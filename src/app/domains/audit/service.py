"""Audit business rules: one place that writes privileged-action records."""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.dependencies.pagination import PaginationParams
from app.domains.audit import repository as audit_repo
from app.domains.audit.context import current_organization_id as audit_organization_id
from app.domains.audit.models import AuditLog
from app.domains.organizations import repository as organizations_repo


def _resolve_organization_id(
    db: Session, actor_user_id: UUID | None, organization_id: UUID | None
) -> UUID | None:
    """Keep audit rows tenant-scoped without threading org through every caller."""
    if organization_id is not None:
        return organization_id
    request_scope = audit_organization_id.get()
    if request_scope is not None:
        return request_scope
    if actor_user_id is None:
        return None
    return organizations_repo.primary_organization_id(db, actor_user_id)


def record(
    db: Session,
    *,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    organization_id: UUID | None = None,
    result: str = "success",
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Append one audit entry. The caller owns the surrounding transaction."""
    return audit_repo.add_log(
        db,
        actor_user_id=actor_user_id,
        organization_id=_resolve_organization_id(db, actor_user_id, organization_id),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        result=result,
        request_id=request_id,
        details=details,
    )


def list_logs(
    db: Session,
    *,
    organization_id: UUID,
    action: str | None,
    resource_type: str | None,
    result: str | None,
    query_text: str | None,
    pagination: PaginationParams,
) -> tuple[list[AuditLog], int]:
    extra_ids = _project_ids_matching_code(db, organization_id, query_text)
    return audit_repo.list_logs(
        db,
        organization_id=organization_id,
        action=action,
        resource_type=resource_type,
        result=result,
        query_text=query_text,
        pagination=pagination,
        extra_resource_ids=extra_ids,
    )


def _project_ids_matching_code(
    db: Session, organization_id: UUID, query_text: str | None
) -> list[str]:
    """对象列显示项目编号，按编号搜索时先把编号换成内部主键再进过滤。"""
    from sqlalchemy import select

    from app.domains.projects.models import Project

    keyword = (query_text or "").strip()
    if not keyword:
        return []
    rows = db.execute(
        select(Project.id).where(
            Project.organization_id == organization_id,
            Project.code.ilike(f"%{keyword}%"),
        )
    ).all()
    return [str(project_id) for (project_id,) in rows]


def project_codes(db: Session, rows: list[AuditLog]) -> dict[str, str]:
    """项目类留痕的对象列要给项目编号，不能把内部主键直接铺到列表上。"""
    from sqlalchemy import select

    from app.domains.projects.models import Project

    wanted: set[UUID] = set()
    for row in rows:
        if row.resource_type != "project" or not row.resource_id:
            continue
        try:
            wanted.add(UUID(str(row.resource_id)))
        except (TypeError, ValueError):
            continue
    if not wanted:
        return {}
    found = db.execute(select(Project.id, Project.code).where(Project.id.in_(wanted))).all()
    return {str(project_id): code for project_id, code in found}
