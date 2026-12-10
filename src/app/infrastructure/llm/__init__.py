"""基于 LiteLLM 的统一模型接入模块。

用法::

    from app.infrastructure.llm import (
        ChatMessage, ChatRequest, GenerationParams, ModelRegistry, LLMClient,
    )

    registry = ModelRegistry()
    registry.load_file("config/llm_models.yaml")
    client = LLMClient(registry)
    response = client.complete(
        ChatRequest(
            messages=(ChatMessage(role="user", content="写一句台词"),),
            model="gpt-4o-mini",
            params=GenerationParams(temperature=0.7),
        )
    )
"""

from app.infrastructure.llm.client import LLMClient
from app.infrastructure.llm.config import ModelConfig, parse_config_document, parse_model_config
from app.infrastructure.llm.errors import (
    LLMAuthError,
    LLMConnectionError,
    LLMContentPolicyError,
    LLMContextWindowError,
    LLMError,
    LLMInvalidRequestError,
    LLMModelNotFoundError,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnsupportedFeatureError,
    LLMUpstreamError,
    build_error,
    translate_exception,
)
from app.infrastructure.llm.factory import build_client, build_registry, get_client, get_registry
from app.infrastructure.llm.registry import ModelRegistry
from app.infrastructure.llm.types import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    GenerationParams,
    StreamChunk,
    ToolCall,
    ToolSpec,
    Usage,
)

__all__ = [
    "ChatMessage",
    "ChatRequest",
    "ChatResponse",
    "GenerationParams",
    "LLMAuthError",
    "LLMClient",
    "LLMConnectionError",
    "LLMContentPolicyError",
    "LLMContextWindowError",
    "LLMError",
    "LLMInvalidRequestError",
    "LLMModelNotFoundError",
    "LLMNotConfiguredError",
    "LLMRateLimitError",
    "LLMTimeoutError",
    "LLMUnsupportedFeatureError",
    "LLMUpstreamError",
    "ModelConfig",
    "ModelRegistry",
    "StreamChunk",
    "ToolCall",
    "ToolSpec",
    "Usage",
    "build_client",
    "build_error",
    "build_registry",
    "get_client",
    "get_registry",
    "parse_config_document",
    "parse_model_config",
    "translate_exception",
]
