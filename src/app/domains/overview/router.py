"""首页聚合 HTTP 契约。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.overview import service as overview_service
from app.domains.users.schemas import UserRead
from app.public.exceptions import authentication_required
from app.public.schemas import envelope

router = APIRouter(tags=["overview"])


@router.get("/workspace/home")
def read_home(
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """首页聚合：身份、指标、阶段链、在制项目、运行任务、待办通知与最近审计。"""
    if principal.organization_id is None:
        raise authentication_required()
    identity = UserRead.model_validate(principal.user).model_dump(mode="json")
    identity["organization_id"] = str(principal.organization_id)
    return envelope(
        overview_service.build_home(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user.id,
            permissions=principal.permissions,
            identity=identity,
        )
    )
