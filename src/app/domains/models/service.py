"""Model configuration service: providers, profiles, routes and runtime resolution.

The service owns three jobs:

1. administrative CRUD over provider credentials, model profiles and capability
   routes, with validation that mirrors the routing UI and writes audit entries;
2. connectivity verification against the real endpoint (never a fake success);
3. runtime composition of a :class:`ProviderRegistry` and the immutable model
   snapshot a generation task carries for its whole lifetime.
"""

import re
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config.logging import get_logger
from app.config.settings import get_settings
from app.domains.generation.models import GenerationTask
from app.domains.models import repository as models_repo
from app.domains.models.constants import (
    ADAPTER_CAPABILITIES,
    AUTH_TYPES,
    CAPABILITY_BY_CODE,
    CAPABILITY_SPECS,
    LICENSE_NO_PRIMARY,
    MODE_ENTERPRISE,
    MODEL_PROFILE_ID_PREFIX,
    PROFILE_STATUS_ENABLED,
    PROFILE_STATUS_PENDING,
    PROVIDER_ID_PREFIX,
    PROVIDER_KINDS,
    PROVIDER_STATUS_ENABLED,
    ROUTE_MODE_AUTO,
    ROUTE_MODE_SINGLE,
    ROUTE_MODE_UNSET,
    VERIFY_STATUS_FAILED,
    VERIFY_STATUS_UNVERIFIED,
    VERIFY_STATUS_VERIFIED,
    CapabilitySpec,
    capability_label,
    capability_spec,
    integrated_capabilities,
    parse_fallback_strategy,
    routable_capabilities,
)
from app.domains.models.models import CapabilityRoute, ModelProfile, ModelProviderConfig
from app.domains.models.schemas import (
    CapabilityRouteUpdate,
    ModelProfileCreate,
    ProviderCreate,
)
from app.domains.projects.models import Project
from app.infrastructure.llm.adapters import get_adapter
from app.infrastructure.providers.audio_gateway import ADAPTER_CODE as ADAPTER_AUDIO_GATEWAY
from app.infrastructure.providers.audio_gateway import AudioGatewayProvider
from app.infrastructure.providers.base import Capability, ModelListingAdapter
from app.infrastructure.providers.frame_sequence import (
    ADAPTER_CODE as ADAPTER_FRAME_SEQUENCE,
)
from app.infrastructure.providers.frame_sequence import FrameSequenceProvider
from app.infrastructure.providers.litellm_provider import (
    ADAPTER_CODE as ADAPTER_LITELLM,
)
from app.infrastructure.providers.litellm_provider import (
    LiteLLMProvider,
    LiteLLMProviderConfig,
)
from app.infrastructure.providers.openai_compatible import (
    OpenAICompatibleProvider,
    RemoteProviderConfig,
    assert_outbound_url,
)
from app.infrastructure.providers.registry import ProviderRegistry, build_registry
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, conflict, not_found, validation_error
from app.utils.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.utils.datetime import format_display, utcnow

logger = get_logger(__name__)

PROVIDER_CODE_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,39}$")
MODEL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{1,119}$")

# 模型不再要求管理员选择能力：先按供应商可执行范围收口，再按模型名的稳定特征识别。
_MODEL_CAPABILITY_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("embedding", ("embed", "rerank", "bge-", "m3e", "gte-", "e5-", "text-embedding")),
    ("tts", ("tts", "voice", "speech", "cosyvoice")),
    ("asr", ("whisper", "asr", "transcribe", "sensevoice")),
    ("image_edit", ("inpaint", "img2img", "image-edit", "edit-image")),
    ("video_generation", ("video", "sora", "veo", "kling", "hunyuan", "wan2", "runway")),
    (
        "image_generation",
        (
            "sd-",
            "stable-diffusion",
            "flux",
            "kolors",
            "dall-e",
            "midjourney",
            "seedream",
            "image",
        ),
    ),
)


def infer_model_capability(provider: ModelProviderConfig, model_id: str) -> CapabilitySpec:
    """按供应商可执行能力与模型名识别路由能力，不把该选择交给管理员。"""
    declared = {str(code) for code in (provider.capabilities or [])}
    allowed = (
        declared & set(routable_capabilities(provider.adapter))
        if declared
        else set(routable_capabilities(provider.adapter))
    )
    if not allowed:
        raise validation_error("该供应商没有可执行的能力，不能登记模型档案")
    name = model_id.strip().lower()
    for capability, patterns in _MODEL_CAPABILITY_HINTS:
        if capability not in allowed:
            continue
        if any(pattern in name for pattern in patterns):
            spec = capability_spec(capability)
            if spec is not None:
                return spec
    for fallback in (
        "text_generation",
        "embedding",
        "image_generation",
        "tts",
        "video_generation",
        "image_edit",
    ):
        if fallback in allowed:
            spec = capability_spec(fallback)
            if spec is not None:
                return spec
    spec = capability_spec(sorted(allowed)[0])
    if spec is None:
        raise validation_error("无法识别模型能力，请检查供应商能力声明")
    return spec


RESERVED_PROVIDER_PREFIXES = ("mock",)

ACTIVE_TASK_STATUSES = ("queued", "running", "retry_wait", "paused", "cancel_requested")
# 探测失败后的冷却时长：常驻巡检不重复撞同一个坏上游。
UPSTREAM_FAILURE_COOLDOWN_MINUTES = 30

# 内置适配器的保留编号：只在测试与显式开启的环境参与路由。
BUILTIN_PROVIDER_CODE = "mock"


# --------------------------------------------------------------------- serialization


def _fmt(value) -> str:
    """供应商与模型的时间统一按展示时区输出。"""
    return format_display(value)


def _capability_names(codes: list[str]) -> list[str]:
    return [capability_label(code) for code in codes]


def serialize_provider(
    provider: ModelProviderConfig,
    *,
    model_count: int | None = None,
    known_models: list[str] | None = None,
) -> dict:
    """Provider row shaped for the model configuration pages.

    The plaintext credential never appears here: only ``credential_hint``,
    which was masked when the key was sealed.
    """
    names = _capability_names(list(provider.capabilities or []))
    kind_label = PROVIDER_KINDS.get(provider.adapter, provider.adapter)
    kind = f"{kind_label} · {names[0]}" if names else kind_label
    if provider.verify_status == VERIFY_STATUS_VERIFIED:
        test = f"已验证 · {_fmt(provider.verified_at)}"
    elif provider.verify_status == VERIFY_STATUS_FAILED:
        test = "验证失败"
    else:
        test = "未验证"
    default_for = _capability_names(list(provider.default_for or []))
    upstream = list(provider.upstream_models or [])
    known = set(known_models or [])
    upstream_set = set(upstream)
    return {
        "id": provider.code,
        "code": provider.code,
        "name": provider.name,
        "owner": provider.owner_user.full_name if provider.owner_user is not None else "—",
        "mode": provider.owner_mode,
        "kind": kind,
        "adapter": provider.adapter,
        "endpoint": provider.base_url or "—",
        "auth": AUTH_TYPES.get(provider.auth_type, provider.auth_type),
        "masked": provider.credential_hint or "—",
        "capabilities": " / ".join(names) if names else "—",
        "capabilityCodes": list(provider.capabilities or []),
        "models": int(model_count or 0),
        "region": provider.region or "—",
        "quota": provider.quota_note or "—",
        "test": test,
        "verifyStatus": provider.verify_status,
        "status": provider.status,
        "defaultFor": " / ".join(default_for) if default_for else "—",
        "timeoutSeconds": provider.request_timeout_seconds,
        "configVersion": provider.config_version,
        "updatedAt": _fmt(provider.updated_at),
        "lastError": provider.verify_error or "",
        "upstreamCheckedAt": (
            _fmt(provider.upstream_checked_at) if provider.upstream_checked_at else "—"
        ),
        "pendingAdd": len([model for model in upstream if model not in known]),
        "pendingRemove": len([model for model in known if model not in upstream_set]),
        "upstreamHint": _upstream_hint(
            added=len([model for model in upstream if model not in known]),
            removed=len([model for model in known if model not in upstream_set]),
            checked=provider.upstream_checked_at is not None,
        ),
        "upstreamDue": _upstream_due(provider, now=utcnow()),
        "upstreamNextCheckAt": _fmt(_next_upstream_check(provider)),
        "upstreamIntervalMinutes": upstream_check_interval_minutes(),
        "upstreamErrorAt": _fmt(provider.upstream_error_at),
    }


def _upstream_hint(*, added: int, removed: int, checked: bool) -> str:
    """供应商名旁的待处理提示，与成熟网关的「+N / -N」同口径。"""
    if not checked:
        return "未巡检"
    if not added and not removed:
        return "无变更"
    parts = []
    if added:
        parts.append(f"+{added}")
    if removed:
        parts.append(f"-{removed}")
    return " / ".join(parts)


def upstream_check_interval_minutes() -> int:
    """常驻巡检间隔；0 表示关闭常驻、只留手动。"""
    try:
        return max(0, int(get_settings().model_upstream_check_interval_minutes))
    except Exception:  # noqa: BLE001 - 配置异常按默认间隔处理
        return 360


def _next_upstream_check(provider: ModelProviderConfig):
    interval = upstream_check_interval_minutes()
    if interval <= 0 or provider.upstream_checked_at is None:
        return None
    return provider.upstream_checked_at + timedelta(minutes=interval)


