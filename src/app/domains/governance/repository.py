"""治理明细查询：只读聚合既有表，不新增事实来源。"""

from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import Select, desc, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.domains.compliance.models import RightRecord
from app.domains.generation.models import GenerationTask, TaskAttempt, UsageRecord
from app.domains.models.models import CapabilityRoute, ModelProfile
from app.domains.organizations.models import OffboardingRecord
from app.domains.projects.models import Project, ProjectMember
from app.domains.quality.models import QualityIssue, QualityReport
from app.domains.roles.models import Role
from app.domains.users.models import User


def list_invocations(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    offset: int,
    limit: int,
) -> tuple[list[tuple[UsageRecord, TaskAttempt | None, GenerationTask | None]], int]:
    query: Select = select(UsageRecord)
    if project_id is not None:
        query = query.where(UsageRecord.project_id == project_id)
    else:
        query = query.where(UsageRecord.project_id.in_(project_ids))
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    usage_rows = db.scalars(
        query.order_by(desc(UsageRecord.created_at), desc(UsageRecord.code))
        .offset(offset)
        .limit(limit)
    ).all()
    attempt_ids = [row.attempt_id for row in usage_rows if row.attempt_id]
    task_ids = [row.task_id for row in usage_rows if row.task_id]
    attempts = (
        {
            row.id: row
            for row in db.scalars(
                select(TaskAttempt).where(TaskAttempt.id.in_(attempt_ids))
            ).all()
        }
        if attempt_ids
        else {}
    )
    tasks = (
        {
            row.id: row
            for row in db.scalars(
                select(GenerationTask).where(GenerationTask.id.in_(task_ids))
            ).all()
        }
        if task_ids
        else {}
    )
    return [
        (row, attempts.get(row.attempt_id), tasks.get(row.task_id)) for row in usage_rows
    ], total


def list_expired_rights(
    db: Session, *, today: date, project_ids: list[UUID]
) -> list[RightRecord]:
    return list(
        db.scalars(
            select(RightRecord).where(
                RightRecord.project_id.in_(project_ids),
                RightRecord.expires_on.is_not(None),
                RightRecord.expires_on < today,
            )
        ).all()
    )


def list_blocking_issues(
    db: Session, *, project_ids: list[UUID]
) -> list[tuple[QualityIssue, QualityReport]]:
    rows = db.execute(
        select(QualityIssue, QualityReport)
        .join(QualityReport, QualityReport.id == QualityIssue.report_id)
        .where(
            QualityReport.project_id.in_(project_ids),
            QualityIssue.blocking.is_(True),
            QualityIssue.status != "已关闭",
        )
    ).all()
    return [(issue, report) for issue, report in rows]


def list_overrun_projects(db: Session, *, project_ids: list[UUID]) -> list[Project]:
    return list(
        db.scalars(
            select(Project).where(
                Project.id.in_(project_ids),
                Project.budget > 0,
                Project.actual >= Project.budget,
            )
        ).all()
    )


def list_capability_routes(db: Session, *, organization_id: UUID) -> list[CapabilityRoute]:
    return list(
        db.scalars(
            select(CapabilityRoute)
            .where(CapabilityRoute.organization_id == organization_id)
            .order_by(CapabilityRoute.capability.asc())
        ).all()
    )


def profiles_by_id(db: Session, ids: list[UUID]) -> dict[UUID, ModelProfile]:
    if not ids:
        return {}
    rows = db.scalars(select(ModelProfile).where(ModelProfile.id.in_(ids))).all()
    return {row.id: row for row in rows}


def list_project_members(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    query: str | None = None,
) -> list[tuple[ProjectMember, Project, User]]:
    statement = (
        select(ProjectMember, Project, User)
        .join(Project, Project.id == ProjectMember.project_id)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.is_active.is_(True))
    )
    if project_id is not None:
        statement = statement.where(ProjectMember.project_id == project_id)
    else:
        statement = statement.where(ProjectMember.project_id.in_(project_ids))
    # 页面有搜索框，就得真的能搜：项目编码、项目名、成员姓名与账号都参与匹配。
    keyword = (query or "").strip()
    if keyword:
        pattern = f"%{keyword}%"
        statement = statement.where(
            or_(
                Project.code.ilike(pattern),
                Project.title.ilike(pattern),
                User.email.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )
    return [(member, project, user) for member, project, user in db.execute(statement).all()]


def list_offboarding(
    db: Session,
    *,
    organization_id: UUID,
    query: str | None = None,
    days: int | None = None,
    month: str | None = None,
) -> list[tuple[OffboardingRecord, User | None, User | None]]:
    """离职记录连同离职人与接手人一起取出：台账要显示接手对象，不能只回编号。

    记录会一直累积，台账必须能按时间收窄、能按人找：关键字同时匹配离职人与接手人的姓名与账号。
    月份按中国时区切分——数据库存的是世界时，直接按月截断会把月初月末各八小时的记录算错月份。
    """
    handover = aliased(User)
    statement = (
        select(OffboardingRecord, User, handover)
        .outerjoin(User, User.id == OffboardingRecord.user_id)
        .outerjoin(handover, handover.id == OffboardingRecord.handover_to_user_id)
        .where(OffboardingRecord.organization_id == organization_id)
    )
    if days is not None:
        statement = statement.where(
            OffboardingRecord.completed_at >= func.now() - timedelta(days=days)
        )
    if month:
        # 月份按中国时区切分：数据库存世界时，直接按月截断会把月初月末各八小时的记录算错月份。
        start = datetime.strptime(month, "%Y-%m")
        end = (start + timedelta(days=32)).replace(day=1)
        local_month = func.timezone("Asia/Shanghai", OffboardingRecord.completed_at)
        statement = statement.where(local_month >= start, local_month < end)
    if query:
        pattern = f"%{query.strip()}%"
        statement = statement.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                handover.full_name.ilike(pattern),
                handover.email.ilike(pattern),
            )
        )
    rows = db.execute(statement.order_by(desc(OffboardingRecord.completed_at))).all()
    return [(record, user, handover_user) for record, user, handover_user in rows]


def project_codes(db: Session, ids: list[str]) -> dict[str, str]:
    """把离职记录里的项目编号还原成项目编码：详情要能说清回收的是哪几部作品。"""
    wanted: list[UUID] = []
    for raw in ids:
        try:
            wanted.append(UUID(str(raw)))
        except (TypeError, ValueError):
            continue
    if not wanted:
        return {}
    rows = db.execute(select(Project.id, Project.code).where(Project.id.in_(wanted))).all()
    return {str(project_id): code for project_id, code in rows}


def role_names(db: Session, *, organization_id: UUID, codes: list[str]) -> dict[str, str]:
    """角色编码还原成组织里的角色名；组织改过名字时按当时的名字展示。"""
    if not codes:
        return {}
    rows = db.execute(
        select(Role.code, Role.name).where(
            Role.organization_id == organization_id, Role.code.in_(codes)
        )
    ).all()
    return {code: name for code, name in rows}
