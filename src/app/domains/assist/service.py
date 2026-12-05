"""工作区一键生成的服务层。

只做四件事：列出「这一次能选哪些模型」、把按钮任务翻成一次生成任务、把任务交给后台跑、
把任务状态整理成前端能直接渲染的结构。真正的模型调用、用量记账与失败重试全部复用生成域
既有实现，这里不另写 HTTP 客户端，也不绕过参数门禁。

提交与读结果是分开的两步：提交立即回任务号，页面自己轮询进度。这样「不再等待」才能落到
真实的取消动作上——同步接口里页面根本拿不到任务号，只能干等。
"""

import logging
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

logger = logging.getLogger(__name__)

TEXT_CAPABILITY = Capability.TEXT_GENERATION
_TEXT_SPEC_CODE = "text_generation"
# 任务码随参数一起落库：读结果时靠它挑解析器，不必再让页面回传一次任务名。
ASSIST_TASK_KEY = "assist_task"
IN_FLIGHT = {"pending", "queued", "running", "cancel_requested"}
NO_MODEL_HINT = (
    "当前没有可用的文本模型：请先登记供应商、完成连通性验证，"
    "再登记模型档案并配置文本生成的主模型"
)


def _usable(profile) -> bool:
    """一条档案能不能出现在工作区：能力对口、档案启用、供应商启用且已验证。"""
    provider = profile.provider
    if profile.capability != _TEXT_SPEC_CODE:
        return False
    if profile.status != models_constants.PROFILE_STATUS_ENABLED:
        return False
    if provider is None or provider.status != models_constants.PROVIDER_STATUS_ENABLED:
        return False
    return provider.verify_status == models_constants.VERIFY_STATUS_VERIFIED


def _exclusion_reason(profile) -> str:
    """说不出现的具体原因：先讲能力，再讲状态，最后讲供应商。

    顺序不能反：图像、语音、嵌入式模型即使全部启用也不该进文本清单，
    先讲能力才不会让人误以为是「登记失效」。
    """
    provider = profile.provider
    if profile.capability != _TEXT_SPEC_CODE:
        label = models_constants.capability_label(profile.capability)
        return f"登记能力是「{label}」，不参与文本生成"
    if profile.status != models_constants.PROFILE_STATUS_ENABLED:
        return "档案已停用，重新启用后会回到这里"
    if provider is None:
        return "没有关联供应商，无法发起调用"
    if provider.status != models_constants.PROVIDER_STATUS_ENABLED:
        return f"所属供应商「{provider.name}」已停用"
    if provider.verify_status != models_constants.VERIFY_STATUS_VERIFIED:
        return f"所属供应商「{provider.name}」还没通过连通性验证"
    return ""


def _classify(db: Session, organization_id: UUID) -> tuple[list, list[dict]]:
    """一次取全量档案，分成「可选中」与「不出现但给出原因」两路。"""
    rows = models_repo.list_profiles(db, organization_id=organization_id)
    usable: list = []
    excluded: list[dict] = []
    for profile in rows:
        if _usable(profile):
            usable.append(profile)
            continue
        excluded.append(
            {
                "profile": profile.code,
                "modelId": profile.model_id,
                "capability": profile.capability,
                "capabilityLabel": models_constants.capability_label(profile.capability),
                "reason": _exclusion_reason(profile),
            }
        )
    return usable, excluded


def _text_profiles(db: Session, organization_id: UUID) -> list:
    """可被工作区选中的模型：档案启用、供应商启用且已验证、能力属文本生成。"""
    return _classify(db, organization_id)[0]


def _route_of(db: Session, organization_id: UUID):
    for route in models_repo.list_routes(db, organization_id=organization_id):
        if route.capability == _TEXT_SPEC_CODE:
            return route
    return None


def list_models(db: Session, *, project) -> dict:
    """模型清单：列出可选的文本模型，并把没进清单的档案连同原因一并交出去。

    只给可选清单会让人以为「登记过的模型丢了」：模型管理页按能力登记了图像、语音、
    嵌入式档案，它们同样显示「启用」，却不该出现在文本生成的下拉里。把原因带上，
    这个疑问在界面上就能自答，不必再去查设置。
    """
    profiles, excluded = _classify(db, project.organization_id)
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
        "excluded": excluded,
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


