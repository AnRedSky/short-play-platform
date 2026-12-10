"""Model configuration constants: capability catalog, adapters and status vocabularies.

The catalog is the single source of truth for what the platform can route. A
capability is only *routable* when a provider adapter exists that can actually
execute it; otherwise the catalog reports the family as not integrated and the
model registry refuses to register a profile for it.
"""

from dataclasses import dataclass

from app.infrastructure.providers.base import Capability


@dataclass(frozen=True, slots=True)
class CapabilitySpec:
    """One capability family exposed to the model registry and the routing UI."""

    code: str
    name: str
    use: str
    io: str
    unit: str
    provider_capability: Capability | None


CAPABILITY_SPECS: tuple[CapabilitySpec, ...] = (
    CapabilitySpec(
        "text_generation",
        "文本生成",
        "创意、剧本、大纲、结构化内容",
        "文本 → 文本",
        "tokens",
        Capability.TEXT_GENERATION,
    ),
    CapabilitySpec(
        "reasoning",
        "推理",
        "剧情逻辑、连续性、复杂内容分析",
        "文本 → 结构化文本",
        "tokens",
        Capability.TEXT_GENERATION,
    ),
    CapabilitySpec(
        "image_generation",
        "图像生成",
        "人物、场景、道具、分镜",
        "文本/参考图 → 图像",
        "张",
        Capability.IMAGE_GENERATION,
    ),
    CapabilitySpec(
        "image_edit",
        "图像编辑",
        "参考图修正、局部重绘、风格统一",
        "图像 + 指令 → 图像",
        "张",
        Capability.IMAGE_GENERATION,
    ),
    CapabilitySpec(
        "video_generation",
        "视频生成",
        "镜头生成、动态分镜、成片片段",
        "文/图/参考视频 → MP4",
        "秒",
        Capability.VIDEO_GENERATION,
    ),
    CapabilitySpec(
        "video_edit",
        "视频编辑",
        "镜头重剪、节奏调整、画面替换",
        "视频 + 指令 → MP4",
        "秒",
        None,
    ),
    CapabilitySpec(
        "tts",
        "语音合成",
        "对白配音、旁白、多语种音色",
        "文本 → 音频",
        "千字符",
        Capability.TTS,
    ),
    CapabilitySpec(
        "asr",
        "语音识别",
        "台词转写、字幕识别、口播拆条",
        "音频 → 文本/字幕",
        "分钟",
        Capability.ASR,
    ),
    CapabilitySpec(
        "embedding",
        "嵌入式",
        "语义检索、相似度与知识库向量",
        "文本 → 向量",
        "千 tokens",
        Capability.EMBEDDING,
    ),
    CapabilitySpec(
        "music_generation",
        "音乐生成",
        "配乐、主题曲、氛围铺底",
        "文本/参考音频 → 音频",
        "首",
        Capability.MUSIC_GENERATION,
    ),
    CapabilitySpec(
        "sound_effect",
        "音效生成",
        "环境声、拟音、动效声",
        "文本 → 音频",
        "条",
        Capability.SOUND_EFFECT,
    ),
    CapabilitySpec(
        "lip_sync", "口型同步", "对白与口型对齐", "视频 + 音频 → 视频", "秒", Capability.LIP_SYNC
    ),
    CapabilitySpec("digital_human", "数字人", "数字演员与播报形象", "文本/音频 → 视频", "秒", None),
    CapabilitySpec(
        "visual_understanding",
        "视觉理解",
        "参考资产校验、单集/整剧质检",
        "图像/视频 → 结构化结论",
        "次",
        None,
    ),
    CapabilitySpec(
        "content_moderation", "内容审核", "合规检测与风险标注", "文本/图像/视频 → 结论", "次", None
    ),
    CapabilitySpec(
        "video_processing", "视频处理", "超分、去抖、增强与降噪", "视频 → 视频", "秒", None
    ),
    CapabilitySpec(
        "media_transcode", "媒体转码", "单集合成、封装与码率适配", "视频/音频 → 成片", "分钟", None
    ),
)

CAPABILITY_BY_CODE: dict[str, CapabilitySpec] = {spec.code: spec for spec in CAPABILITY_SPECS}
CAPABILITY_BY_NAME: dict[str, CapabilitySpec] = {spec.name: spec for spec in CAPABILITY_SPECS}
CAPABILITY_LABELS: dict[str, str] = {spec.code: spec.name for spec in CAPABILITY_SPECS}

PROVIDER_KINDS: dict[str, str] = {
    "openai_compatible": "OpenAI 兼容",
    "litellm": "LiteLLM 统一接入",
    "frame_sequence": "多帧合成",
    "audio_gateway": "音频生成网关",
    "mock": "内置 Mock",
}
BUILTIN_PROVIDER_KINDS = frozenset({"mock"})
# Adapters that can really execute a request; mock adapters never make a
# capability routable in production.
REAL_ADAPTERS: tuple[str, ...] = (
    "openai_compatible",
    "litellm",
    "frame_sequence",
    "audio_gateway",
)

