"""统一模型调用客户端。

对外三件事：文本生成、流式输出、函数调用。厂商差异全部由适配规则消化，
调用方只面对 ``ChatRequest`` 与 ``ChatResponse``。

可靠性策略集中在这一层：超时透传给上游 SDK，可重试错误按退避重试，
每次调用记录一条请求日志（含耗时与令牌用量），日志不落凭据与正文。
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

from app.config.logging import get_logger
from app.infrastructure.llm.adapters import get_adapter
from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.errors import (
    LLMError,
    LLMNotConfiguredError,
    build_error,
)
from app.infrastructure.llm.registry import ModelRegistry
from app.infrastructure.llm.types import (
    ChatRequest,
    ChatResponse,
    GenerationParams,
    StreamChunk,
)

logger = get_logger("app.infrastructure.llm")

# 重试等待上限（秒），避免长时间挂起调用方。
MAX_RETRY_BACKOFF = 30.0


def _secrets(config: ModelConfig) -> tuple[str, ...]:
    """本次调用会用到的凭据，用于错误消息脱敏。"""
    key = config.resolved_api_key()
    return (key,) if key else ()


class LLMClient:
    """统一调用入口。"""

    def __init__(self, registry: ModelRegistry | None = None) -> None:
        self._registry = registry

    def _resolve(self, model: str) -> ModelConfig:
        """按名称取模型配置。客户端未绑定注册表时直接拒绝。"""
        if self._registry is None:
            raise LLMNotConfiguredError("客户端未绑定模型注册表，请改用按配置直调")
        return self._registry.get(model)

    # ------------------------------------------------------------------ 文本

    def complete(self, request: ChatRequest) -> ChatResponse:
        """发起一次非流式调用。"""
        return self.complete_with_config(self._resolve(request.model), request)

    def complete_with_config(self, config: ModelConfig, request: ChatRequest) -> ChatResponse:
        """按给定模型配置发起一次非流式调用。

        注册表之外的调用方（例如平台侧从数据库档案解析出的模型）用这个入口：
        配置来源不同，重试、超时、日志的口径完全一致。
        """
        adapter = self._require_adapter(config)
        kwargs = self._build_kwargs(adapter, config, request, stream=False)
        request_id = self._request_id(request)
        started = time.perf_counter()
        attempts = self._max_attempts(config, request)
        last_error: LLMError | None = None
        for attempt in range(1, attempts + 1):
            try:
                raw = self._invoke(kwargs)
            except Exception as error:  # 上游异常一律翻译成统一错误
                last_error = build_error(
                    error,
                    provider=config.provider,
                    model=config.model,
                    secrets=_secrets(config),
                )
                if not last_error.retryable or attempt >= attempts:
                    self._log_failure(request_id, config, request, started, last_error, attempt)
                    raise last_error from error
                self._sleep_before_retry(last_error, attempt)
                continue
            response = adapter.normalize_response(raw, config.model)
            self._log_success(request_id, config, request, started, response, attempt)
            return response
        raise last_error or LLMError("模型调用失败")

    def complete_with_tools(self, request: ChatRequest) -> ChatResponse:
        """发起一次带工具声明的调用，结果里的工具调用由调用方处理。"""
        if not request.tools:
            raise LLMNotConfiguredError("函数调用请求必须声明工具")
        return self.complete(request)

    # ------------------------------------------------------------------ 流式

    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        """发起一次流式调用，逐帧产出统一增量。"""
        config = self._resolve(request.model)
        adapter = self._require_adapter(config)
        if not adapter.capabilities.supports("stream"):
            raise LLMNotConfiguredError(f"模型 '{config.name}' 不支持流式输出")
        kwargs = self._build_kwargs(adapter, config, request, stream=True)
        request_id = self._request_id(request)
        started = time.perf_counter()
        try:
            for raw in self._invoke(kwargs):
                yield adapter.normalize_chunk(raw, config.model)
        except Exception as error:
            mapped = build_error(
                    error,
                    provider=config.provider,
                    model=config.model,
                    secrets=_secrets(config),
                )
            self._log_failure(request_id, config, request, started, mapped, 1)
            raise mapped from error
        self._log_stream_end(request_id, config, request, started)

    # -------------------------------------------------------------- 异步版本

    async def acomplete(self, request: ChatRequest) -> ChatResponse:
        """异步非流式调用，供异步接口层使用。"""
        config = self._resolve(request.model)
        adapter = self._require_adapter(config)
        kwargs = self._build_kwargs(adapter, config, request, stream=False)
        request_id = self._request_id(request)
        started = time.perf_counter()
        attempts = self._max_attempts(config, request)
        last_error: LLMError | None = None
        for attempt in range(1, attempts + 1):
            try:
                raw = await self._ainvoke(kwargs)
            except Exception as error:
                last_error = build_error(
                    error,
                    provider=config.provider,
                    model=config.model,
                    secrets=_secrets(config),
                )
                if not last_error.retryable or attempt >= attempts:
                    self._log_failure(request_id, config, request, started, last_error, attempt)
                    raise last_error from error
                await self._asleep_before_retry(last_error, attempt)
                continue
            response = adapter.normalize_response(raw, config.model)
            self._log_success(request_id, config, request, started, response, attempt)
            return response
        raise last_error or LLMError("模型调用失败")

    async def astream(self, request: ChatRequest) -> AsyncIterator[StreamChunk]:
        """异步流式调用，逐帧产出统一增量。"""
        config = self._resolve(request.model)
        adapter = self._require_adapter(config)
        if not adapter.capabilities.supports("stream"):
            raise LLMNotConfiguredError(f"模型 '{config.name}' 不支持流式输出")
        kwargs = self._build_kwargs(adapter, config, request, stream=True)
        request_id = self._request_id(request)
        started = time.perf_counter()
        try:
            async for raw in self._ainvoke_stream(kwargs):
                yield adapter.normalize_chunk(raw, config.model)
        except Exception as error:
            mapped = build_error(
                    error,
                    provider=config.provider,
                    model=config.model,
                    secrets=_secrets(config),
                )
            self._log_failure(request_id, config, request, started, mapped, 1)
            raise mapped from error
        self._log_stream_end(request_id, config, request, started)

    # -------------------------------------------------------------- 内部实现

    @staticmethod
    def _request_id(request: ChatRequest) -> str:
        """请求标识：优先取调用方自带，便于串联业务链路。"""
        value = request.metadata.get("request_id")
        return str(value) if value else uuid.uuid4().hex[:16]

    @staticmethod
    def _require_adapter(config: ModelConfig):
        adapter = get_adapter(config.provider)
        if adapter is None:
            raise LLMNotConfiguredError(f"厂商 '{config.provider}' 没有适配规则")
        return adapter

    @staticmethod
    def _max_attempts(config: ModelConfig, request: ChatRequest) -> int:
        """总尝试次数：请求级配置优先，否则用模型配置。"""
        retries = request.max_retries if request.max_retries is not None else config.max_retries
        return max(1, int(retries) + 1)

    def _build_kwargs(
        self,
        adapter,
        config: ModelConfig,
        request: ChatRequest,
        *,
        stream: bool,
    ) -> dict[str, Any]:
        """组装 LiteLLM 调用参数。"""
        model_string = adapter.build_model_string(config.model, config.deployment)
        kwargs: dict[str, Any] = {
            "model": model_string,
            "messages": adapter.map_messages(request),
            "stream": stream,
        }
        kwargs.update(adapter.map_params(self._merged_params(config, request), config.model))
        api_key = config.resolved_api_key()
        if api_key:
            kwargs["api_key"] = api_key
        if config.base_url:
            kwargs["base_url"] = config.base_url
        if config.api_version:
            kwargs["api_version"] = config.api_version
        timeout = request.timeout if request.timeout is not None else config.timeout
        if timeout:
            kwargs["timeout"] = timeout
        if request.tools:
            kwargs["tools"] = adapter.map_tools(request)
            tool_choice = adapter.map_tool_choice(request.tool_choice)
            if tool_choice is not None:
                kwargs["tool_choice"] = tool_choice
        kwargs.update(adapter.extra_kwargs(request))
        kwargs.update(adapter.control_kwargs())
        return kwargs

    @staticmethod
    def _merged_params(config: ModelConfig, request: ChatRequest) -> ChatRequest:
        """合并参数：配置文件里的默认值，请求级显式值优先。

        配置文件 ``params`` 里已知的键映射到统一参数，其余键原样进入扩展参数，
        供适配规则按厂商口径处理（例如通义千问的 ``disable_thinking``）。
        """
        defaults = config.params
        if not defaults:
            return request
        params = request.params
        known = {
            "temperature",
            "top_p",
            "max_tokens",
            "stop",
            "seed",
            "presence_penalty",
            "frequency_penalty",
            "response_format",
            "extra",
        }
        extra = {key: value for key, value in defaults.items() if key not in known}
        extra.update(defaults.get("extra") or {})
        extra.update(params.extra)
        merged = GenerationParams(
            temperature=(
                params.temperature
                if params.temperature is not None
                else defaults.get("temperature")
            ),
            top_p=params.top_p if params.top_p is not None else defaults.get("top_p"),
            max_tokens=(
                params.max_tokens if params.max_tokens is not None else defaults.get("max_tokens")
            ),
            stop=params.stop or tuple(defaults.get("stop") or ()),
            seed=params.seed if params.seed is not None else defaults.get("seed"),
            presence_penalty=(
                params.presence_penalty
                if params.presence_penalty is not None
                else defaults.get("presence_penalty")
            ),
            frequency_penalty=(
                params.frequency_penalty
                if params.frequency_penalty is not None
                else defaults.get("frequency_penalty")
            ),
            response_format=(
                params.response_format
                if params.response_format is not None
                else defaults.get("response_format")
            ),
            extra=extra,
        )
        return ChatRequest(
            messages=request.messages,
            model=request.model,
            params=merged,
            tools=request.tools,
            tool_choice=request.tool_choice,
            timeout=request.timeout,
            max_retries=request.max_retries,
            metadata=request.metadata,
        )

    @staticmethod
    def _invoke(kwargs: dict[str, Any]) -> Any:
        """调用 LiteLLM 同步接口。延迟导入，避免进程启动即加载 SDK。"""
        import litellm

        return litellm.completion(**kwargs)

    @staticmethod
    async def _ainvoke(kwargs: dict[str, Any]) -> Any:
        import litellm

        return await litellm.acompletion(**kwargs)

    @staticmethod
    async def _ainvoke_stream(kwargs: dict[str, Any]) -> Any:
        """异步流式调用。LiteLLM 的流式返回需先 await 再异步迭代。"""
        import litellm

        stream = await litellm.acompletion(**kwargs)
        async for chunk in stream:
            yield chunk

    @staticmethod
    def _sleep_before_retry(error: LLMError, attempt: int) -> None:
        """退避等待。上游给了 Retry-After 就按它来。"""
        delay = error.retry_after
        if delay is None:
            delay = min(MAX_RETRY_BACKOFF, 0.5 * (2 ** (attempt - 1)))
        time.sleep(min(delay, MAX_RETRY_BACKOFF))

    @staticmethod
    async def _asleep_before_retry(error: LLMError, attempt: int) -> None:
        import asyncio

        delay = error.retry_after
        if delay is None:
            delay = min(MAX_RETRY_BACKOFF, 0.5 * (2 ** (attempt - 1)))
        await asyncio.sleep(min(delay, MAX_RETRY_BACKOFF))

    # ------------------------------------------------------------------ 日志

    def _log_success(
        self,
        request_id: str,
        config: ModelConfig,
        request: ChatRequest,
        started: float,
        response: ChatResponse,
        attempt: int,
    ) -> None:
        logger.info(
            "llm call ok request_id=%s model=%s provider=%s attempts=%s "
            "elapsed_ms=%s prompt_tokens=%s completion_tokens=%s tool_calls=%s",
            request_id,
            config.name,
            config.provider,
            attempt,
            int((time.perf_counter() - started) * 1000),
            response.usage.prompt_tokens,
            response.usage.completion_tokens,
            len(response.tool_calls),
        )

    def _log_failure(
        self,
        request_id: str,
        config: ModelConfig,
        request: ChatRequest,
        started: float,
        error: LLMError,
        attempt: int,
    ) -> None:
        logger.error(
            "llm call failed request_id=%s model=%s provider=%s attempts=%s "
            "elapsed_ms=%s code=%s retryable=%s message=%s",
            request_id,
            config.name,
            config.provider,
            attempt,
            int((time.perf_counter() - started) * 1000),
            error.code,
            error.retryable,
            error.message[:300],
        )

    def _log_stream_end(
        self,
        request_id: str,
        config: ModelConfig,
        request: ChatRequest,
        started: float,
    ) -> None:
        logger.info(
            "llm stream ended request_id=%s model=%s provider=%s elapsed_ms=%s",
            request_id,
            config.name,
            config.provider,
            int((time.perf_counter() - started) * 1000),
        )
