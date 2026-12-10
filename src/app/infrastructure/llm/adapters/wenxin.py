"""文心一言（千帆）适配规则。

文心一言没有独立 SDK 适配，走千帆官方 OpenAI 兼容端点，因此模型标识沿用
``openai/`` 前缀；差异集中在参数口径：温度上限为 1，不支持惩罚系数与种子。

端点：默认 ``https://qianfan.baidubce.com/v2``；模型清单在 ``/models``，
认证用 ``Authorization: Bearer``（千帆兼容接口的取值方式）。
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


class WenxinAdapter(ProviderAdapter):
    name = "wenxin"
    model_prefix = "openai/"
    capabilities = AdapterCapabilities(frozenset({CAP_TEXT, CAP_STREAM, CAP_TOOLS}))
    default_timeout = 90.0
    default_base_url = "https://qianfan.baidubce.com/v2"
    models_path = "/models"

    def map_params(self, request: ChatRequest, model: str = "") -> dict[str, Any]:
        kwargs = super().map_params(request, model)
        temperature = kwargs.get("temperature")
        if isinstance(temperature, (int, float)):
            kwargs["temperature"] = min(max(float(temperature), 0.0), 1.0)
        kwargs.pop("presence_penalty", None)
        kwargs.pop("frequency_penalty", None)
        kwargs.pop("seed", None)
        return kwargs
