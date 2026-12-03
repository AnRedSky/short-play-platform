"""Project business rules: access control, creation, membership and transitions."""

from datetime import UTC
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.dependencies.pagination import PaginationParams
from app.domains.audit import service as audit_service
from app.domains.notifications import service as notifications_service
from app.domains.organizations import repository as organizations_repo
from app.domains.projects import repository as projects_repo
from app.domains.projects.constants import PROJECT_WRITE_ROLES
from app.domains.projects.models import Project, ProjectMember, ProjectTransition
from app.domains.projects.schemas import ProjectRead
from app.domains.projects.state_machine import (
    STATUS_PHASE,
    SUSPENDED_STATUSES,
    allowed_actions,
    find_action,
    is_terminal,
    normalize_status,
    resolve_target,
    resume_target,
    stage_index_of,
    stage_key_of,
    stage_name_of,
)
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, conflict, not_found, permission_denied
from app.utils.datetime import format_display, utcnow


def _iso_moment(moment: Any) -> str:
    """带时区的时刻给标准串；万一拿到不带时区的旧值，按协调世界时补齐，别让界面猜。"""
    if moment is None:
        return ""
    if getattr(moment, "tzinfo", None) is None:
        return moment.replace(tzinfo=UTC).isoformat()
    return moment.isoformat()


def _budget_state(project: Project) -> str:
    budget = float(project.budget or 0)
    actual = float(project.actual or 0)
    if budget <= 0:
        return "正常"
    ratio = actual / budget
    if ratio > 1:
        return "超限"
    if ratio >= 0.85:
        return "预警"
    return "正常"


def serialize_project(project: Project) -> dict[str, Any]:
    """The single Project -> page DTO boundary used by every project endpoint."""
    status = normalize_status(project.status)
    owner = project.owner
    return ProjectRead(
        record_id=project.id,
        id=project.code,
        name=project.title,
        summary=project.summary,
        genre=project.genre or "",
        audience=project.audience or "",
        episodes=int(project.episodes or 1),
        duration=project.duration or "",
        ratio=project.ratio or "",
        language=project.language or "",
        style=project.style or "",
        constraints=project.constraints or "",
        budget=float(project.budget or 0),
        actual=float(project.actual or 0),
        estimated=float(project.estimated or 0),
        status=status,
        phase=STATUS_PHASE.get(status, status),
        stage=stage_name_of(status),
        stageKey=stage_key_of(status),
        stageIndex=stage_index_of(status),
        done=int(project.done_episodes or 0),
        delivered=int(project.delivered_episodes or 0),
        quality=project.quality or "",
        ownerId=str(project.owner_user_id) if project.owner_user_id else "",
        owner=owner.full_name if owner is not None else "",
        deptId=str(project.department_id) if project.department_id else "",
        dept=project.department.name if project.department is not None else "",
        budgetState=_budget_state(project),
        created=format_display(project.created_at, "%Y-%m-%d"),
        # 时间交给界面按本地时区渲染：这里只给带时区的标准值，不在这里截成另一个时区的墙上时间。
        updated=_iso_moment(project.updated_at),
        scriptVersion=project.script_version or "",
        timelineVersion=project.timeline_version or "",
        previousStatus=normalize_status(project.previous_status or ""),
        resumeTarget=resume_target(project.previous_status),
        terminal=is_terminal(status),
    ).model_dump(mode="json")


def get_project_or_404(db: Session, project_id: UUID) -> Project:
    project = projects_repo.get_project(db, project_id)
    if project is None:
        raise not_found("Project not found")
    return project


def is_project_member(db: Session, project_id: UUID, user_id: UUID) -> bool:
    return projects_repo.member_role(db, project_id, user_id) is not None


def project_role(db: Session, project_id: UUID, user_id: UUID) -> str | None:
    return projects_repo.member_role(db, project_id, user_id)


def assert_project_access(
    db: Session,
    project: Project,
    *,
    user_id: UUID,
    permissions: frozenset[str],
    permission_needed: str = "project.read",
) -> None:
    """Server-side project authorization: permission code plus membership.

    The URL's project id is never the authorization basis: the caller must hold
    the endpoint permission *and* be an active member, unless they hold the
    project-manage permission.
    """
    if permission_needed not in permissions:
        raise permission_denied(f"Permission '{permission_needed}' is required")
    if "project.manage" in permissions:
        return
    role = project_role(db, project.id, user_id)
    if role is None:
        # Missing membership is reported as 403 so project existence does not leak.
        raise permission_denied("You are not a member of this project")
    if permission_needed == "creation.write" and role not in PROJECT_WRITE_ROLES:
        raise permission_denied(f"Project role '{role}' cannot modify this project")


