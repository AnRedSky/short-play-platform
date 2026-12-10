"""Generation queue: idempotent enqueue, leasing, retries, callbacks and recovery.

Every state change is made in the caller's transaction. Providers are called
only from :func:`dispatch_tasks`; callbacks never create a second business
effect for the same ``(task, callback_id)``.
"""

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config.logging import get_logger
from app.config.settings import get_settings
from app.domains.costs import service as cost_service
from app.domains.creation import service as creation_service
from app.domains.generation import repository as generation_repo
from app.domains.generation.constants import (
    DEFAULT_LEASE_SECONDS,
    PAUSABLE_TASK_STATUSES,
    TERMINAL_TASK_STATUSES,
    retry_delay,
)
from app.domains.generation.models import GenerationTask, TaskAttempt
from app.domains.generation.schemas import GenerationTaskRead, ProviderCallback
from app.domains.notifications import service as notifications_service
from app.domains.projects.models import Project
from app.infrastructure import storage
from app.infrastructure.providers.base import (
    Capability,
    GenerationRequest,
    GenerationResult,
    ProviderAdapter,
    ProviderError,
)
from app.infrastructure.providers.registry import ProviderRegistry
from app.public.constants import ErrorCode
from app.public.exceptions import conflict, not_found, permission_denied, validation_error
from app.utils.datetime import utcnow

logger = get_logger(__name__)


def digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def serialize_task(task: GenerationTask) -> dict:
    return GenerationTaskRead.model_validate(task).model_dump(mode="json")


def get_task_or_404(db: Session, task_id: UUID) -> GenerationTask:
    task = generation_repo.get_task(db, task_id)
    if task is None:
        raise not_found("Generation task not found")
    return task


def get_attempts(db: Session, task_id: UUID) -> list[TaskAttempt]:
    return generation_repo.list_attempts(db, task_id)


def list_tasks(
    db: Session, *, project_id: UUID, status: str | None, offset: int, limit: int
) -> tuple[list[GenerationTask], int]:
    return (
        generation_repo.list_tasks(
            db, project_id=project_id, status=status, offset=offset, limit=limit
        ),
        generation_repo.count_tasks(db, project_id=project_id, status=status),
    )


def list_tasks_in_projects(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None,
    status: str | None,
    capability: str | None,
    offset: int,
    limit: int,
) -> tuple[list[GenerationTask], int]:
    return generation_repo.list_tasks_in_projects(
        db,
        project_ids=project_ids,
        project_id=project_id,
        status=status,
        capability=capability,
        offset=offset,
        limit=limit,
    )


def resolve_capability(raw: str) -> Capability:
    try:
        return Capability(raw)
    except ValueError:
        raise validation_error(f"Unknown capability '{raw}'") from None


