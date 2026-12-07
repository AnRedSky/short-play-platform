"""Project HTTP contract."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audit import service as audit_service
from app.domains.projects import deletion as deletion_service
from app.domains.projects import episode_state as episode_state_service
from app.domains.projects import profile_backfill
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.domains.projects import summary as summary_service
from app.domains.projects import workspace_content as workspace_content_service
from app.domains.projects.schemas import (
    ProjectCreate,
    ProjectMemberAdd,
    ProjectMemberRead,
    ProjectMemberUpdate,
    ProjectOwnerTransfer,
    ProjectUpdate,
    TransitionRequest,
    WorkspaceContentWrite,
)
from app.public.exceptions import conflict, not_found
from app.public.schemas import envelope

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
def list_projects(
    pagination: PaginationParams = Depends(get_pagination),
    genre: str | None = None,
    audience: str | None = None,
    style: str | None = None,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = projects_service.list_projects(
        db,
        organization_id=principal.organization_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        pagination=pagination,
        filters=projects_service.parse_profile_filters(genre, audience, style),
    )
    return envelope(
        [projects_service.serialize_project(project) for project in rows],
        pagination.meta(total),
    )


@router.get("/profile-stats")
def project_profile_stats(
    dimension: str | None = None,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """画像分布：题材、受众、风格、时长的项目数分布，与列表筛选同一可见范围。"""
    dimensions = [item.strip() for item in str(dimension or "").split(",") if item.strip()]
    return envelope(
        projects_service.profile_stats(
            db,
            organization_id=principal.organization_id,
            user_id=principal.user.id,
            permissions=principal.permissions,
            dimensions=dimensions or None,
        )
    )


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreate,
    request: Request,
    principal: Principal = Depends(require_permission("project.create")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.create_project(
        db,
        organization_id=principal.organization_id,
        code=payload.code,
        title=payload.resolved_title,
        summary=payload.summary,
        owner_user_id=payload.owner_user_id or principal.user.id,
        department_id=payload.department_id,
        brief={
            "genre": payload.genre,
            "audience": payload.audience,
            "episodes": payload.episodes,
            "duration": payload.duration,
            "ratio": payload.ratio,
            "language": payload.language,
            "style": payload.style,
            "constraints": payload.constraints,
            "budget": payload.budget,
        },
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.created",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"code": project.code},
    )
    started = False
    # 「创建后直接进入剧本创作」在两个过渡里落地：草稿→创意策划中→剧本创作中。
    # 缺 creation.write 的账号只建草稿，回执里的状态就是真实状态。
    if payload.start_workflow and "creation.write" in principal.permissions:
        for action in ("start", "confirmBrief"):
            projects_service.transition_project(
                db,
                project,
                action=action,
                reason="建项后直接开始剧本创作",
                expected_state=None,
                permissions=principal.permissions,
                actor_user_id=principal.user.id,
                request_id=getattr(request.state, "request_id", None),
            )
        started = True
    db.commit()
    db.refresh(project)
    body = projects_service.serialize_project(project)
    body["started"] = started
    return envelope(body)


@router.get("/profile-coverage")
def project_profile_coverage(
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """画像回填覆盖率：逐维度给已标注与未标注，并列出仍缺画像、待人工补齐的项目。"""
    manageable = "project.manage" in principal.permissions
    project_ids = projects_repo.list_accessible_project_ids(
        db,
        principal.organization_id,
        user_id=principal.user.id,
        manage=manageable,
    )
    return envelope(profile_backfill.coverage(db, project_ids=project_ids))


@router.get("/trash")
def list_deleted_projects(
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """回收站：只列已删除项目；恢复与彻底删除都在这一页完成。"""
    rows, total = projects_repo.list_deleted_projects(
        db, principal.organization_id, pagination=pagination
    )
    return envelope(
        [deletion_service.serialize_trash_row(project) for project in rows],
        pagination.meta(total),
    )


@router.get("/{project_id}")
def read_project(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(projects_service.serialize_project(project))


@router.get("/{project_id}/summary")
def read_project_summary(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """项目概览聚合：一次往返拿齐实体、计数、阶段、指标与最近产出。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(summary_service.build_summary(db, project))