def _upstream_due(provider: ModelProviderConfig, *, now: datetime) -> bool:
    interval = upstream_check_interval_minutes()
    if interval <= 0:
        return False
    # 刚探测失败的供应商先冷却，别让常驻任务每轮都去撞同一个坏上游。
    if (
        provider.upstream_error_at is not None
        and provider.upstream_error_at
        + timedelta(minutes=min(interval, UPSTREAM_FAILURE_COOLDOWN_MINUTES))
        > now
    ):
        return False
    if provider.upstream_checked_at is None:
        return True
    return provider.upstream_checked_at + timedelta(minutes=interval) <= now


def serialize_profile(profile: ModelProfile) -> dict:
    provider = profile.provider
    return {
        "id": profile.code,
        "provider": provider.code if provider is not None else "—",
        "providerName": provider.name if provider is not None else "—",
        "model": profile.model_id,
        "cap": capability_label(profile.capability),
        "capability": profile.capability,
        "io": profile.io_spec or "—",
        "limits": profile.limits or "—",
        "price": profile.price_note or "—",
        "currency": profile.currency,
        "license": profile.license or "—",
        "status": profile.status,
        "source": profile.source,
        "params": profile.params or {},
        "updatedAt": _fmt(profile.updated_at),
        "note": profile.note or "",
    }


# ----------------------------------------------------------------------- providers


def _normalize_capabilities(adapter: str, capabilities: list[str]) -> list[str]:
    allowed = ADAPTER_CAPABILITIES.get(adapter)
    if allowed is None:
        raise validation_error(f"适配器 '{adapter}' 尚不支持接入")
    # 未显式声明能力时按适配器可执行的能力全集登记：界面只选适配器即可跑通，
    # 少选漏选不会变成「供应商登记了但没有能力」的空配置。
    if not capabilities:
        capabilities = sorted(allowed)
    normalized: list[str] = []
    for raw in capabilities:
        spec = capability_spec(str(raw))
        if spec is None:
            raise validation_error(f"未知能力 '{raw}'")
        if spec.code not in allowed:
            raise validation_error(
                f"适配器 {PROVIDER_KINDS.get(adapter, adapter)} 尚不支持能力「{spec.name}」"
            )
        if spec.code not in normalized:
            normalized.append(spec.code)
    return normalized


def validate_provider_endpoint(base_url: str, *, adapter: str) -> str:
    """Validate an admin-supplied endpoint; secrets and private hosts are refused."""
    url = (base_url or "").strip()
    if adapter == "mock":
        return ""
    if not url:
        raise validation_error("自定义供应商必须提供端点地址")
    settings = get_settings()
    try:
        assert_outbound_url(
            url,
            allow_private=settings.private_provider_networks_allowed,
            allowed_hosts=settings.allowed_provider_hosts,
        )
    except ValueError as error:
        raise validation_error(str(error)) from None
    return url.rstrip("/")


def _build_adapter(provider: ModelProviderConfig) -> ModelListingAdapter:
    """按供应商记录构建运行时适配器。"""
    runtime_adapters = {
        "openai_compatible",
        ADAPTER_LITELLM,
        ADAPTER_FRAME_SEQUENCE,
        ADAPTER_AUDIO_GATEWAY,
    }
    if provider.adapter not in runtime_adapters:
        raise validation_error(f"适配器 '{provider.adapter}' 没有可用的运行时实现")
    try:
        api_key = decrypt_secret(provider.credential_ciphertext or "")
    except ValueError as error:
        raise validation_error(str(error)) from None
    capabilities = frozenset(
        spec.provider_capability
        for code in provider.capabilities or []
        if (spec := CAPABILITY_BY_CODE.get(str(code))) is not None
        and spec.provider_capability is not None
    )
    extra = provider.extra_config or {}
    # LiteLLM 统一接入：厂商、部署名与接口版本都放在供应商扩展配置里。
    if provider.adapter == ADAPTER_LITELLM:
        vendor = str(extra.get("vendor") or "").strip()
        if not vendor:
            raise validation_error("LiteLLM 供应商必须在扩展配置里指定厂商（vendor）")
        if get_adapter(vendor) is None:
            raise validation_error(f"厂商 '{vendor}' 没有适配规则")
        return LiteLLMProvider(
            LiteLLMProviderConfig(
                code=provider.code,
                vendor=vendor,
                base_url=provider.base_url,
                api_key=api_key,
                api_version=str(extra.get("api_version") or "").strip(),
                deployment=str(extra.get("deployment") or "").strip(),
                capabilities=capabilities,
                timeout_seconds=float(provider.request_timeout_seconds),
                max_retries=int(extra.get("max_retries", 2)),
                params=dict(extra.get("params") or {}),
            )
        )
    config = RemoteProviderConfig(
        code=provider.code,
        base_url=provider.base_url,
        api_key=api_key,
        auth_type=provider.auth_type,
        auth_header=provider.auth_header,
        auth_scheme=provider.auth_scheme,
        capabilities=capabilities,
        timeout_seconds=float(provider.request_timeout_seconds),
        paths=dict(extra.get("paths") or {}),
    )
    # 多帧合成适配器：视频能力由「关键帧 + 本机 ffmpeg」实现，其余协议保持一致。
    if provider.adapter == ADAPTER_FRAME_SEQUENCE:
        return FrameSequenceProvider(config)
    # 音频网关：配乐与音效走 /audio/generations，其余能力仍按兼容协议回落到父类。
    if provider.adapter == ADAPTER_AUDIO_GATEWAY:
        return AudioGatewayProvider(config)
    return OpenAICompatibleProvider(config)


def create_provider(
    db: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    payload,
) -> ModelProviderConfig:
    adapter = payload.adapter
    if adapter not in PROVIDER_KINDS:
        raise validation_error(f"未知适配器 '{adapter}'")
    if adapter == "mock" and get_settings().is_production:
        raise validation_error("生产环境不允许创建 Mock 供应商")
    code = (payload.code or "").strip() or models_repo.next_provider_code(
        db, organization_id=organization_id, prefix=PROVIDER_ID_PREFIX
    )
    if not PROVIDER_CODE_PATTERN.match(code):
        raise validation_error("供应商编号只能由字母、数字、下划线或连字符组成，长度 2–40")
    if code.lower().startswith(RESERVED_PROVIDER_PREFIXES):
        raise validation_error("供应商编号不能使用 mock 前缀（内置适配器保留）")
    if models_repo.get_provider_by_code(db, organization_id=organization_id, code=code):
        raise conflict(f"供应商编号 {code} 已存在", {"code": ErrorCode.CONFLICT})

    capabilities = _normalize_capabilities(adapter, payload.capabilities)
    default_for = [
        spec.code
        for raw in payload.default_for or []
        if (spec := capability_spec(str(raw))) is not None and spec.code in capabilities
    ]
    base_url = validate_provider_endpoint(payload.base_url, adapter=adapter)
    if payload.auth_type not in AUTH_TYPES:
        raise validation_error(f"未知认证方式 '{payload.auth_type}'")
    api_key = (payload.api_key or "").strip()
    if adapter == "openai_compatible" and payload.auth_type != "none" and not api_key:
        raise validation_error("自定义供应商必须提供 API Key（或显式选择无需认证）")
    extra_config = dict(payload.extra_config or {})
    if adapter == ADAPTER_LITELLM:
        # LiteLLM 适配器靠厂商适配规则寻址：厂商缺失或拼错在这里就要拦住，
        # 否则供应商会建好却在运行时装不上适配器。
        vendor = str(extra_config.get("vendor") or "").strip()
        if not vendor:
            raise validation_error("LiteLLM 供应商必须在扩展配置里指定厂商（vendor）")
        if get_adapter(vendor) is None:
            raise validation_error(f"厂商 '{vendor}' 没有适配规则")
        if payload.auth_type != "none" and not api_key:
            raise validation_error("LiteLLM 供应商必须提供 API Key（或显式选择无需认证）")

    provider = models_repo.create_provider(
        db,
        organization_id=organization_id,
        code=code,
        name=payload.name.strip(),
        adapter=adapter,
        base_url=base_url,
        auth_type=payload.auth_type,
        auth_header=payload.auth_header.strip() or "Authorization",
        auth_scheme=payload.auth_scheme.strip() or "Bearer",
        credential_ciphertext=encrypt_secret(api_key) if api_key else None,
        credential_hint=mask_secret(api_key),
        capabilities=capabilities,
        region=payload.region.strip() or "境内",
        quota_note=payload.quota.strip(),
        owner_mode=payload.owner_mode or MODE_ENTERPRISE,
        owner_user_id=actor_user_id if payload.owner_mode != MODE_ENTERPRISE else None,
        status=payload.status,
        default_for=default_for,
        request_timeout_seconds=int(payload.timeout_seconds),
        extra_config=extra_config,
        created_by=actor_user_id,
    )
    return provider