def get_accessible_project(
    db: Session,
    project_id: UUID,
    *,
    user_id: UUID,
    permissions: frozenset[str],
    permission_needed: str = "project.read",
    for_update: bool = False,
) -> Project:
    """Resolve a project and enforce access in one step for every entry point."""
    project = (
        projects_repo.get_project_for_update(db, project_id)
        if for_update
        else get_project_or_404(db, project_id)
    )
    if project is None:
        raise not_found("Project not found")
    assert_project_access(
        db,
        project,
        user_id=user_id,
        permissions=permissions,
        permission_needed=permission_needed,
    )
    return project


def assert_department(db: Session, organization_id: UUID, department_id: UUID) -> None:
    """部门必须真实存在、属于本项目所在组织且未停用。

    停用部门不再接新挂载：跨组织会把项目挂到别的树下，停用部门则会让项目落进一个
    组织上已经不再使用的分组，后续按部门统计与交接都会失真。
    """
    department = organizations_repo.get_department(db, department_id)
    if (
        department is None
        or department.organization_id != organization_id
        or not department.is_active
    ):
        raise AppError(
            "Department not found or inactive in this organization",
            code=ErrorCode.PROJECT_DEPARTMENT_UNAVAILABLE,
            status_code=409,
        )


def create_project(
    db: Session,
    *,
    organization_id: UUID,
    code: str,
    title: str,
    summary: str,
    owner_user_id: UUID | None,
    department_id: UUID | None = None,
    brief: dict[str, Any] | None = None,
) -> Project:
    if projects_repo.get_project_by_code(db, organization_id, code) is not None:
        raise conflict("Project code already exists", {"code": code})
    if owner_user_id is not None and not organizations_repo.is_active_member(
        db, organization_id, owner_user_id
    ):
        # 负责人必须是在册成员：停用账号或跨组织账号建出来的项目没人能接。
        raise AppError(
            "Project owner must be an active member of the organization",
            code=ErrorCode.PROJECT_OWNER_UNAVAILABLE,
            status_code=409,
        )
    if department_id is not None:
        assert_department(db, organization_id, department_id)
    project = projects_repo.create_project_row(
        db,
        organization_id=organization_id,
        code=code,
        title=title,
        summary=summary,
        owner_user_id=owner_user_id,
        department_id=department_id,
        brief=brief,
    )
    if owner_user_id is not None:
        # The creator is always an owner so the project is reachable without a second write.
        add_member(
            db,
            project_id=project.id,
            organization_id=organization_id,
            user_id=owner_user_id,
            project_role="owner",
            actor_user_id=owner_user_id,
        )
    return project


def update_project(db: Session, project: Project, changes: dict) -> Project:
    department_id = changes.get("department_id")
    if "department_id" in changes and department_id is not None:
        assert_department(db, project.organization_id, department_id)
    for field, value in changes.items():
        setattr(project, field, value)
    db.flush()
    return project


def describe_changes(db: Session, project: Project, changes: dict) -> list[dict[str, Any]]:
    """把一次改动翻成「字段中文名 + 改前改后」，留痕给人看，而不是只留编号。"""
    from app.domains.audit.labels import FIELD_LABELS, NO_DEPARTMENT, NO_OWNER

    described: list[dict[str, Any]] = []
    for field, value in changes.items():
        before: str
        after: str
        if field == "department_id":
            before = _department_name(db, project.department_id)
            after = _department_name(db, value)
        elif field == "owner_user_id":
            before = _user_name(db, project.owner_user_id)
            after = _user_name(db, value)
        else:
            before = _plain(project_value(project, field))
            after = _plain(value)
        described.append(
            {
                "field": field,
                "label": FIELD_LABELS.get(field, field),
                "from": before,
                "to": after,
            }
        )
    # 空值与缺省都写成可读文案，读接口直接拼句子。
    for item in described:
        if item["field"] == "department_id":
            item["from"] = item["from"] or NO_DEPARTMENT
            item["to"] = item["to"] or NO_DEPARTMENT
        elif item["field"] == "owner_user_id":
            item["from"] = item["from"] or NO_OWNER
            item["to"] = item["to"] or NO_OWNER
    return described


