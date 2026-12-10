"""模块级注册表与客户端的装配入口。

配置文件路径来自环境变量 ``LLM_MODELS_CONFIG``：指向 YAML 或 JSON 文件，
里面登记所有可用模型。文件不存在时注册表为空，调用方按需自行登记模型。
"""

from __future__ import annotations

from functools import lru_cache

from app.config.settings import get_settings
from app.infrastructure.llm.client import LLMClient
from app.infrastructure.llm.registry import ModelRegistry


def build_registry() -> ModelRegistry:
    """按配置装配一个全新的注册表（测试与显式注入使用）。"""
    registry = ModelRegistry()
    path = get_settings().llm_models_config
    if path:
        registry.load_file(path)
    return registry


def build_client() -> LLMClient:
    """装配一个新的客户端。"""
    return LLMClient(build_registry())


@lru_cache
def get_registry() -> ModelRegistry:
    """进程级注册表。"""
    return build_registry()


@lru_cache
def get_client() -> LLMClient:
    """进程级客户端。"""
    return LLMClient(get_registry())


def reload_registry() -> ModelRegistry:
    """重新加载配置文件，使模型新增与切换立即生效。"""
    registry = get_registry()
    path = get_settings().llm_models_config
    if path:
        registry.reload_file(path)
    return registry
