"""厂商适配规则登记表。

新增厂商接入只需两步：实现一个 ``ProviderAdapter`` 子类，在 ``ADAPTERS``
登记它的标识。客户端与注册表只依赖这张表，不认识具体厂商。
"""

from __future__ import annotations

from app.infrastructure.llm.adapters.anthropic import AnthropicAdapter
from app.infrastructure.llm.adapters.azure import AzureAdapter
from app.infrastructure.llm.adapters.base import ProviderAdapter
from app.infrastructure.llm.adapters.openai import OpenAIAdapter
from app.infrastructure.llm.adapters.qwen import QwenAdapter
from app.infrastructure.llm.adapters.wenxin import WenxinAdapter

ADAPTERS: dict[str, ProviderAdapter] = {
    adapter.name: adapter
    for adapter in (
        OpenAIAdapter(),
        AnthropicAdapter(),
        AzureAdapter(),
        QwenAdapter(),
        WenxinAdapter(),
    )
}


def register_adapter(adapter: ProviderAdapter) -> None:
    """登记新的适配规则。同名覆盖用于测试与私有厂商定制。"""
    ADAPTERS[adapter.name] = adapter


def get_adapter(name: str) -> ProviderAdapter | None:
    """按标识取适配规则，未登记时返回 None。"""
    return ADAPTERS.get(name)


__all__ = [
    "ADAPTERS",
    "AnthropicAdapter",
    "AzureAdapter",
    "OpenAIAdapter",
    "ProviderAdapter",
    "QwenAdapter",
    "WenxinAdapter",
    "get_adapter",
    "register_adapter",
]
