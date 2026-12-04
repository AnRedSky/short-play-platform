"""Authentication HTTP contract."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.dependencies.auth import Principal, get_principal
from app.dependencies.db import get_db
from app.domains.audit import service as audit_service
from app.domains.auth import service as auth_service
from app.domains.auth.schemas import (
    BootstrapRequest,
    LoginRequest,
    LogoutRequest,
    MeRead,
    OwnProfileUpdate,
    PasswordChangeRequest,
    RefreshRequest,
    UserRead,
)
from app.domains.roles import service as roles_service
from app.public.constants import USER_AGENT_HEADER
from app.public.exceptions import authentication_required
from app.public.schemas import envelope

router = APIRouter(prefix="/auth", tags=["auth"])


def _attempted_organization_id(db: Session, email: str):
    """登录失败也要落到被尝试账号所属的组织，组织管理员才看得到这条留痕。

    只用于写库，不改变对外回执：账号不存在或不属于任何组织时返回空，避免借登录接口试探账号。
    """
    from app.domains.organizations import service as organizations_service
    from app.domains.users import repository as users_repo

    user = users_repo.get_user_by_email(db, email.strip().lower())
    if user is None:
        return None
    return organizations_service.primary_organization_id(db, user.id)


def _token_payload(tokens: dict) -> dict:
    return {
        "access_token": tokens["access_token"],
        "token_type": tokens["token_type"],
        "expires_in": tokens["expires_in"],
        "refresh_token": tokens["refresh_token"],
        "user": UserRead.model_validate(tokens["user"]).model_dump(mode="json"),
    }


def _me_payload(db: Session, principal: Principal) -> dict:
    roles = (
        roles_service.user_role_codes(
            db, user_id=principal.user.id, organization_id=principal.organization_id
        )
        if principal.organization_id and principal.user is not None
        else []
    )
    return MeRead(
        user=UserRead.model_validate(principal.user),
        organization_id=principal.organization_id,
        permissions=sorted(principal.permissions),
        roles=sorted(roles),
        password_min_length=get_settings().password_min_length,
    ).model_dump(mode="json")


@router.post("/bootstrap")
def bootstrap(
    payload: BootstrapRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    user = auth_service.bootstrap_first_administrator(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        organization_name=payload.organization_name,
    )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="identity.bootstrap",
        resource_type="user",
        resource_id=str(user.id),
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return envelope(UserRead.model_validate(user).model_dump(mode="json"))


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    request_id = getattr(request.state, "request_id", None)
    try:
        tokens = auth_service.authenticate(
            db,
            email=payload.email,
            password=payload.password,
            user_agent=request.headers.get(USER_AGENT_HEADER),
        )
    except Exception:
        db.rollback()
        audit_service.record(
            db,
            actor_user_id=None,
            action="identity.login",
            resource_type="user",
            result="failure",
            organization_id=_attempted_organization_id(db, payload.email),
            request_id=request_id,
            details={"email": payload.email.strip().lower(), "reason": "账号或口令不正确"},
        )
        db.commit()
        raise
    audit_service.record(
        db,
        actor_user_id=tokens["user"].id,
        action="identity.login",
        resource_type="user",
        resource_id=str(tokens["user"].id),
        request_id=request_id,
    )
    db.commit()
    return envelope(_token_payload(tokens))


@router.post("/refresh")
def refresh(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    tokens = auth_service.refresh(
        db,
        raw_refresh_token=payload.refresh_token,
        user_agent=request.headers.get(USER_AGENT_HEADER),
    )
    db.commit()
    return envelope(_token_payload(tokens))


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    db: Session = Depends(get_db),
) -> dict:
    auth_service.revoke(db, raw_refresh_token=payload.refresh_token)
    db.commit()
    return envelope({"revoked": True})


@router.get("/me")
def me(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)) -> dict:
    if principal.user is None:
        raise authentication_required()
    return envelope(_me_payload(db, principal))


@router.patch("/me/profile")
def update_own_profile(
    payload: OwnProfileUpdate,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> dict:
    """只更新本人展示信息：账号、角色、部门仍由组织管理员维护。"""
    if principal.user is None:
        raise authentication_required()
    changed = auth_service.update_own_profile(
        db,
        principal.user,
        full_name=payload.full_name,
        nickname=payload.nickname,
        fields_set=payload.model_fields_set,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="identity.profile.updated",
        resource_type="user",
        resource_id=str(principal.user.id),
        request_id=getattr(request.state, "request_id", None),
        details={"changed_fields": sorted(changed)},
    )
    db.commit()
    return envelope(_me_payload(db, principal))


@router.post("/me/password")
def change_own_password(
    payload: PasswordChangeRequest,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> dict:
    """校验当前口令后换密，并只保留当前设备的新会话。"""
    if principal.user is None:
        raise authentication_required()
    tokens = auth_service.change_own_password(
        db,
        principal.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        user_agent=request.headers.get(USER_AGENT_HEADER),
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="identity.password.changed",
        resource_type="user",
        resource_id=str(principal.user.id),
        request_id=getattr(request.state, "request_id", None),
        details={"other_sessions_revoked": True},
    )
    db.commit()
    return envelope(_token_payload(tokens))


@router.post("/me/revoke-all")
def revoke_all(
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
) -> dict:
    count = auth_service.revoke_all_for_user(db, principal.user.id)
    db.commit()
    return envelope({"revoked_sessions": count})
