"""Audit log HTTP contract: read-only, append-only records."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audit import service as audit_service
from app.domains.audit.labels import (
    RESOURCE_LABELS,
    RESULT_LABELS,
    action_label,
    change_summary,
    src_label,
)
from app.domains.audit.models import AuditLog
from app.domains.audit.schemas import AuditLogRead
from app.public.schemas import envelope

router = APIRouter(prefix="/audit-logs", tags=["audit"])


def _serialize(log: AuditLog, display_name: str | None = None) -> dict:
    details = log.details or {}
    resource_label = RESOURCE_LABELS.get(log.resource_type, log.resource_type)
    business_id = (
        details.get("code") or details.get("project_code") or display_name or log.resource_id or ""
    )
    if not business_id and log.resource_type == "user":
        # 登录失败时没有匹配到账号，对象不能空着，也不能把猜的账号铺出来。
        business_id = "未匹配账号"
    object_label = f"{resource_label} {business_id}".strip()
    actor_name = log.actor.full_name if log.actor is not None else "系统"
    return AuditLogRead(
        id=log.id,
        actor_user_id=log.actor_user_id,
        action=log.action,
        action_label=action_label(log.action),
        resource_type=log.resource_type,
        resource_id=log.resource_id,
        result=RESULT_LABELS.get(log.result, log.result),
        result_code=log.result,
        request_id=log.request_id,
        details=details,
        created_at=log.created_at,
        time=log.created_at,
        actor=actor_name,
        object=object_label,
        change=change_summary(details),
        src=src_label(details, log.request_id),
        link=details.get("link"),
    ).model_dump(mode="json")


@router.get("")
def list_audit_logs(
    pagination: PaginationParams = Depends(get_pagination),
    action: str | None = Query(default=None, max_length=80),
    resource_type: str | None = Query(default=None, max_length=60),
    result: str | None = Query(default=None, max_length=20),
    q: str | None = Query(default=None, max_length=120),
    principal: Principal = Depends(require_permission("audit.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = audit_service.list_logs(
        db,
        organization_id=principal.organization_id,
        action=action,
        resource_type=resource_type,
        result=result,
        query_text=q,
        pagination=pagination,
    )
    names = audit_service.resource_display_names(db, rows)
    return envelope(
        [
            _serialize(log, names.get(f"{log.resource_type}:{log.resource_id}"))
            for log in rows
        ],
        pagination.meta(total),
    )
