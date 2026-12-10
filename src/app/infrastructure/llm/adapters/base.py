"""厂商适配规则的公共契约。

新增一家厂商只需实现一个适配类并在 ``ADAPTERS`` 里登记：适配类负责
「模型标识拼装、参数映射、工具选择映射、响应归一」四件事，其余流程
（重试、超时、日志）由客户端统一处理，厂商差异不再散落到调用方。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.infrastructure.llm.types import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    GenerationParams,
    StreamChunk,
    ToolCall,
    Usage,
)

# 能力标识：注册表按能力过滤可用模型。
CAP_TEXT = "text"
CAP_STREAM = "stream"
CAP_TOOLS = "tools"
CAP_VISION = "vision"


@dataclass(frozen=True, slots=True)
class AdapterCapabilities:
    """适配器声明的模型能力集合。"""

    capabilities: frozenset[str] = frozenset({CAP_TEXT})

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities


class ProviderAdapter:
    """厂商适配规则基类。子类覆盖需要差异化的方法即可。"""

    #: 适配规则标识，配置文件里的 provider 字段用它匹配。
    name: str = ""
    #: 适配规则声明的能力。
    capabilities: AdapterCapabilities = AdapterCapabilities()
    #: 构造 LiteLLM 模型标识的前缀，例如 ``openai/``。
    model_prefix: str = ""
    #: 该厂商的默认超时（秒）。
    default_timeout: float = 60.0
    #: 该厂商的默认端点。留空表示由 LiteLLM 按厂商默认地址寻址。
    default_base_url: str = ""
    #: 读取上游模型清单的相对路径。留空表示该厂商不提供清单接口。
    models_path: str = "/models"
    #: 读取模型清单时使用的认证头。Bearer 为默认值。
    models_auth_header: str = "Authorization"
    #: 读取模型清单时的认证前缀。Bearer 为默认值。
    models_auth_scheme: str = "Bearer"

    # ------------------------------------------------------------------ 标识

    def build_model_string(self, model: str, deployment: str | None = None) -> str:
        """拼装 LiteLLM 使用的模型标识。

        默认形如 ``<前缀><模型名>``；Azure 这类按部署名寻址的厂商用覆盖实现。
        """
        target = deployment or model
        return f"{self.model_prefix}{target}"

    def models_url(self, base_url: str | None) -> str:
        """拼装上游模型清单地址。

        清单端点各厂商不同（OpenAI 兼容为 ``/models``、Anthropic 为 ``/v1/models``、
        Azure 为 ``/openai/models?api-version=``），由适配规则各自声明。
        """
        if not self.models_path:
            return ""
        base = (base_url or self.default_base_url).rstrip("/")
        if not base:
            return ""
        return f"{base}{self.models_path}"

    def models_headers(self, api_key: str) -> dict[str, str]:
        """读取模型清单时的认证头。"""
        if not api_key:
            return {}
        scheme = self.models_auth_scheme.strip()
        value = f"{scheme} {api_key}".strip() if scheme else api_key
        return {self.models_auth_header: value}

    # ------------------------------------------------------------------ 参数

    def map_params(self, request: ChatRequest, model: str = "") -> dict[str, Any]:
        """把统一参数映射成 LiteLLM 调用参数。

        ``model`` 是上游模型标识，部分厂商的参数口径按模型系列不同，
        因此映射时必须知道具体模型。
        """
        params = request.params
        kwargs: dict[str, Any] = {}
        if params.temperature is not None:
            kwargs["temperature"] = params.temperature
        if params.top_p is not None:
            kwargs["top_p"] = params.top_p
        if params.max_tokens is not None:
            kwargs["max_tokens"] = params.max_tokens
        if params.stop:
            kwargs["stop"] = list(params.stop)
        if params.seed is not None:
            kwargs["seed"] = params.seed
        if params.presence_penalty is not None:
            kwargs["presence_penalty"] = params.presence_penalty
        if params.frequency_penalty is not None:
            kwargs["frequency_penalty"] = params.frequency_penalty
        if params.response_format:
            kwargs["response_format"] = {"type": params.response_format}
        kwargs.update(self.map_extra(params.extra))
        return kwargs

    def map_extra(self, extra: dict[str, Any]) -> dict[str, Any]:
        """把扩展参数映射成上游调用参数。

        扩展参数默认不外发：它们多数是给适配规则看的内部提示（例如关闭思考输出），
        原样传给上游会被当成未知参数报错。需要外发的由适配规则显式声明。
        """
        return {}

    def map_tool_choice(self, tool_choice: str | None) -> Any:
        """把统一的工具选择方式映射成厂商口径。"""
        return tool_choice

    def map_messages(self, request: ChatRequest) -> list[dict[str, Any]]:
        """把统一消息转成上游消息数组。"""
        return [message.to_payload() for message in request.messages]

    def map_tools(self, request: ChatRequest) -> list[dict[str, Any]]:
        """把工具声明转成上游工具数组。"""
        return [tool.to_payload() for tool in request.tools]

    def build_chat_body(
        self, prompt: str, params: GenerationParams, model: str = ""
    ) -> dict[str, Any]:
        """构造上游聊天请求体。

        走 SDK 的调用方不需要它（SDK 自己拼请求体）；直连 HTTP 的调用方
        用它，保证「平台参数到上游参数」的映射只有这一份实现。
        """
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
        }
        request = ChatRequest(
            messages=(ChatMessage("user", prompt),),
            model=model or "unknown",
            params=params,
        )
        body.update(self.map_params(request, model))
        return body

    def extra_kwargs(self, request: ChatRequest) -> dict[str, Any]:
        """厂商专属的附加参数。不支持的参数由子类在此丢弃。"""
        return {}

    @staticmethod
    def control_kwargs() -> dict[str, Any]:
        """传给 LiteLLM 的调用控制项。

        重试由本模块统一负责（可重试错误判定与退避策略都在客户端层），
        因此关闭 SDK 自带的内部重试，避免两层重试叠加导致尝试次数翻倍。
        """
        return {"num_retries": 0}

    # ------------------------------------------------------------------ 响应

    def normalize_response(self, raw: Any, model: str = "") -> ChatResponse:
        """把上游响应归一成统一结果。"""
        if raw is None:
            return ChatResponse(model=model)
        try:
            choice = raw.choices[0]
        except (AttributeError, IndexError, KeyError, TypeError):
            return ChatResponse(model=model)
        message = getattr(choice, "message", None)
        text = str(getattr(message, "content", "") or "")
        tool_calls = self._normalize_tool_calls(getattr(message, "tool_calls", None))
        finish_reason = str(getattr(choice, "finish_reason", "") or "")
        usage = Usage.from_payload(getattr(raw, "usage", None))
        return ChatResponse(
            text=text,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=usage,
            model=model or str(getattr(raw, "model", "") or ""),
            raw=raw,
        )

    def normalize_chunk(self, raw: Any, model: str = "") -> StreamChunk:
        """把流式帧归一成统一增量。"""
        if raw is None:
            return StreamChunk(model=model)
        try:
            choice = raw.choices[0]
        except (AttributeError, IndexError, KeyError, TypeError):
            return StreamChunk(model=model)
        delta = getattr(choice, "delta", None)
        text = str(getattr(delta, "content", "") or "")
        tool_calls = self._normalize_tool_calls(getattr(delta, "tool_calls", None))
        finish_reason = str(getattr(choice, "finish_reason", "") or "")
        usage = getattr(raw, "usage", None)
        return StreamChunk(
            text=text,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
            usage=Usage.from_payload(usage) if usage else None,
            model=model,
        )

    @staticmethod
    def _normalize_tool_calls(raw_calls: Any) -> tuple[ToolCall, ...]:
        """归一工具调用列表，参数统一解析成字典。"""
        if not raw_calls:
            return ()
        calls: list[ToolCall] = []
        for item in raw_calls:
            function = getattr(item, "function", None)
            name = str(getattr(function, "name", "") or "")
            raw_arguments = getattr(function, "arguments", "") or ""
            if isinstance(raw_arguments, dict):
                arguments = dict(raw_arguments)
                raw_text = json.dumps(raw_arguments, ensure_ascii=False)
            else:
                raw_text = str(raw_arguments)
                try:
                    parsed = json.loads(raw_text)
                    arguments = parsed if isinstance(parsed, dict) else {"value": parsed}
                except (ValueError, TypeError):
                    arguments = {}
            calls.append(
                ToolCall(
                    id=str(getattr(item, "id", "") or ""),
                    name=name,
                    arguments=arguments,
                    raw_arguments=raw_text,
                )
            )
        return tuple(calls)
