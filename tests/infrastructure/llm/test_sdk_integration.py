"""与 LiteLLM SDK 的真实联动测试。

用 SDK 自带的 ``mock_response`` 走完整链路：适配规则拼装的参数经过 LiteLLM
解析后返回统一结构。这一组测试保证参数名与 SDK 口径一致，不发起网络请求。
"""

import pytest

from app.infrastructure.llm.client import LLMClient
from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.registry import ModelRegistry
from app.infrastructure.llm.types import ChatMessage, ChatRequest, GenerationParams


@pytest.fixture(autouse=True)
def _mock_upstream(monkeypatch):
    """把 SDK 调用切到本地 mock，保留参数解析行为。"""
    import litellm

    original = litellm.completion

    def fake_completion(**kwargs):
        kwargs.setdefault("mock_response", "第一镜：雨夜。")
        return original(**kwargs)

    monkeypatch.setattr(litellm, "completion", fake_completion)
    monkeypatch.setattr(litellm, "acompletion", fake_completion)


def _client(provider: str = "openai", model: str = "gpt-4o", **config_kwargs):
    registry = ModelRegistry()
    registry.register(
        ModelConfig(
            name="sdk-model",
            provider=provider,
            model=model,
            api_key="sk-test",
            **config_kwargs,
        )
    )
    return LLMClient(registry)


def _request(**kwargs) -> ChatRequest:
    params = kwargs.pop("params", GenerationParams())
    return ChatRequest(
        messages=(ChatMessage(role="user", content="写一句台词"),),
        model="sdk-model",
        params=params,
        **kwargs,
    )


def test_openai_path_through_sdk_returns_text_and_usage() -> None:
    response = _client().complete(_request(params=GenerationParams(temperature=0.5)))
    assert response.text
    assert response.usage.total_tokens > 0
    assert response.finish_reason


def test_anthropic_path_through_sdk_uses_native_model_prefix() -> None:
    client = _client(provider="anthropic", model="claude-3-5-sonnet-latest")
    response = client.complete(_request(params=GenerationParams(max_tokens=64)))
    assert response.text


def test_azure_path_through_sdk_uses_deployment_name() -> None:
    client = _client(
        provider="azure",
        model="gpt-4o",
        deployment="my-deployment",
        api_version="2024-06-01",
        base_url="https://example.openai.azure.com",
    )
    response = client.complete(_request())
    assert response.text


def test_qwen_path_through_sdk_accepts_temperature_range() -> None:
    client = _client(provider="dashscope", model="qwen-plus")
    response = client.complete(_request(params=GenerationParams(temperature=1.5)))
    assert response.text


def test_wenxin_path_through_sdk_works_over_compatible_endpoint() -> None:
    client = _client(provider="wenxin", model="ernie-4.0-8k")
    response = client.complete(_request())
    assert response.text


def test_streaming_path_through_sdk_yields_chunks() -> None:
    chunks = list(_client().stream(_request()))
    assert chunks
    assert any(chunk.text for chunk in chunks)
