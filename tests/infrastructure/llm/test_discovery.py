"""上游模型清单发现与错误保真测试。"""

import httpx
import pytest

from app.infrastructure.llm.config import ModelConfig
from app.infrastructure.llm.discovery import discover_models
from app.infrastructure.llm.errors import (
    ERROR_AUTH,
    ERROR_RATE_LIMIT,
    LLMError,
    build_error,
    translate_exception,
)


def _config(**overrides) -> ModelConfig:
    return ModelConfig(
        name=overrides.pop("name", "m"),
        provider=overrides.pop("provider", "openai"),
        model=overrides.pop("model", "gpt-4o"),
        api_key=overrides.pop("api_key", "sk-test"),
        base_url=overrides.pop("base_url", "https://api.openai.com/v1"),
        **overrides,
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_openai_style_model_list_is_extracted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/models"
        assert request.headers["authorization"] == "Bearer sk-test"
        return httpx.Response(200, json={"data": [{"id": "gpt-4o"}, {"id": "gpt-4o-mini"}]})

    result = discover_models(_config(), client=_client(handler))
    assert result.succeeded
    assert result.models == ("gpt-4o", "gpt-4o-mini")
    assert "2 个可用模型" in result.detail


def test_anthropic_uses_its_own_list_path_and_auth_header() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/models"
        assert request.headers["x-api-key"] == "sk-test"
        return httpx.Response(200, json={"data": [{"id": "claude-3-5-sonnet-latest"}]})

    result = discover_models(
        _config(provider="anthropic", base_url="https://api.anthropic.com"),
        client=_client(handler),
    )
    assert result.succeeded
    assert result.models == ("claude-3-5-sonnet-latest",)


def test_qianfan_style_list_is_extracted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/models"
        return httpx.Response(200, json={"data": [{"id": "ernie-4.0-8k"}]})

    result = discover_models(
        _config(provider="wenxin", base_url="https://qianfan.baidubce.com/v2"),
        client=_client(handler),
    )
    assert result.succeeded
    assert result.models == ("ernie-4.0-8k",)


def test_auth_failure_is_reported_as_such() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key"})

    result = discover_models(_config(), client=_client(handler))
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == ERROR_AUTH


def test_rate_limit_is_reported_as_such() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "slow down"})

    result = discover_models(_config(), client=_client(handler))
    assert not result.succeeded
    assert result.error is not None
    assert result.error.code == ERROR_RATE_LIMIT


def test_connection_failure_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    result = discover_models(_config(), client=_client(handler))
    assert not result.succeeded
    assert result.error is not None


def test_non_json_response_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    result = discover_models(_config(), client=_client(handler))
    assert not result.succeeded
    assert "JSON" in result.detail


def test_empty_list_is_a_success_with_a_note() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": []})

    result = discover_models(_config(), client=_client(handler))
    assert result.succeeded
    assert result.models == ()


def test_module_errors_keep_their_code_when_retranslated() -> None:
    """模块自身的错误再翻译一次不能丢码，否则平台侧会按未知错误处理。"""
    original = build_error(RuntimeError("boom"))
    assert original.code
    again = translate_exception(original)
    assert again.code == original.code
    assert again.retryable == original.retryable


def test_credentials_are_stripped_from_the_error_message() -> None:
    error = build_error(
        RuntimeError("请求失败，密钥 sk-live-123456 无效"),
        secrets=("sk-live-123456",),
    )
    assert "sk-live-123456" not in error.message
    assert "***" in error.message


def test_short_secrets_are_not_redacted() -> None:
    """太短的片段不做替换，避免把常见词误伤成乱码。"""
    error = build_error(RuntimeError("值是 ab"), secrets=("ab",))
    assert "ab" in error.message


def test_unknown_vendor_has_no_list_endpoint() -> None:
    result = discover_models(_config(provider="unknown"))
    assert not result.succeeded
    assert isinstance(result.error, LLMError)


@pytest.mark.parametrize("vendor", ["openai", "anthropic", "azure", "dashscope", "wenxin"])
def test_every_builtin_vendor_declares_a_list_endpoint(vendor: str) -> None:
    from app.infrastructure.llm.adapters import get_adapter

    adapter = get_adapter(vendor)
    assert adapter is not None
    assert adapter.models_url("https://example.com/v1") != ""