def project_value(project: Project, field: str) -> Any:
    return getattr(project, field, None)


def _plain(value: Any) -> str:
    if value is None or value == "":
        return "空"
    return str(value)


def _department_name(db: Session, department_id: UUID | None) -> str:
    if department_id is None:
        return ""
    department = organizations_repo.get_department(db, department_id)
    return department.name if department is not None else "已删除的部门"


def _user_name(db: Session, user_id: UUID | None) -> str:
    if user_id is None:
        return ""
    from app.domains.users.repository import get_user_by_id

    user = get_user_by_id(db, user_id)
    return user.full_name if user is not None else "已离岗账号"


def list_projects(
    db: Session,
    *,
    organization_id: UUID,
    user_id: UUID,
    permissions: frozenset[str],
    pagination: PaginationParams,
    filters: dict[str, list[str]] | None = None,
) -> tuple[list[Project], int]:
    manage = "project.manage" in permissions
    return projects_repo.list_projects(
        db,
        organization_id,
        user_id=user_id,
        manage=manage,
        pagination=pagination,
        filters=filters,
    )


PROFILE_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("genre", "题材"),
    ("audience", "受众"),
    ("style", "风格"),
    ("duration", "时长"),
)
PROFILE_DIMENSION_LABELS: dict[str, str] = dict(PROFILE_DIMENSIONS)
UNLABELED_PROFILE = "未标注"


def parse_profile_filters(
    genre: str | None = None,
    audience: str | None = None,
    style: str | None = None,
) -> dict[str, list[str]]:
    """查询串按逗号分隔多值，空值不参与筛选，避免空筛选把列表清空。"""
    filters: dict[str, list[str]] = {}
    for key, raw in (("genre", genre), ("audience", audience), ("style", style)):
        values = [item.strip() for item in str(raw or "").split(",") if item.strip()]
        if values:
            filters[key] = values
    return filters


def profile_stats(
    db: Session,
    *,
    organization_id: UUID,
    user_id: UUID,
    permissions: frozenset[str],
    dimensions: list[str] | None = None,
) -> dict[str, Any]:
    """画像分布统计：一次把四个维度算完，统计口径与列表筛选共用同一个可见范围。"""
    manage = "project.manage" in permissions
    selected = [
        (key, PROFILE_DIMENSION_LABELS[key])
        for key in (dimensions or [key for key, _ in PROFILE_DIMENSIONS])
        if key in PROFILE_DIMENSION_LABELS
    ]
    payload: list[dict[str, Any]] = []
    for key, label in selected:
        column = projects_repo.PROFILE_FILTER_COLUMNS.get(key)
        if column is None:
            # 时长不是独立列，按项目时长文本归并，口径与页面一致。
            column = Project.duration
        counts = projects_repo.profile_counts(
            db, organization_id, user_id=user_id, manage=manage, column=column
        )
        items = [
            {
                "value": str(value or UNLABELED_PROFILE),
                "projects": projects,
            }
            for value, projects in counts
        ]
        items.sort(key=lambda item: (-item["projects"], item["value"]))
        payload.append(
            {
                "key": key,
                "label": label,
                "total": sum(item["projects"] for item in items),
                "items": items,
            }
        )
    return {"dimensions": payload}


def list_members(db: Session, project_id: UUID) -> list[ProjectMember]:
    return projects_repo.list_members(db, project_id)


def add_member(
    db: Session,
    *,
    project_id: UUID,
    organization_id: UUID,
    user_id: UUID,
    project_role: str,
    actor_user_id: UUID | None = None,
) -> ProjectMember:
    if not organizations_repo.is_active_member(db, organization_id, user_id):
        raise not_found("User not found in this organization")
    project = projects_repo.get_project(db, project_id)
    if project is None:
        raise not_found("Project not found")
    if project_role == "owner" and project.owner_user_id != user_id:
        raise AppError(
            "Only the project owner can hold the owner role",
            code=ErrorCode.PROJECT_OWNER_IMMUTABLE,
            status_code=409,
        )
    existing = projects_repo.find_member(db, project_id, user_id)
    now = utcnow()
    if existing is not None:
        existing.project_role = project_role
        existing.is_active = True
        existing.granted_by = actor_user_id
        existing.granted_at = now
        existing.revoked_by = None
        existing.revoked_at = None
        db.flush()
        return existing
    return projects_repo.add_member_row(
        db,
        project_id=project_id,
        user_id=user_id,
        project_role=project_role,
        granted_by=actor_user_id,
        granted_at=now,
    )