def create_task(
    db: Session,
    *,
    project_id: UUID,
    capability: Capability,
    prompt: str,
    parameters: dict,
    model_code: str,
    provider_code: str,
    idempotency_key: str,
    requested_by: UUID | None,
    shot_id: UUID | None = None,
    max_attempts: int = 3,
) -> tuple[GenerationTask, bool]:
    """Returns ``(task, created)``; the same key always resolves to the same task."""
    if not idempotency_key.strip():
        raise validation_error("Idempotency-Key is required")

    existing = generation_repo.find_by_idempotency_key(
        db, project_id=project_id, idempotency_key=idempotency_key
    )
    if existing is not None:
        return existing, False

    # 未集成能力在提交时即拒绝：不建任务、不进队列、不降级（SUP-11）。
    from app.domains.models import service as models_service

    models_service.assert_capability_integrated(capability)

    project = db.get(Project, project_id)
    if project is None:
        raise not_found("Project not found")

    # SBD-08 与 VID-08 共用同一入口：参数按「项目默认 < 镜级覆盖 < 请求」合并，
    # 五项门禁一次判完；未固化、缺输入、超预算、同镜在途、能力不可路由都会在这里被点名。
    from app.domains.generation import gate

    if shot_id is not None:
        creation_service.get_shot_or_404(db, shot_id)
        if creation_service.project_of_shot(db, shot_id) != project_id:
            raise permission_denied(
                "A generation task cannot reference a shot from another project"
            )
    report = gate.assert_preflight(
        db,
        project=project,
        project_id=project_id,
        capability=capability,
        shot_id=shot_id,
        prompt=prompt,
        parameters=parameters,
        provider_code=provider_code,
        model_code=model_code,
    )
    parameters = report["parameters"]

    payload: dict = {"prompt": prompt, "parameters": parameters}
    if report["parameter_sources"]:
        # 记下每个参数来自哪一层，回看任务即可解释某个值为什么是这个值。
        payload["parameter_sources"] = report["parameter_sources"]
    if shot_id is not None:
        storyboard = creation_service.assert_shot_dispatchable(db, shot_id)
        payload["shot_id"] = str(shot_id)
        payload["storyboard_id"] = str(storyboard.id)
        payload["plan_version"] = storyboard.version_number

    # Resolve the model snapshot before the row is written: a task may only use a
    # model that was registered, verified and routable at the moment it is created.
    # 门禁已经把路由解析过一次，这里直接复用同一份结果，避免重复解析。
    target = report.get("model_target")

    if target is not None:
        provider_code = str(target["provider"])
        model_code = str(target["model"])
        payload["model_snapshot"] = target
    elif (
        not provider_code.strip()
        and not model_code.strip()
        and get_settings().mock_providers_enabled
    ):
        # 只有显式开启内置适配器的环境（持续集成、本地联调）才有这条兜底：
        # 模板不再写死演示模型，测试链路由这里补上内置适配器，并在快照里标记 demo。
        provider_code = "mock"
        model_code = f"mock-{capability.value}"
        payload["model_snapshot"] = {
            "profile": model_code,
            "provider": provider_code,
            "adapter": "mock",
            "demo": True,
        }

    task = generation_repo.create_task_row(
        db,
        project_id=project_id,
        capability=capability.value,
        provider_code=provider_code,
        model_code=model_code,
        idempotency_key=idempotency_key,
        request_payload=payload,
        requested_by=requested_by,
        max_attempts=max_attempts,
    )
    return task, True


def _attempt_duration(attempt: TaskAttempt, finished_at: datetime) -> int:
    if attempt.started_at is None:
        return 0
    return max(0, int((finished_at - attempt.started_at).total_seconds() * 1000))


def _record_success(
    db: Session,
    task: GenerationTask,
    attempt: TaskAttempt,
    result: GenerationResult,
    finished_at: datetime,
) -> None:
    output = _materialize_output(task, result.output)
    attempt.status = "succeeded"
    attempt.finished_at = finished_at
    attempt.duration_ms = _attempt_duration(attempt, finished_at)
    attempt.provider_task_id = result.provider_task_id
    attempt.response_digest = digest(output)
    task.last_provider_task_id = result.provider_task_id
    task.lease_expires_at = None
    task.next_run_at = None

    cost_service.record_attempt_usage(
        db,
        task=task,
        attempt=attempt,
        failure=False,
        usage=result.usage,
        source="provider",
    )

    if task.status == "cancel_requested":
        task.status = "cancelled"
        task.finished_at = finished_at
        return

    task.status = "succeeded"
    task.result_payload = output
    task.error_code = None
    task.error_message = None
    task.finished_at = finished_at
    _writeback_audio_asset(db, task, output)



_AUDIO_CAPABILITIES = {"tts", "music_generation", "sound_effect"}


def _writeback_audio_asset(db: Session, task: GenerationTask, output: dict) -> None:
    """语音与音乐合成成功后回写音频台账：旁路动作，不改判已成功的任务事实。"""
    from app.domains.audio import service as audio_service

    capability = getattr(task.capability, "value", str(task.capability))
    if capability not in _AUDIO_CAPABILITIES:
        return
    try:
        audio_service.register_synthesis_result(db, task=task, output=output)
    except Exception:  # noqa: BLE001 - 回写失败只记日志，任务已成功
        logger.exception("generation task %s audio writeback failed", task.id)


_EXTENSION_BY_MIME = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/ogg": ".ogg",
    "video/mp4": ".mp4",
}