def update_provider(
    db: Session, provider: ModelProviderConfig, *, actor_user_id: UUID | None, payload
) -> ModelProviderConfig:
    fields = payload.model_dump(exclude_unset=True)
    changed = False
    if "name" in fields and fields["name"] and fields["name"].strip() != provider.name:
        provider.name = fields["name"].strip()
        changed = True
    if "base_url" in fields:
        base_url = validate_provider_endpoint(fields["base_url"], adapter=provider.adapter)
        if base_url != provider.base_url:
            provider.base_url = base_url
            provider.verify_status = VERIFY_STATUS_UNVERIFIED
            provider.verified_at = None
            provider.verify_error = None
            changed = True
    if "capabilities" in fields and fields["capabilities"] is not None:
        capabilities = _normalize_capabilities(provider.adapter, fields["capabilities"])
        if capabilities != list(provider.capabilities or []):
            provider.capabilities = capabilities
            provider.default_for = [
                code
        for code in provider.default_for or []
        if str(code) in capabilities
            ]
            changed = True
    if fields.get("api_key"):
        provider.credential_ciphertext = encrypt_secret(fields["api_key"].strip())
        provider.credential_hint = mask_secret(fields["api_key"].strip())
        provider.verify_status = VERIFY_STATUS_UNVERIFIED
        provider.verified_at = None
        provider.verify_error = None
        changed = True
    for key, attribute in (
        ("status", "status"),
        ("region", "region"),
        ("owner_mode", "owner_mode"),
        ("auth_type", "auth_type"),
        ("auth_header", "auth_header"),
    ):
        if (
            key in fields
            and fields[key] is not None
            and getattr(provider, attribute) != fields[key]
        ):
            setattr(provider, attribute, fields[key])
            changed = True
    if "quota" in fields and fields["quota"] is not None:
        provider.quota_note = fields["quota"]
        changed = True
    if "timeout_seconds" in fields and fields["timeout_seconds"] is not None:
        provider.request_timeout_seconds = int(fields["timeout_seconds"])
        changed = True
    if "default_for" in fields and fields["default_for"] is not None:
        provider.default_for = [
            spec.code
            for raw in fields["default_for"]
            if (spec := capability_spec(str(raw))) is not None
            and spec.code in (provider.capabilities or [])
        ]
        changed = True
    if "extra_config" in fields and fields["extra_config"] is not None:
        provider.extra_config = dict(fields["extra_config"])
        changed = True
    if changed:
        provider.config_version += 1
        provider.updated_by = actor_user_id
    db.flush()
    return provider


def probe_provider(db: Session, provider: ModelProviderConfig) -> dict:
    """Run one real connectivity test and persist its outcome."""
    if provider.status != PROVIDER_STATUS_ENABLED:
        raise conflict(
            f"供应商 {provider.code} 当前状态为「{provider.status}」，请先启用再测试",
            {"code": "PROVIDER_DISABLED"},
        )
    try:
        adapter = _build_adapter(provider)
        health = adapter.health()
    except AppError as error:  # validation from credential or endpoint
        provider.verify_status = VERIFY_STATUS_FAILED
        provider.verified_at = None
        provider.verify_error = error.message[:300]
        db.flush()
        return {"code": provider.code, "healthy": False, "detail": error.message}
    now = utcnow()
    if health.healthy:
        provider.verify_status = VERIFY_STATUS_VERIFIED
        provider.verified_at = now
        provider.verify_error = None
    else:
        provider.verify_status = VERIFY_STATUS_FAILED
        provider.verified_at = None
        provider.verify_error = health.detail[:300]
    db.flush()
    return {"code": provider.code, "healthy": health.healthy, "detail": health.detail}


def _ephemeral_provider(
    *,
    organization_id: UUID,
    base_url: str,
    api_key: str,
    adapter: str,
    auth_type: str,
    capabilities: list[str] | None = None,
    extra_config: dict | None = None,
) -> ModelProviderConfig:
    """未登记的临时连接对象：只用来拉取上游模型清单或试连通。"""
    return ModelProviderConfig(
        organization_id=organization_id,
        code="ephemeral",
        name="临时连接",
        adapter=adapter,
        base_url=base_url,
        auth_type=auth_type,
        auth_header="Authorization",
        auth_scheme="Bearer",
        credential_ciphertext=encrypt_secret(api_key) if api_key else None,
        credential_hint=mask_secret(api_key),
        capabilities=list(capabilities or []),
        region="境内",
        status=PROVIDER_STATUS_ENABLED,
        default_for=[],
        request_timeout_seconds=30,
        extra_config=dict(extra_config or {}),
    )


def _probe_connection(
    *,
    organization_id: UUID,
    base_url: str,
    api_key: str,
    adapter: str,
    auth_type: str,
    extra_config: dict | None = None,
) -> dict:
    """在落库前用临时连接对象试一次连通性，失败不产生任何配置残留。"""
    endpoint = validate_provider_endpoint(base_url, adapter=adapter)
    key = (api_key or "").strip()
    provider = _ephemeral_provider(
        organization_id=organization_id,
        base_url=endpoint,
        api_key=key,
        adapter=adapter,
        auth_type=auth_type,
        extra_config=extra_config,
    )
    health = _build_adapter(provider).health()
    return {"healthy": health.healthy, "detail": health.detail, "endpoint": endpoint}


def discover_models(
    db: Session,
    *,
    organization_id: UUID,
    base_url: str,
    api_key: str,
    adapter: str = "openai_compatible",
    auth_type: str = "bearer",
    extra_config: dict | None = None,
) -> list[str]:
    """读取上游网关的模型清单，供「一键接入」直接勾选。

    对应 OpenAI 兼容的 ``GET /v1/models``；与成熟网关的「填入默认模型」同口径。
    LiteLLM 适配器的清单端点由厂商适配规则决定，因此要带厂商等扩展配置。
    """
    endpoint = validate_provider_endpoint(base_url, adapter=adapter)
    key = (api_key or "").strip()
    if adapter != "mock" and auth_type != "none" and not key:
        raise validation_error("读取模型清单需要 API Key（或显式选择无需认证）")
    provider = _ephemeral_provider(
        organization_id=organization_id,
        base_url=endpoint,
        api_key=key,
        adapter=adapter,
        auth_type=auth_type,
        extra_config=extra_config,
    )
    models, error = _build_adapter(provider).list_models()
    if error is not None:
        raise AppError(
            f"读取模型清单失败：{error.message}",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={"endpoint": endpoint, "reason": error.code},
        ) from None
    if not models:
        raise AppError(
            "上游没有返回可用模型，请确认地址是否指向 OpenAI 兼容的 /v1 根路径",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={"endpoint": endpoint},
        )
    return models


def quick_connect(
    db: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    payload,
) -> dict:
    """一键接入：连接、模型档案与能力路由一次配好。

    对齐 LiteLLM 的 ``model_list`` 与 New API 的渠道模型：管理员只填名称、地址、
    密钥与模型名，连通性验证、模型登记与路由补齐由后端完成；说明、限额、计费与
    许可都可选，缺省按能力族填默认值。
    """
    items = [item for item in payload.models if str(item.model or "").strip()]
    if not items:
        raise validation_error("请至少填写一个模型标识")
    specs = []
    for item in items:
        cap = str(item.cap or payload.cap or "text_generation").strip()
        spec = capability_spec(cap)
        if spec is None:
            raise validation_error(f"未知能力族 '{cap}'")
        if spec.provider_capability is None or spec.code not in integrated_capabilities():
            raise validation_error(f"能力「{spec.name}」尚未接入，不能接入模型")
        specs.append(spec)
    capability_names = []
    for spec in specs:
        if spec.name not in capability_names:
            capability_names.append(spec.name)

    code = str(payload.code or "").strip() or models_repo.next_provider_code(
        db, organization_id=organization_id, prefix="gw"
    )
    # LiteLLM 适配器：厂商适配规则与部署信息随请求带进来，落库时写进扩展配置。
    extra_config: dict = {}
    if payload.adapter == ADAPTER_LITELLM:
        vendor = str(getattr(payload, "vendor", "") or "").strip()
        if not vendor:
            raise validation_error("LiteLLM 接入必须指定厂商（vendor）")
        if get_adapter(vendor) is None:
            raise validation_error(f"厂商 '{vendor}' 没有适配规则")
        extra_config["vendor"] = vendor
        api_version = str(getattr(payload, "api_version", "") or "").strip()
        if api_version:
            extra_config["api_version"] = api_version
        deployment = str(getattr(payload, "deployment", "") or "").strip()
        if deployment:
            extra_config["deployment"] = deployment
    # 先探连通性再建档：连不上就不留半成品供应商，管理员改完地址直接重试。
    probe = _probe_connection(
        organization_id=organization_id,
        base_url=payload.base_url,
        api_key=payload.api_key,
        adapter=payload.adapter,
        auth_type=payload.auth_type,
        extra_config=extra_config,
    )
    if not probe["healthy"]:
        raise AppError(
            f"网关连通性验证未通过：{probe['detail'][:200]}",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={"endpoint": payload.base_url, "detail": probe["detail"][:300]},
        )

    provider = create_provider(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        payload=ProviderCreate(
            code=code,
            name=payload.name,
            adapter=payload.adapter,
            base_url=payload.base_url,
            auth_type=payload.auth_type,
            api_key=payload.api_key,
            capabilities=capability_names,
            status="启用",
            timeout_seconds=payload.timeout_seconds,
            extra_config=extra_config,
        ),
    )
    probe = probe_provider(db, provider)
    if not probe["healthy"]:
        raise AppError(
            f"网关连通性验证未通过：{probe['detail'][:200]}",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={"provider": provider.code, "detail": probe["detail"][:300]},
        )

    profiles = []
    for item, spec in zip(items, specs, strict=True):
        profile = create_profile(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            payload=ModelProfileCreate(
                provider=provider.code,
                model=str(item.model).strip(),
                cap=spec.name,
                status="启用",
                source="自定义接入",
                note=str(item.note or "").strip(),
            ),
        )
        profiles.append(profile)

    routes = []
    for profile in profiles:
        existing = models_repo.get_route(
            db, organization_id=organization_id, capability=profile.capability
        )
        if existing is not None and existing.primary_profile_id is not None:
            continue
        route = update_route(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            capability_value=profile.capability,
            payload=CapabilityRouteUpdate(
                primary_id=profile.code,
                fallback="无",
                reason=f"一键接入自动登记（{provider.name}）",
            ),
        )
        routes.append(route)

    return {
        "provider": serialize_provider(provider),
        "profiles": [serialize_profile(profile) for profile in profiles],
        "routes": [route.capability for route in routes],
        "verified": True,
    }