def update_member_role(
    db: Session,
    *,
    project: Project,
    user_id: UUID,
    project_role: str,
    actor_user_id: UUID,
) -> ProjectMember:
    member = projects_repo.find_member(db, project.id, user_id)
    if member is None or not member.is_active:
        raise not_found("Project member not found")
    if member.project_role == "owner" and project_role != "owner":
        raise AppError(
            "Project owner role cannot be demoted; transfer ownership instead",
            code=ErrorCode.PROJECT_OWNER_IMMUTABLE,
            status_code=409,
        )
    if project_role == "owner" and project.owner_user_id != user_id:
        raise AppError(
            "Only the project owner can hold the owner role",
            code=ErrorCode.PROJECT_OWNER_IMMUTABLE,
            status_code=409,
        )
    member.project_role = project_role
    member.granted_by = actor_user_id
    member.granted_at = utcnow()
    db.flush()
    return member


def transfer_owner(
    db: Session,
    *,
    project: Project,
    user_id: UUID,
    actor_user_id: UUID,
) -> ProjectMember:
    """把负责人转给另一名在册成员：中标人升为负责人，原负责人降为制片，两者都留成员记录。

    负责人不是普通角色，直接降级会让项目失去归属，所以只提供「转移」这一条路径。
    """
    if project.owner_user_id == user_id:
        raise AppError(
            "Member already owns this project",
            code=ErrorCode.PROJECT_OWNER_IMMUTABLE,
            status_code=409,
        )
    member = projects_repo.find_member(db, project.id, user_id)
    if member is None or not member.is_active:
        raise not_found("Project member not found")
    if not organizations_repo.is_active_member(db, project.organization_id, user_id):
        raise not_found("User not found in this organization")

    previous_owner_id = project.owner_user_id
    now = utcnow()
    project.owner_user_id = user_id
    previous = (
        projects_repo.find_member(db, project.id, previous_owner_id)
        if previous_owner_id is not None
        else None
    )
    if previous is not None and previous.user_id != user_id:
        previous.project_role = "producer"
        previous.granted_by = actor_user_id
        previous.granted_at = now
    member.project_role = "owner"
    member.granted_by = actor_user_id
    member.granted_at = now
    db.flush()
    return member


def remove_member(
    db: Session, *, project_id: UUID, user_id: UUID, actor_user_id: UUID
) -> ProjectMember:
    member = projects_repo.find_member(db, project_id, user_id)
    if member is None or not member.is_active:
        raise not_found("Project member not found")
    if member.project_role == "owner":
        raise AppError(
            "Project owner cannot be removed; transfer ownership instead",
            code=ErrorCode.PROJECT_OWNER_IMMUTABLE,
            status_code=409,
        )
    member.is_active = False
    member.revoked_by = actor_user_id
    member.revoked_at = utcnow()
    db.flush()
    return member