def _materialize_output(task: GenerationTask, output: dict) -> dict:
    """Persist inline provider bytes as an asset file and keep only the storage key.

    Adapters return base64 so they never touch storage; this step is the business
    side that owns asset files, checksums and the size guard.
    """
    encoded = output.get("content_base64")
    if not encoded:
        return output
    cleaned = {key: value for key, value in output.items() if key != "content_base64"}
    try:
        data = base64.b64decode(str(encoded), validate=True)
    except ValueError:
        logger.warning("generation task %s returned undecodable inline content", task.id)
        cleaned["materialize_error"] = "inline content could not be decoded"
        return cleaned
    mime = str(output.get("mime_type") or "application/octet-stream")
    suffix = _EXTENSION_BY_MIME.get(mime, ".bin")
    storage_key = storage.build_key(task.project_id, f"generation{suffix}", prefix="generated")
    storage.write_bytes(storage_key, data)
    cleaned["storage_key"] = storage_key
    cleaned["checksum"] = storage.checksum_of(data)
    cleaned["size_bytes"] = len(data)
    cleaned.setdefault("mime_type", mime)
    return cleaned


def _notify_failed_task(db: Session, task: GenerationTask) -> None:
    project = db.get(Project, task.project_id)
    if project is None:
        return
    notifications_service.notify_generation_failure(
        db,
        project=project,
        task_id=task.id,
        capability=task.capability,
        error_code=task.error_code,
        error_message=task.error_message,
    )


def _record_attempt_failure(
    db: Session,
    task: GenerationTask,
    attempt: TaskAttempt,
    *,
    code: str,
    message: str,
    finished_at: datetime,
    usage: dict | None = None,
) -> None:
    """记一次失败的尝试：尝试行变红、用量照记（失败不计费）。"""
    attempt.status = "failed"
    attempt.error_code = code
    attempt.finished_at = finished_at
    attempt.duration_ms = _attempt_duration(attempt, finished_at)
    task.error_code = code
    task.error_message = message
    task.lease_expires_at = None
    task.next_run_at = None

    cost_service.record_attempt_usage(
        db,
        task=task,
        attempt=attempt,
        failure=True,
        usage=usage,
        source="provider",
    )


def _settle_failure(
    db: Session,
    task: GenerationTask,
    *,
    retryable: bool,
    finished_at: datetime,
) -> None:
    """按降级口径与重试预算给这次失败落终态。

    降级口径是「主模型与备选都不可用时的处理方式」：链走完了就按口径落终态，
    不再排一次队重试。因此「挂起」优先于「再试一次」。
    """
    if task.status == "cancel_requested":
        # 运行期间收到取消指令：这一次的失败不再重试，直接落终态。
        task.status = "cancelled"
        task.finished_at = finished_at
        return

    if _degrade_policy(task).get("suspendOnExhausted"):
        task.status = "paused"
        task.paused_at = finished_at
        task.finished_at = None
        _notify_failed_task(db, task)
        return

    if retryable and task.attempt_count < task.max_attempts:
        task.status = "retry_wait"
        task.next_run_at = finished_at + timedelta(seconds=retry_delay(task.attempt_count))
        task.finished_at = None
        return

    task.status = "failed"
    task.finished_at = finished_at
    _notify_failed_task(db, task)


def _provider_request(task: GenerationTask) -> GenerationRequest:
    return GenerationRequest(
        capability=Capability(task.capability),
        prompt=str(task.request_payload.get("prompt", "")),
        model_code=task.model_code,
        parameters=dict(task.request_payload.get("parameters") or {}),
    )


def _fallback_chain(task: GenerationTask) -> list[dict]:
    """任务快照里冻结的降级候选链（主模型之后还能换谁）。"""
    snapshot = task.request_payload.get("model_snapshot") or {}
    chain = snapshot.get("fallbacks") if isinstance(snapshot, dict) else None
    return [item for item in (chain or []) if isinstance(item, dict)]


