"""OpenAI-compatible adapter: protocol mapping, outbound guard and error contract."""

import base64

import httpx
import pytest

from app.infrastructure.providers.base import Capability, GenerationRequest
from app.infrastructure.providers.openai_compatible import (
    OpenAICompatibleProvider,
    RemoteProviderConfig,
    assert_outbound_url,
)


def _provider(handler, *, capabilities=None) -> OpenAICompatibleProvider:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    import app.infrastructure.providers.openai_compatible as module

    module.get_http_client = lambda: client  # type: ignore[assignment]
    return OpenAICompatibleProvider(
        RemoteProviderConfig(
            code="PRV-01",
            base_url="https://gateway.example.com/v1",
            api_key="sk-live-abcdefgh1234",
            capabilities=frozenset(
                capabilities
                if capabilities is not None
                else {Capability.TEXT_GENERATION, Capability.IMAGE_GENERATION, Capability.TTS}
            ),
        )
    )


def test_outbound_guard_rejects_private_hosts_and_bad_schemes() -> None:
    with pytest.raises(ValueError, match="本机"):
        assert_outbound_url("https://127.0.0.1:11434/v1", allow_private=False, allowed_hosts=[])
    with pytest.raises(ValueError, match="http"):
        assert_outbound_url("ftp://gateway.example.com/v1", allow_private=True, allowed_hosts=[])
    with pytest.raises(ValueError, match="账号密码"):
        assert_outbound_url(
            "https://user:pass@gateway.example.com/v1", allow_private=True, allowed_hosts=[]
        )
    with pytest.raises(ValueError, match="白名单"):
        assert_outbound_url(
            "https://other.example.com/v1",
            allow_private=True,
            allowed_hosts=["gateway.example.com"],
        )


def test_health_reports_auth_failure_without_leaking_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer sk-live-abcdefgh1234"
        return httpx.Response(401, json={"error": "bad key"})

    health = _provider(handler).health()
    assert health.healthy is False
    assert "sk-live" not in health.detail


def test_text_generation_maps_choice_and_token_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        assert payload["model"] == "gateway-text-1"
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-9",
                "choices": [{"message": {"content": "第一镜：雨夜。"}}],
                "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
            },
        )

    result = _provider(handler).generate(
        GenerationRequest(
            capability=Capability.TEXT_GENERATION,
            prompt="写一个冷开场。",
            model_code="gateway-text-1",
        )
    )
    assert result.succeeded
    assert result.output["text"] == "第一镜：雨夜。"
    assert result.usage["unit"] == "token"
    assert result.usage["quantity"] == 40
    assert result.provider_task_id == "chatcmpl-9"


def test_text_generation_can_disable_thinking_and_cap_output() -> None:
    """本机推理型模型：关思考与输出上限要真的进请求体，否则正文会被思考挤空。"""

    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        assert payload["chat_template_kwargs"] == {"enable_thinking": False}
        assert payload["max_tokens"] == 1800
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"scenes":[]}'}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
            },
        )

    result = _provider(handler).generate(
        GenerationRequest(
            capability=Capability.TEXT_GENERATION,
            prompt="拆场。",
            model_code="local-text-1",
            parameters={"disable_thinking": True, "max_tokens": 1800},
        )
    )
    assert result.succeeded
    assert result.output["text"] == '{"scenes":[]}'


def test_image_generation_returns_inline_bytes() -> None:
    png = base64.b64encode(b"fake-png-bytes").decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        assert payload["size"] == "1024x576"
        assert payload["response_format"] == "b64_json"
        return httpx.Response(200, json={"data": [{"b64_json": png}]})

    result = _provider(handler).generate(
        GenerationRequest(
            capability=Capability.IMAGE_GENERATION,
            prompt="雨夜街头",
            model_code="gateway-image-1",
            parameters={"width": 1024, "height": 576},
        )
    )
    assert result.succeeded
    assert result.output["content_base64"] == png
    assert result.output["mime_type"] == "image/png"


def test_speech_generation_returns_audio_bytes_and_character_usage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = __import__("json").loads(request.content)
        assert payload["voice"] == "alloy"
        return httpx.Response(
            200, content=b"ID3-audio", headers={"content-type": "audio/mpeg"}
        )

    result = _provider(handler).generate(
        GenerationRequest(
            capability=Capability.TTS,
            prompt="第一句台词",
            model_code="gateway-tts-1",
        )
    )
    assert result.succeeded
    assert result.output["kind"] == "audio"
    assert result.output["format"] == "mp3"
    assert result.usage["unit"] == "character"


def test_rate_limit_is_retryable_and_auth_is_not() -> None:
    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "slow down"})

    result = _provider(limited).generate(
        GenerationRequest(capability=Capability.TEXT_GENERATION, prompt="hi", model_code="m")
    )
    assert result.error is not None
    assert result.error.code == "PROVIDER_RATE_LIMITED"
    assert result.error.retryable is True

    def rejected(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": "forbidden"})

    denied = _provider(rejected).generate(
        GenerationRequest(capability=Capability.TEXT_GENERATION, prompt="hi", model_code="m")
    )
    assert denied.error is not None
    assert denied.error.code == "PROVIDER_AUTH_FAILED"
    assert denied.error.retryable is False


def test_undeclared_capability_is_rejected_before_any_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError("adapter must not call an undeclared capability")

    result = _provider(handler, capabilities={Capability.TEXT_GENERATION}).generate(
        GenerationRequest(capability=Capability.TTS, prompt="hi", model_code="m")
    )
    assert result.error is not None
    assert result.error.code == "PROVIDER_CAPABILITY_UNSUPPORTED"
