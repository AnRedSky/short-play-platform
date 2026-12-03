"""首页聚合：按登录身份返回指标、在制项目、运行任务与待办通知。"""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.dependencies.pagination import PaginationParams
from app.domains.audit.labels import action_label
from app.domains.audit.models import AuditLog
from app.domains.generation.constants import ACTIVE_TASK_STATUSES
from app.domains.generation.models import GenerationTask
from app.domains.notifications.models import Notification
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.domains.projects.models import Project
from app.domains.projects.state_machine import normalize_status
from app.domains.projects.summary import stage_chain
from app.utils.datetime import format_display

# 与前端一致的「在制」口径：草稿与终态不计入。
ACTIVE_PROJECT_STATUSES = frozenset(
    {
        "创意策划中",
        "剧本创作中",
        "待剧本审核",
        "生产准备中",
        "生产中",
        "后期制作中",
        "质量检测中",
        "待最终审核",
        "已完成",
        "已暂停",
        "异常中",
    }
)
PROJECT_LIMIT = 6
TASK_LIMIT = 8
NOTICE_LIMIT = 6
AUDIT_LIMIT = 6


def _accessible_project_ids(
    db: Session, organization_id: UUID, user_id: UUID, permissions: frozenset[str]
) -> list[UUID]:
    return projects_repo.list_accessible_project_ids(
        db, organization_id, user_id=user_id, manage="project.manage" in permissions
    )


def _active_projects(
    db: Session, organization_id: UUID, user_id: UUID, permissions: frozenset[str]
) -> tuple[list[Any], int]:
    rows, total = projects_service.list_projects(
        db,
        organization_id=organization_id,
        user_id=user_id,
        permissions=permissions,
        pagination=PaginationParams(page=1, page_size=50),
    )
    active = [row for row in rows if normalize_status(row.status) in ACTIVE_PROJECT_STATUSES]
    return active, total


def _running_tasks(db: Session, project_ids: list[UUID]) -> list[dict[str, Any]]:
    if not project_ids:
        return []
    rows = db.scalars(
        select(GenerationTask)
        .where(
            GenerationTask.project_id.in_(project_ids),
            GenerationTask.status.in_(ACTIVE_TASK_STATUSES),
        )
        .order_by(GenerationTask.created_at.desc())
        .limit(TASK_LIMIT)
    ).all()
    codes = dict(
        db.execute(select(Project.id, Project.code).where(Project.id.in_(project_ids))).all()
    )
    return [
        {
            "id": str(row.id),
            "project_id": str(row.project_id),
            # 页面按业务编号展示，内部标识只用于跳转
            "project_code": codes.get(row.project_id, ""),
            "kind": row.capability,
            "episode_number": row.request_payload.get("episode_number"),
            "status": row.status,
            "attempt_count": int(row.attempt_count or 0),
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def _notices(db: Session, organization_id: UUID, user_id: UUID) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Notification)
        .where(
            Notification.organization_id == organization_id,
            Notification.recipient_user_id == user_id,
        )
        .order_by(Notification.unread.desc(), Notification.last_at.desc())
        .limit(NOTICE_LIMIT)
    ).all()
    return [
        {
            "id": str(row.id),
            "type": row.type,
            "title": row.title,
            "unread": bool(row.unread),
            "state": row.state,
            "link": row.link,
            "at": format_display(row.last_at),
        }
        for row in rows
    ]


def _audits(db: Session, organization_id: UUID, limit: int = AUDIT_LIMIT) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(row.id),
            "action": row.action,
            "action_label": action_label(row.action),
            "resource_type": row.resource_type,
            "resource_id": row.resource_id,
            "result": row.result,
            "time": row.created_at.isoformat(),
            "at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def _metrics(
    db: Session,
    project_ids: list[UUID],
    active_count: int,
    total_projects: int,
    user_id: UUID,
    organization_id: UUID,
) -> list[dict[str, Any]]:
    running = 0
    failed = 0
    if project_ids:
        running = int(
            db.scalar(
                select(func.count())
                .select_from(GenerationTask)
                .where(
                    GenerationTask.project_id.in_(project_ids),
                    GenerationTask.status.in_(ACTIVE_TASK_STATUSES),
                )
            )
            or 0
        )
        failed = int(
            db.scalar(
                select(func.count())
                .select_from(GenerationTask)
                .where(
                    GenerationTask.project_id.in_(project_ids),
                    GenerationTask.status == "failed",
                )
            )
            or 0
        )
    unread = int(
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.organization_id == organization_id,
                Notification.recipient_user_id == user_id,
                Notification.unread.is_(True),
            )
        )
        or 0
    )
    return [
        {"label": "在制项目", "value": active_count, "hint": f"共 {total_projects} 个"},
        {
            "label": "运行任务",
            "value": running,
            "hint": f"失败 {failed}" if failed else "无失败任务",
        },
        {"label": "待处理", "value": unread, "hint": "待办与通知"},
        {"label": "预算占用", "value": "按项目汇总", "hint": "进入项目查看明细"},
    ]


def build_home(
    db: Session,
    *,
    organization_id: UUID,
    user_id: UUID,
    permissions: frozenset[str] | set[str],
    identity: dict[str, Any],
) -> dict[str, Any]:
    """首页一次往返：身份、指标、阶段链、在制项目、运行任务、通知与审计。"""
    perms = frozenset(permissions)
    project_ids = _accessible_project_ids(db, organization_id, user_id, perms)
    active, total_projects = _active_projects(db, organization_id, user_id, perms)
    focus = active[0] if active else None
    return {
        "identity": identity,
        "permissions": sorted(perms),
        "metrics": _metrics(db, project_ids, len(active), total_projects, user_id, organization_id),
        "pipeline": stage_chain(normalize_status(focus.status)) if focus is not None else [],
        "projects": [
            projects_service.serialize_project(row) for row in active[:PROJECT_LIMIT]
        ],
        "tasks": _running_tasks(db, project_ids),
        "notifications": _notices(db, organization_id, user_id),
        "audits": _audits(db, organization_id),
    }
