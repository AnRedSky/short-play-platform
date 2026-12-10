"""通义千问（DashScope）适配规则。

与 OpenAI 的差异：温度取值范围是 0 到 2；思考型模型要显式关闭思考输出，
否则正文会被思考内容挤掉。

端点：默认百炼 OpenAI 兼容地址 ``https://dashscope.aliyuncs.com/compatible-mode/v1``。
百炼的模型清单走原生接口 ``/api/v1/models``，与兼容地址不同源，
因此这里只声明兼容地址下的相对路径，清单接口交由调用方按需覆盖。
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

# 思考型模型前缀：这些模型默认先输出思考过程。
THINKING_MODEL_PREFIXES = ("qwen3", "qwen-max", "qwq")


def is_thinking_model(model: str) -> bool:
    """判断模型是否属于默认带思考输出的系列。"""
    name = (model or "").lower()
    return any(name.startswith(prefix) for prefix in THINKING_MODEL_PREFIXES)


class QwenAdapter(ProviderAdapter):
    name = "dashscope"
    model_prefix = "dashscope/"
    capabilities = AdapterCapabilities(frozenset({CAP_TEXT, CAP_STREAM, CAP_TOOLS}))
    default_timeout = 90.0
    default_base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    def map_params(self, request: ChatRequest, model: str = "") -> dict[str, Any]:
        kwargs = super().map_params(request, model)
        temperature = kwargs.get("temperature")
        if isinstance(temperature, (int, float)):
            kwargs["temperature"] = min(max(float(temperature), 0.0), 2.0)
        # 思考型模型默认输出思考内容：只在调用方明确要求时才关闭。
        disable_thinking = bool(request.params.extra.get("disable_thinking"))
        if disable_thinking and is_thinking_model(model):
            extra_body = dict(kwargs.get("extra_body") or {})
            extra_body["enable_thinking"] = False
            kwargs["extra_body"] = extra_body
        return kwargs

    def map_extra(self, extra: dict[str, Any]) -> dict[str, Any]:
        """关闭思考输出通过 ``extra_body`` 传给百炼，不作为顶层参数外发。"""
        return {}