def _degrade_policy(task: GenerationTask) -> dict:
    """任务快照里冻结的降级口径。"""
    snapshot = task.request_payload.get("model_snapshot") or {}
    policy = snapshot.get("degrade_policy") if isinstance(snapshot, dict) else None
    return policy if isinstance(policy, dict) else {}


def _switch_to_fallback(db: Session, task: GenerationTask, candidate: dict) -> bool:
    """把任务切到指定的降级候选。

    切换只改「这次用哪个供应商与模型」，不改提示词、不改参数、不改幂等键：
    同一个生成意图，换个模型再试一次。切换事实记进请求体与审计，回看任务即可
    知道主模型失败后换到了谁。
    """
    provider = str(candidate.get("provider") or "")
    model = str(candidate.get("model") or "")
    if not provider or not model:
        return False
    previous = {"provider": task.provider_code, "model": task.model_code}
    task.provider_code = provider
    task.model_code = model
    payload = dict(task.request_payload or {})
    history = list(payload.get("fallback_history") or [])
    history.append(
        {
            "from": previous,
            "to": {"provider": provider, "model": model},
            "at": utcnow().isoformat(),
        }
    )
    payload["fallback_history"] = history
    task.request_payload = payload
    _audit_degrade(db, task, previous=previous, target={"provider": provider, "model": model})
    return True


def _audit_degrade(
    db: Session,
    task: GenerationTask,
    *,
    previous: dict,
    target: dict,
) -> None:
    """降级留痕：换模型这件事进审计并通知项目负责人。"""
    from app.domains.audit import service as audit_service

    project = db.get(Project, task.project_id)
    audit_service.record(
        db,
        actor_user_id=task.requested_by,
        organization_id=project.organization_id if project is not None else None,
        action="generation.model_degraded",
        resource_type="generation_task",
        resource_id=str(task.id),
        details={
            "from": previous,
            "to": target,
            "capability": task.capability,
        },
    )
    if project is None:
        return
    notifications_service.notify_model_degraded(
        db,
        project=project,
        task_id=task.id,
        capability=task.capability,
        from_model=str(previous.get("model") or ""),
        to_model=str(target.get("model") or ""),
        actor_user_id=task.requested_by,
    )


def _switch_to_next_candidate(db: Session, task: GenerationTask) -> bool:
    """切到降级链上还没用过的下一个候选。

    链按快照顺序走，已经切过的候选不再复用：同一个模型失败两次没有新信息，
    只该往链上更后面的候选走。链走完就返回假，交给原有的重试与终态处理。
    """
    chain = _fallback_chain(task)
    if not chain:
        return False
    tried: set[tuple[str, str]] = set()
    for item in task.request_payload.get("fallback_history") or []:
        if not isinstance(item, dict):
            continue
        target = item.get("to") or {}
        tried.add((str(target.get("provider") or ""), str(target.get("model") or "")))
    current = (task.provider_code, task.model_code)
    for candidate in chain:
        provider = str(candidate.get("provider") or "")
        model = str(candidate.get("model") or "")
        if not provider or not model:
            continue
        if (provider, model) in tried or (provider, model) == current:
            continue
        return _switch_to_fallback(db, task, candidate)
    return False


def _call_provider(registry: ProviderRegistry, task: GenerationTask) -> GenerationResult:
    """调用任务当前绑定的供应商：拿不到适配器或调用崩溃都归一成一次失败。"""
    try:
        adapter: ProviderAdapter = registry.get(task.provider_code)
    except Exception:  # noqa: BLE001 - 供应商不在注册表里是配置问题，不是调用失败
        # 与「调用失败」区分开：这类任务重试多少次都不会成功，只能先补配置。
        return GenerationResult(
            status="failed",
            error=ProviderError.not_configured(
                f"供应商「{task.provider_code}」未配置或未通过验证："
                "请在企业设置里登记该供应商、完成连通性验证并配置该能力的主模型后再派发"
            ),
        )
    try:
        return adapter.generate(_provider_request(task))
    except Exception as error:  # noqa: BLE001 - any adapter crash is a provider failure
        return GenerationResult(
            status="failed",
            error=ProviderError.unavailable(str(error) or "Provider call crashed"),
        )