# Capabilities each adapter can really execute. Anything absent is reported as
# "not integrated" instead of being silently routed to a placeholder.
ADAPTER_CAPABILITIES: dict[str, frozenset[str]] = {
    "openai_compatible": frozenset(
        {"text_generation", "reasoning", "image_generation", "image_edit", "tts", "embedding"}
    ),
    # LiteLLM 适配器走统一模型接入模块，当前只覆盖文本与推理。
    "litellm": frozenset({"text_generation", "reasoning"}),
    "frame_sequence": frozenset({"video_generation", "image_generation"}),
    # 音频网关只接「配乐」与「音效」两类：对白配音走语音合成，不在这里混流。
    "audio_gateway": frozenset({"music_generation", "sound_effect"}),
    "mock": frozenset(
        {
            "text_generation",
            "image_generation",
            "video_generation",
            "tts",
            "music_generation",
            "sound_effect",
        }
    ),
}

PROVIDER_STATUS_ENABLED = "启用"
PROVIDER_STATUS_DISABLED = "停用"
PROVIDER_STATUSES: tuple[str, ...] = (PROVIDER_STATUS_ENABLED, PROVIDER_STATUS_DISABLED)

VERIFY_STATUS_VERIFIED = "已验证"
VERIFY_STATUS_FAILED = "验证失败"
VERIFY_STATUS_UNVERIFIED = "未验证"
VERIFY_STATUSES: tuple[str, ...] = (
    VERIFY_STATUS_VERIFIED,
    VERIFY_STATUS_FAILED,
    VERIFY_STATUS_UNVERIFIED,
)

PROFILE_STATUS_ENABLED = "启用"
PROFILE_STATUS_PENDING = "待验证"
PROFILE_STATUS_DISABLED = "停用"
PROFILE_STATUSES: tuple[str, ...] = (
    PROFILE_STATUS_ENABLED,
    PROFILE_STATUS_PENDING,
    PROFILE_STATUS_DISABLED,
)

MODE_ENTERPRISE = "企业托管"
MODE_PERSONAL = "个人自持"
OWNER_MODES: tuple[str, ...] = (MODE_ENTERPRISE, MODE_PERSONAL)

ROUTE_MODE_AUTO = "自动降级"
ROUTE_MODE_SINGLE = "单模型"
ROUTE_MODE_UNSET = "未配置"

# 降级策略是自由文本，但语义只落在三件事上：是否切备选、链走完后挂起还是失败保留。
# 界面上的四种取值与测试里的历史取值都归到这三件事上，未识别的按「不切备选、
# 失败保留任务」处理——宁可少做一次切换，也不要在管理员没要求时换模型。
FALLBACK_KEYWORD_SINGLE = "单模型"
FALLBACK_KEYWORD_NONE = "无"
FALLBACK_KEYWORD_SUSPEND = "挂起"


@dataclass(frozen=True)
class DegradePolicy:
    """降级策略解析结果。

    ``use_backup``：主模型失败后是否切到备选模型。
    ``suspend_on_exhausted``：备选也不可用时，任务是挂起等人工，还是失败并保留。
    """

    use_backup: bool = False
    suspend_on_exhausted: bool = False


def parse_fallback_strategy(strategy: str | None) -> DegradePolicy:
    """把降级策略文本解析成可判定的降级口径。"""
    text = (strategy or "").strip()
    if not text or text == FALLBACK_KEYWORD_NONE:
        return DegradePolicy(use_backup=False, suspend_on_exhausted=False)
    if FALLBACK_KEYWORD_SINGLE in text:
        return DegradePolicy(
            use_backup=False,
            suspend_on_exhausted=FALLBACK_KEYWORD_SUSPEND in text,
        )
    return DegradePolicy(use_backup=True, suspend_on_exhausted=FALLBACK_KEYWORD_SUSPEND in text)

LICENSE_NO_PRIMARY = "不可作主生产"

PROVIDER_ID_PREFIX = "PRV"
MODEL_PROFILE_ID_PREFIX = "MP"

AUTH_TYPES: dict[str, str] = {
    "bearer": "Bearer Token",
    "header": "API Key",
    "none": "无需认证",
}


def capability_spec(value: str) -> CapabilitySpec | None:
    """Resolve a capability by canonical code or by its Chinese display name."""
    return CAPABILITY_BY_CODE.get(value) or CAPABILITY_BY_NAME.get(value)


def capability_label(code: str) -> str:
    return CAPABILITY_LABELS.get(code, code)


def routable_capabilities(adapter: str) -> frozenset[str]:
    return ADAPTER_CAPABILITIES.get(adapter, frozenset())


def integrated_capabilities() -> frozenset[str]:
    """Capabilities that at least one real (non-mock) adapter can execute."""
    return frozenset().union(*(routable_capabilities(adapter) for adapter in REAL_ADAPTERS))


# 常驻巡检的任务名放常量里：调度表与任务体都引它，避免互相导入。
UPSTREAM_CHECK_TASK_NAME = "models.upstream.check"
