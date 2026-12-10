"""统一客户端测试：文本、流式、函数调用、重试、超时、日志。"""

import logging

import pytest

import app.infrastructure.llm.client as client_module
from app.infrastructure.llm.adapters import register_adapter
from app.infrastructure.llm.adapters.base import AdapterCapabilities, ProviderAdapter
from app.infrastructure.llm.client import LLMClient
from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.errors import (
    ERROR_AUTH,
    ERROR_RATE_LIMIT,
    LLMError,
    LLMRateLimitError,
)
from app.infrastructure.llm.registry import ModelRegistry
from app.infrastructure.llm.types import ChatMessage, ChatRequest, GenerationParams, ToolSpec


class _Function:
    def __init__(self, name: str, arguments: str) -> None:
        self.name = name
        self.arguments = arguments


class _ToolCall:
    def __init__(self, call_id: str, name: str, arguments: str) -> None:
        self.id = call_id
        self.function = _Function(name, arguments)


class _Message:
    def __init__(self, content: str, tool_calls: list | None = None) -> None:
        self.content = content
        self.tool_calls = tool_calls or []


class _Choice:
    def __init__(self, message: _Message, finish_reason: str = "stop") -> None:
        self.message = message
        self.finish_reason = finish_reason


class _Delta:
    def __init__(self, content: str) -> None:
        self.content = content


class _StreamChoice:
    def __init__(self, delta: _Delta, finish_reason: str = "") -> None:
        self.delta = delta
        self.finish_reason = finish_reason


class _Raw:
    def __init__(self, choices: list, usage: dict | None = None, model: str = "gpt-4o") -> None:
        self.choices = choices
        self.usage = usage
        self.model = model


def _registry(**overrides) -> ModelRegistry:
    config = ModelConfig(
        name=overrides.pop("name", "test-model"),
        provider=overrides.pop("provider", "openai"),
        model=overrides.pop("model", "gpt-4o"),
        api_key=overrides.pop("api_key", "sk-test"),
        timeout=overrides.pop("timeout", 30.0),
        max_retries=overrides.pop("max_retries", 2),
        **overrides,
    )
    registry = ModelRegistry()
    registry.register(config)
    return registry


def _request(**kwargs) -> ChatRequest:
    params = kwargs.pop("params", GenerationParams())
    tools = kwargs.pop("tools", ())
    tool_choice = kwargs.pop("tool_choice", None)
    metadata = kwargs.pop("metadata", {})
    return ChatRequest(
        messages=(ChatMessage(role="user", content="写一句台词"),),
        model=kwargs.pop("model", "test-model"),
        params=params,
        tools=tools,
        tool_choice=tool_choice,
        metadata=metadata,
        **kwargs,
    )