def _start_attempt(db: Session, task: GenerationTask) -> TaskAttempt:
    """开一条新的尝试行并把任务置为运行中。

    降级换模型时也要留下独立尝试记录：一次尝试 = 一次供应商调用。
    """
    now = utcnow()
    task.attempt_count = max(
        task.attempt_count + 1, generation_repo.next_attempt_number(db, task.id)
    )
    attempt = generation_repo.add_attempt_row(
        db,
        task_id=task.id,
        attempt_number=task.attempt_count,
        request_digest=digest(task.request_payload),
        started_at=now,
    )
    task.status = "running"
    task.next_run_at = None
    task.lease_expires_at = now + timedelta(seconds=DEFAULT_LEASE_SECONDS)
    db.flush()
    return attempt


def _run_claimed(
    db: Session, registry: ProviderRegistry, task: GenerationTask, attempt: TaskAttempt
) -> GenerationTask:
    """执行这次已领取的尝试。

    降级是「同一轮派发内的换模型重试」：当前模型失败且错误可重试时，立刻切到
    链上下一个候选再跑一次，不排进退避队列等下次派发。链上每个候选各占一条尝试
    行与一条成本行，「一次尝试 = 一次供应商调用」这条口径始终成立。
    """
    current = attempt
    while True:
        result = _call_provider(registry, task)
        finished_at = utcnow()
        if result.succeeded:
            _record_success(db, task, current, result, finished_at)
            break

        provider_error = result.error
        retryable = bool(provider_error.retryable) if provider_error else True
        _record_attempt_failure(
            db,
            task,
            current,
            code=(provider_error.code if provider_error else ErrorCode.PROVIDER_UNAVAILABLE),
            message=(provider_error.message if provider_error else "Provider call failed"),
            finished_at=finished_at,
            usage=result.usage,
        )
        if (
            retryable
            and task.status != "cancel_requested"
            and _switch_to_next_candidate(db, task)
        ):
            # 换模型重试：开一条新尝试行，用新模型再跑一次。
            current = _start_attempt(db, task)
            continue
        _settle_failure(db, task, retryable=retryable, finished_at=finished_at)
        break
    db.flush()
    return task


def execute_task_now(
    db: Session, registry: ProviderRegistry, task: GenerationTask
) -> GenerationTask:
    """Run a freshly enqueued task in the caller's transaction, bypassing the queue.

    Used by the workflow domain, which owns its own node retry budget and must observe
    the provider outcome synchronously. The task is given a single attempt so a failed
    inline run never leaves a duplicate retry behind in the shared queue.
    """
    if task.status not in {"pending", "queued"}:
        raise conflict(
            "Task is not waiting for an inline run", {"code": ErrorCode.TASK_NOT_RETRYABLE}
        )

    now = utcnow()
    task.attempt_count = max(
        task.attempt_count + 1, generation_repo.next_attempt_number(db, task.id)
    )
    attempt = generation_repo.add_attempt_row(
        db,
        task_id=task.id,
        attempt_number=task.attempt_count,
        request_digest=digest(task.request_payload),
        started_at=now,
    )
    task.status = "running"
    task.next_run_at = None
    task.lease_expires_at = now + timedelta(seconds=DEFAULT_LEASE_SECONDS)
    db.flush()
    return _run_claimed(db, registry, task, attempt)


def dispatch_tasks(
    db: Session, registry: ProviderRegistry | None = None, *, limit: int = 10
) -> list[GenerationTask]:
    """Claim due tasks and run them once; each claim is serialized by a row lock.

    Without an explicit registry every task gets the registry of the organization
    that owns its project, so configured providers stay tenant-scoped.
    """
    from app.domains.models import service as models_service

    now = utcnow()
    claimed = generation_repo.claim_due_tasks(db, now=now, limit=limit)
    results: list[GenerationTask] = []
    for task in claimed:
        task_registry = registry or models_service.registry_for_project(
            db, project_id=task.project_id
        )
        task.attempt_count = max(
            task.attempt_count + 1, generation_repo.next_attempt_number(db, task.id)
        )
        attempt = generation_repo.add_attempt_row(
            db,
            task_id=task.id,
            attempt_number=task.attempt_count,
            request_digest=digest(task.request_payload),
            started_at=now,
        )
        task.status = "running"
        task.lease_expires_at = now + timedelta(seconds=DEFAULT_LEASE_SECONDS)
        task.next_run_at = None
        db.flush()
        results.append(_run_claimed(db, task_registry, task, attempt))
    return results


