"""项目删除口径：回收站、恢复与彻底删除。

删除不直接抹行：先把项目标记为已删除，列表、详情与统计全部看不到；恢复只清标记，彻底删除
才真正移除项目行并清理素材文件。这里把「能不能删、会删掉什么、删完留什么」算在一处，路由只
负责权限与审计。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import ceil
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.assets.models import AssetUploadSession, ExportJob, MediaAsset
from app.domains.creation.models import (
    Character,
    Episode,
    ProductionScene,
    Shot,
    Storyboard,
)
from app.domains.generation.constants import ACTIVE_TASK_STATUSES
from app.domains.generation.models import GenerationTask, UsageRecord
from app.domains.projects.models import Project, WorkspaceContent
from app.domains.projects.service import serialize_project
from app.domains.projects.state_machine import normalize_status
from app.infrastructure import storage
from app.public.exceptions import conflict

DELETABLE_STATUSES: frozenset[str] = frozenset({"草稿", "已终止"})
RETENTION_DAYS = 30


def remaining_days(deleted_at: datetime | None) -> int:
    """回收站里的建议处理期限；只用于提示，不触发任何自动删除。"""
    if deleted_at is None:
        return 0
    deadline = deleted_at + timedelta(days=RETENTION_DAYS)
    return max(0, ceil((deadline - datetime.now(UTC)).total_seconds() / 86400))


def running_task_count(db: Session, project_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count(GenerationTask.id)).where(
                GenerationTask.project_id == project_id,
                GenerationTask.status.in_(ACTIVE_TASK_STATUSES),
            )
        )
        or 0
    )


def _count(db: Session, model, project_id: UUID) -> int:
    return int(
        db.scalar(select(func.count()).select_from(model).where(model.project_id == project_id))
        or 0
    )


def _shot_count(db: Session, project_id: UUID) -> int:
    """镜头挂在分镜上，分镜才挂项目；按分镜回连计数，避免把别的项目镜头算进来。"""
    return int(
        db.scalar(
            select(func.count(Shot.id))
            .join(Storyboard, Storyboard.id == Shot.storyboard_id)
            .join(Episode, Episode.id == Storyboard.episode_id)
            .where(Episode.project_id == project_id)
        )
        or 0
    )


def _counts(db: Session, project_id: UUID) -> list[dict[str, Any]]:
    """删除会带走的对象数量。审计记录不在其中：它是独立只增账本，不随项目删除。"""
    return [
        {"key": "episodes", "label": "分集", "value": _count(db, Episode, project_id)},
        {"key": "characters", "label": "人物", "value": _count(db, Character, project_id)},
        {"key": "scenes", "label": "制作场景", "value": _count(db, ProductionScene, project_id)},
        {"key": "shots", "label": "镜头", "value": _shot_count(db, project_id)},
        {"key": "assets", "label": "素材", "value": _count(db, MediaAsset, project_id)},
        {
            "key": "tasks",
            "label": "生成任务",
            "value": _count(db, GenerationTask, project_id),
        },
        {
            "key": "usages",
            "label": "费用记录",
            "value": _count(db, UsageRecord, project_id),
        },
        {
            "key": "workspace",
            "label": "工作区内容",
            "value": _count(db, WorkspaceContent, project_id),
        },
    ]


def preview(db: Session, project: Project) -> dict[str, Any]:
    status = normalize_status(project.status)
    running = running_task_count(db, project.id)
    blocked = ""
    if status not in DELETABLE_STATUSES:
        blocked = "只有草稿或已终止项目可以移入回收站；在制项目请先在生命周期里终止或归档"
    elif running:
        blocked = f"项目还有 {running} 个排队或执行中的任务，先到任务台取消后再删除"
    return {
        "id": project.code,
        "recordId": str(project.id),
        "name": project.title,
        "status": status,
        "deletable": not blocked,
        "blockedReason": blocked,
        "runningTasks": running,
        "counts": _counts(db, project.id),
    }


def assert_deletable(db: Session, project: Project) -> None:
    status = normalize_status(project.status)
    if status not in DELETABLE_STATUSES:
        raise conflict(
            "只有草稿或已终止项目可以移入回收站",
            {"status": status, "allowedStatuses": sorted(DELETABLE_STATUSES)},
        )
    running = running_task_count(db, project.id)
    if running:
        raise conflict(
            "项目还有排队或执行中的任务，先取消任务再删除",
            {"runningTasks": running},
        )


def mark_deleted(
    db: Session, project: Project, *, actor_user_id: UUID | None, reason: str
) -> None:
    assert_deletable(db, project)
    project.deleted_at = datetime.now(UTC)
    project.deleted_by = actor_user_id
    project.delete_reason = reason.strip()[:500]
    db.flush()


def restore(db: Session, project: Project) -> None:
    if project.deleted_at is None:
        raise conflict("项目不在回收站", {"id": project.code})
    duplicate = db.scalar(
        select(Project).where(
            Project.organization_id == project.organization_id,
            Project.code == project.code,
            Project.deleted_at.is_(None),
        )
    )
    if duplicate is not None:
        raise conflict(
            "项目编号已被同组织的新项目占用，无法恢复；请先处理占用编号的项目",
            {"code": project.code, "occupiedBy": str(duplicate.id)},
        )
    project.deleted_at = None
    project.deleted_by = None
    project.delete_reason = ""
    db.flush()


def collect_storage_keys(db: Session, project_id: UUID) -> list[str]:
    """彻底删除前先取出文件键：项目行删掉后，素材记录会被级联清理，键就查不到了。"""
    keys: list[str] = []
    keys.extend(
        str(key)
        for key in db.scalars(
            select(MediaAsset.storage_key).where(MediaAsset.project_id == project_id)
        ).all()
        if key
    )
    keys.extend(
        str(key)
        for key in db.scalars(
            select(AssetUploadSession.storage_key).where(
                AssetUploadSession.project_id == project_id
            )
        ).all()
        if key
    )
    keys.extend(
        str(key)
        for key in db.scalars(
            select(ExportJob.output_key).where(
                ExportJob.project_id == project_id, ExportJob.output_key.is_not(None)
            )
        ).all()
        if key
    )
    return sorted(set(keys))


def purge(db: Session, project: Project) -> tuple[list[dict[str, Any]], list[str]]:
    """彻底删除：返回删除前数量与待清理文件键；数据库级联在 flush 时生效。"""
    if project.deleted_at is None:
        raise conflict("只有回收站里的项目才能彻底删除", {"id": project.code})
    counts = _counts(db, project.id)
    keys = collect_storage_keys(db, project.id)
    db.delete(project)
    db.flush()
    return counts, keys


def delete_files(keys: list[str]) -> list[str]:
    """文件清理失败不回滚数据库；把失败的键交给审计，后续可用存储清理任务补。"""
    failed: list[str] = []
    for key in keys:
        if not storage.delete(key) and storage.exists(key):
            failed.append(key)
    return failed


def serialize_trash_row(project: Project) -> dict[str, Any]:
    row = serialize_project(project)
    row.update(
        {
            "deletedAt": project.deleted_at.isoformat() if project.deleted_at else "",
            "deletedBy": (
                project.deleted_by_user.full_name
                if project.deleted_by_user is not None
                else ""
            ),
            "deleteReason": project.delete_reason or "",
            "remainingDays": remaining_days(project.deleted_at),
        }
    )
    return row