def _require_provider(
    db: Session, *, organization_id: UUID, provider_code: str
) -> ModelProviderConfig:
    provider = models_repo.get_provider_by_code(
        db, organization_id=organization_id, code=provider_code
    )
    if provider is None:
        raise not_found(f"供应商 {provider_code} 不存在")
    return provider


def _remember_upstream(provider: ModelProviderConfig, upstream: list[str]) -> None:
    """记住最近一次拉到的上游清单，供应商行据此显示待新增与待移除。"""
    provider.upstream_models = list(upstream)
    provider.upstream_checked_at = utcnow()
    provider.upstream_error_at = None


def preview_provider_models(
    db: Session, *, organization_id: UUID, provider_code: str
) -> dict:
    """拉取上游模型清单并与已登记档案比对，先预览再决定写回哪些。

    对齐成熟网关的「获取模型」：上游有、库内没有的算新增，库内有、上游没有的算
    已移除，只有在保存时才写库，取消失败都不动已登记的模型。
    """
    provider = _require_provider(
        db, organization_id=organization_id, provider_code=provider_code
    )
    upstream = _upstream_models(provider, organization_id=organization_id, db=db)
    known = [
        profile.model_id
        for profile in models_repo.list_profiles_for_provider(
            db, organization_id=organization_id, provider_id=provider.id
        )
    ]
    known_set = set(known)
    upstream_set = set(upstream)
    return {
        "provider": provider.code,
        "endpoint": provider.base_url,
        "upstream": upstream,
        "known": known,
        "new": [model for model in upstream if model not in known_set],
        "missing": [model for model in known if model not in upstream_set],
    }


def _upstream_models(
    provider: ModelProviderConfig, *, db: Session, organization_id: UUID
) -> list[str]:
    if provider.status != PROVIDER_STATUS_ENABLED:
        raise conflict(
            f"供应商 {provider.code} 当前状态为「{provider.status}」，请先启用再拉取模型",
            {"code": "PROVIDER_DISABLED"},
        )
    known_caps = _capability_names(list(provider.capabilities or []))
    models, error = _build_adapter(provider).list_models()
    if error is not None:
        provider.verify_status = VERIFY_STATUS_FAILED
        provider.verify_error = error.message[:300]
        db.flush()
        raise AppError(
            f"读取模型清单失败：{error.message}",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={
                "provider": provider.code,
                "organization": str(organization_id),
                "capabilities": known_caps,
                "reason": error.code,
            },
        ) from None
    if not models:
        raise AppError(
            "上游没有返回可用模型，请确认地址是否指向 OpenAI 兼容的 /v1 根路径",
            code=ErrorCode.PROVIDER_UNAVAILABLE,
            status_code=409,
            details={"provider": provider.code},
        )
    return models


def sync_provider_models(
    db: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    provider_code: str,
    payload,
) -> dict:
    """把选中的上游模型登记成档案，并按需补齐能力路由。"""
    provider = _require_provider(
        db, organization_id=organization_id, provider_code=provider_code
    )
    wanted: list[str] = []
    for raw in payload.models:
        model = str(raw or "").strip()
        if model and model not in wanted:
            wanted.append(model)
    if not wanted:
        raise validation_error("请至少选择一个要登记的上游模型")

    cap_hint = str(payload.cap or "").strip()
    spec = capability_spec(cap_hint) if cap_hint else None
    if cap_hint and spec is None:
        raise validation_error(f"未知能力族 '{cap_hint}'")
    if spec is not None and (
        spec.provider_capability is None or spec.code not in integrated_capabilities()
    ):
        raise validation_error(f"能力「{spec.name}」尚未接入，不能接入模型")

    existing = {
        profile.model_id
        for profile in models_repo.list_profiles_for_provider(
            db, organization_id=organization_id, provider_id=provider.id
        )
    }
    created: list[ModelProfile] = []
    skipped: list[str] = []
    for model in wanted:
        if model in existing:
            skipped.append(model)
            continue
        profile = create_profile(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            payload=ModelProfileCreate(
                provider=provider.code,
                model=model,
                cap=cap_hint,
                status="启用",
                source="自定义接入",
                note=payload.note or "",
            ),
        )
        created.append(profile)
        existing.add(model)

    routes: list[str] = []
    if payload.auto_route:
        for profile in created:
            route = models_repo.get_route(
                db, organization_id=organization_id, capability=profile.capability
            )
            if route is not None and route.primary_profile_id is not None:
                continue
            update_route(
                db,
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                capability_value=profile.capability,
                payload=CapabilityRouteUpdate(
                    primary_id=profile.code,
                    fallback="无",
                    reason=f"获取模型后自动登记（{provider.name}）",
                ),
            )
            routes.append(profile.capability)

    return {
        "provider": provider.code,
        "created": [serialize_profile(profile) for profile in created],
        "skipped": skipped,
        "routes": routes,
    }


def auto_fill_routes(
    db: Session, *, organization_id: UUID, actor_user_id: UUID | None
) -> dict:
    """为「有可用模型但没配主路由」的能力一次性补齐路由。

    成熟网关把模型与路由分层：登记了模型就该能跑，路由只是覆盖手段。这里把
    漏配的能力补齐，仍按能力挑第一个已启用且验证通过的模型。
    """
    filled: list[dict] = []
    for spec in CAPABILITY_SPECS:
        if spec.provider_capability is None or spec.code not in integrated_capabilities():
            continue
        route = models_repo.get_route(db, organization_id=organization_id, capability=spec.code)
        if route is not None and route.primary_profile_id is not None:
            continue
        profile = models_repo.first_usable_profile(
            db, organization_id=organization_id, capabilities=[spec.code]
        )
        if profile is None:
            continue
        update_route(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            capability_value=spec.code,
            payload=CapabilityRouteUpdate(
                primary_id=profile.code,
                fallback="无",
                reason="补齐路由：该能力已有可用模型但未指定主模型",
            ),
        )
        filled.append(
            {
                "capability": spec.code,
                "cap": spec.name,
                "primary": profile.code,
                "model": profile.model_id,
            }
        )
    return {"filled": filled, "total": len(filled)}


def _auto_register_upstream(
    db: Session, *, organization_id: UUID, provider: ModelProviderConfig, models: list[str]
) -> dict:
    """巡检发现新增模型时登记为「待验证」档案，把「发现」接到「可用」的第一步。

    默认关闭：巡检的职责是比对与提醒，自动写档案要显式开启。登记不设主路由，
    也不把档案置为启用，仍要管理员验证后再上线。单个模型失败不影响整轮巡检。
    """
    if not get_settings().model_upstream_auto_register_enabled:
        return {"enabled": False, "created": [], "errors": []}
    usable = [
        item
        for item in (capability_spec(str(code or "")) for code in (provider.capabilities or []))
        if item is not None
        and item.provider_capability is not None
        and item.code in routable_capabilities(provider.adapter)
    ]
    # 上游清单不给模型能力，只有单一能力供应商才能安全推断；多能力一律留给人工选。
    if len(usable) != 1:
        return {
            "enabled": True,
            "created": [],
            "errors": [
                {
                    "model": "",
                    "detail": (
                        f"供应商声明了 {len(usable)} 个可接入能力，"
                        "无法推断模型归属，请手动获取模型"
                    ),
                }
            ],
        }
    spec = usable[0]
    created: list[str] = []
    errors: list[dict] = []
    for model in models:
        try:
            profile = create_profile(
                db,
                organization_id=organization_id,
                actor_user_id=None,
                payload=ModelProfileCreate(
                    provider=provider.code,
                    model=model,
                    cap=spec.code,
                    status=PROFILE_STATUS_PENDING,
                    source="自定义接入",
                    note=f"上游巡检自动登记（{provider.name}），验证后再启用",
                ),
            )
        except AppError as error:
            errors.append({"model": model, "detail": error.message[:200]})
            continue
        created.append(profile.code)
    return {"enabled": True, "capability": spec.code, "created": created, "errors": errors}


