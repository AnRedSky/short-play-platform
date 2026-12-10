"""S4·SBD-08 与 VID-08：生成参数继承与提交前门禁的统一入口。

两件事必须在一起，否则会出现「页面校验通过、建任务却用了另一组参数」：
1. 参数继承 —— 模型档案默认 < 项目级默认值 < 镜级覆盖 < 请求显式传入，合并结果
   连同每个键的来源一起记进任务请求体，回看任务即可解释某个值从哪来。
2. 提交前门禁 —— 契约固化、资产就绪、预算、同镜冲突、能力可路由五项一次判完，
   任一项不过就把**全部**失败项逐条返回，不做「修一条再报一条」的挤牙膏。

门禁既能被建任务直接调用，也能被预检接口单独调用，两条路径走同一段代码。
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.creation import service as creation_service
from app.domains.generation import repository as generation_repo
from app.public.exceptions import AppError, ConflictError, ValidationError

GATE_FAILED = "GENERATION_GATE_FAILED"
PARAM_SOURCES = ("model_default", "project_default", "shot_override", "request")
ACTIVE_TASK_STATUSES = ("running", "retry_wait")


def merge_parameters(
    model_defaults: dict | None,
    project_defaults: dict | None,
    shot_overrides: dict | None,
    explicit: dict | None,
) -> tuple[dict, dict[str, str]]:
    """合并四层参数并记录来源：后一层只覆盖它自己写了的键。

    档案默认在最底层——它是「这个模型固有的默认值」；项目、镜级、请求都是
    针对这一次生成的更具体意图，逐层覆盖。
    """
    merged: dict = {}
    sources: dict[str, str] = {}
    layers = (
        ("model_default", model_defaults or {}),
        ("project_default", project_defaults or {}),
        ("shot_override", shot_overrides or {}),
        ("request", explicit or {}),
    )
    for name, layer in layers:
        for key, value in layer.items():
            if value is None:
                continue
            merged[str(key)] = value
            sources[str(key)] = name
    return merged, sources


def _check(
    code: str,
    ok: bool,
    message: str,
    *,
    detail: str = "",
    error_code: str | None = None,
    status_code: int = 409,
    error_details: dict | None = None,
) -> dict:
    """一项门禁的结果。

    除了门禁自己的稳定代号，还带上被调用方原本的业务错误码：只有一项失败时对外
    仍然沿用既有错误码，前端不必为新门禁改写引导逻辑。
    """
    return {
        "code": code,
        "ok": ok,
        "message": "" if ok else message,
        "detail": detail,
        "error_code": None if ok else error_code,
        "status_code": status_code if not ok else 200,
        "error_details": {} if ok else dict(error_details or {}),
    }


def _contract_check(db: Session, shot_id: UUID | None) -> dict:
    if shot_id is None:
        return _check("CONTRACT_FROZEN", True, "")
    try:
        storyboard = creation_service.assert_shot_dispatchable(db, shot_id)
    except AppError as error:
        return _check(
            "CONTRACT_FROZEN",
            False,
            f"分镜计划尚未固化：{error.message}",
            detail=str((error.details or {}).get("storyboard", "")),
            error_code=getattr(error, "code", None),
            status_code=getattr(error, "status_code", 409),
            error_details=getattr(error, "details", None),
        )
    return _check("CONTRACT_FROZEN", True, "", detail=str(storyboard.id))


def _asset_check(db: Session, shot_id: UUID | None, prompt: str) -> dict:
    """资产就绪的最小口径：这一镜得先有可用的生成输入（提示词或描述）。"""
    if shot_id is None:
        return _check("ASSET_READY", bool(prompt.strip()), "提示词为空，无法提交生成")
    shot = creation_service.get_shot_or_404(db, shot_id)
    text = prompt.strip() or str(shot.prompt or "").strip() or str(shot.description or "").strip()
    if not text:
        return _check("ASSET_READY", False, "该镜没有提示词或描述，先生成分镜契约再提交")
    return _check("ASSET_READY", True, "")


def _budget_check(db: Session, project) -> dict:
    from app.domains.costs import service as cost_service

    try:
        cost_service.assert_budget_available(db, project)
    except AppError as error:
        return _check(
            "BUDGET_AVAILABLE",
            False,
            error.message,
            error_code=getattr(error, "code", None),
            status_code=getattr(error, "status_code", 409),
            error_details=getattr(error, "details", None),
        )
    return _check("BUDGET_AVAILABLE", True, "")


def _conflict_check(db: Session, shot_id: UUID | None) -> dict:
    if shot_id is None:
        return _check("NO_CONFLICT", True, "")
    active = generation_repo.active_task_for_shot(db, shot_id, ACTIVE_TASK_STATUSES)
    if active is None:
        return _check("NO_CONFLICT", True, "")
    # 试跑在途时明确说清是试跑：同一镜不能同时跑两条，但用户要知道拦他的是小样任务。
    kind = "，小样试跑任务" if generation_repo.is_pilot(active) else ""
    return _check(
        "NO_CONFLICT",
        False,
        f"该镜已有在途任务（{active.status}{kind}），等它结束或先取消再提交",
        detail=str(active.id),
    )


def _resolve_target(
    db: Session, project, capability, provider_code: str, model_code: str
) -> tuple[dict | None, AppError | None]:
    """解析这次生成实际会用的模型档案；失败时把错误带回门禁。"""
    from app.domains.models import service as models_service

    try:
        models_service.assert_capability_integrated(capability)
        target = models_service.resolve_generation_target(
            db,
            organization_id=project.organization_id,
            capability=capability,
            provider_code=provider_code,
            model_code=model_code,
        )
    except AppError as error:
        return None, error
    return target, None


def _routing_check(target: dict | None, error: AppError | None) -> dict:
    if error is not None:
        return _check(
            "CAPABILITY_ROUTABLE",
            False,
            error.message,
            error_code=getattr(error, "code", None),
            status_code=getattr(error, "status_code", 409),
            error_details=getattr(error, "details", None),
        )
    if target is None:
        return _check("CAPABILITY_ROUTABLE", True, "", detail="内置适配器兜底")
    return _check(
        "CAPABILITY_ROUTABLE",
        True,
        "",
        detail=f"{target.get('provider')} / {target.get('model')}",
    )


def preflight(
    db: Session,
    *,
    project,
    project_id: UUID,
    capability,
    shot_id: UUID | None,
    prompt: str,
    parameters: dict | None,
    provider_code: str = "",
    model_code: str = "",
) -> dict:
    """五项门禁一次判完，返回逐项结果与合并后的参数，不抛异常。"""
    shot = creation_service.get_shot_or_404(db, shot_id) if shot_id is not None else None
    # 档案默认参数要先知道会走哪个档案才拿得到，所以先解析路由目标再合并参数。
    target, target_error = _resolve_target(db, project, capability, provider_code, model_code)
    merged, sources = merge_parameters(
        (target or {}).get("params"),
        getattr(project, "generation_defaults", None),
        getattr(shot, "generation_overrides", None),
        parameters,
    )
    checks = [
        _contract_check(db, shot_id),
        _asset_check(db, shot_id, prompt),
        _budget_check(db, project),
        _conflict_check(db, shot_id),
        _routing_check(target, target_error),
    ]
    return {
        "project_id": str(project_id),
        "shot_id": str(shot_id) if shot_id else None,
        "capability": str(getattr(capability, "value", capability)),
        "checks": checks,
        "ok": all(item["ok"] for item in checks),
        "parameters": merged,
        "parameter_sources": sources,
        # 解析出的模型档案：建任务时直接复用，避免同一请求把路由解析两遍。
        # 预检接口对外返回前会摘掉这一项，它属于内部中间结果。
        "model_target": target,
    }


def assert_preflight(db: Session, **kwargs) -> dict:
    """建任务前的强制校验：把全部失败项一次性抛出，而不是只报第一条。"""
    report = preflight(db, **kwargs)
    failures = [item for item in report["checks"] if not item["ok"]]
    if not failures:
        return report
    codes = {item["code"] for item in failures}
    # 单项失败时沿用被调用方原本的业务码、状态码与细节（如预算水位），前端既有
    # 引导不必改写；多项失败才归到统一门禁码上，细节里带全部失败项。
    details = {"checks": failures}
    details.update(failures[0].get("error_details") or {})
    if len(failures) == 1 and failures[0].get("error_code"):
        raise AppError(
            failures[0]["message"],
            code=failures[0]["error_code"],
            status_code=failures[0].get("status_code") or 409,
            details=details,
        )
    if codes == {"CONTRACT_FROZEN"}:
        raise ConflictError(
            failures[0]["message"],
            code="plan_not_frozen",
            details={"checks": failures},
        )
    raise ConflictError(
        "提交前校验未通过：" + "；".join(item["message"] for item in failures),
        code=GATE_FAILED,
        details=details,
    )


def set_project_defaults(project, payload: dict) -> dict:
    """项目级默认值：整体替换，交空对象即清空，不做逐键合并以免删不掉旧键。"""
    if not isinstance(payload, dict):
        raise ValidationError("生成参数默认值必须是键值对象", code="GENERATION_PARAMS_INVALID")
    project.generation_defaults = dict(payload)
    return project.generation_defaults


def set_shot_overrides(shot, payload: dict) -> dict:
    """镜级覆盖：同样整体替换；空对象表示这一镜完全继承项目默认值。"""
    if not isinstance(payload, dict):
        raise ValidationError("镜级生成参数必须是键值对象", code="GENERATION_PARAMS_INVALID")
    shot.generation_overrides = dict(payload)
    return shot.generation_overrides
