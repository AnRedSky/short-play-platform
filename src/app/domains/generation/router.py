"""Generation task HTTP contract: queue, controls, callbacks and recovery."""

from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.audit import service as audit_service
from app.domains.creation import service as creation_service
from app.domains.generation import batch as generation_batch
from app.domains.generation import gate as generation_gate
from app.domains.generation import pilot as generation_pilot
from app.domains.generation import service as generation_service
from app.domains.generation.models import GenerationTask
from app.domains.generation.schemas import (
    GenerationBatchCreate,
    GenerationPilotCreate,
    GenerationTaskCreate,
    GenerationTaskDetailRead,
    GenerationTaskRead,
    ProviderCallback,
    ProviderHealthRead,
    TaskAttemptRead,
)
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.infrastructure.providers.registry import ProviderRegistry, get_registry
from app.public.constants import IDEMPOTENCY_KEY_HEADER
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["generation"])


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _registry_for(db: Session, principal: Principal) -> ProviderRegistry:
    """Registry of this organization: built-ins plus its verified providers."""
    if principal.organization_id is None:
        return get_registry()
    from app.domains.models import service as models_service

    return models_service.registry_for_organization(
        db, organization_id=principal.organization_id
    )


def _task_access(
    db: Session,
    principal: Principal,
    task_id: UUID,
    *,
    need: str = "project.read",
) -> GenerationTask:
    task = generation_service.get_task_or_404(db, task_id)
    projects_service.get_accessible_project(
        db,
        task.project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=need,
    )
    return task


@router.get("/models/providers")
def list_providers(
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    registry = _registry_for(db, principal)
    return envelope(
        [
            ProviderHealthRead(code=health.code, healthy=health.healthy).model_dump(mode="json")
            for health in registry.health()
        ]
    )


@router.get("/projects/{project_id}/generation/tasks")
def list_generation_tasks(
    project_id: UUID,
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_permission("task.read")),
    db: Session = Depends(get_db),
) -> dict:
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="task.read",
    )
    rows, total = generation_service.list_tasks(
        db,
        project_id=project_id,
        status=status,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return envelope(
        [generation_service.serialize_task(task) for task in rows],
        {"total": total, "page": page, "page_size": page_size},
    )


@router.get("/generation-tasks")
def list_visible_tasks(
    project: str | None = None,
    status: str | None = None,
    capability: str | None = None,
    limit: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_permission("task.read")),
    db: Session = Depends(get_db),
) -> dict:
    """跨项目任务列表：按可访问项目收口，兼容规格页的 limit 取数。"""
    project_ids = projects_repo.list_accessible_project_ids(
        db,
        principal.organization_id,
        user_id=principal.user.id,
        manage="project.manage" in principal.permissions,
    )
    project_id = None
    if project:
        try:
            project_id = UUID(project)
        except ValueError:
            row = projects_repo.get_project_by_code(db, principal.organization_id, project)
            if row is None:
                raise not_found("Project not found") from None
            project_id = row.id
        if project_id not in project_ids:
            raise not_found("Project not found")
    size = limit or page_size
    rows, total = generation_service.list_tasks_in_projects(
        db,
        project_ids=project_ids,
        project_id=project_id,
        status=status,
        capability=capability,
        offset=(page - 1) * page_size,
        limit=size,
    )
    meta = {"total": total, "page": page, "page_size": page_size}
    if limit:
        meta["limit"] = size
    return envelope([generation_service.serialize_task(task) for task in rows], meta)


