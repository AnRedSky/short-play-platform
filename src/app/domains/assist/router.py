"""Assist HTTP contract: 右栏「模型清单」「一键生成」「读结果」与「停止等待」四个入口。

生成拆成两段：提交立即返回任务号，页面拿着任务号轮询结果。这样「不再等待」能落到真实的
取消上，而不是只把页面的等待动画关掉、后台继续烧算力与费用。
"""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.assist import service as assist_service
from app.domains.assist.schemas import AssistGenerateRequest
from app.domains.audit import service as audit_service
from app.domains.projects import service as projects_service
from app.public.constants import IDEMPOTENCY_KEY_HEADER
from app.public.schemas import envelope

router = APIRouter(tags=["assist"])


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/projects/{project_id}/assist/models")
def read_assist_models(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """工作区可选的文本模型：只列能跑通的档案，并指出哪一个是主路由。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(assist_service.list_models(db, project=project))


@router.post("/projects/{project_id}/assist/generate", status_code=202)
def run_assist_generation(
    project_id: UUID,
    payload: AssistGenerateRequest,
    request: Request,
    background: BackgroundTasks,
    idempotency_key: str = Header(alias=IDEMPOTENCY_KEY_HEADER, min_length=1, max_length=120),
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按钮触发的一次生成：建任务 → 立即回任务号 → 响应发出后执行 → 页面轮询结果。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    receipt = assist_service.submit(
        db,
        project=project,
        payload=payload,
        user_id=principal.user.id,
        idempotency_key=idempotency_key,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="assist.submitted",
        resource_type="generation_task",
        resource_id=receipt["taskId"],
        request_id=_request_id(request),
        details={
            "task": receipt["task"],
            "profile": receipt["model"]["profile"],
            "provider": receipt["model"]["providerCode"],
        },
    )
    db.commit()
    background.add_task(
        assist_service.run_submitted, db, task_id=UUID(receipt["taskId"]), project_id=project.id
    )
    return envelope(receipt)


@router.get("/projects/{project_id}/assist/tasks/{task_id}")
def read_assist_task(
    project_id: UUID,
    task_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """轮询一次：还在跑回进度，跑完回结构化结果，失败回可照着做的原因。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="project.read",
    )
    return envelope(assist_service.read_result(db, project=project, task_id=task_id))


@router.post("/projects/{project_id}/assist/tasks/{task_id}/cancel")
def cancel_assist_task(
    project_id: UUID,
    task_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """停止等待：只标记取消，不再返回结果；已经产生的上游调用费用不会因此退回。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    result = assist_service.cancel(db, project=project, task_id=task_id)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="assist.cancelled",
        resource_type="generation_task",
        resource_id=result["taskId"],
        request_id=_request_id(request),
        details={"status": result["status"]},
    )
    db.commit()
    return envelope(result)
