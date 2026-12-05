"""工作区一键生成的服务层。

只做三件事：列出「这一次能选哪些模型」、把按钮任务翻成一次同步生成任务、
把任务回执整理成前端能直接渲染的结构。真正的模型调用、用量记账与失败重试
全部复用生成域既有实现，这里不另写 HTTP 客户端，也不绕过参数门禁。
"""

import time
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.assist import prompts
from app.domains.assist.schemas import AssistGenerateRequest
from app.domains.generation import repository as generation_repo
from app.domains.generation import service as generation_service
from app.domains.models import constants as models_constants
from app.domains.models import repository as models_repo
from app.domains.models import service as models_service
from app.infrastructure.providers.base import Capability
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, validation_error

TEXT_CAPABILITY = Capability.TEXT_GENERATION
_TEXT_SPEC_CODE = "text_generation"
NO_MODEL_HINT = (
    "当前没有可用的文本模型：请先登记供应商、完成连通性验证，"
    "再登记模型档案并配置文本生成的主模型"
)


def _text_profiles(db: Session, organization_id: UUID) -> list:
    """可被工作区选中的模型：档案启用、供应商启用且已验证、能力属文本生成。"""
    rows = models_repo.list_profiles(
        db,
        organization_id=organization_id,
        capability=_TEXT_SPEC_CODE,
        status=models_constants.PROFILE_STATUS_ENABLED,
    )
    usable = []
    for profile in rows:
        provider = profile.provider
        if provider is None:
            continue
        if provider.status != models_constants.PROVIDER_STATUS_ENABLED:
            continue
        if provider.verify_status != models_constants.VERIFY_STATUS_VERIFIED:
            continue
        usable.append(profile)
    return usable


def _route_of(db: Session, organization_id: UUID):
    for route in models_repo.list_routes(db, organization_id=organization_id):
        if route.capability == _TEXT_SPEC_CODE:
            return route
    return None


def list_models(db: Session, *, project) -> dict:
    """模型清单：只暴露能真正跑通的文本模型，并标明哪一个是主路由。"""
    profiles = _text_profiles(db, project.organization_id)
    route = _route_of(db, project.organization_id)
    primary_id = getattr(route, "primary_profile_id", None)
    backup_id = getattr(route, "backup_profile_id", None)
    rows: list[dict] = []
    for profile in profiles:
        provider = profile.provider
        rows.append(
            {
                "profile": profile.code,
                "providerCode": provider.code,
                "providerName": provider.name,
                "modelId": profile.model_id,
                "label": profile.model_id,
                "capability": profile.capability,
                "primary": profile.id == primary_id,
                "backup": profile.id == backup_id,
                "license": profile.license,
                "price": profile.price_note,
                "timeoutSeconds": provider.request_timeout_seconds,
            }
        )
    # 主路由排最前，其余按编号稳定排序，前端不必再自己判断谁该在第一行。
    rows.sort(key=lambda row: (not row["primary"], not row["backup"], row["profile"]))
    default_profile = next((row["profile"] for row in rows if row["primary"]), "")
    if not default_profile and rows:
        default_profile = rows[0]["profile"]
    return {
        "models": rows,
        "defaultProfile": default_profile,
        "routeVersion": getattr(route, "version", None),
        "routeUpdatedAt": getattr(getattr(route, "updated_at", None), "isoformat", lambda: "")(),
        "tasks": prompts.catalog(),
        "hint": "" if rows else NO_MODEL_HINT,
    }


def _resolve_profile(db: Session, *, project, profile_code: str):
    """选中的档案必须落在本次可选清单里：越权或已停用的档案一律拒绝，并给出原因。"""
    profiles = _text_profiles(db, project.organization_id)
    if not profile_code:
        route = _route_of(db, project.organization_id)
        primary_id = getattr(route, "primary_profile_id", None)
        chosen = next((row for row in profiles if row.id == primary_id), None)
        if chosen is None and profiles:
            chosen = profiles[0]
        if chosen is None:
            raise AppError(
                "当前没有可用的文本模型：请先登记供应商、完成连通性验证，再登记模型档案并配置文本生成的主模型",
                code=ErrorCode.PROVIDER_NOT_CONFIGURED,
                status_code=409,
                details={"capability": _TEXT_SPEC_CODE},
            )
        return chosen
    chosen = next((row for row in profiles if row.code == profile_code), None)
    if chosen is None:
        raise AppError(
            f"所选模型「{profile_code}」当前不可用于工作区生成："
            "可能已停用、供应商未通过验证或不属于文本生成能力",
            code=ErrorCode.MODEL_NOT_ROUTABLE,
            status_code=422,
            details={"profile": profile_code},
        )
    return chosen


