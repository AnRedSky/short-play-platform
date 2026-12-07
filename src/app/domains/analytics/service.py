"""Analytics aggregation: enterprise and personal production/cost views."""

from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.domains.delivery.models import EpisodeOutput
from app.domains.generation.models import GenerationTask, UsageRecord
from app.domains.projects.models import Project
from app.domains.quality.models import QualityReport

_CAPABILITY_LABELS = {
    "video.generate": "视频生成",
    "video.edit": "视频编辑",
    "image.generate": "图像生成",
    "image.edit": "图像编辑",
    "audio.tts": "语音合成",
    "audio.asr": "语音识别",
    "quality.check": "质量检测",
    "media.render": "合成与转码",
}


def _cost_by_project(db: Session, project_ids: list[UUID]) -> dict[UUID, float]:
    if not project_ids:
        return {}
    rows = db.execute(
        select(UsageRecord.project_id, func.coalesce(func.sum(UsageRecord.amount), 0))
        .where(UsageRecord.project_id.in_(project_ids))
        .group_by(UsageRecord.project_id)
    ).all()
    return {project_id: float(amount or 0) for project_id, amount in rows}


def _outputs_by_project(db: Session, project_ids: list[UUID]) -> dict[UUID, int]:
    if not project_ids:
        return {}
    rows = db.execute(
        select(
            EpisodeOutput.project_id,
            func.count(func.distinct(EpisodeOutput.episode_number)),
        )
        .where(EpisodeOutput.project_id.in_(project_ids))
        .group_by(EpisodeOutput.project_id)
    ).all()
    return {project_id: int(count or 0) for project_id, count in rows}


def _quality_by_project(db: Session, project_ids: list[UUID]) -> dict[UUID, str]:
    if not project_ids:
        return {}
    rows = db.scalars(
        select(QualityReport)
        .where(QualityReport.project_id.in_(project_ids))
        .order_by(QualityReport.created_at.asc())
    ).all()
    latest: dict[UUID, str] = {}
    labels = {"PASS": "通过", "REVIEW_REQUIRED": "待复核", "FAIL": "未通过"}
    for report in rows:
        latest[report.project_id] = labels.get(report.result, report.result)
    return latest


def _task_mix(db: Session, project_ids: list[UUID]) -> list[dict]:
    if not project_ids:
        return []
    rows = db.execute(
        select(
            GenerationTask.capability,
            func.count(GenerationTask.id),
            func.sum(case((GenerationTask.status == "failed", 1), else_=0)),
        )
        .where(GenerationTask.project_id.in_(project_ids))
        .group_by(GenerationTask.capability)
        .order_by(GenerationTask.capability)
    ).all()
    return [
        {
            "kind": _CAPABILITY_LABELS.get(capability, capability),
            "count": int(total or 0),
            "failed": int(failed or 0),
        }
        for capability, total, failed in rows
    ]


def build_analytics(
    db: Session, *, organization_id: UUID, user_id: UUID, scope: str
) -> dict:
    """按企业或个人口径聚合项目产能与成本；不引入无法核验的口径指标。"""
    if scope == "me":
        projects = list(
            db.scalars(
                select(Project)
                .where(
                    Project.organization_id == organization_id,
                    Project.owner_user_id == user_id,
                    Project.deleted_at.is_(None),
                )
                .order_by(Project.created_at.desc())
            ).all()
        )
    else:
        projects = list(
            db.scalars(
                select(Project)
                .where(
                    Project.organization_id == organization_id,
                    Project.deleted_at.is_(None),
                )
                .order_by(Project.created_at.desc())
            ).all()
        )

    project_ids = [project.id for project in projects]
    costs = _cost_by_project(db, project_ids)
    outputs = _outputs_by_project(db, project_ids)
    quality = _quality_by_project(db, project_ids)

    by_project = [
        {
            "project": project.code,
            # 只给编号，五个项目的表就变成一串相似代号，认人要回去翻项目列表；名称一起给。
            "project_name": project.title,
            "episodes": project.episodes,
            "done": project.done_episodes,
            "stage": project.status,
            "cost": round(costs.get(project.id, 0.0), 2),
            "quality": quality.get(project.id, project.quality or "—"),
        }
        for project in projects
    ]
    total = len(projects)
    stage_counts: dict[str, int] = {}
    for project in projects:
        stage_counts[project.status] = stage_counts.get(project.status, 0) + 1
    by_stage = [
        {
            "stage": stage,
            "count": count,
            "ratio": f"{round(count / total * 100) if total else 0}%",
        }
        for stage, count in sorted(stage_counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "kpis": {
            "projects": total,
            "episodes": sum(outputs.values()),
            "cost": round(sum(costs.values()), 2),
        },
        "by_project": by_project,
        "by_stage": by_stage,
        "task_mix": _task_mix(db, project_ids),
    }