@router.get("/{project_id}/workflow")
def read_project_workflow(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """项目工作流聚合：阶段链与当前身份可执行的治理动作。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(summary_service.build_workflow(db, project, principal.permissions))


@router.get("/{project_id}/episode-states")
def read_episode_states(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """集状态口径：逐集七步进度与集状态都由真实对象派生，不另存一份状态字段。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    rows = episode_state_service.build_episode_states(db, project)
    return envelope(rows, episode_state_service.episode_state_summary(rows))


@router.get("/{project_id}/workspace-content")
def read_workspace_content(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """工作区内容快照：没有记录时返回空内容，前端继续用本地那份，不清空页面。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    row = workspace_content_service.get_content(db, project.id)
    return envelope(workspace_content_service.serialize(row))


@router.put("/{project_id}/workspace-content")
def write_workspace_content(
    project_id: UUID,
    payload: WorkspaceContentWrite,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """整份写入工作区内容；带 baseRevision 时做乐观并发，被抢先写过返回 409。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    try:
        row = workspace_content_service.save_content(
            db,
            project,
            payload=payload.payload,
            entry=payload.entry,
            choice=payload.choice,
            base_revision=payload.baseRevision,
            user_id=principal.user.id,
        )
    except workspace_content_service.WorkspaceConflict as conflict:
        db.rollback()
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "WORKSPACE_CONFLICT",
                    "message": "云端已有更新的工作区内容",
                    "details": {
                        "revision": conflict.revision,
                        "updatedAt": (
                            conflict.updated_at.isoformat() if conflict.updated_at else None
                        ),
                    },
                }
            },
        )
    db.commit()
    db.refresh(row)
    return envelope(workspace_content_service.serialize(row))


@router.patch("/{project_id}")
def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    request: Request,
    # 声明与服务层口径一致：项目信息更新是管理动作，不能只凭只读权限进入
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    changes = payload.changes()
    described = projects_service.describe_changes(db, project, changes)
    projects_service.update_project(db, project, changes)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.updated",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "code": project.code,
            "name": project.title,
            "changes": described,
        },
    )
    db.commit()
    db.refresh(project)
    return envelope(projects_service.serialize_project(project))