def _model_receipt(profile, primary: bool) -> dict:
    return {
        "profile": profile.code,
        "providerCode": profile.provider.code,
        "providerName": profile.provider.name,
        "modelId": profile.model_id,
        "label": profile.model_id,
        "primary": primary,
    }


def _failure_hint(code: str, *, timeout_seconds: int) -> str:
    if code == ErrorCode.PROVIDER_TIMEOUT:
        return (
            f"这次调用超过供应商超时（{timeout_seconds} 秒）：可在企业设置里调大该供应商的超时，"
            "或换一个更小的模型重试"
        )
    if code == ErrorCode.PROVIDER_RATE_LIMITED:
        return "供应商限流：稍等一会儿再点一次，或换一个模型"
    if code == ErrorCode.PROVIDER_AUTH_FAILED:
        return "供应商鉴权失败：请在企业设置里重新填写密钥并做一次连通性验证"
    if code == ErrorCode.PROVIDER_NOT_CONFIGURED:
        return "供应商未登记或未通过验证：请先在企业设置里补配置"
    return "可以先换一个模型重试；连续失败时到企业设置里看该供应商的最近错误"


def generate(
    db: Session,
    *,
    project,
    payload: AssistGenerateRequest,
    user_id: UUID,
    idempotency_key: str,
) -> dict:
    spec = prompts.TASK_SPECS.get(payload.task)
    if spec is None:
        raise validation_error(f"未知的生成任务「{payload.task}」")

    profile = _resolve_profile(db, project=project, profile_code=payload.profile)
    route = _route_of(db, project.organization_id)
    primary = getattr(route, "primary_profile_id", None) == profile.id
    prompt = spec.build_prompt(payload.input.model_dump())
    parameters: dict = {
        # 本机小模型默认会先输出一段思考再给正文，正文常被截断成空；
        # 生成 JSON 只需要结论，关掉思考并给足输出上限。
        "disable_thinking": True,
        "max_tokens": spec.max_tokens,
    }
    if payload.temperature is not None:
        parameters["temperature"] = payload.temperature

    started = time.monotonic()
    task, _created = generation_service.create_task(
        db,
        project_id=project.id,
        capability=TEXT_CAPABILITY,
        prompt=prompt,
        parameters=parameters,
        model_code=profile.model_id,
        provider_code=profile.provider.code,
        idempotency_key=idempotency_key,
        requested_by=user_id,
        # 同步执行只给一次机会：失败立即回给页面，重试由用户点按钮决定，
        # 不在后台留一条看不见的队列任务。
        max_attempts=1,
    )
    registry = models_service.registry_for_project(db, project_id=project.id)
    task = generation_service.execute_task_now(db, registry, task)
    latency_ms = int((time.monotonic() - started) * 1000)

    model = _model_receipt(profile, primary)
    if task.status != "succeeded":
        timeout_seconds = int(profile.provider.request_timeout_seconds or 0)
        code = str(task.error_code or ErrorCode.PROVIDER_UNAVAILABLE)
        message = str(task.error_message or "模型调用失败")
        raise AppError(
            f"生成失败：{message}",
            code=code,
            status_code=502,
            details={
                "taskId": str(task.id),
                "model": model,
                "task": spec.code,
                "hint": _failure_hint(code, timeout_seconds=timeout_seconds),
                "latencyMs": latency_ms,
            },
        )

    result_payload = dict(task.result_payload or {})
    text = str(result_payload.get("text") or "")
    structured, warnings = spec.parse(text)
    return {
        "taskId": str(task.id),
        "task": spec.code,
        "taskLabel": spec.label,
        "status": "succeeded",
        "model": model,
        "text": text,
        "structured": structured,
        "warnings": warnings,
        # 用量与金额直接读生成域落下的用量记录，不在工作区另开一套算法。
        "usage": _usage_receipt(db, task),
        "latencyMs": latency_ms,
        "error": None,
    }


def _usage_receipt(db: Session, task) -> dict | None:
    record = generation_repo.usage_for_task(db, task.id)
    if record is None:
        return None
    return {
        "unit": record.unit,
        "quantity": int(record.quantity or 0),
        "amount": float(record.amount or 0),
        "currency": record.currency,
        "source": record.billing_basis,
    }