def pause_task(db: Session, task: GenerationTask) -> GenerationTask:
    if task.status == "paused":
        return task
    if task.status not in PAUSABLE_TASK_STATUSES:
        raise conflict(
            f"Task in state '{task.status}' cannot be paused",
            {"code": ErrorCode.TASK_NOT_RETRYABLE},
        )
    task.status = "paused"
    task.paused_at = utcnow()
    db.flush()
    return task


def resume_task(db: Session, task: GenerationTask) -> GenerationTask:
    if task.status != "paused":
        raise conflict(
            f"Task in state '{task.status}' is not paused",
            {"code": ErrorCode.TASK_NOT_RETRYABLE},
        )
    task.status = "queued"
    task.paused_at = None
    task.next_run_at = utcnow()
    db.flush()
    return task


def retry_task(db: Session, task: GenerationTask) -> GenerationTask:
    if task.status in ("queued", "running", "cancel_requested"):
        raise conflict(
            f"Task in state '{task.status}' cannot be retried now",
            {"code": ErrorCode.TASK_NOT_RETRYABLE},
        )
    if task.status == "paused":
        raise conflict(
            "Resume the paused task instead of retrying it",
            {"code": ErrorCode.TASK_NOT_RETRYABLE},
        )
    if task.status == "succeeded":
        raise conflict("Task already succeeded", {"code": ErrorCode.TASK_NOT_RETRYABLE})
    if task.attempt_count >= task.max_attempts:
        raise conflict(
            "Task exhausted its retry budget",
            {"code": ErrorCode.TASK_NOT_RETRYABLE, "attempts": task.attempt_count},
        )
    task.status = "queued"
    task.next_run_at = utcnow()
    task.error_code = None
    task.error_message = None
    task.lease_expires_at = None
    task.finished_at = None
    db.flush()
    return task


def request_cancel(db: Session, task: GenerationTask) -> GenerationTask:
    if task.status == "cancelled":
        return task
    if task.status == "cancel_requested":
        return task
    if task.status in TERMINAL_TASK_STATUSES:
        raise conflict(
            f"Task is already terminal in state '{task.status}'",
            {"code": ErrorCode.TASK_NOT_RETRYABLE},
        )
    now = utcnow()
    task.cancel_requested_at = now
    if task.status == "running":
        task.status = "cancel_requested"
    else:
        task.status = "cancelled"
        task.finished_at = now
        task.lease_expires_at = None
        task.next_run_at = None
    db.flush()
    return task


def recover_expired_tasks(db: Session, *, limit: int = 20) -> list[GenerationTask]:
    now = utcnow()
    expired = generation_repo.list_expired_leases(db, now=now, limit=limit)
    recovered: list[GenerationTask] = []
    for task in expired:
        attempt = generation_repo.latest_attempt(db, task.id)
        if attempt is not None and attempt.status == "running":
            attempt.status = "failed"
            attempt.error_code = ErrorCode.PROVIDER_TIMEOUT
            attempt.finished_at = now
            attempt.duration_ms = _attempt_duration(attempt, now)
            cost_service.record_attempt_usage(
                db,
                task=task,
                attempt=attempt,
                failure=True,
                usage=None,
                source="provider",
            )
        task.attempt_count = max(task.attempt_count, attempt.attempt_number if attempt else 0)
        task.error_code = ErrorCode.PROVIDER_TIMEOUT
        task.error_message = "Worker lease expired before a provider callback"
        task.lease_expires_at = None
        if task.attempt_count < task.max_attempts:
            task.status = "retry_wait"
            task.next_run_at = now + timedelta(seconds=retry_delay(task.attempt_count))
            task.finished_at = None
        else:
            task.status = "failed"
            task.finished_at = now
            task.next_run_at = None
            _notify_failed_task(db, task)
        db.flush()
        recovered.append(task)
    return recovered


