"""Anthropic 适配规则。

与 OpenAI 的差异：必须显式给最大输出令牌；温度上限为 1；不支持惩罚系数与种子；
工具选择方式用 any / tool 而不是 required。

端点：默认 ``https://api.anthropic.com``；模型清单在 ``/v1/models``，
认证头为 ``x-api-key``（不是 Bearer）。
"""

from __future__ import annotations

from typing import Any

from app.infrastructure.llm.adapters.base import (
    CAP_STREAM,
    CAP_TEXT,
    CAP_TOOLS,
    AdapterCapabilities,
    ProviderAdapter,
)
from app.infrastructure.llm.types import ChatRequest

# Anthropic 不传最大输出令牌会直接报错，这里给一个保守默认值。
DEFAULT_MAX_TOKENS = 4096


class AnthropicAdapter(ProviderAdapter):
    name = "anthropic"
    model_prefix = "anthropic/"
    capabilities = AdapterCapabilities(frozenset({CAP_TEXT, CAP_STREAM, CAP_TOOLS}))
    default_timeout = 90.0
    default_base_url = "https://api.anthropic.com"
    models_path = "/v1/models"
    models_auth_header = "x-api-key"
    models_auth_scheme = ""

    def map_params(self, request: ChatRequest, model: str = "") -> dict[str, Any]:
        kwargs = super().map_params(request, model)
        kwargs.pop("presence_penalty", None)
        kwargs.pop("frequency_penalty", None)
        kwargs.pop("seed", None)
        temperature = kwargs.get("temperature")
        if isinstance(temperature, (int, float)):
            kwargs["temperature"] = min(float(temperature), 1.0)
        kwargs["max_tokens"] = kwargs.get("max_tokens") or DEFAULT_MAX_TOKENS
        return kwargs

    def map_tool_choice(self, tool_choice: str | None) -> Any:
        if not tool_choice:
            return None
        if tool_choice == "required":
            return "any"
        if tool_choice.startswith("function:"):
            return {"type": "tool", "name": tool_choice.split(":", 1)[1]}
        return tool_choice
