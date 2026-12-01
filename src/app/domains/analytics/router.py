"""Analytics HTTP contract: enterprise and personal production views."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_any_permission
from app.dependencies.db import get_db
from app.domains.analytics import service as analytics_service
from app.public.exceptions import permission_denied
from app.public.schemas import envelope

router = APIRouter(tags=["analytics"])


@router.get("/analytics/{scope}")
def read_analytics(
    scope: str,
    principal: Principal = Depends(
        require_any_permission("project.read", "analytics.read", "analytics.own")
    ),
    db: Session = Depends(get_db),
) -> dict:
    """产能与成本分析；``scope`` 只接受企业与企业内个人两个口径。"""
    if scope not in {"enterprise", "me"}:
        return envelope({}, {"scope": scope, "supported": ["enterprise", "me"]})
    if principal.organization_id is None:
        raise permission_denied("Organization is required for analytics")
    return envelope(
        analytics_service.build_analytics(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user.id,
            scope=scope,
        )
    )
