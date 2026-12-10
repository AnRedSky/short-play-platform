"""LiteLLM 供应商适配器测试：平台协议与模块协议之间的翻译。

覆盖：参数映射、模型标识拼装、工具与思考参数、错误归一、能力拒绝。
"""

import pytest

from app.infrastructure.llm.errors import (
    LLMAuthError,
    LLMContextWindowError,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUpstreamError,
)
from app.infrastructure.providers.base import Capability, GenerationRequest
from app.infrastructure.providers.litellm_provider import (
    LiteLLMProvider,
    LiteLLMProviderConfig,
)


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


class _Raw:
    def __init__(self, choices: list, usage: dict | None = None, model: str = "gpt-4o") -> None:
        self.choices = choices
        self.usage = usage
        self.model = model


def _provider(**overrides) -> LiteLLMProvider:
    config = LiteLLMProviderConfig(
        code=overrides.pop("code", "PRV-01"),
        vendor=overrides.pop("vendor", "openai"),
        base_url=overrides.pop("base_url", "https://api.openai.com/v1"),
        api_key=overrides.pop("api_key", "sk-test"),
        api_version=overrides.pop("api_version", ""),
        deployment=overrides.pop("deployment", ""),
        capabilities=overrides.pop("capabilities", frozenset({Capability.TEXT_GENERATION})),
        timeout_seconds=overrides.pop("timeout_seconds", 30.0),
        max_retries=overrides.pop("max_retries", 0),
        params=overrides.pop("params", {}),
    )
    return LiteLLMProvider(config)


def _request(**overrides) -> GenerationRequest:
    return GenerationRequest(
        capability=overrides.pop("capability", Capability.TEXT_GENERATION),
        prompt=overrides.pop("prompt", "写一句台词"),
        model_code=overrides.pop("model_code", "gpt-4o"),
        parameters=overrides.pop("parameters", {}),
    )


def test_text_generation_returns_platform_shape(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw(
            [_Choice(_Message("第一镜：雨夜。"))],
            usage={"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
        )

    monkeypatch.setattr("litellm.completion", fake_completion)
    result = _provider().generate(_request())
    assert result.succeeded
    assert result.output["kind"] == "text"
    assert result.output["text"] == "第一镜：雨夜。"
    assert result.output["checksum"]
    assert result.usage["unit"] == "token"
    assert result.usage["quantity"] == 40
    assert result.usage["prompt_tokens"] == 30


def test_vendor_prefix_is_assembled_from_provider_and_model(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    _provider(vendor="anthropic").generate(_request(model_code="claude-3-5-sonnet-latest"))
    assert captured["model"] == "anthropic/claude-3-5-sonnet-latest"


def test_azure_uses_deployment_name(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    _provider(vendor="azure", deployment="my-deployment", api_version="2024-06-01").generate(
        _request()
    )
    assert captured["model"] == "azure/my-deployment"
    assert captured["api_version"] == "2024-06-01"


def test_only_known_parameters_reach_the_upstream(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    _provider().generate(
        _request(
            parameters={
                "temperature": 0.4,
                "max_tokens": 256,
                "assist_task": "storyboard",  # 业务自己的键，不能外发
                "disable_thinking": True,
            }
        )
    )
    assert captured["temperature"] == 0.4
    assert captured["max_tokens"] == 256
    assert "assist_task" not in captured
    assert "disable_thinking" not in captured


def test_request_parameters_override_provider_defaults(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    provider = _provider(params={"temperature": 0.2, "max_tokens": 100})
    provider.generate(_request())
    assert captured["temperature"] == 0.2
    assert captured["max_tokens"] == 100
    provider.generate(_request(parameters={"temperature": 0.9}))
    assert captured["temperature"] == 0.9
    assert captured["max_tokens"] == 100


def test_disable_thinking_reaches_the_vendor_as_extra_body(monkeypatch) -> None:
    captured: dict = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Raw([_Choice(_Message("ok"))])

    monkeypatch.setattr("litellm.completion", fake_completion)
    _provider(vendor="dashscope").generate(
        _request(model_code="qwen3-max", parameters={"disable_thinking": True})
    )
    assert captured["extra_body"] == {"enable_thinking": False}


def test_private_endpoint_is_refused_before_any_call(monkeypatch) -> None:
    """LiteLLM 链路也必须做出站校验：端点指向内网时直接拒绝，不发请求。"""
    monkeypatch.setenv("PROVIDER_ALLOW_PRIVATE_NETWORKS", "false")
    from app.config.settings import get_settings

    get_settings.cache_clear()

    def fake_completion(**kwargs):  # pragma: no cover - must not run
        raise AssertionError("private endpoint must not reach upstream")

    monkeypatch.setattr("litellm.completion", fake_completion)
    result = _provider(base_url="http://127.0.0.1:11434/v1").generate(_request())
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == "PROVIDER_NOT_CONFIGURED"
    get_settings.cache_clear()


def test_unsupported_capability_is_rejected_before_any_call(monkeypatch) -> None:
    def fake_completion(**kwargs):  # pragma: no cover - must not run
        raise AssertionError("unsupported capability must not reach upstream")

    monkeypatch.setattr("litellm.completion", fake_completion)
    result = _provider().generate(_request(capability=Capability.IMAGE_GENERATION))
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == "PROVIDER_CAPABILITY_UNSUPPORTED"


def test_empty_prompt_is_rejected() -> None:
    result = _provider().generate(_request(prompt="   "))
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("error", "code", "retryable"),
    [
        (LLMAuthError("凭据无效"), "PROVIDER_AUTH_FAILED", False),
        (LLMRateLimitError("限流"), "PROVIDER_RATE_LIMITED", True),
        (LLMTimeoutError("超时"), "PROVIDER_TIMEOUT", True),
        (LLMUpstreamError("上游异常"), "PROVIDER_UNAVAILABLE", True),
        (LLMContextWindowError("上下文超限"), "VALIDATION_ERROR", False),
        (LLMNotConfiguredError("未配置"), "PROVIDER_NOT_CONFIGURED", False),
    ],
)
def test_module_errors_are_translated_to_platform_codes(
    monkeypatch, error, code, retryable
) -> None:
    def fake_completion(**kwargs):
        raise error

    monkeypatch.setattr("litellm.completion", fake_completion)
    result = _provider().generate(_request())
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == code
    assert result.error.retryable is retryable


def test_credentials_never_appear_in_the_error_message(monkeypatch) -> None:
    def fake_completion(**kwargs):
        raise LLMAuthError("凭据 sk-live-secret 无效")

    monkeypatch.setattr("litellm.completion", fake_completion)
    result = _provider(api_key="sk-live-secret").generate(_request())
    assert result.error is not None
    assert "sk-live-secret" not in result.error.message