def submit(
    db: Session,
    *,
    project,
    payload: AssistGenerateRequest,
    user_id: UUID,
    idempotency_key: str,
) -> dict:
    """建任务并立刻返回：页面拿到任务号就能轮询，也能在被等急了的时候取消。"""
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
        ASSIST_TASK_KEY: spec.code,
    }
    if payload.temperature is not None:
        parameters["temperature"] = payload.temperature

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
        # 一次机会：失败立即回给页面，重试由用户点按钮决定，
        # 不在后台留一条看不见的队列任务。
        max_attempts=1,
    )
    db.commit()
    return {
        "taskId": str(task.id),
        "task": spec.code,
        "taskLabel": spec.label,
        "status": task.status,
        "model": _model_receipt(profile, primary),
        "submittedAt": (task.created_at.isoformat() if task.created_at else ""),
    }


def run_submitted(db: Session, *, task_id: UUID, project_id: UUID) -> None:
    """在响应发出之后跑任务：同一个会话，不额外开连接，失败只记日志不抛回页面。"""
    try:
        task = generation_service.get_task_or_404(db, task_id)
        registry = models_service.registry_for_project(db, project_id=project_id)
        generation_service.execute_task_now(db, registry, task)
        db.commit()
    except Exception:  # noqa: BLE001 - 后台执行失败不能冒泡到已经返回的响应
        db.rollback()
        logger.exception("assist task %s failed to run", task_id)


def read_result(db: Session, *, project, task_id: UUID) -> dict:
    """读一次任务状态：还在跑就回进度，跑完就回结构化结果或带原因的失败。"""
    task = generation_service.get_task_or_404(db, task_id)
    if task.project_id != project.id:
        raise AppError("任务不属于当前项目", code=ErrorCode.RESOURCE_NOT_FOUND, status_code=404)

    parameters = dict(task.request_payload.get("parameters") or {})
    spec_code = str(parameters.get(ASSIST_TASK_KEY) or "")
    spec = prompts.TASK_SPECS.get(spec_code)
    if spec is None:
        raise validation_error("这条任务不是工作区生成任务，无法按按钮结果解析")

    profiles = _text_profiles(db, project.organization_id)
    profile = next((row for row in profiles if row.model_id == task.model_code), None)
    route = _route_of(db, project.organization_id)
    model = (
        _model_receipt(profile, getattr(route, "primary_profile_id", None) == profile.id)
        if profile is not None
        else {
            "profile": "",
            "providerCode": task.provider_code,
            "providerName": task.provider_code,
            "modelId": task.model_code,
            "label": task.model_code,
            "primary": False,
        }
    )

    base = {
        "taskId": str(task.id),
        "task": spec.code,
        "taskLabel": spec.label,
        "model": model,
        "text": "",
        "structured": None,
        "warnings": [],
        "usage": None,
        "error": None,
    }
    if task.status in IN_FLIGHT:
        return {**base, "status": task.status, "latencyMs": _elapsed_ms(task)}
    if task.status == "cancelled":
        return {
            **base,
            "status": "cancelled",
            "latencyMs": _elapsed_ms(task),
            "error": {"code": "CANCELLED", "message": "已停止等待：这条任务不会再给出结果"},
        }
    if task.status != "succeeded":
        timeout_seconds = int(
            getattr(getattr(profile, "provider", None), "request_timeout_seconds", 0) or 0
        )
        code = str(task.error_code or ErrorCode.PROVIDER_UNAVAILABLE)
        raise AppError(
            f"生成失败：{task.error_message or '模型调用失败'}",
            code=code,
            status_code=502,
            details={
                "taskId": str(task.id),
                "model": model,
                "task": spec.code,
                "hint": _failure_hint(code, timeout_seconds=timeout_seconds),
                "latencyMs": _elapsed_ms(task),
            },
        )

    result_payload = dict(task.result_payload or {})
    text = str(result_payload.get("text") or "")
    structured, warnings = spec.parse(text)
    return {
        **base,
        "status": "succeeded",
        "text": text,
        "structured": structured,
        "warnings": warnings,
        # 用量与金额直接读生成域落下的用量记录，不在工作区另开一套算法。
        "usage": _usage_receipt(db, task),
        "latencyMs": _elapsed_ms(task),
    }


def _elapsed_ms(task) -> int:
    if task.created_at is None or task.finished_at is None:
        return 0
    return max(0, int((task.finished_at - task.created_at).total_seconds() * 1000))


def cancel(db: Session, *, project, task_id: UUID) -> dict:
    """停止等待：只对还在跑的任务生效，已结束的任务原样回执。"""
    task = generation_service.get_task_or_404(db, task_id)
    if task.project_id != project.id:
        raise AppError("任务不属于当前项目", code=ErrorCode.RESOURCE_NOT_FOUND, status_code=404)
    if task.status in IN_FLIGHT:
        generation_service.request_cancel(db, task)
    db.commit()
    return {"taskId": str(task.id), "status": task.status}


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