def upstream_check(
    db: Session, *, organization_id: UUID, only_due: bool = False
) -> dict:
    """巡检所有启用供应商的上游清单，只记录待新增/待移除，不改动任何档案。

    对齐成熟网关的「检测所有上游更新」：一次批量检查，结果挂在供应商行上，
    真正写回仍要走「获取模型」，避免巡检顺手改了线上配置。``only_due`` 只处理
    到期（或从未巡检）的供应商，供常驻任务按间隔巡检使用。显式开启
    ``MODEL_UPSTREAM_AUTO_REGISTER_ENABLED`` 时，新增模型会登记为「待验证」档案。
    """
    providers = models_repo.list_providers(db, organization_id=organization_id)
    counts = models_repo.models_by_provider(db, organization_id=organization_id)
    now = utcnow()
    checked: list[dict] = []
    failed: list[dict] = []
    skipped: list[str] = []
    registered: list[dict] = []
    for provider in providers:
        if provider.status != PROVIDER_STATUS_ENABLED:
            skipped.append(provider.code)
            continue
        if only_due and not _upstream_due(provider, now=now):
            skipped.append(provider.code)
            continue
        try:
            upstream = _upstream_models(db=db, provider=provider, organization_id=organization_id)
        except AppError as error:
            provider.upstream_error_at = now
            failed.append(
                {
                    "provider": provider.code,
                    "name": provider.name,
                    "detail": error.message[:200],
                }
            )
            continue
        _remember_upstream(provider, upstream)
        known_models = counts.get(provider.id, [])
        known = set(known_models)
        pending_add = [model for model in upstream if model not in known]
        pending_remove = [model for model in known_models if model not in set(upstream)]
        auto = (
            _auto_register_upstream(
                db, organization_id=organization_id, provider=provider, models=pending_add
            )
            if pending_add
            else {"enabled": False, "created": [], "errors": []}
        )
        if auto["created"] or auto["errors"]:
            registered.append(
                {
                    "provider": provider.code,
                    "name": provider.name,
                    "created": auto["created"],
                    "errors": auto["errors"],
                }
            )
        checked.append(
            {
                "provider": provider.code,
                "name": provider.name,
                "upstream": len(upstream),
                "pendingAdd": pending_add,
                "pendingRemove": pending_remove,
                "registered": auto["created"],
                "due": True,
            }
        )
    db.flush()
    return {
        "checked": checked,
        "failed": failed,
        "skipped": skipped,
        "registered": registered,
        "checkedAt": _fmt(now),
        "intervalMinutes": upstream_check_interval_minutes(),
        "onlyDue": only_due,
    }


def upstream_check_plan(db: Session, *, organization_id: UUID) -> dict:
    """哪些供应商该巡检了：常驻任务与页面共用同一份判断。"""
    providers = models_repo.list_providers(db, organization_id=organization_id)
    counts = models_repo.models_by_provider(db, organization_id=organization_id)
    now = utcnow()
    interval = upstream_check_interval_minutes()
    rows: list[dict] = []
    for provider in providers:
        known_models = counts.get(provider.id, [])
        known = set(known_models)
        upstream = list(provider.upstream_models or [])
        uploaded = set(upstream)
        rows.append(
            {
                "provider": provider.code,
                "name": provider.name,
                "status": provider.status,
                "due": _upstream_due(provider, now=now),
                "lastCheckedAt": _fmt(provider.upstream_checked_at),
                "nextCheckAt": _fmt(_next_upstream_check(provider)),
                "pendingAdd": len([model for model in upstream if model not in known]),
                "pendingRemove": len([model for model in known_models if model not in uploaded]),
            }
        )
    return {
        "intervalMinutes": interval,
        "autoCheckEnabled": interval > 0,
        "due": len([row for row in rows if row["due"]]),
        "providers": rows,
    }


def probe_all_providers(db: Session, *, organization_id: UUID) -> dict:
    tested = 0
    skipped = 0
    skipped_names: list[str] = []
    failed: list[str] = []
    for provider in models_repo.list_providers(db, organization_id=organization_id):
        if provider.status != PROVIDER_STATUS_ENABLED:
            skipped += 1
            skipped_names.append(provider.name)
            continue
        result = probe_provider(db, provider)
        tested += 1
        if not result["healthy"]:
            failed.append(provider.name)
    return {
        "tested": tested,
        "skipped": skipped,
        "skippedNames": skipped_names,
        "failed": failed,
        "failedNames": failed,
    }


# ------------------------------------------------------------------------ profiles


def _profile_defaults(spec, payload) -> dict[str, str]:
    """说明性字段全部可选，缺省按能力族填可读默认值。

    成熟网关（LiteLLM 的 model_list、New API 的渠道模型）只要求「对外名称 +
    上游模型名 + 连接凭据」，说明、限额、计费与许可都是选填。这里对齐同一口径：
    不填就按能力族给默认值，绝不因为说明没写而拦住配置。
    """
    return {
        "io_spec": (payload.io_spec or "").strip() or spec.io,
        "limits": (payload.limits or "").strip() or "未声明",
        "price_note": (payload.price_note or "").strip() or f"按上游计费（{spec.unit}）",
        "license": (payload.license or "").strip() or "遵循上游许可条款",
    }


def create_profile(
    db: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    payload,
) -> ModelProfile:
    provider = models_repo.get_provider_by_code(
        db, organization_id=organization_id, code=payload.provider
    )
    if provider is None:
        raise not_found(f"供应商 {payload.provider} 不存在")
    if provider.status != PROVIDER_STATUS_ENABLED:
        raise conflict(
            f"供应商 {provider.name} 当前状态为「{provider.status}」，不能登记模型档案",
            {"code": "PROVIDER_DISABLED"},
        )
    if provider.verify_status != VERIFY_STATUS_VERIFIED:
        raise conflict(
            f"供应商 {provider.name} 尚未通过连通性验证，请先测试",
            {"code": "PROVIDER_NOT_VERIFIED"},
        )
    model_id = payload.model.strip()
    if not MODEL_ID_PATTERN.match(model_id):
        raise validation_error("模型标识只能由字母、数字、点、下划线、冒号或连字符组成")
    requested_cap = str(getattr(payload, "cap", "") or "").strip()
    if requested_cap:
        spec = capability_spec(requested_cap)
        if spec is None:
            raise validation_error(f"未知能力族 '{requested_cap}'")
        if spec.provider_capability is None or spec.code not in routable_capabilities(
            provider.adapter
        ):
            raise validation_error(f"能力「{spec.name}」尚未接入，不能登记模型档案")
    else:
        spec = infer_model_capability(provider, model_id)
    existing = models_repo.find_profile_by_model(
        db,
        organization_id=organization_id,
        provider_id=provider.id,
        model_id=model_id,
    )
    if existing is not None:
        raise conflict(
            f"供应商 {provider.name} 下已存在模型 {model_id}（{existing.code}）",
            {"code": ErrorCode.CONFLICT},
        )
    defaults = _profile_defaults(spec, payload)
    profile = models_repo.create_profile(
        db,
        organization_id=organization_id,
        code=models_repo.next_profile_code(
            db, organization_id=organization_id, prefix=MODEL_PROFILE_ID_PREFIX
        ),
        provider_id=provider.id,
        model_id=model_id,
        capability=spec.code,
        io_spec=defaults["io_spec"],
        limits=defaults["limits"],
        price_note=defaults["price_note"],
        currency=payload.currency or "CNY",
        license_text=defaults["license"],
        status=payload.status or PROFILE_STATUS_ENABLED,
        source=payload.source,
        params=dict(payload.params or {}),
        note=payload.note.strip(),
        created_by=actor_user_id,
    )
    return profile


def update_profile(
    db: Session, profile: ModelProfile, *, actor_user_id: UUID | None, payload
) -> ModelProfile:
    fields = payload.model_dump(exclude_unset=True)
    for immutable in ("provider", "model", "cap"):
        if fields.get(immutable) and fields[immutable] != getattr(profile, immutable):
            raise validation_error(f"模型档案的 {immutable} 不可变更，请新建档案")
    changed = False
    for key, attribute in (
        ("status", "status"),
        ("io_spec", "io_spec"),
        ("limits", "limits"),
        ("price_note", "price_note"),
        ("license", "license"),
        ("note", "note"),
    ):
        if key in fields and fields[key] is not None and getattr(profile, attribute) != fields[key]:
            setattr(profile, attribute, fields[key])
            changed = True
    if "params" in fields and fields["params"] is not None:
        profile.params = dict(fields["params"])
        changed = True
    if "currency" in fields and fields["currency"]:
        profile.currency = fields["currency"]
        changed = True
    if changed:
        profile.config_version += 1
    db.flush()
    return profile


# -------------------------------------------------------------------------- routes


def _profile_or_404(
    db: Session, *, organization_id: UUID, code: str, field: str
) -> ModelProfile:
    profile = models_repo.get_profile_by_code(db, organization_id=organization_id, code=code)
    if profile is None:
        raise not_found(f"{field}模型档案 {code} 不存在")
    return profile


