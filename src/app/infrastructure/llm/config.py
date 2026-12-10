"""模型配置对象与配置文件解析。

配置描述「一个可调用的模型实例」：厂商适配规则标识、上游模型名、
凭据来源、端点、超时、重试与默认参数。新增模型只改配置文件，不动代码。

密钥不写进配置文件：配置里只写环境变量名，运行时从环境读取。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from app.infrastructure.llm.adapters import get_adapter
from app.infrastructure.llm.errors import LLMNotConfiguredError

DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BACKOFF = 0.5


@dataclass(frozen=True, slots=True)
class ModelConfig:
    """一个模型的完整调用配置。"""

    name: str
    provider: str
    model: str
    api_key: str = ""
    base_url: str | None = None
    api_version: str | None = None
    deployment: str | None = None
    timeout: float = 60.0
    max_retries: int = DEFAULT_MAX_RETRIES
    retry_backoff: float = DEFAULT_RETRY_BACKOFF
    params: dict[str, Any] = field(default_factory=dict)
    capabilities: frozenset[str] = frozenset()
    enabled: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    def resolved_api_key(self) -> str:
        """读取运行时凭据。配置里只允许写环境变量名。"""
        if self.api_key:
            return self.api_key
        env_name = str(self.extra.get("api_key_env") or "").strip()
        return os.environ.get(env_name, "") if env_name else ""


def parse_model_config(payload: dict[str, Any]) -> ModelConfig:
    """从配置片段解析出一个模型配置。"""
    if not isinstance(payload, dict):
        raise LLMNotConfiguredError("模型配置必须是对象结构")
    name = str(payload.get("name") or "").strip()
    provider = str(payload.get("provider") or "").strip()
    model = str(payload.get("model") or "").strip()
    if not name:
        raise LLMNotConfiguredError("模型配置缺少 name 字段")
    if not provider:
        raise LLMNotConfiguredError(f"模型 '{name}' 缺少 provider 字段")
    if not model:
        raise LLMNotConfiguredError(f"模型 '{name}' 缺少 model 字段")
    adapter = get_adapter(provider)
    if adapter is None:
        raise LLMNotConfiguredError(f"模型 '{name}' 指定的厂商 '{provider}' 没有适配规则")
    params = payload.get("params")
    extra = payload.get("extra")
    capabilities = payload.get("capabilities")
    return ModelConfig(
        name=name,
        provider=provider,
        model=model,
        api_key=str(payload.get("api_key") or ""),
        base_url=(str(payload.get("base_url")).strip() or None)
        if payload.get("base_url")
        else None,
        api_version=(str(payload.get("api_version")).strip() or None)
        if payload.get("api_version")
        else None,
        deployment=(str(payload.get("deployment")).strip() or None)
        if payload.get("deployment")
        else None,
        timeout=float(payload.get("timeout") or adapter.default_timeout),
        max_retries=int(payload.get("max_retries", DEFAULT_MAX_RETRIES)),
        retry_backoff=float(payload.get("retry_backoff", DEFAULT_RETRY_BACKOFF)),
        params=dict(params) if isinstance(params, dict) else {},
        capabilities=frozenset(str(item) for item in capabilities)
        if isinstance(capabilities, list)
        else adapter.capabilities.capabilities,
        enabled=bool(payload.get("enabled", True)),
        extra=dict(extra) if isinstance(extra, dict) else {},
    )


def parse_config_document(document: dict[str, Any]) -> list[ModelConfig]:
    """解析整份模型配置文档，返回模型列表。"""
    if not isinstance(document, dict):
        raise LLMNotConfiguredError("模型配置文件根节点必须是对象")
    entries = document.get("models")
    if not isinstance(entries, list):
        raise LLMNotConfiguredError("模型配置文件缺少 models 列表")
    return [parse_model_config(item) for item in entries if isinstance(item, dict)]