def test_text_generation_returns_unified_response(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw(
            [_Choice(_Message("第一镜：雨夜。"))],
            usage={"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
        )

    monkeypatch.setattr("litellm.completion", fake_completion)
    response = LLMClient(_registry()).complete(_request())
    assert response.text == "第一镜：雨夜。"
    assert response.usage.prompt_tokens == 30
    assert response.usage.completion_tokens == 10
    assert response.finish_reason == "stop"


def test_request_carries_credentials_endpoint_and_timeout(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    registry = _registry(
        name="azure-model",
        provider="azure",
        model="gpt-4o",
        api_key="",
        base_url="https://example.openai.azure.com",
        api_version="2024-06-01",
        deployment="my-deployment",
        timeout=45.0,
    )
    LLMClient(registry).complete(_request(model="azure-model"))
    assert captured["model"] == "azure/my-deployment"
    assert captured["base_url"] == "https://example.openai.azure.com"
    assert captured["api_version"] == "2024-06-01"
    assert captured["timeout"] == 45.0


def test_api_key_comes_from_environment_not_hardcoded(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    monkeypatch.setenv("TEST_LLM_KEY", "sk-from-env")
    registry = _registry(api_key="", extra={"api_key_env": "TEST_LLM_KEY"})
    LLMClient(registry).complete(_request())
    assert captured["api_key"] == "sk-from-env"


def test_function_call_arguments_are_parsed(monkeypatch) -> None:
    def fake_completion(**kwargs):
        call = _ToolCall("call_1", "search", '{"query":"雨夜"}')
        return _Raw([_Choice(_Message("", [call]), "tool_calls")])

    monkeypatch.setattr("litellm.completion", fake_completion)
    tool = ToolSpec(name="search", description="检索", parameters={"type": "object"})
    response = LLMClient(_registry()).complete_with_tools(
        _request(tools=(tool,), tool_choice="auto")
    )
    assert response.has_tool_calls
    assert response.tool_calls[0].name == "search"
    assert response.tool_calls[0].arguments == {"query": "雨夜"}


def test_function_call_requires_declared_tools() -> None:
    with pytest.raises(LLMError) as error:
        LLMClient(_registry()).complete_with_tools(_request())
    assert error.value.code == "LLM_NOT_CONFIGURED"


def test_streaming_yields_unified_chunks(monkeypatch) -> None:
    def fake_completion(**kwargs):
        assert kwargs["stream"] is True
        return iter(
            [
                _Raw([_StreamChoice(_Delta("第一段"))]),
                _Raw([_StreamChoice(_Delta("第二段"))]),
            ]
        )

    monkeypatch.setattr("litellm.completion", fake_completion)
    chunks = list(LLMClient(_registry()).stream(_request()))
    assert [chunk.text for chunk in chunks] == ["第一段", "第二段"]


def test_streaming_rejects_model_without_stream_capability() -> None:
    class _NoStreamAdapter(ProviderAdapter):
        name = "no-stream"
        model_prefix = "openai/"
        capabilities = AdapterCapabilities(frozenset({"text"}))

    register_adapter(_NoStreamAdapter())
    registry = _registry(name="no-stream", provider="no-stream")
    with pytest.raises(LLMError) as error:
        list(LLMClient(registry).stream(_request(model="no-stream")))
    assert error.value.code == "LLM_NOT_CONFIGURED"


def test_rate_limit_is_retried_then_succeeds(monkeypatch) -> None:
    attempts: list[int] = []

    class _RateLimit(Exception):
        status_code = 429

    def fake_completion(**kwargs):
        attempts.append(1)
        if len(attempts) < 3:
            raise _RateLimit("rate limited")
        return _Raw([_Choice(_Message("成功"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    monkeypatch.setattr(client_module.time, "sleep", lambda seconds: None)
    response = LLMClient(_registry()).complete(_request())
    assert response.text == "成功"
    assert len(attempts) == 3


def test_retry_gives_up_after_max_attempts(monkeypatch) -> None:
    attempts: list[int] = []

    class _RateLimit(Exception):
        status_code = 429

    def fake_completion(**kwargs):
        attempts.append(1)
        raise _RateLimit("rate limited")

    monkeypatch.setattr("litellm.completion", fake_completion)
    monkeypatch.setattr(client_module.time, "sleep", lambda seconds: None)
    with pytest.raises(LLMRateLimitError) as error:
        LLMClient(_registry(max_retries=2)).complete(_request())
    assert error.value.code == ERROR_RATE_LIMIT
    assert error.value.retryable is True
    assert len(attempts) == 3


def test_auth_failure_is_not_retried(monkeypatch) -> None:
    attempts: list[int] = []

    class _Auth(Exception):
        status_code = 401

    def fake_completion(**kwargs):
        attempts.append(1)
        raise _Auth("bad key")

    monkeypatch.setattr("litellm.completion", fake_completion)
    with pytest.raises(LLMError) as error:
        LLMClient(_registry()).complete(_request())
    assert error.value.code == ERROR_AUTH
    assert error.value.retryable is False
    assert len(attempts) == 1


def test_request_level_retry_override_wins(monkeypatch) -> None:
    attempts: list[int] = []

    class _RateLimit(Exception):
        status_code = 429

    def fake_completion(**kwargs):
        attempts.append(1)
        raise _RateLimit("rate limited")

    monkeypatch.setattr("litellm.completion", fake_completion)
    monkeypatch.setattr(client_module.time, "sleep", lambda seconds: None)
    with pytest.raises(LLMRateLimitError):
        LLMClient(_registry(max_retries=5)).complete(_request(max_retries=0))
    assert len(attempts) == 1


def test_config_params_act_as_defaults_and_request_overrides(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    registry = _registry(params={"temperature": 0.3, "max_tokens": 100})
    client = LLMClient(registry)
    client.complete(_request())
    assert captured["temperature"] == 0.3
    assert captured["max_tokens"] == 100
    client.complete(_request(params=GenerationParams(temperature=0.9)))
    assert captured["temperature"] == 0.9
    assert captured["max_tokens"] == 100


def test_sdk_internal_retry_is_disabled(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    LLMClient(_registry()).complete(_request())
    assert captured["num_retries"] == 0


def test_unknown_model_is_rejected_before_any_call(monkeypatch) -> None:
    def fake_completion(**kwargs):  # pragma: no cover - must not run
        raise AssertionError("unknown model must not reach upstream")

    monkeypatch.setattr("litellm.completion", fake_completion)
    with pytest.raises(LLMError) as error:
        LLMClient(_registry()).complete(_request(model="missing"))
    assert error.value.code == "LLM_NOT_CONFIGURED"


def test_call_log_records_model_latency_and_usage(monkeypatch, caplog) -> None:
    def fake_completion(**kwargs):
        return _Raw(
            [_Choice(_Message("正文"))],
            usage={"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
        )

    monkeypatch.setattr("litellm.completion", fake_completion)
    # 用 set_level 而非 at_level：后者只改目标 logger 的级别，根 logger 被别处
    # 调高时记录会在传播链上被截断，这条断言就会时好时坏。
    caplog.set_level(logging.INFO, logger="app.infrastructure.llm")
    LLMClient(_registry()).complete(_request(metadata={"request_id": "req-42"}))
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "req-42" in text
    assert "prompt_tokens=12" in text
    assert "completion_tokens=4" in text


def test_call_log_never_contains_credentials(monkeypatch, caplog) -> None:
    def fake_completion(**kwargs):
        return _Raw([_Choice(_Message("正文"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    caplog.set_level(logging.DEBUG, logger="app.infrastructure.llm")
    LLMClient(_registry(api_key="sk-super-secret")).complete(_request())
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "sk-super-secret" not in text


def test_empty_messages_are_rejected() -> None:
    with pytest.raises(ValueError, match="至少要有一条消息"):
        ChatRequest(messages=(), model="m")


def test_blank_model_is_rejected() -> None:
    with pytest.raises(ValueError, match="必须指定模型"):
        ChatRequest(messages=(ChatMessage(role="user", content="x"),), model="  ")


def test_unknown_role_is_rejected() -> None:
    with pytest.raises(ValueError, match="未知的消息角色"):
        ChatMessage(role="robot", content="x")