def _assert_routable(profile: ModelProfile, capability: str, *, for_primary: bool) -> None:
    if profile.capability != capability:
        raise validation_error(
            f"模型 {profile.code} 属于「{capability_label(profile.capability)}」，"
            f"与能力「{capability_label(capability)}」不符"
        )
    if profile.status != PROFILE_STATUS_ENABLED:
        raise conflict(
            f"模型 {profile.code} 当前状态为「{profile.status}」，不可用于路由",
            {"code": "MODEL_NOT_ENABLED"},
        )
    provider = profile.provider
    if provider is None:
        raise conflict(f"模型 {profile.code} 的供应商不存在", {"code": "PROVIDER_NOT_CONFIGURED"})
    if provider.status != PROVIDER_STATUS_ENABLED:
        raise conflict(
            f"模型 {profile.code} 的供应商 {provider.name} 已停用，不可用于路由",
            {"code": "PROVIDER_DISABLED"},
        )
    if provider.verify_status != VERIFY_STATUS_VERIFIED:
        raise conflict(
            f"供应商 {provider.name} 尚未通过连通性验证，不可用于路由",
            {"code": "PROVIDER_NOT_VERIFIED"},
        )
    if for_primary and LICENSE_NO_PRIMARY in (profile.license or ""):
        raise validation_error(
            f"模型 {profile.code} 的许可注明「不可作主生产」，只能作为备选"
        )


def update_route(
    db: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    capability_value: str,
    payload,
) -> CapabilityRoute:
    spec = capability_spec(capability_value)
    if spec is None:
        raise validation_error(f"未知能力族 '{capability_value}'")
    if spec.provider_capability is None or spec.code not in integrated_capabilities():
        raise validation_error(f"能力「{spec.name}」尚未接入，不能配置路由")

    primary = _profile_or_404(
        db, organization_id=organization_id, code=payload.primary_id, field="主"
    )
    _assert_routable(primary, spec.code, for_primary=True)
    backup = None
    if payload.backup_id:
        if payload.backup_id == payload.primary_id:
            raise validation_error("备选模型需与主模型不同")
        backup = _profile_or_404(
            db, organization_id=organization_id, code=payload.backup_id, field="备选"
        )
        if backup.capability != spec.code:
            raise validation_error(
                f"备选模型 {backup.code} 与能力「{spec.name}」不符"
            )
        _assert_routable(backup, spec.code, for_primary=False)
    if not payload.fallback.strip():
        raise validation_error("请选择降级策略")

    route = models_repo.ensure_route(
        db, organization_id=organization_id, capability=spec.code
    )
    previous = (
        models_repo.get_profile(db, route.primary_profile_id)
        if route.primary_profile_id is not None
        else None
    )
    route.primary_profile_id = primary.id
    route.backup_profile_id = backup.id if backup is not None else None
    route.fallback_strategy = payload.fallback.strip()
    route.reason = payload.reason.strip()
    route.changed_by = actor_user_id
    route.changed_at = utcnow()
    route.version = int(route.version or 0) + 1
    db.flush()
    # 主模型真的换了才留痕：只改降级策略或备选不算切换。
    if previous is None or previous.id != primary.id:
        models_repo.add_route_switch(
            db,
            organization_id=organization_id,
            capability=spec.code,
            from_profile=previous,
            to_profile=primary,
            reason=route.reason,
            changed_by=actor_user_id,
            route_version=route.version,
            switched_at=route.changed_at,
        )
    return route


def serialize_route(route: CapabilityRoute | None, profiles: dict[UUID, ModelProfile]) -> dict:
    if route is None or route.primary_profile_id is None:
        return {
            "routePrimary": "",
            "routePrimaryId": "",
            "routeBackup": "",
            "routeBackupId": "",
            "routeFallback": "未配置",
            "routeMode": ROUTE_MODE_UNSET,
            "routeReason": "",
            "routeChangedBy": "—",
            "routeUpdatedAt": "—",
            "routeVersion": 0,
        }
    primary = profiles.get(route.primary_profile_id)
    backup = profiles.get(route.backup_profile_id) if route.backup_profile_id else None
    return {
        "routePrimary": f"{primary.provider.name} · {primary.model_id}" if primary else "",
        "routePrimaryId": primary.code if primary else "",
        "routeBackup": f"{backup.provider.name} · {backup.model_id}" if backup else "",
        "routeBackupId": backup.code if backup else "",
        "routeFallback": route.fallback_strategy or "未配置",
        "routeMode": ROUTE_MODE_AUTO if backup else ROUTE_MODE_SINGLE,
        "routeReason": route.reason or "",
        "routeChangedBy": (
            route.changed_by_user.full_name if route.changed_by_user is not None else "—"
        ),
        "routeUpdatedAt": _fmt(route.changed_at),
        "routeVersion": route.version or 0,
    }


def serialize_capabilities(db: Session, *, organization_id: UUID) -> list[dict]:
    counts = models_repo.count_models_by_capability(db, organization_id=organization_id)
    profiles = {
        profile.id: profile
        for profile in models_repo.list_profiles(db, organization_id=organization_id)
    }
    if get_settings().is_production:
        # 生产口径的模型数按可见档案重算，演示模型不计入「已有模型」
        visible = visible_profiles(list(profiles.values()))
        counts = {}
        for profile in visible:
            counts[profile.capability] = counts.get(profile.capability, 0) + 1
        profiles = {profile.id: profile for profile in visible}
    routes = {
        route.capability: route
        for route in models_repo.list_routes(db, organization_id=organization_id)
    }
    rows: list[dict] = []
    integrated = integrated_capabilities()
    for spec in CAPABILITY_SPECS:
        implemented = spec.provider_capability is not None and spec.code in integrated
        row = {
            "cap": spec.name,
            "code": spec.code,
            "use": spec.use,
            "io": spec.io,
            "unit": spec.unit,
            "models": counts.get(spec.code, 0),
            "implemented": implemented,
            "degrade_policy": "allowed" if implemented else "forbidden",
            "submit_hint": (
                ""
                if implemented
                else "该能力尚未接入适配器，提交会被拒绝；不会降级到其他能力执行"
            ),
        }
        row.update(serialize_route(routes.get(spec.code), profiles))
        rows.append(row)
    return rows


# ----------------------------------------------------------------- runtime wiring


def _families_for(capability: Capability) -> tuple[str, ...]:
    return tuple(
        spec.code
        for spec in CAPABILITY_SPECS
        if spec.provider_capability is capability
    )


def _snapshot(profile: ModelProfile) -> dict:
    provider = profile.provider
    return {
        "profile": profile.code,
        "provider": provider.code,
        "adapter": provider.adapter,
        "model": profile.model_id,
        "capability": profile.capability,
        "configVersion": provider.config_version,
        "license": profile.license,
        "price": profile.price_note,
        # 档案的默认生成参数随快照一起固化：任务派发时按它补齐请求参数，
        # 之后改档案只影响新任务，在途任务仍按建任务那一刻的默认值跑。
        "params": dict(profile.params or {}),
    }


def _ensure_profile_usable(profile: ModelProfile) -> dict:
    provider = profile.provider
    if profile.status != PROFILE_STATUS_ENABLED:
        raise validation_error(
            "所选模型档案当前不可用于生产路由",
            {"code": ErrorCode.MODEL_NOT_ROUTABLE, "profile": profile.code},
        )
    if provider is None or provider.status != PROVIDER_STATUS_ENABLED:
        raise AppError(
            "所选模型的供应商已停用：请在企业设置里重新启用该供应商后再派发",
            code=ErrorCode.PROVIDER_NOT_CONFIGURED,
            status_code=409,
            details={"profile": profile.code},
        )
    if provider.verify_status != VERIFY_STATUS_VERIFIED:
        raise AppError(
            "所选模型的供应商尚未通过连通性验证：请先在企业设置里对该供应商执行一次验证后再派发",
            code=ErrorCode.PROVIDER_NOT_CONFIGURED,
            status_code=409,
            details={"profile": profile.code},
        )
    return _snapshot(profile)


def resolve_fallback_candidates(
    db: Session,
    *,
    organization_id: UUID,
    capability: Capability,
    primary: ModelProfile,
) -> list[dict]:
    """解析该能力族在主模型之后的降级候选链。

    降级链在任务创建时一次性解析并冻结进任务快照：链上每个候选都是「主模型之后
    还能换谁」，按路由的备选档案给出。路由只配了主模型时链为空——那时失败就按
    重试与终态处理，不静默换模型。
    """
    families = _families_for(capability)
    candidates: list[dict] = []
    for family in families:
        route = models_repo.get_route(db, organization_id=organization_id, capability=family)
        if route is None or route.backup_profile_id is None:
            continue
        backup = models_repo.get_profile(db, route.backup_profile_id)
        if backup is None or backup.id == primary.id:
            continue
        try:
            candidates.append(_ensure_profile_usable(backup))
        except AppError:
            # 备选自身不可用（停用、供应商未验证）就不进链：换过去也只是换一个失败对象。
            continue
    return candidates


def _target_with_fallbacks(
    db: Session,
    *,
    organization_id: UUID,
    capability: Capability,
    profile: ModelProfile,
) -> dict:
    """主目标快照 + 降级链与降级口径。

    快照是任务创建那一刻冻结的：路由改了就只影响新任务，在途任务仍按原链执行。
    """
    target = _ensure_profile_usable(profile)
    route = _route_for(db, organization_id=organization_id, capability=capability)
    policy = parse_fallback_strategy(route.fallback_strategy if route is not None else "")
    target["fallbacks"] = (
        resolve_fallback_candidates(
            db,
            organization_id=organization_id,
            capability=capability,
            primary=profile,
        )
        if policy.use_backup
        else []
    )
    target["degrade_policy"] = {
        "useBackup": policy.use_backup,
        "suspendOnExhausted": policy.suspend_on_exhausted,
        "strategy": (route.fallback_strategy if route is not None else ""),
    }
    return target


