"""上游模型清单发现。

各厂商的清单端点与认证方式不同，由适配规则声明（``models_url`` 与
``models_headers``）；这里负责发起请求并把响应里的模型标识抽出来。

清单接口是「读」操作：失败只影响登记流程，不影响既有模型调用。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from app.infrastructure.llm.adapters import get_adapter
from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.errors import LLMError, build_error

# 响应体大小上限，避免异常大的响应拖垮进程。
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
# 单次发现请求的超时（秒）。
DISCOVERY_TIMEOUT = 20.0


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    """一次清单发现的结果。"""

    models: tuple[str, ...] = ()
    detail: str = ""
    error: LLMError | None = None
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def succeeded(self) -> bool:
        return self.error is None


def _extract_model_ids(payload: Any) -> list[str]:
    """从清单响应里抽出模型标识。

    各厂商响应结构不同（OpenAI 兼容用 ``data[].id``、Anthropic 用 ``data[].id``、
    Azure 用 ``data[].id``），这里兼容常见的几种字段名。
    """
    if not isinstance(payload, dict):
        return []
    rows = payload.get("data")
    if not isinstance(rows, list):
        rows = payload.get("models")
    if not isinstance(rows, list):
        return []
    found: list[str] = []
    for row in rows:
        if isinstance(row, str):
            identifier = row
        elif isinstance(row, dict):
            identifier = str(row.get("id") or row.get("name") or row.get("model") or "")
        else:
            continue
        identifier = identifier.strip()
        if identifier and identifier not in found:
            found.append(identifier)
    return found


def discover_models(
    config: ModelConfig,
    *,
    client: httpx.Client | None = None,
) -> DiscoveryResult:
    """拉取上游可用模型清单。

    返回的模型标识是上游原样值（不含 LiteLLM 前缀），由调用方决定如何登记。
    """
    adapter = get_adapter(config.provider)
    if adapter is None:
        return DiscoveryResult(error=build_error(LLMError("没有适配规则")))
    url = adapter.models_url(config.base_url)
    if not url:
        return DiscoveryResult(
            detail=f"厂商 '{config.provider}' 不提供模型清单接口，请手工登记模型"
        )
    api_key = config.resolved_api_key()
    headers = {"Accept": "application/json", "User-Agent": "short-play-platform"}
    headers.update(adapter.models_headers(api_key))
    try:
        if client is not None:
            response = client.get(url, headers=headers, timeout=DISCOVERY_TIMEOUT)
        else:
            with httpx.Client() as own:
                response = own.get(url, headers=headers, timeout=DISCOVERY_TIMEOUT)
    except httpx.HTTPError as error:
        return DiscoveryResult(
            detail=f"读取上游模型清单失败：{type(error).__name__}",
            error=build_error(error, provider=config.provider, model=config.model),
        )
    if response.status_code >= 400:
        snippet = response.text.strip()[:200]
        return DiscoveryResult(
            detail=f"上游返回 HTTP {response.status_code} {snippet}".strip(),
            error=build_error(
                httpx.HTTPStatusError(
                    f"HTTP {response.status_code}", request=response.request, response=response
                ),
                provider=config.provider,
                model=config.model,
            ),
        )
    if len(response.content) > MAX_RESPONSE_BYTES:
        return DiscoveryResult(
            detail="上游模型清单响应体超出大小限制",
            error=build_error(
                LLMError("响应体过大"),
                provider=config.provider,
                model=config.model,
            ),
        )
    try:
        payload = response.json()
    except ValueError:
        return DiscoveryResult(
            detail="上游模型清单不是合法 JSON",
            error=build_error(
                LLMError("响应不是合法 JSON"),
                provider=config.provider,
                model=config.model,
            ),
        )
    models = tuple(_extract_model_ids(payload))
    detail = f"共 {len(models)} 个可用模型" if models else "上游未返回可用模型"
    return DiscoveryResult(models=models, detail=detail)
