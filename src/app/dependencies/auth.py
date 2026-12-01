"""Authentication and authorization dependencies for the HTTP layer.

* ``get_current_user`` validates the bearer token and returns the ORM user.
* ``get_current_active_user`` is the "must still be active" variant used by
  every protected route.
* ``get_principal`` adds the organization scope and the permission set.
* ``require_permission(code)`` builds a guard for a single permission code.
"""

from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.dependencies.db import get_db
from app.domains.audit.context import current_organization_id as audit_organization_id
from app.domains.organizations import repository as organizations_repo
from app.domains.roles.service import permission_codes_for_user
from app.domains.users.models import User
from app.domains.users.repository import get_user_by_id
from app.public.constants import AUTHORIZATION_HEADER
from app.public.exceptions import authentication_required, permission_denied

CLAIMS_STATE_KEY = "access_token_claims"


@dataclass(frozen=True)
class Principal:
    """Authenticated request identity: user, organization scope and permissions."""

    user: User
    organization_id: UUID | None
    permissions: frozenset[str]


def _bearer_claims(request: Request) -> dict:
    header = request.headers.get(AUTHORIZATION_HEADER, "")
    scheme, _, credentials = header.partition(" ")
    if scheme.lower() != "bearer" or not credentials.strip():
        raise authentication_required()
    # Imported lazily: the token policy belongs to the auth domain, the dependency
    # only consumes it, which keeps the import graph one-directional.
    from app.domains.auth.tokens import decode_access_token

    try:
        claims = decode_access_token(credentials.strip())
        UUID(str(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise authentication_required("Invalid or expired access token") from None
    return claims


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    audit_organization_id.set(None)
    claims = _bearer_claims(request)
    user = get_user_by_id(db, UUID(str(claims["sub"])))
    if user is None or not user.is_active:
        raise authentication_required("User is no longer active")
    setattr(request.state, CLAIMS_STATE_KEY, claims)

    organization_id = None
    if claims.get("org"):
        try:
            organization_id = UUID(str(claims["org"]))
        except ValueError:
            organization_id = None
    request.state.organization_id = organization_id
    audit_organization_id.set(organization_id)
    if organization_id is not None and not organizations_repo.is_active_member(
        db, organization_id, user.id
    ):
        raise authentication_required("Organization membership is no longer active")
    return user


def get_current_active_user(user: User = Depends(get_current_user)) -> User:
    """Routes that need an active account depend on this, not on the raw token."""
    return user


def get_principal(
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Principal:
    return Principal(
        user=user,
        organization_id=getattr(request.state, "organization_id", None),
        permissions=permission_codes_for_user(
            db, user.id, getattr(request.state, "organization_id", None)
        ),
    )


def require_permission(code: str):
    """Build a dependency enforcing one permission code."""

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if code not in principal.permissions:
            raise permission_denied(f"Permission '{code}' is required")
        return principal

    return dependency


def require_any_permission(*codes: str):
    """任一权限即可通过：用于同一动作有多种授权口径的接口（如自持模型与企业模型）。"""
    required = tuple(dict.fromkeys(codes))

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.permissions.intersection(required):
            raise permission_denied(
                "One of the following permissions is required: " + ", ".join(required),
                {"required_any": list(required)},
            )
        return principal

    return dependency
