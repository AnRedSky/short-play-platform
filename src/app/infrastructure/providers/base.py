"""Provider contracts: the only surface a business module may depend on."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


class Capability(StrEnum):
    TEXT_GENERATION = "text_generation"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    TTS = "tts"
    ASR = "asr"
    EMBEDDING = "embedding"
    MUSIC_GENERATION = "music_generation"
    # 音效与音乐分开：输入同为文本，但时长量级、循环语义与计费单位都不同，
    # 合成一条里会让「配乐按首、音效按条」的账单口径无法自洽。
    SOUND_EFFECT = "sound_effect"
    # 口型同步是独立能力：输入是「视频 + 音频」，不能并入视频生成计费与路由。
    LIP_SYNC = "lip_sync"


RETRYABLE_PROVIDER_ERRORS = frozenset(
    {"PROVIDER_UNAVAILABLE", "PROVIDER_TIMEOUT", "PROVIDER_RATE_LIMITED"}
)
PROVIDER_NOT_CONFIGURED = "PROVIDER_NOT_CONFIGURED"
CAPABILITY_NOT_SUPPORTED = "PROVIDER_CAPABILITY_UNSUPPORTED"


@dataclass(frozen=True)
class ProviderError:
    code: str
    message: str
    retryable: bool = False

    @classmethod
    def unavailable(cls, message: str = "Provider is unavailable") -> "ProviderError":
        return cls("PROVIDER_UNAVAILABLE", message, retryable=True)

    @classmethod
    def timeout(cls, message: str = "Provider timed out") -> "ProviderError":
        return cls("PROVIDER_TIMEOUT", message, retryable=True)

    @classmethod
    def invalid_request(cls, message: str = "Provider rejected the request") -> "ProviderError":
        return cls("VALIDATION_ERROR", message, retryable=False)

    @classmethod
    def not_configured(cls, message: str) -> "ProviderError":
        """供应商缺失或未通过验证：重试同一任务不会自愈，必须先补配置。"""
        return cls(PROVIDER_NOT_CONFIGURED, message, retryable=False)

    @classmethod
    def unsupported_capability(cls, message: str) -> "ProviderError":
        """适配器能力缺口：重试无用，要么换供应商，要么补齐该能力的适配实现。"""
        return cls(CAPABILITY_NOT_SUPPORTED, message, retryable=False)


@dataclass(frozen=True)
class GenerationRequest:
    capability: Capability
    prompt: str
    model_code: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)
    input_assets: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class GenerationResult:
    status: str
    output: dict[str, Any] = field(default_factory=dict)
    usage: dict[str, Any] = field(default_factory=dict)
    provider_task_id: str | None = None
    error: ProviderError | None = None

    @property
    def succeeded(self) -> bool:
        return self.status == "succeeded" and self.error is None


@dataclass(frozen=True)
class ProviderHealth:
    code: str
    healthy: bool
    detail: str = ""


class ProviderAdapter(Protocol):
    """Adapters translate protocols only; they never touch business state."""

    code: str
    capabilities: frozenset[Capability]

    def health(self) -> ProviderHealth: ...

    def generate(self, request: GenerationRequest) -> GenerationResult: ...


class ModelListingAdapter(ProviderAdapter, Protocol):
    """能读取上游模型清单的适配器。

    清单接口是登记流程的一部分，只有真正对接上游的适配器才有；
    内置演示适配器不实现它。
    """

    def list_models(self) -> tuple[list[str], ProviderError | None]:
        """读取上游可用模型清单；失败时一并返回错误，由调用方决定怎么处理。"""
        ...