def _route_for(
    db: Session, *, organization_id: UUID, capability: Capability
) -> CapabilityRoute | None:
    """该能力族当前配置的路由（多能力族时取第一个配了主模型的）。"""
    for family in _families_for(capability):
        route = models_repo.get_route(db, organization_id=organization_id, capability=family)
        if route is not None and route.primary_profile_id is not None:
            return route
    return None


def is_demo_provider(provider) -> bool:
    """演示供应商：内置 mock 适配器，或其编号落在 mock 前缀下（VID-10）。"""
    code = str(getattr(provider, "code", "") or "")
    adapter = str(getattr(provider, "adapter", "") or "")
    return adapter == "mock" or code.startswith("mock")


def is_demo_profile(profile) -> bool:
    provider = getattr(profile, "provider", None)
    if provider is not None and is_demo_provider(provider):
        return True
    return str(getattr(profile, "model_id", "") or "").startswith("mock-") or str(
        getattr(profile, "code", "") or ""
    ).startswith("mock")


def visible_providers(providers: list) -> list:
    """生产环境不展示演示供应商；历史任务仍按原快照可查（VID-10）。"""
    if not get_settings().is_production:
        return list(providers)
    return [provider for provider in providers if not is_demo_provider(provider)]


def visible_profiles(profiles: list) -> list:
    if not get_settings().is_production:
        return list(profiles)
    return [profile for profile in profiles if not is_demo_profile(profile)]


def assert_capability_integrated(capability: Capability) -> None:
    """未集成能力在提交前就拒绝（SUP-11）。

    以前的做法是「先建任务、执行时失败」，用户看到的是排队中的任务最后变红；
    更容易被误解成「再试一次就好」。这里改成提交即报错，并明确写出为什么不能做、
    允许怎么做，界面按同一份口径禁用提交按钮。
    """
    families = _families_for(capability)
    integrated = integrated_capabilities()
    if any(family in integrated for family in families):
        return
    label = capability_label(capability.value)
    raise AppError(
        f"「{label}」尚未接入任何已适配的供应商能力，无法提交生产任务；"
        "该能力不会降级为其他能力执行，请先在能力字典中接入适配器并完成验证",
        code=ErrorCode.CAPABILITY_NOT_INTEGRATED,
        status_code=409,
        details={
            "capability": capability.value,
            "capability_label": label,
            "families": list(families),
            "integrated_families": sorted(integrated),
            "degrade_policy": "forbidden",
        },
    )


def resolve_generation_target(
    db: Session,
    *,
    organization_id: UUID,
    capability: Capability,
    provider_code: str,
    model_code: str,
) -> dict | None:
    """Resolve the immutable model snapshot for a new generation task.

    ``provider + model`` 留空即"未指定"，由该能力的主模型路由决定。点名了
    供应商或模型，就必须在企业配置里登记过、且可用；两者都缺时不允许建任务：
    宁可让调用方看到「还没配置供应商」，也不要悄悄落到内置适配器上。

    唯一例外是持续集成里显式打开的 mock 适配器（``PROVIDER_MOCK_ENABLED``，
    生产恒关）：此时未指定模型可以放行，用于离线跑通契约。
    """
    families = _families_for(capability)
    provider_code = provider_code.strip()
    model_code = model_code.strip()
    # 内置适配器（mock 家族）只在显式开启的环境可用：生产环境点名演示模型一律拒绝，
    # 错误码单列，避免和「供应商没配」混为一谈（VID-10、SUP-06）。
    if provider_code.startswith(BUILTIN_PROVIDER_CODE) or model_code.startswith("mock-"):
        if get_settings().mock_providers_enabled:
            return None
        raise AppError(
            "演示模型已从生产环境下线：请改用企业已登记的供应商与模型档案",
            code=ErrorCode.DEMO_ARTIFACT_FORBIDDEN,
            status_code=409,
            details={
                "provider": provider_code,
                "model": model_code,
                "capability": capability.value,
            },
        )
    unspecified = not provider_code and not model_code
    if not unspecified:
        provider = models_repo.get_provider_by_code(
            db, organization_id=organization_id, code=provider_code
        )
        if provider is None:
            raise _provider_not_configured(
                capability=capability, provider=provider_code, reason="供应商未登记"
            )
        profiles = models_repo.find_profiles_by_model(
            db,
            organization_id=organization_id,
            provider_code=provider_code,
            model_id=model_code,
            capabilities=frozenset(families),
        )
        if not profiles:
            raise validation_error(
                f"模型 {model_code} 未登记在供应商 {provider_code}，请先登记模型档案",
                {
                    "code": ErrorCode.MODEL_NOT_REGISTERED,
                    "provider": provider_code,
                    "model": model_code,
                },
            )
        return _target_with_fallbacks(
            db,
            organization_id=organization_id,
            capability=capability,
            profile=profiles[0],
        )

    for family in families:
        route = models_repo.get_route(db, organization_id=organization_id, capability=family)
        if route is None or route.primary_profile_id is None:
            continue
        profile = models_repo.get_profile(db, route.primary_profile_id)
        if profile is None:
            continue
        return _target_with_fallbacks(
            db,
            organization_id=organization_id,
            capability=capability,
            profile=profile,
        )
    # 没配路由不等于没配置：按能力挑一个已启用、供应商已验证的模型即可派发。
    # 路由表因此从「必须登记」变成「可选覆盖」，与成熟网关「同能力取首个可用」一致。
    fallback = models_repo.first_usable_profile(
        db, organization_id=organization_id, capabilities=frozenset(families)
    )
    if fallback is not None:
        return _target_with_fallbacks(
            db,
            organization_id=organization_id,
            capability=capability,
            profile=fallback,
        )
    if get_settings().mock_providers_enabled:
        return None
    raise _provider_not_configured(capability=capability, provider="", reason="能力没有可用路由")


def _provider_not_configured(
    *, capability: Capability, provider: str, reason: str
) -> AppError:
    """统一的「供应商未配置」口径：错误码固定，说明写成能照着做的下一步。"""
    label = capability_label(capability.value)
    return AppError(
        f"「{label}」还没有可用的模型供应商（{reason}）："
        "请先在企业设置里登记供应商并完成连通性验证，再登记模型档案并把它配成该能力的主模型",
        code=ErrorCode.PROVIDER_NOT_CONFIGURED,
        status_code=409,
        details={
            "capability": capability.value,
            "provider": provider,
            "actions": ["登记供应商", "验证连通性", "登记模型档案", "配置能力主模型"],
        },
    )


def registry_for_organization(db: Session, *, organization_id: UUID) -> ProviderRegistry:
    """Compose built-in adapters and every verified provider of this organization."""
    registry: ProviderRegistry = build_registry()
    for provider in models_repo.list_providers(db, organization_id=organization_id):
        if provider.status != PROVIDER_STATUS_ENABLED:
            continue
        if provider.verify_status != VERIFY_STATUS_VERIFIED:
            continue
        if provider.adapter not in {"openai_compatible", ADAPTER_LITELLM, ADAPTER_FRAME_SEQUENCE}:
            continue
        try:
            registry.register(_build_adapter(provider))
        except AppError as error:
            logger.warning("provider %s skipped from registry: %s", provider.code, error.message)
    return registry


def registry_for_project(db: Session, *, project_id: UUID) -> ProviderRegistry:
    project = db.get(Project, project_id)
    if project is None:
        return build_registry()
    return registry_for_organization(db, organization_id=project.organization_id)


def route_impact_for_profile(db: Session, *, organization_id: UUID, profile_code: str) -> dict:
    """把某个档案设为主模型之前，先算清会改什么、影响多少执行中任务。

    成熟网关把「换主模型」当成一次显式变更：先看当前主模型与受影响范围，确认后
    才写库。这里不直接改路由，只返回预览，提交仍走路由更新接口并留审计。
    """
    profile = models_repo.get_profile_by_code(
        db, organization_id=organization_id, code=profile_code
    )
    if profile is None:
        raise not_found(f"模型档案 {profile_code} 不存在")
    if profile.status != PROFILE_STATUS_ENABLED:
        raise conflict(
            f"档案 {profile.code} 当前状态为「{profile.status}」，请先启用再设为主模型",
            {"code": "PROFILE_DISABLED"},
        )
    provider = models_repo.get_provider(db, profile.provider_id)
    if provider is None or provider.status != PROVIDER_STATUS_ENABLED:
        raise conflict(
            f"供应商 {provider.code if provider else '—'} 未启用，不能设为主模型",
            {"code": "PROVIDER_DISABLED"},
        )
    if provider.verify_status != VERIFY_STATUS_VERIFIED:
        raise conflict(
            f"供应商 {provider.name} 尚未通过连通性验证，不能设为主模型",
            {"code": "PROVIDER_UNVERIFIED"},
        )
    route = models_repo.get_route(
        db, organization_id=organization_id, capability=profile.capability
    )
    current = None
    if route is not None and route.primary_profile_id is not None:
        current = models_repo.get_profile(db, route.primary_profile_id)
    affected = impact(db, organization_id=organization_id, capability_value=profile.capability)
    siblings = [
        item
        for item in models_repo.list_profiles(db, organization_id=organization_id)
        if item.capability == profile.capability and item.id != profile.id
    ]
    return {
        "capability": profile.capability,
        "cap": capability_label(profile.capability),
        "target": serialize_profile(profile),
        "currentPrimary": serialize_profile(current) if current is not None else None,
        "unchanged": current is not None and current.id == profile.id,
        "activeTasks": affected["count"],
        "alternatives": [
            {"id": item.code, "model": item.model_id, "status": item.status} for item in siblings
        ],
    }