@router.post("/projects/{project_id}/generation/tasks", status_code=201)
def create_generation_task(
    project_id: UUID,
    payload: GenerationTaskCreate,
    request: Request,
    idempotency_key: str = Header(alias=IDEMPOTENCY_KEY_HEADER, min_length=1, max_length=120),
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    capability = generation_service.resolve_capability(payload.capability)
    # 供应商与模型是否可用由模型服务统一裁决：那里会区分「未登记」「未验证」
    # 「能力不匹配」，回执里带能照着做的下一步；此处不再用注册表做重复判断。
    task, created = generation_service.create_task(
        db,
        project_id=project_id,
        capability=capability,
        prompt=payload.prompt,
        parameters=payload.parameters,
        model_code=payload.model_code,
        provider_code=payload.provider_code,
        idempotency_key=idempotency_key,
        requested_by=principal.user.id,
        shot_id=payload.shot_id,
        max_attempts=payload.max_attempts,
    )
    if created:
        audit_service.record(
            db,
            actor_user_id=principal.user.id,
            action="generation.task_enqueued",
            resource_type="generation_task",
            resource_id=str(task.id),
            request_id=_request_id(request),
            details={
                "capability": task.capability,
                "status": task.status,
                "idempotency_key": task.idempotency_key,
                "max_attempts": task.max_attempts,
            },
        )
        db.commit()
    return envelope(
        generation_service.serialize_task(task),
        {"created": created, "queued": task.status == "queued"},
    )


@router.get("/projects/{project_id}/generation-defaults")
def read_generation_defaults(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """项目级生成参数默认值：镜级未覆盖时按这里生效。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(
        {
            "project_id": str(project.id),
            "defaults": dict(project.generation_defaults or {}),
        }
    )


@router.put("/projects/{project_id}/generation-defaults")
def write_generation_defaults(
    project_id: UUID,
    payload: dict = Body(default_factory=dict),
    request: Request = None,
    principal: Principal = Depends(require_permission("production.write")),
    db: Session = Depends(get_db),
) -> dict:
    """整体替换项目默认值：交空对象即清空，避免删不掉旧键。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="production.write",
    )
    defaults = generation_gate.set_project_defaults(project, payload)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.defaults_updated",
        resource_type="project",
        resource_id=str(project.id),
        request_id=_request_id(request),
        details={"keys": sorted(defaults.keys())},
    )
    db.commit()
    return envelope({"project_id": str(project.id), "defaults": dict(defaults)})


@router.put("/shots/{shot_id}/generation-overrides")
def write_shot_overrides(
    shot_id: UUID,
    payload: dict = Body(default_factory=dict),
    request: Request = None,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """镜级覆盖：只写这一镜要改的键，空对象表示完全继承项目默认值。"""
    shot = creation_service.get_shot_or_404(db, shot_id)
    project_id = creation_service.project_of_shot(db, shot_id)
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    overrides = generation_gate.set_shot_overrides(shot, payload)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.shot_overrides_updated",
        resource_type="shot",
        resource_id=str(shot.id),
        request_id=_request_id(request),
        details={"keys": sorted(overrides.keys())},
    )
    db.commit()
    return envelope({"shot_id": str(shot.id), "overrides": dict(overrides)})