def _as_aware(value: datetime | None) -> datetime:
    if value is None:
        return utcnow()
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _event_outcome(task: GenerationTask, *, applied: bool, reason: str = "") -> dict:
    outcome: dict = {"task": serialize_task(task), "applied": applied}
    if reason:
        outcome["reason"] = reason
    return outcome


def _record_callback(
    db: Session,
    task: GenerationTask,
    payload: ProviderCallback,
    *,
    occurred_at: datetime,
    applied: bool,
    reason: str,
) -> dict:
    outcome = _event_outcome(task, applied=applied, reason=reason)
    generation_repo.add_callback_event(
        db,
        task_id=task.id,
        provider_code=task.provider_code,
        callback_id=payload.callback_id,
        event_type=payload.event,
        provider_task_id=payload.provider_task_id,
        attempt_number=payload.attempt_number,
        payload=payload.model_dump(mode="json"),
        applied=applied,
        outcome=outcome,
        occurred_at=occurred_at,
    )
    return outcome


def handle_provider_callback(
    db: Session, task: GenerationTask, payload: ProviderCallback, *, provider_code: str
) -> dict:
    """Apply one provider event; duplicate id and stale ordering never re-apply."""
    if provider_code != task.provider_code:
        raise validation_error(f"Callback provider '{provider_code}' does not match task provider")
    existing = generation_repo.find_callback_event(db, task.id, payload.callback_id)
    if existing is not None:
        duplicate = dict(existing.outcome)
        duplicate["duplicate"] = True
        return duplicate

    occurred_at = _as_aware(payload.occurred_at)
    if task.last_callback_at is not None and occurred_at < _as_aware(task.last_callback_at):
        return _record_callback(
            db,
            task,
            payload,
            occurred_at=occurred_at,
            applied=False,
            reason="STALE_CALLBACK",
        )

    if payload.event == "accepted":
        if task.status != "running":
            outcome = _record_callback(
                db,
                task,
                payload,
                occurred_at=occurred_at,
                applied=False,
                reason="TASK_NOT_RUNNING",
            )
            outcome["duplicate"] = False
            return outcome
        attempt = generation_repo.find_attempt(
            db,
            task.id,
            attempt_number=payload.attempt_number,
            provider_task_id=payload.provider_task_id,
        ) or generation_repo.latest_attempt(db, task.id)
        if attempt is None:
            outcome = _record_callback(
                db,
                task,
                payload,
                occurred_at=occurred_at,
                applied=False,
                reason="ATTEMPT_NOT_FOUND",
            )
            outcome["duplicate"] = False
            return outcome
        if payload.provider_task_id:
            attempt.provider_task_id = payload.provider_task_id
        task.last_provider_task_id = attempt.provider_task_id
        task.last_callback_at = occurred_at
        outcome = _record_callback(
            db, task, payload, occurred_at=occurred_at, applied=True, reason=""
        )
        outcome["duplicate"] = False
        db.flush()
        return outcome

    if task.status in TERMINAL_TASK_STATUSES:
        outcome = _record_callback(
            db,
            task,
            payload,
            occurred_at=occurred_at,
            applied=False,
            reason="TASK_TERMINAL",
        )
        outcome["duplicate"] = False
        return outcome

    if task.status not in ("running", "cancel_requested"):
        outcome = _record_callback(
            db,
            task,
            payload,
            occurred_at=occurred_at,
            applied=False,
            reason="TASK_NOT_RUNNING",
        )
        outcome["duplicate"] = False
        return outcome

    attempt = generation_repo.find_attempt(
        db,
        task.id,
        attempt_number=payload.attempt_number,
        provider_task_id=payload.provider_task_id,
    ) or generation_repo.latest_attempt(db, task.id)
    if attempt is None:
        outcome = _record_callback(
            db,
            task,
            payload,
            occurred_at=occurred_at,
            applied=False,
            reason="ATTEMPT_NOT_FOUND",
        )
        outcome["duplicate"] = False
        return outcome

    attempt.provider_task_id = payload.provider_task_id or attempt.provider_task_id
    task.last_provider_task_id = attempt.provider_task_id
    task.last_callback_at = occurred_at
    task.lease_expires_at = None
    if payload.status == "succeeded":
        result = GenerationResult(
            status="succeeded",
            output=payload.output,
            usage=payload.usage,
            provider_task_id=attempt.provider_task_id,
        )
        _record_success(db, task, attempt, result, occurred_at)
    else:
        error = payload.error
        # 回调失败只结算这一次尝试：换模型重试属于派发环节的降级动作，
        # 回调路径不重新发起供应商调用。
        _record_attempt_failure(
            db,
            task,
            attempt,
            code=error.code if error else ErrorCode.PROVIDER_UNAVAILABLE,
            message=error.message if error else "Provider call failed",
            finished_at=occurred_at,
            usage=payload.usage,
        )
        _settle_failure(
            db,
            task,
            retryable=bool(error.retryable) if error else False,
            finished_at=occurred_at,
        )
    outcome = _record_callback(db, task, payload, occurred_at=occurred_at, applied=True, reason="")
    outcome["duplicate"] = False
    db.flush()
    return outcome


