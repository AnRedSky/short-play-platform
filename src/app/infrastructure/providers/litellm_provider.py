"""LiteLLM 供应商适配器：把平台的供应商配置接到统一模型接入模块。

平台侧的供应商记录（端点、密钥、能力）与模型档案（模型名）在这里合成一份
模型配置，交给 ``app.infrastructure.llm`` 执行调用。厂商差异仍由模块内的适配
规则消化，本文件只负责平台协议与模块协议之间的翻译。

约定：
* 供应商 ``extra_config`` 里用 ``vendor`` 指定适配规则（openai / anthropic /
  azure / dashscope / wenxin），``deployment`` 用于按部署寻址的厂商，
  ``api_version`` 用于 Azure；
* 模型档案的 ``model_id`` 是上游模型名（如 ``claude-3-5-sonnet-latest``）；
* 模型档案的 ``params`` 作为该模型的默认生成参数，与请求级参数合并时
  请求级优先。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from app.config.settings import get_settings
from app.infrastructure.llm.client import LLMClient
from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.discovery import DiscoveryResult, discover_models
from app.infrastructure.llm.types import (
    ChatMessage,
    ChatRequest,
    GenerationParams,
)
from app.infrastructure.providers.base import (
    Capability,
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderHealth,
)
from app.infrastructure.providers.openai_compatible import assert_outbound_url

# 供应商 extra_config 中指定厂商适配规则的键。
VENDOR_KEY = "vendor"
# 供应商 extra_config 中指定部署名的键。
DEPLOYMENT_KEY = "deployment"
# 供应商 extra_config 中指定接口版本的键。
API_VERSION_KEY = "api_version"

# 平台侧供应商记录里的适配器标识。
ADAPTER_CODE = "litellm"


@dataclass(frozen=True, slots=True)
class LiteLLMProviderConfig:
    """一个 LiteLLM 供应商适配器实例所需的全部信息。"""

    code: str
    vendor: str
    base_url: str = ""
    api_key: str = ""
    api_version: str = ""
    deployment: str = ""
    capabilities: frozenset[Capability] = frozenset()
    timeout_seconds: float = 60.0
    max_retries: int = 2
    params: dict[str, Any] = field(default_factory=dict)


class LiteLLMProvider:
    """走统一模型接入模块的供应商适配器。"""

    def __init__(self, config: LiteLLMProviderConfig) -> None:
        self.code = config.code
        self.capabilities = config.capabilities
        self._config = config
        # 平台侧模型来自数据库，不经文件注册表：客户端按配置直调。
        self._client = LLMClient()

    def _guard(self) -> ProviderError | None:
        """每次调用前重校验端点。

        与手写 HTTP 适配器同一口径：主机白名单、私网/回环地址、DNS 重解析都要
        在每次调用时重新判定，避免登记后被 DNS rebinding 换到内网。
        """
        base_url = self._config.base_url
        if not base_url:
            return None
        settings = get_settings()
        try:
            assert_outbound_url(
                base_url,
                allow_private=settings.private_provider_networks_allowed,
                allowed_hosts=settings.allowed_provider_hosts,
            )
        except ValueError as error:
            return ProviderError.not_configured(str(error))
        return None

    # ------------------------------------------------------------------ 健康

    def health(self) -> ProviderHealth:
        """连通性验证：读取上游模型清单。"""
        guard = self._guard()
        if guard is not None:
            return ProviderHealth(code=self.code, healthy=False, detail=guard.message)
        result = self.discover()
        if result.error is not None:
            return ProviderHealth(code=self.code, healthy=False, detail=result.detail)
        return ProviderHealth(code=self.code, healthy=True, detail=result.detail)

    def discover(self) -> DiscoveryResult:
        """读取上游可用模型清单。"""
        return discover_models(self._model_config(model=""))

    def list_models(self) -> tuple[list[str], ProviderError | None]:
        """读取上游可用模型清单，失败时给出平台侧错误。

        与其他适配器同一口径：返回 (模型列表, 错误)，由调用方决定怎么处理。
        """
        result = self.discover()
        if result.error is not None:
            return [], ProviderError.unavailable(result.detail or result.error.message)
        if not result.models:
            return [], ProviderError.unavailable(result.detail or "上游没有返回可用模型")
        return list(result.models), None

    # ------------------------------------------------------------------ 生成

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """执行一次生成调用。"""
        if request.capability is not Capability.TEXT_GENERATION:
            return GenerationResult(
                status="failed",
                error=ProviderError.unsupported_capability(
                    f"供应商 {self.code} 只支持文本生成，不支持 '{request.capability}'"
                ),
            )
        if not request.prompt.strip():
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request("提示词为空，无法生成"),
            )
        guard = self._guard()
        if guard is not None:
            return GenerationResult(status="failed", error=guard)
        config = self._model_config(model=request.model_code, params=request.parameters)
        chat = ChatRequest(
            messages=(ChatMessage(role="user", content=request.prompt),),
            model=request.model_code or config.name,
            params=self._params(config, request.parameters),
            timeout=self._config.timeout_seconds,
            max_retries=self._config.max_retries,
        )
        try:
            response = self._client.complete_with_config(config, chat)
        except Exception as error:  # 模块已把上游异常翻译成统一错误
            return GenerationResult(
                status="failed",
                error=self._provider_error(error),
            )
        text = response.text
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "text",
                "text": text,
                "checksum": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            },
            usage={
                "unit": "token",
                "quantity": response.usage.total_tokens or 1,
                "source": "provider",
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
            },
        )

    # ------------------------------------------------------------------ 内部

    def _model_config(self, model: str, params: dict[str, Any] | None = None) -> ModelConfig:
        """把供应商配置与模型名合成模块侧模型配置。"""
        merged = dict(self._config.params)
        merged.update(params or {})
        return ModelConfig(
            name=model or self._config.code,
            provider=self._config.vendor,
            model=model,
            api_key=self._config.api_key,
            base_url=self._config.base_url or None,
            api_version=self._config.api_version or None,
            deployment=self._config.deployment or None,
            timeout=self._config.timeout_seconds,
            max_retries=self._config.max_retries,
            params=merged,
            capabilities=frozenset(),
        )

    def _params(self, config: ModelConfig, request_params: dict[str, Any]) -> GenerationParams:
        """把请求参数与模型默认参数合并成统一生成参数。

        平台请求体里还带着业务自己的键（例如辅助域的任务代号），
        它们不是模型参数，不能外发给上游——过滤规则由模块统一承担。
        """
        defaults = GenerationParams.from_mapping(config.params)
        requested = GenerationParams.from_mapping(request_params)
        merged = GenerationParams(
            temperature=(
                requested.temperature if requested.temperature is not None else defaults.temperature
            ),
            top_p=requested.top_p if requested.top_p is not None else defaults.top_p,
            max_tokens=(
                requested.max_tokens if requested.max_tokens is not None else defaults.max_tokens
            ),
            stop=requested.stop or defaults.stop,
            seed=requested.seed if requested.seed is not None else defaults.seed,
            presence_penalty=(
                requested.presence_penalty
                if requested.presence_penalty is not None
                else defaults.presence_penalty
            ),
            frequency_penalty=(
                requested.frequency_penalty
                if requested.frequency_penalty is not None
                else defaults.frequency_penalty
            ),
            response_format=(
                requested.response_format
                if requested.response_format is not None
                else defaults.response_format
            ),
            extra={**defaults.extra, **requested.extra},
        )
        return merged

    @staticmethod
    def _provider_error(error: Exception) -> ProviderError:
        """把模块的统一错误翻译成平台供应商错误。"""
        code = str(getattr(error, "code", "") or "")
        message = str(getattr(error, "message", "") or str(error))
        if code == "LLM_AUTH_FAILED":
            return ProviderError("PROVIDER_AUTH_FAILED", message)
        if code == "LLM_RATE_LIMITED":
            return ProviderError("PROVIDER_RATE_LIMITED", message, retryable=True)
        if code == "LLM_TIMEOUT":
            return ProviderError("PROVIDER_TIMEOUT", message, retryable=True)
        if code == "LLM_NOT_CONFIGURED":
            return ProviderError.not_configured(message)
        if code in {"LLM_CONTEXT_WINDOW_EXCEEDED", "LLM_CONTENT_POLICY"}:
            return ProviderError.invalid_request(message)
        if code in {"LLM_UPSTREAM_ERROR", "LLM_CONNECTION_FAILED"}:
            return ProviderError.unavailable(message)
        return ProviderError.invalid_request(message)