@router.post("/shots/{shot_id}/generation-check")
def check_generation(
    shot_id: UUID,
    payload: GenerationTaskCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """提交前预检：五项门禁逐条返回，同时给出合并后的参数与各自来源。"""
    project_id = creation_service.project_of_shot(db, shot_id)
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    capability = generation_service.resolve_capability(payload.capability)
    report = generation_gate.preflight(
        db,
        project=project,
        project_id=project_id,
        capability=capability,
        shot_id=shot_id,
        prompt=payload.prompt,
        parameters=payload.parameters,
        provider_code=payload.provider_code,
        model_code=payload.model_code,
    )
    # 解析出的模型档案是内部中间结果：建任务时复用，对外只给门禁结论。
    report.pop("model_target", None)
    return envelope(report)


@router.post("/projects/{project_id}/episodes/{episode_number}/generation-batch", status_code=201)
def submit_episode_generation_batch(
    project_id: UUID,
    episode_number: int,
    payload: GenerationBatchCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按集批量提交：逐镜给结论，失败项带业务码与中文原因，可单独重提。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    capability = generation_service.resolve_capability(payload.capability)
    result = generation_batch.submit_episode_batch(
        db,
        project=project,
        episode_number=episode_number,
        capability=capability,
        prompt_template=payload.prompt,
        parameters=payload.parameters,
        provider_code=payload.provider_code,
        model_code=payload.model_code,
        max_attempts=payload.max_attempts,
        max_concurrency=payload.max_concurrency,
        shot_ids=payload.shot_ids,
        retry_failed=payload.retry_failed,
        requested_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.batch_submitted",
        resource_type="project",
        resource_id=str(project.id),
        request_id=_request_id(request),
        details={
            "episode_number": episode_number,
            "created": result["created"],
            "retried": result["retried"],
            "failed": result["failed"],
            "skipped": result["skipped"],
            "shot_ids": [item["shot_id"] for item in result["items"]],
        },
    )
    db.commit()
    return envelope(result)


@router.post(
    "/projects/{project_id}/episodes/{episode_number}/generation-pilot", status_code=201
)
def submit_episode_pilot(
    project_id: UUID,
    episode_number: int,
    payload: GenerationPilotCreate,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """小样试跑：只挑少量镜头、按小样档封顶，产出任务带标记与正式任务分开。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    capability = generation_service.resolve_capability(payload.capability)
    result = generation_pilot.submit_pilot(
        db,
        project=project,
        episode_number=episode_number,
        capability=capability,
        prompt_template=payload.prompt,
        parameters=payload.parameters,
        provider_code=payload.provider_code,
        model_code=payload.model_code,
        max_attempts=payload.max_attempts,
        shot_limit=payload.shot_limit,
        shot_ids=payload.shot_ids,
        requested_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.pilot_submitted",
        resource_type="project",
        resource_id=str(project.id),
        request_id=_request_id(request),
        details={
            "episode_number": episode_number,
            "selected": result["pilot"]["selected"],
            "created": result["created"],
            "failed": result["failed"],
            "shot_ids": [item["shot_id"] for item in result["items"]],
        },
    )
    db.commit()
    return envelope(result)


@router.get("/projects/{project_id}/episodes/{episode_number}/generation-pilot")
def read_episode_pilot(
    project_id: UUID,
    episode_number: int,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """小样试跑结论：逐镜最新状态、失败原因与能否转正式。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(
        generation_pilot.pilot_report(db, project=project, episode_number=episode_number)
    )


@router.get("/projects/{project_id}/episodes/{episode_number}/generation-batch/package")
def export_episode_batch_package(
    project_id: UUID,
    episode_number: int,
    fmt: str = Query("json", alias="format", pattern="^(json|zip)$"),
    include_pilot: bool = False,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> Response:
    """批次包：返回清单结构，或按集打成 zip（清单、逐镜表、说明三件）。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    package = generation_pilot.batch_package(
        db,
        project=project,
        episode_number=episode_number,
        include_pilot=include_pilot,
    )
    if fmt == "zip":
        return Response(
            content=generation_pilot.package_zip(package),
            media_type="application/zip",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="episode-{episode_number}-batch-package.zip"'
                )
            },
        )
    return envelope(package)


@router.get("/projects/{project_id}/episodes/{episode_number}/video-stage")
def read_video_stage(
    project_id: UUID,
    episode_number: int,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """视频阶段聚合读取：一次返回分镜版本、逐镜候选、最近任务与失败原因。"""
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(
        generation_service.video_stage(
            db, project_id=project_id, episode_number=episode_number
        )
    )


@router.get("/generation/tasks/{task_id}")
def read_generation_task(
    task_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    task = _task_access(db, principal, task_id)
    attempts = [
        TaskAttemptRead.model_validate(attempt)
        for attempt in generation_service.get_attempts(db, task.id)
    ]
    detail = GenerationTaskDetailRead(
        **GenerationTaskRead.model_validate(task).model_dump(), attempts=attempts
    )
    return envelope(detail.model_dump(mode="json"))


@router.post("/generation/queue/dispatch")
def dispatch_queue(
    request: Request,
    limit: int = Query(default=10, ge=1, le=50),
    principal: Principal = Depends(require_permission("platform.config")),
    db: Session = Depends(get_db),
) -> dict:
    tasks = generation_service.dispatch_tasks(db, limit=limit)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.queue_dispatched",
        resource_type="generation_queue",
        resource_id="dispatch",
        request_id=_request_id(request),
        details={"claimed": len(tasks), "task_ids": [str(task.id) for task in tasks]},
    )
    db.commit()
    return envelope(
        {
            "claimed": len(tasks),
            "tasks": [generation_service.serialize_task(task) for task in tasks],
        }
    )


@router.post("/generation/queue/recover")
def recover_queue(
    request: Request,
    limit: int = Query(default=20, ge=1, le=50),
    principal: Principal = Depends(require_permission("platform.config")),
    db: Session = Depends(get_db),
) -> dict:
    tasks = generation_service.recover_expired_tasks(db, limit=limit)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.queue_recovered",
        resource_type="generation_queue",
        resource_id="recover",
        request_id=_request_id(request),
        details={"recovered": len(tasks), "task_ids": [str(task.id) for task in tasks]},
    )
    db.commit()
    return envelope(
        {
            "recovered": len(tasks),
            "tasks": [generation_service.serialize_task(task) for task in tasks],
        }
    )


@router.post("/generation/tasks/{task_id}/pause")
def pause_generation_task(
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("task.operate")),
    db: Session = Depends(get_db),
) -> dict:
    task = _task_access(db, principal, task_id, need="task.operate")
    generation_service.pause_task(db, task)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.task_paused",
        resource_type="generation_task",
        resource_id=str(task.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(generation_service.serialize_task(task))


@router.post("/generation/tasks/{task_id}/resume")
def resume_generation_task(
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("task.operate")),
    db: Session = Depends(get_db),
) -> dict:
    task = _task_access(db, principal, task_id, need="task.operate")
    generation_service.resume_task(db, task)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.task_resumed",
        resource_type="generation_task",
        resource_id=str(task.id),
        request_id=_request_id(request),
    )
    db.commit()
    return envelope(generation_service.serialize_task(task))


@router.post("/generation/tasks/{task_id}/retry")
def retry_generation_task(
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("task.operate")),
    db: Session = Depends(get_db),
) -> dict:
    task = _task_access(db, principal, task_id, need="task.operate")
    generation_service.retry_task(db, task)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.task_retried",
        resource_type="generation_task",
        resource_id=str(task.id),
        request_id=_request_id(request),
        details={"attempt_count": task.attempt_count, "max_attempts": task.max_attempts},
    )
    db.commit()
    return envelope(generation_service.serialize_task(task))


@router.post("/generation/tasks/{task_id}/cancel")
def cancel_generation_task(
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    task = _task_access(db, principal, task_id, need="creation.write")
    generation_service.request_cancel(db, task)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.task_cancel_requested",
        resource_type="generation_task",
        resource_id=str(task.id),
        request_id=_request_id(request),
        details={"status": task.status},
    )
    db.commit()
    return envelope(generation_service.serialize_task(task))


@router.post("/generation/providers/{provider_code}/callbacks")
def provider_callback(
    provider_code: str,
    payload: ProviderCallback,
    request: Request,
    principal: Principal = Depends(require_permission("platform.config")),
    db: Session = Depends(get_db),
) -> dict:
    task = generation_service.get_task_or_404(db, payload.task_id)
    result = generation_service.handle_provider_callback(
        db, task, payload, provider_code=provider_code
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="generation.provider_callback",
        resource_type="generation_task",
        resource_id=str(task.id),
        request_id=_request_id(request),
        details={
            "callback_id": payload.callback_id,
            "event": payload.event,
            "applied": result.get("applied"),
            "duplicate": result.get("duplicate"),
        },
    )
    db.commit()
    return envelope(result)