@router.delete("/{project_id}", status_code=204)
def delete_project(
    project_id: UUID,
    request: Request,
    reason: str = "",
    confirm: str = "",
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """移入回收站：项目行保留、默认不可见；彻底删除走另一个接口。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    if confirm.strip() != project.code:
        raise conflict(
            "请输入项目编号确认删除",
            {"expected": project.code},
        )
    preview = deletion_service.preview(db, project)
    if not preview["deletable"]:
        raise conflict(
            str(preview["blockedReason"]),
            {
                "status": project.status,
                "runningTasks": preview["runningTasks"],
            },
        )
    deletion_service.mark_deleted(
        db, project, actor_user_id=principal.user.id, reason=reason
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.deleted",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "code": project.code,
            "name": project.title,
            "reason": reason,
            "counts": preview["counts"],
        },
    )
    db.commit()
    return Response(status_code=204)


@router.get("/{project_id}/deletion-preview")
def preview_project_deletion(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    return envelope(deletion_service.preview(db, project))


def _deleted_project_for_manage(db: Session, project_id: UUID, principal: Principal):
    project = projects_repo.get_project(db, project_id, include_deleted=True)
    if project is None or project.organization_id != principal.organization_id:
        raise not_found("Project not found")
    return project


@router.post("/{project_id}/restore")
def restore_project(
    project_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = _deleted_project_for_manage(db, project_id, principal)
    deletion_service.restore(db, project)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.restored",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"code": project.code, "name": project.title},
    )
    db.commit()
    db.refresh(project)
    return envelope(projects_service.serialize_project(project))


@router.delete("/{project_id}/purge", status_code=204)
def purge_project(
    project_id: UUID,
    request: Request,
    confirm: str = "",
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """彻底删除：只对回收站中的项目开放，数据库级联与素材文件一起清。"""
    project = _deleted_project_for_manage(db, project_id, principal)
    if confirm.strip() != project.code:
        raise conflict("请输入项目编号确认彻底删除", {"expected": project.code})
    code, name = project.code, project.title
    counts, keys = deletion_service.purge(db, project)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.purged",
        resource_type="project",
        resource_id=str(project_id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "code": code,
            "name": name,
            "counts": counts,
            "files": len(keys),
        },
    )
    db.commit()
    failed = deletion_service.delete_files(keys)
    if failed:
        audit_service.record(
            db,
            actor_user_id=principal.user.id,
            action="project.purge_files_failed",
            resource_type="project",
            resource_id=str(project_id),
            request_id=getattr(request.state, "request_id", None),
            details={"code": code, "count": len(failed), "keys": failed[:50]},
        )
        db.commit()
    return Response(status_code=204)


@router.post("/{project_id}/transitions")
def transition_project(
    project_id: UUID,
    payload: TransitionRequest,
    request: Request,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
        for_update=True,
    )

    if idempotency_key:
        replay = projects_service.replay_transition(
            db, project_id=project.id, idempotency_key=idempotency_key
        )
        if replay is not None:
            return envelope(replay.result_payload)

    result = projects_service.transition_project(
        db,
        project,
        action=payload.action,
        reason=payload.reason,
        expected_state=payload.expected_state,
        permissions=principal.permissions,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        idempotency_key=idempotency_key,
    )
    db.commit()
    return envelope(result)


@router.get("/{project_id}/members")
def list_project_members(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    rows = projects_service.list_members(db, project.id)
    return envelope(
        [ProjectMemberRead.model_validate(member).model_dump(mode="json") for member in rows]
    )


@router.post("/{project_id}/members", status_code=201)
def add_project_member(
    project_id: UUID,
    payload: ProjectMemberAdd,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    member = projects_service.add_member(
        db,
        project_id=project.id,
        organization_id=project.organization_id,
        user_id=payload.user_id,
        project_role=payload.project_role,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.member_added",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"user_id": str(payload.user_id), "project_role": payload.project_role},
    )
    db.commit()
    return envelope(ProjectMemberRead.model_validate(member).model_dump(mode="json"))


@router.patch("/{project_id}/members/{user_id}")
def update_project_member(
    project_id: UUID,
    user_id: UUID,
    payload: ProjectMemberUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    member = projects_service.update_member_role(
        db,
        project=project,
        user_id=user_id,
        project_role=payload.project_role,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.member_role_changed",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"user_id": str(user_id), "project_role": payload.project_role},
    )
    db.commit()
    return envelope(ProjectMemberRead.model_validate(member).model_dump(mode="json"))


@router.post("/{project_id}/owner")
def transfer_project_owner(
    project_id: UUID,
    payload: ProjectOwnerTransfer,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """转移负责人：原负责人转制片，新负责人接手；只提供转移，不提供直接降级。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    previous_owner_id = project.owner_user_id
    member = projects_service.transfer_owner(
        db,
        project=project,
        user_id=payload.user_id,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.owner_transferred",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "from_user_id": str(previous_owner_id) if previous_owner_id else "",
            "to_user_id": str(payload.user_id),
        },
    )
    db.commit()
    return envelope(ProjectMemberRead.model_validate(member).model_dump(mode="json"))


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_project_member(
    project_id: UUID,
    user_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("project.manage")),
    db: Session = Depends(get_db),
) -> Response:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.manage",
    )
    projects_service.remove_member(
        db, project_id=project.id, user_id=user_id, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.member_removed",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"user_id": str(user_id)},
    )
    db.commit()
    return Response(status_code=204)
