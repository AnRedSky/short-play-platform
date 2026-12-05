"""Assist HTTP contract: 右栏「模型清单」与「一键生成」两个入口。

生成是同步的：调用返回时任务已经跑完（成功或失败），页面拿到的是最终结果，
不需要轮询；失败原因与可照着做的下一步一起回来。
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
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


@router.post("/projects/{project_id}/assist/generate")
def run_assist_generation(
    project_id: UUID,
    payload: AssistGenerateRequest,
    request: Request,
    idempotency_key: str = Header(alias=IDEMPOTENCY_KEY_HEADER, min_length=1, max_length=120),
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按钮触发的一次生成：建任务 → 同步执行 → 回结构化结果或失败原因。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="creation.write",
    )
    result = assist_service.generate(
        db,
        project=project,
        payload=payload,
        user_id=principal.user.id,
        idempotency_key=idempotency_key,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="assist.generated",
        resource_type="generation_task",
        resource_id=result["taskId"],
        request_id=_request_id(request),
        details={
            "task": result["task"],
            "profile": result["model"]["profile"],
            "provider": result["model"]["providerCode"],
            "latency_ms": result["latencyMs"],
        },
    )
    db.commit()
    return envelope(result)