# --- video stage aggregate -----------------------------------------------------

VIDEO_CAPABILITY = "video_generation"


def _task_brief(task: GenerationTask | None) -> dict | None:
    if task is None:
        return None
    return {
        "id": str(task.id),
        "status": task.status,
        "model_code": task.model_code,
        "provider_code": task.provider_code,
        "error_code": task.error_code or "",
        "error_message": task.error_message or "",
        "created_at": task.created_at.isoformat() if task.created_at else None,
    }


def serialize_video_shot(db: Session, shot: Any) -> dict:
    """单镜的视频阶段视图：候选、最近任务、失败原因一次给全。"""
    candidates = creation_service.list_shot_candidates(db, shot.id, VIDEO_CAPABILITY)
    latest = generation_repo.latest_task_for_shot(db, shot.id)
    return {
        "shot_id": str(shot.id),
        "shot_number": shot.shot_number,
        "shot_size": shot.shot_size,
        "duration_seconds": shot.duration_seconds,
        "prompt": shot.prompt or shot.description,
        "status": shot.status,
        "selected_task_id": str(shot.selected_task_id) if shot.selected_task_id else None,
        "extra_candidate_count": len(candidates),
        "candidates": candidates,
        "latest_task": _task_brief(latest),
    }


def video_stage(db: Session, *, project_id: UUID, episode_number: int) -> dict:
    """视频阶段一次读完：分镜版本、逐镜候选、最近任务与失败原因。

    页面据此一次渲染阶段页，不再按镜头逐个再取候选与任务；失败原因取自
    最近一次任务的原始错误，不在这里改写成笼统提示。
    """
    from app.domains.creation import repository as creation_repo

    episode = creation_repo.get_episode_by_number(db, project_id, episode_number)
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    storyboard = creation_repo.latest_storyboard(db, episode.id)
    shots = creation_repo.list_shots(db, storyboard.id) if storyboard is not None else []
    items = [serialize_video_shot(db, shot) for shot in shots]
    blockers = [
        {
            "shot_number": item["shot_number"],
            "code": (item["latest_task"] or {}).get("error_code", ""),
            "message": (item["latest_task"] or {}).get("error_message")
            or "该镜生成失败，后端未给出原因",
        }
        for item in items
        if (item["latest_task"] or {}).get("status") == "failed"
    ]
    return {
        "project_id": str(project_id),
        "episode_number": episode_number,
        "storyboard": None
        if storyboard is None
        else {
            "id": str(storyboard.id),
            "version": f"v{storyboard.version_number}",
            "status": storyboard.status,
            "locked": storyboard.locked_at is not None,
        },
        "shots": items,
        "summary": {
            "shots": len(items),
            "with_candidates": sum(1 for item in items if item["candidates"]),
            "selected": sum(1 for item in items if item["selected_task_id"]),
            "failed": len(blockers),
        },
        "blockers": blockers,
    }
