"""OpenAI 适配规则。

OpenAI 是基线口径：温度、惩罚系数、种子、工具调用都是原生支持的，
其余厂商的规则以本类为参照做删减。

端点：默认 ``https://api.openai.com/v1``；模型清单在 ``/models``。
"""

from __future__ import annotations

from app.infrastructure.llm.adapters.base import (
    CAP_STREAM,
    CAP_TEXT,
    CAP_TOOLS,
    AdapterCapabilities,
    ProviderAdapter,
)


class OpenAIAdapter(ProviderAdapter):
    name = "openai"
    model_prefix = "openai/"
    capabilities = AdapterCapabilities(frozenset({CAP_TEXT, CAP_STREAM, CAP_TOOLS}))
    default_base_url = "https://api.openai.com/v1"
    models_path = "/models"
