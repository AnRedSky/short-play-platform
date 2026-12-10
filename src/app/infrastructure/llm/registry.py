"""模型注册表：配置驱动的模型登记、切换与热更新。

注册表是模型可用性的唯一入口：配置文件加载、运行时新增、停用、切换默认模型
都通过这里完成。业务侧只按模型名调用，不直接接触 LiteLLM 或厂商标识。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from app.infrastructure.llm.adapters import get_adapter
from app.infrastructure.llm.config import ModelConfig, parse_config_document, parse_model_config
from app.infrastructure.llm.errors import LLMNotConfiguredError

CONFIG_SUFFIXES = (".yaml", ".yml", ".json")


class ModelRegistry:
    """按模型名登记模型配置。线程安全，支持运行时增删改。"""

    def __init__(self, models: dict[str, ModelConfig] | None = None) -> None:
        self._models: dict[str, ModelConfig] = dict(models or {})
        self._default: str | None = None
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ 登记

    def register(self, config: ModelConfig, *, default: bool = False) -> ModelConfig:
        """登记或覆盖一个模型配置。"""
        if get_adapter(config.provider) is None:
            raise LLMNotConfiguredError(f"厂商 '{config.provider}' 没有适配规则")
        with self._lock:
            self._models[config.name] = config
            if default or self._default is None:
                self._default = config.name
        return config

    def register_many(self, configs: list[ModelConfig]) -> None:
        for config in configs:
            self.register(config)

    def unregister(self, name: str) -> None:
        """移除一个模型。移除当前默认模型时，默认模型顺延到其余首个。"""
        with self._lock:
            self._models.pop(name, None)
            if self._default == name:
                self._default = next(iter(self._models), None)

    def update(self, name: str, **changes: Any) -> ModelConfig:
        """局部更新模型配置，未指定的字段保持原值。"""
        with self._lock:
            current = self._models.get(name)
            if current is None:
                raise LLMNotConfiguredError(f"模型 '{name}' 未注册")
            payload = {
                "name": current.name,
                "provider": current.provider,
                "model": current.model,
                "api_key": current.api_key,
                "base_url": current.base_url,
                "api_version": current.api_version,
                "deployment": current.deployment,
                "timeout": current.timeout,
                "max_retries": current.max_retries,
                "retry_backoff": current.retry_backoff,
                "params": dict(current.params),
                "capabilities": sorted(current.capabilities),
                "enabled": current.enabled,
                "extra": dict(current.extra),
            }
            payload.update(changes)
            updated = parse_model_config(payload)
            self._models[name] = updated
            return updated

    # ------------------------------------------------------------------ 查询

    def get(self, name: str) -> ModelConfig:
        """按名称取模型配置。未登记或已停用时抛错。"""
        with self._lock:
            config = self._models.get(name)
        if config is None:
            raise LLMNotConfiguredError(f"模型 '{name}' 未在注册表中登记")
        if not config.enabled:
            raise LLMNotConfiguredError(f"模型 '{name}' 已停用")
        return config

    def list_models(self, *, enabled_only: bool = True) -> list[ModelConfig]:
        """列出已登记的模型。"""
        with self._lock:
            configs = list(self._models.values())
        return [item for item in configs if item.enabled] if enabled_only else configs

    def names(self, *, enabled_only: bool = True) -> list[str]:
        return [item.name for item in self.list_models(enabled_only=enabled_only)]

    def default_model(self) -> str:
        """当前默认模型名。"""
        with self._lock:
            if self._default and self._default in self._models:
                return self._default
            for config in self._models.values():
                if config.enabled:
                    return config.name
        raise LLMNotConfiguredError("注册表中没有可用模型")

    def set_default(self, name: str) -> None:
        """切换默认模型。"""
        self.get(name)
        with self._lock:
            self._default = name

    # ------------------------------------------------------------------ 装载

    def load_file(self, path: str | Path) -> list[ModelConfig]:
        """从配置文件加载模型配置，覆盖同名条目。"""
        file_path = Path(path)
        if not file_path.is_file():
            raise LLMNotConfiguredError(f"模型配置文件不存在：{file_path}")
        text = file_path.read_text(encoding="utf-8")
        if file_path.suffix.lower() == ".json":
            document = json.loads(text)
        else:
            document = yaml.safe_load(text)
        if not isinstance(document, dict):
            raise LLMNotConfiguredError(f"模型配置文件格式无效：{file_path}")
        configs = parse_config_document(document)
        default = str(document.get("default_model") or "").strip()
        with self._lock:
            for config in configs:
                self._models[config.name] = config
            if default:
                if default not in self._models:
                    raise LLMNotConfiguredError(f"默认模型 '{default}' 不在配置文件中")
                self._default = default
        return configs

    def reload_file(self, path: str | Path) -> list[ModelConfig]:
        """重新加载配置文件：先清空再装载，保证与文件完全一致。"""
        with self._lock:
            self._models.clear()
            self._default = None
        return self.load_file(path)

    def __len__(self) -> int:
        with self._lock:
            return len(self._models)

    def __contains__(self, name: object) -> bool:
        with self._lock:
            return name in self._models
