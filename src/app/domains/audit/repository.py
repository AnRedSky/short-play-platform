"""Audit log data access."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.dependencies.pagination import PaginationParams
from app.domains.audit.labels import ACTION_LABELS, RESOURCE_LABELS
from app.domains.audit.models import AuditLog


def _codes_matching_label(text: str) -> list[str]:
    """界面显示的是中文动作，搜索也得认中文；这里把中文反查成动作码。"""
    keyword = text.strip()
    if not keyword:
        return []
    return [code for code, label in ACTION_LABELS.items() if keyword in label]


def _resources_matching_label(text: str) -> list[str]:
    keyword = text.strip()
    if not keyword:
        return []
    return [code for code, label in RESOURCE_LABELS.items() if keyword in label]


def add_log(
    db: Session,
    *,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    organization_id: UUID | None = None,
    result: str = "success",
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    log = AuditLog(
        actor_user_id=actor_user_id,
        organization_id=organization_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        result=result,
        request_id=request_id,
        details=details or {},
    )
    db.add(log)
    db.flush()
    return log


def find_by_action_and_resource(
    db: Session, *, action: str, resource_type: str, resource_id: str
) -> AuditLog | None:
    return db.scalar(
        select(AuditLog).where(
            AuditLog.action == action,
            AuditLog.resource_type == resource_type,
            AuditLog.resource_id == resource_id,
        )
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
    extra_resource_ids: list[str] | None = None,
) -> tuple[list[AuditLog], int]:
    filters = [AuditLog.organization_id == organization_id]
    if action:
        filters.append(AuditLog.action == action)
    if resource_type:
        filters.append(AuditLog.resource_type == resource_type)
    if result:
        filters.append(AuditLog.result == result)
    if query_text:
        pattern = f"%{query_text.strip()}%"
        condition = (
            AuditLog.action.ilike(pattern)
            | AuditLog.resource_type.ilike(pattern)
            | AuditLog.resource_id.ilike(pattern)
        )
        label_codes = _codes_matching_label(query_text)
        if label_codes:
            condition = condition | AuditLog.action.in_(label_codes)
        resource_codes = _resources_matching_label(query_text)
        if resource_codes:
            condition = condition | AuditLog.resource_type.in_(resource_codes)
        if extra_resource_ids:
            # 对象列显示的是项目编号，按编号搜也得命中。
            condition = condition | AuditLog.resource_id.in_(extra_resource_ids)
        filters.append(condition)
    query = select(AuditLog).where(*filters)
    count_query = select(func.count(AuditLog.id)).where(*filters)
    rows = db.scalars(
        query.order_by(AuditLog.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()
    total = int(db.scalar(count_query) or 0)
    return list(rows), total
