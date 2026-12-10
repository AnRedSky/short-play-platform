"""Azure OpenAI 适配规则。

与 OpenAI 的差异：模型标识是部署名而非模型名；必须带接口版本；
推理系列模型用 ``max_completion_tokens`` 而不是 ``max_tokens``。

端点：资源根地址，例如 ``https://<资源名>.openai.azure.com``；
模型清单在 ``/openai/models?api-version=``，认证头为 ``api-key``（不带前缀）。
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

# 推理系列模型不接受 max_tokens，必须换成 max_completion_tokens。
COMPLETION_TOKEN_MODELS = ("o1", "o3", "o4", "gpt-5")

# Azure 缺省接口版本：与官方文档示例一致。
DEFAULT_API_VERSION = "2024-06-01"


def uses_completion_tokens(model: str) -> bool:
    """判断模型是否属于必须用 ``max_completion_tokens`` 的系列。"""
    name = (model or "").lower()
    return any(name.startswith(prefix) for prefix in COMPLETION_TOKEN_MODELS)


class AzureAdapter(ProviderAdapter):
    name = "azure"
    model_prefix = "azure/"
    capabilities = AdapterCapabilities(frozenset({CAP_TEXT, CAP_STREAM, CAP_TOOLS}))
    default_timeout = 90.0
    models_auth_header = "api-key"
    models_auth_scheme = ""

    def build_model_string(self, model: str, deployment: str | None = None) -> str:
        """Azure 按部署寻址，部署名缺省时退回模型名。"""
        return f"{self.model_prefix}{deployment or model}"

    def models_url(self, base_url: str | None) -> str:
        """Azure 的清单端点必须带接口版本参数。"""
        base = (base_url or "").rstrip("/")
        if not base or not self.models_path:
            return ""
        return f"{base}{self.models_path}"

    def map_params(self, request: ChatRequest, model: str = "") -> dict[str, Any]:
        kwargs = super().map_params(request, model)
        max_tokens = kwargs.pop("max_tokens", None)
        if max_tokens is not None:
            key = "max_completion_tokens" if uses_completion_tokens(model) else "max_tokens"
            kwargs[key] = max_tokens
        if uses_completion_tokens(model):
            kwargs.pop("presence_penalty", None)
            kwargs.pop("frequency_penalty", None)
        return kwargs
