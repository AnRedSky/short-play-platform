"""Project data access: rows, membership scoping and listings."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.dependencies.pagination import PaginationParams
from app.domains.projects.models import Project, ProjectMember, ProjectTransition


def get_project(db: Session, project_id: UUID, *, include_deleted: bool = False) -> Project | None:
    """默认只取未删除项目；回收站的恢复与彻底删除显式带上已删除。"""
    query = select(Project).where(Project.id == project_id)
    if not include_deleted:
        query = query.where(Project.deleted_at.is_(None))
    return db.scalar(query)


def get_project_for_update(
    db: Session, project_id: UUID, *, include_deleted: bool = False
) -> Project | None:
    """Row lock: serializes concurrent transitions for optimistic checking."""
    query = select(Project).where(Project.id == project_id)
    if not include_deleted:
        query = query.where(Project.deleted_at.is_(None))
    return db.scalar(query.with_for_update(of=Project))


def find_transition(
    db: Session, project_id: UUID, idempotency_key: str
) -> ProjectTransition | None:
    return db.scalar(
        select(ProjectTransition).where(
            ProjectTransition.project_id == project_id,
            ProjectTransition.idempotency_key == idempotency_key,
        )
    )


def get_project_by_code(db: Session, organization_id: UUID, code: str) -> Project | None:
    return db.scalar(
        select(Project).where(
            Project.organization_id == organization_id,
            Project.code == code,
            Project.deleted_at.is_(None),
        )
    )


def create_project_row(
    db: Session,
    *,
    organization_id: UUID,
    code: str,
    title: str,
    summary: str = "",
    owner_user_id: UUID | None = None,
    department_id: UUID | None = None,
    brief: dict | None = None,
) -> Project:
    brief = brief or {}
    project = Project(
        organization_id=organization_id,
        code=code,
        title=title,
        summary=summary,
        owner_user_id=owner_user_id,
        department_id=department_id,
        genre=brief.get("genre", ""),
        audience=brief.get("audience", ""),
        episodes=brief.get("episodes", 1),
        duration=brief.get("duration", ""),
        ratio=brief.get("ratio", ""),
        language=brief.get("language", ""),
        style=brief.get("style", ""),
        constraints=brief.get("constraints", ""),
        budget=brief.get("budget", 0),
        estimated=brief.get("estimated", 0),
    )
    db.add(project)
    db.flush()
    return project


def _scoped_query(organization_id: UUID, *, user_id: UUID | None, manage: bool):
    query = select(Project).where(
        Project.organization_id == organization_id, Project.deleted_at.is_(None)
    )
    count_query = select(func.count(Project.id)).where(
        Project.organization_id == organization_id, Project.deleted_at.is_(None)
    )
    if not manage and user_id is not None:
        member_conditions = (
            ProjectMember.user_id == user_id,
            ProjectMember.is_active.is_(True),
        )
        query = query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
            *member_conditions
        )
        count_query = count_query.join(
            ProjectMember, ProjectMember.project_id == Project.id
        ).where(*member_conditions)
    return query, count_query


# 画像可检索字段：题材、受众、风格三项已拆成独立列，筛选直接落到列上。
PROFILE_FILTER_COLUMNS = {
    "genre": Project.genre,
    "audience": Project.audience,
    "style": Project.style,
}


def _apply_profile_filters(query, filters: dict[str, list[str]]):
    for key, values in (filters or {}).items():
        column = PROFILE_FILTER_COLUMNS.get(key)
        if column is None or not values:
            continue
        query = query.where(column.in_(values))
    return query


def list_projects(
    db: Session,
    organization_id: UUID,
    *,
    user_id: UUID | None,
    manage: bool,
    pagination: PaginationParams,
    filters: dict[str, list[str]] | None = None,
) -> tuple[list[Project], int]:
    query, count_query = _scoped_query(organization_id, user_id=user_id, manage=manage)
    query = _apply_profile_filters(query, filters)
    count_query = _apply_profile_filters(count_query, filters)
    rows = db.scalars(
        query.order_by(Project.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()
    total = int(db.scalar(count_query) or 0)
    return list(rows), total


def profile_counts(
    db: Session,
    organization_id: UUID,
    *,
    user_id: UUID | None,
    manage: bool,
    column,
) -> list[tuple[str | None, int]]:
    """画像分布：按一列归并项目数，空值单列一类，页面据此解释「未标注」。"""
    query, _ = _scoped_query(organization_id, user_id=user_id, manage=manage)
    grouped = query.with_only_columns(
        column.label("value"), func.count(Project.id).label("projects")
    ).group_by(column)
    rows = db.execute(grouped).all()
    return [(row[0], int(row[1] or 0)) for row in rows]


def count_projects(
    db: Session, organization_id: UUID, *, user_id: UUID, manage: bool
) -> int:
    _, count_query = _scoped_query(organization_id, user_id=user_id, manage=manage)
    return int(db.scalar(count_query) or 0)


def list_accessible_project_ids(
    db: Session, organization_id: UUID, *, user_id: UUID, manage: bool
) -> list[UUID]:
    """Project ids the principal may read, reused by cross-project ledgers."""
    query = select(Project.id).where(
        Project.organization_id == organization_id, Project.deleted_at.is_(None)
    )
    if not manage:
        query = query.join(ProjectMember, ProjectMember.project_id == Project.id).where(
            ProjectMember.user_id == user_id,
            ProjectMember.is_active.is_(True),
        )
    return list(db.scalars(query).all())


def list_by_ids(db: Session, project_ids: list[UUID]) -> list[Project]:
    """按标识批量取项目：跨项目巡检一次读齐，避免逐项目回表。"""
    if not project_ids:
        return []
    return list(
        db.scalars(
            select(Project).where(
                Project.id.in_(project_ids), Project.deleted_at.is_(None)
            )
        ).all()
    )


def list_members(db: Session, project_id: UUID) -> list[ProjectMember]:
    return list(
        db.scalars(
            select(ProjectMember)
            .where(ProjectMember.project_id == project_id)
            .order_by(ProjectMember.created_at)
        ).all()
    )


def find_member(db: Session, project_id: UUID, user_id: UUID) -> ProjectMember | None:
    return db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    )


def member_role(db: Session, project_id: UUID, user_id: UUID) -> str | None:
    return db.scalar(
        select(ProjectMember.project_role).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
            ProjectMember.is_active.is_(True),
        )
    )


def add_member_row(
    db: Session,
    *,
    project_id: UUID,
    user_id: UUID,
    project_role: str,
    granted_by: UUID | None = None,
    granted_at: datetime | None = None,
) -> ProjectMember:
    member = ProjectMember(
        project_id=project_id,
        user_id=user_id,
        project_role=project_role,
        granted_by=granted_by,
        granted_at=granted_at,
    )
    db.add(member)
    db.flush()
    return member


def list_owned_projects(db: Session, *, organization_id: UUID, user_id: UUID) -> list[Project]:
    return list(
        db.scalars(
            select(Project).where(
                Project.organization_id == organization_id,
                Project.owner_user_id == user_id,
                Project.deleted_at.is_(None),
            )
        ).all()
    )


def list_all_owned_projects_for_user(db: Session, user_id: UUID) -> list[Project]:
    return list(
        db.scalars(
            select(Project).where(
                Project.owner_user_id == user_id, Project.deleted_at.is_(None)
            )
        ).all()
    )


def list_authorizations_for_user(
    db: Session, *, organization_id: UUID, user_id: UUID
) -> list[tuple[ProjectMember, Project]]:
    rows = db.execute(
        select(ProjectMember, Project)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(
            Project.organization_id == organization_id,
            ProjectMember.user_id == user_id,
            Project.deleted_at.is_(None),
        )
        .order_by(ProjectMember.created_at)
    ).all()
    return [(member, project) for member, project in rows]


def list_active_memberships(
    db: Session, *, organization_id: UUID, user_id: UUID
) -> list[ProjectMember]:
    return list(
        db.scalars(
            select(ProjectMember)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(
                Project.organization_id == organization_id,
                ProjectMember.user_id == user_id,
                ProjectMember.is_active.is_(True),
                Project.deleted_at.is_(None),
            )
        ).all()
    )


def list_all_active_memberships_for_user(db: Session, user_id: UUID) -> list[ProjectMember]:
    return list(
        db.scalars(
            select(ProjectMember)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(
                ProjectMember.user_id == user_id,
                ProjectMember.is_active.is_(True),
                Project.deleted_at.is_(None),
            )
        ).all()
    )


def list_deleted_projects(
    db: Session,
    organization_id: UUID,
    *,
    pagination: PaginationParams,
) -> tuple[list[Project], int]:
    """回收站：只列已删除项目，最近删除的在前，供恢复或彻底删除。"""
    condition = (Project.organization_id == organization_id, Project.deleted_at.is_not(None))
    rows = db.scalars(
        select(Project)
        .where(*condition)
        .order_by(Project.deleted_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()
    total = int(db.scalar(select(func.count(Project.id)).where(*condition)) or 0)
    return list(rows), total


def find_active_project_by_code(
    db: Session, organization_id: UUID, code: str
) -> Project | None:
    """恢复前查重：只看未删除项目，避免恢复后两个同编号项目同时可见。"""
    return db.scalar(
        select(Project).where(
            Project.organization_id == organization_id,
            Project.code == code,
            Project.deleted_at.is_(None),
        )
    )