def impact(db: Session, *, organization_id: UUID, capability_value: str) -> dict:
    spec = capability_spec(capability_value)
    if spec is None:
        raise validation_error(f"未知能力族 '{capability_value}'")
    if spec.provider_capability is None:
        return {"capability": spec.name, "count": 0, "tasks": []}
    capability_code = spec.provider_capability.value
    rows = db.execute(
        select(GenerationTask.id, GenerationTask.status)
        .join(Project, GenerationTask.project_id == Project.id)
        .where(
            Project.organization_id == organization_id,
            GenerationTask.capability == capability_code,
            GenerationTask.status.in_(ACTIVE_TASK_STATUSES),
        )
        .order_by(GenerationTask.created_at.desc())
        .limit(50)
    ).all()
    return {
        "capability": spec.name,
        "count": len(rows),
        "tasks": [{"id": str(task_id), "status": status} for task_id, status in rows],
    }


def profile_count_for_provider(db: Session, *, provider_id: UUID) -> int:
    return models_repo.count_profiles_for_provider(db, provider_id=provider_id)


def route_switch_trend(
    db: Session, *, organization_id: UUID, capability_value: str, limit: int = 5
) -> dict:
    """按路由版本串起换主模型的收益趋势：每版首轮耗时、平均耗时与成功率。

    回执只看最近一次切换；复盘「这次换模型值不值」需要把历史版本摆在一起，
    每版区间从它上线那一刻到下一版上线为止，只统计该版模型的终态任务。
    """
    spec = capability_spec(capability_value)
    if spec is None:
        raise validation_error(f"未知能力族 '{capability_value}'")
    switches = list(
        reversed(
            models_repo.list_route_switches(
                db, organization_id=organization_id, capability=spec.code, limit=limit
            )
        )
    )
    if not switches:
        return {
            "capability": spec.code,
            "cap": spec.name,
            "available": False,
            "reason": "该能力还没有换主模型的记录",
            "versions": [],
        }
    now = utcnow()
    versions: list[dict] = []
    for index, switch in enumerate(switches):
        end = switches[index + 1].switched_at if index + 1 < len(switches) else now
        stats = models_repo.task_stats_between(
            db,
            organization_id=organization_id,
            capability=spec.code,
            model_id=switch.to_model,
            start=switch.switched_at,
            end=end,
        )
        # 完成口径：按实际结束时间归版、不限模型，才能看见跨版本才跑完的长尾任务。
        finished = models_repo.task_stats_between(
            db,
            organization_id=organization_id,
            capability=spec.code,
            model_id=None,
            start=switch.switched_at,
            end=end,
            basis="finished",
        )
        versions.append(
            {
                "version": switch.route_version,
                "model": switch.to_model,
                "provider": switch.to_provider,
                "from": switch.from_model or "—",
                "switchedAt": _fmt(switch.switched_at),
                "until": "至今" if index + 1 == len(switches) else _fmt(end),
                "reason": switch.reason,
                "samples": stats["total"],
                "succeeded": stats["succeeded"],
                "failed": stats["failed"],
                "successRate": (
                    round(stats["succeeded"] / stats["total"] * 100, 1) if stats["total"] else 0
                ),
                "firstDurationMs": stats["firstDurationMs"],
                "avgDurationMs": stats["avgDurationMs"],
                "completed": {
                    "samples": finished["total"],
                    "succeeded": finished["succeeded"],
                    "failed": finished["failed"],
                    "successRate": (
                        round(finished["succeeded"] / finished["total"] * 100, 1)
                        if finished["total"]
                        else 0
                    ),
                    "firstDurationMs": finished["firstDurationMs"],
                    "avgDurationMs": finished["avgDurationMs"],
                    "carriedOver": finished["carriedOver"],
                },
            }
        )
    comparable = [item for item in versions if item["samples"] and item["avgDurationMs"]]
    trend = "样本不足"
    delta_ms = 0
    if len(comparable) >= 2:
        latest, previous = comparable[-1], comparable[-2]
        delta_ms = int(latest["avgDurationMs"]) - int(previous["avgDurationMs"])
        if delta_ms <= -abs(previous["avgDurationMs"]) * 0.1:
            trend = "整体变快"
        elif delta_ms >= abs(previous["avgDurationMs"]) * 0.1:
            trend = "整体变慢"
        else:
            trend = "基本持平"
    return {
        "capability": spec.code,
        "cap": spec.name,
        "available": True,
        "trend": trend,
        "deltaMs": delta_ms,
        "carriedOver": sum(item["completed"]["carriedOver"] for item in versions),
        "versions": versions,
    }


def count_providers(db: Session, *, organization_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count(ModelProviderConfig.id)).where(
                ModelProviderConfig.organization_id == organization_id
            )
        )
        or 0
    )


TERMINAL_RECEIPT_STATUSES = ("succeeded", "failed", "cancelled")
RECEIPT_BASELINE_SAMPLES = 5


def _task_receipt(db: Session, task: GenerationTask) -> dict:
    return {
        "taskId": str(task.id),
        "status": task.status,
        "attempts": int(task.attempt_count or 0),
        "durationMs": models_repo.attempt_duration_of(db, task.id),
        "errorCode": task.error_code or "",
        "model": task.model_code,
        "provider": task.provider_code,
        "at": _fmt(task.finished_at or task.created_at),
    }


def route_switch_receipt(db: Session, *, organization_id: UUID, capability_value: str) -> dict:
    """换主模型之后的首轮结果回执：让影响预览里承诺的收益可验证。

    切换留痕在 ``capability_route_switches``；首轮取切换之后第一条跑完的任务，
    基线取切换之前该能力最近几条成功任务。回执只读，不改任何配置。
    """
    spec = capability_spec(capability_value)
    if spec is None:
        raise validation_error(f"未知能力族 '{capability_value}'")
    switch = models_repo.latest_route_switch(
        db, organization_id=organization_id, capability=spec.code
    )
    if switch is None:
        return {
            "capability": spec.code,
            "cap": spec.name,
            "available": False,
            "reason": "该能力还没有换主模型的记录",
            "pending": False,
            "history": [],
        }

    target_model = switch.to_model
    first = models_repo.first_terminal_task_after(
        db,
        organization_id=organization_id,
        capability=spec.code,
        model_id=target_model,
        after=switch.switched_at,
        statuses=TERMINAL_RECEIPT_STATUSES,
    )
    samples = models_repo.recent_succeeded_tasks_before(
        db,
        organization_id=organization_id,
        capability=spec.code,
        before=switch.switched_at,
        limit=RECEIPT_BASELINE_SAMPLES,
    )
    durations = [
        value
        for value in (models_repo.attempt_duration_of(db, task.id) for task in samples)
        if value is not None
    ]
    attempts = [int(task.attempt_count or 0) for task in samples]
    baseline = {
        "samples": len(samples),
        "avgDurationMs": int(sum(durations) / len(durations)) if durations else 0,
        "avgAttempts": round(sum(attempts) / len(attempts), 2) if attempts else 0,
    }

    receipt = _task_receipt(db, first) if first is not None else None
    delta_ms = 0
    verdict = "等待首轮"
    if receipt is not None:
        if receipt["status"] != "succeeded":
            verdict = "首轮未通过"
        elif baseline["avgDurationMs"] and receipt["durationMs"] is not None:
            delta_ms = int(receipt["durationMs"]) - int(baseline["avgDurationMs"])
            ratio = receipt["durationMs"] / baseline["avgDurationMs"]
            if ratio <= 0.9:
                verdict = "快于切换前"
            elif ratio >= 1.1:
                verdict = "慢于切换前"
            else:
                verdict = "与切换前持平"
        else:
            verdict = "首轮通过 · 缺对照样本"

    return {
        "capability": spec.code,
        "cap": spec.name,
        "available": True,
        "switchedAt": _fmt(switch.switched_at),
        "switchedBy": (
            switch.changed_by_user.full_name if switch.changed_by_user is not None else "—"
        ),
        "reason": switch.reason,
        "routeVersion": switch.route_version,
        "from": {
            "profile": switch.from_profile.code if switch.from_profile else "",
            "model": switch.from_model,
            "provider": switch.from_provider,
        },
        "to": {
            "profile": switch.to_profile.code if switch.to_profile else "",
            "model": switch.to_model,
            "provider": switch.to_provider,
        },
        "baseline": baseline,
        "firstRun": receipt,
        "pending": receipt is None,
        "verdict": verdict,
        "deltaMs": delta_ms,
        "history": [
            {
                "at": _fmt(item.switched_at),
                "from": item.from_model or "—",
                "to": item.to_model or "—",
                "reason": item.reason,
                "version": item.route_version,
            }
            for item in models_repo.list_route_switches(
                db, organization_id=organization_id, capability=spec.code, limit=5
            )
        ],
    }