def transition_project(
    db: Session,
    project: Project,
    *,
    action: str,
    reason: str,
    expected_state: str | None,
    permissions: frozenset[str],
    actor_user_id: UUID,
    request_id: str | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Validate and apply one transition in the caller's transaction.

    The caller owns the commit so a composed flow (B-04 script review) can write
    the review record, the status update and the audit entry atomically.
    """
    current = normalize_status(project.status)
    # 终态不可恢复：归档与终止没有任何动作，这里单独给专用错误码，
    # 不把「已归档不能再动」混成普通的越序/非法动作。
    if is_terminal(current):
        raise AppError(
            f"项目已处于「{current}」，终态不可恢复",
            code=ErrorCode.PROJECT_TERMINAL,
            status_code=409,
            details={"status": current, "action": action},
        )
    target_action = find_action(current, action)
    if target_action is None:
        raise AppError(
            f"状态「{current}」不允许动作 {action}",
            code=ErrorCode.ILLEGAL_TRANSITION,
            status_code=409,
            details={"status": current, "action": action},
        )

    assert_project_access(
        db,
        project,
        user_id=actor_user_id,
        permissions=permissions,
        permission_needed=target_action.permission,
    )

    if expected_state is not None and normalize_status(expected_state) != current:
        raise AppError(
            "项目状态已被其他操作更新，请刷新后重试",
            code=ErrorCode.STATE_CONFLICT,
            status_code=409,
            details={
                "expected_state": normalize_status(expected_state),
                "actual_state": current,
            },
        )

    reason_text = (reason or "").strip()
    if target_action.need_reason and not reason_text:
        raise AppError(
            "该动作必须填写原因",
            code=ErrorCode.REASON_REQUIRED,
            status_code=422,
            details={"action": action},
        )

    target_status = resolve_target(current, target_action, project.previous_status)
    project.status = target_status
    # 暂停与异常都是临时挂起：记下当前状态，恢复时才能回到挂起前那一格；
    # 其他动作落地后前态失效，清空以免下一次恢复读到过期值。
    project.previous_status = current if target_status in SUSPENDED_STATUSES else None
    db.flush()
    db.refresh(project)

    allowed = allowed_actions(target_status, permissions)
    payload: dict[str, Any] = {
        "project": serialize_project(project),
        "allowed_actions": allowed,
        "message": f"{current} → {target_status}",
    }

    db.add(
        ProjectTransition(
            project_id=project.id,
            actor_user_id=actor_user_id,
            action=action,
            from_status=current,
            to_status=target_status,
            reason=reason_text,
            idempotency_key=idempotency_key,
            result_payload=payload,
        )
    )
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action=f"project.transition.{action}",
        resource_type="project",
        resource_id=str(project.id),
        request_id=request_id,
        details={
            "action": action,
            "from": current,
            "to": target_status,
            "reason": reason_text,
            "expected_state": expected_state,
            # 幂等键同时进审计，事后能按键把「回执」与「谁改了什么」对上。
            "idempotency_key": idempotency_key or "",
        },
    )
    notifications_service.notify_project_transition(
        db,
        project=project,
        action=action,
        actor_user_id=actor_user_id,
        reason=reason_text,
    )
    db.flush()
    return payload


def replay_transition(
    db: Session, *, project_id: UUID, idempotency_key: str
) -> ProjectTransition | None:
    return projects_repo.find_transition(db, project_id, idempotency_key)


def mark_abnormal(
    db: Session,
    project: Project,
    *,
    reason: str,
    permissions: frozenset[str],
    actor_user_id: UUID,
    request_id: str | None = None,
) -> dict[str, Any]:
    """系统侧把进行中的项目标为异常：先记前态，恢复时才能回到异常前那一格。

    该入口不对外暴露推进动作，只给巡检、后台任务这类系统调用方使用；
    已处于暂停或异常的重复标记按状态冲突拒绝，终态一律拒绝。
    """
    current = normalize_status(project.status)
    if is_terminal(current):
        raise AppError(
            f"项目已处于「{current}」，终态不可恢复",
            code=ErrorCode.PROJECT_TERMINAL,
            status_code=409,
            details={"status": current},
        )
    if current in SUSPENDED_STATUSES:
        raise AppError(
            f"项目已处于「{current}」，无需重复标记异常",
            code=ErrorCode.STATE_CONFLICT,
            status_code=409,
            details={"status": current},
        )
    reason_text = (reason or "").strip()
    if not reason_text:
        raise AppError(
            "标记异常必须填写原因",
            code=ErrorCode.REASON_REQUIRED,
            status_code=422,
            details={"action": "markAbnormal"},
        )
    project.previous_status = current
    project.status = "异常中"
    db.add(
        ProjectTransition(
            project_id=project.id,
            actor_user_id=actor_user_id,
            action="markAbnormal",
            from_status=current,
            to_status="异常中",
            reason=reason_text,
            result_payload={"resumeTarget": resume_target(current)},
        )
    )
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="project.abnormal.marked",
        resource_type="project",
        resource_id=str(project.id),
        request_id=request_id,
        details={
            "from": current,
            "to": "异常中",
            "reason": reason_text,
            "resume_target": resume_target(current),
        },
    )
    db.flush()
    db.refresh(project)
    return {
        "project": serialize_project(project),
        "allowed_actions": allowed_actions("异常中", permissions),
        "message": f"{current} → 异常中（恢复后回到 {resume_target(current)}）",
    }
