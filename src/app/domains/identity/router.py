"""Identity and enterprise views: 身份字典与企业主体概览。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.organizations import service as organizations_service
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["identity"])


@router.get("/identities")
def list_identities(
    principal: Principal = Depends(require_permission("org.read")),
    db: Session = Depends(get_db),
) -> dict:
    """身份字典：组织内有效成员及其角色与生效权限。"""
    if principal.organization_id is None:
        return envelope([], {"total": 0})
    rows = organizations_service.list_identities(db, principal.organization_id)
    return envelope(rows, {"total": len(rows)})


@router.get("/orgs/enterprise")
def read_enterprise(
    principal: Principal = Depends(require_permission("org.read")),
    db: Session = Depends(get_db),
) -> dict:
    """企业主体概览：成员、部门、项目与预算均由库内数据聚合。"""
    if principal.organization_id is None:
        raise not_found("Organization not found")
    organization = organizations_service.get_organization_for_member_or_404(
        db, principal.organization_id, principal.user.id
    )
    return envelope(organizations_service.enterprise_profile(db, organization))
