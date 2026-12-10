"""厂商适配规则测试：参数映射、模型标识拼装、响应归一。"""

import pytest

from app.infrastructure.llm.adapters import get_adapter, register_adapter
from app.infrastructure.llm.adapters.anthropic import AnthropicAdapter
from app.infrastructure.llm.adapters.azure import AzureAdapter, uses_completion_tokens
from app.infrastructure.llm.adapters.base import ProviderAdapter
from app.infrastructure.llm.adapters.openai import OpenAIAdapter
from app.infrastructure.llm.adapters.qwen import QwenAdapter, is_thinking_model
from app.infrastructure.llm.adapters.wenxin import WenxinAdapter
from app.infrastructure.llm.types import ChatMessage, ChatRequest, GenerationParams


def _request(**kwargs) -> ChatRequest:
    params = kwargs.pop("params", GenerationParams())
    tools = kwargs.pop("tools", ())
    tool_choice = kwargs.pop("tool_choice", None)
    return ChatRequest(
        messages=(ChatMessage(role="user", content="写一句台词"),),
        model=kwargs.pop("model", "m"),
        params=params,
        tools=tools,
        tool_choice=tool_choice,
        **kwargs,
    )


def test_every_builtin_vendor_has_an_adapter_rule() -> None:
    for name in ("openai", "anthropic", "azure", "dashscope", "wenxin"):
        assert get_adapter(name) is not None
    assert get_adapter("not-a-vendor") is None


def test_openai_keeps_full_parameter_set() -> None:
    adapter = OpenAIAdapter()
    request = _request(
        params=GenerationParams(
            temperature=0.5,
            top_p=0.9,
            max_tokens=512,
            stop=("。",),
            seed=7,
            presence_penalty=0.1,
            frequency_penalty=0.2,
            response_format="json_object",
        )
    )
    kwargs = adapter.map_params(request, "gpt-4o")
    assert kwargs["temperature"] == 0.5
    assert kwargs["top_p"] == 0.9
    assert kwargs["max_tokens"] == 512
    assert kwargs["stop"] == ["。"]
    assert kwargs["seed"] == 7
    assert kwargs["presence_penalty"] == 0.1
    assert kwargs["frequency_penalty"] == 0.2
    assert kwargs["response_format"] == {"type": "json_object"}
    assert adapter.build_model_string("gpt-4o") == "openai/gpt-4o"


def test_chat_body_reuses_the_same_parameter_mapping() -> None:
    """直连 HTTP 的调用方必须与 SDK 链路得到同一份请求体。"""
    adapter = OpenAIAdapter()
    params = GenerationParams.from_mapping(
        {"temperature": 0.3, "max_tokens": 128, "assist_task": "storyboard"}
    )
    body = adapter.build_chat_body("写一句台词", params, "gpt-4o")
    assert body["model"] == "gpt-4o"
    assert body["messages"] == [{"role": "user", "content": "写一句台词"}]
    assert body["temperature"] == 0.3
    assert body["max_tokens"] == 128
    # 业务键不是模型参数，不能进请求体。
    assert "assist_task" not in body


def test_from_mapping_keeps_only_model_parameters() -> None:
    params = GenerationParams.from_mapping(
        {
            "temperature": 0.4,
            "top_p": 0.8,
            "max_tokens": 256,
            "seed": 9,
            "stop": ["。"],
            "disable_thinking": True,
            "assist_task": "storyboard",
            "ratio": "9:16",
        }
    )
    assert params.temperature == 0.4
    assert params.top_p == 0.8
    assert params.max_tokens == 256
    assert params.seed == 9
    assert params.stop == ("。",)
    assert params.extra == {"disable_thinking": True}


def test_from_mapping_drops_invalid_output_limit() -> None:
    """非正数的输出上限等同于没设：不下发，避免上游直接报错。"""
    assert GenerationParams.from_mapping({"max_tokens": 0}).max_tokens is None
    assert GenerationParams.from_mapping({"max_tokens": -1}).max_tokens is None
    assert GenerationParams.from_mapping({"max_tokens": "512"}).max_tokens is None


def test_anthropic_drops_unsupported_params_and_caps_temperature() -> None:
    adapter = AnthropicAdapter()
    request = _request(
        params=GenerationParams(
            temperature=1.8,
            max_tokens=256,
            presence_penalty=0.5,
            frequency_penalty=0.5,
            seed=11,
        )
    )
    kwargs = adapter.map_params(request, "claude-3-5-sonnet-latest")
    assert kwargs["temperature"] == 1.0
    assert kwargs["max_tokens"] == 256
    assert "presence_penalty" not in kwargs
    assert "frequency_penalty" not in kwargs
    assert "seed" not in kwargs
    assert adapter.build_model_string("claude-3-5-sonnet-latest") == (
        "anthropic/claude-3-5-sonnet-latest"
    )


def test_anthropic_supplies_default_max_tokens_when_missing() -> None:
    kwargs = AnthropicAdapter().map_params(_request(), "claude-3-5-sonnet-latest")
    assert kwargs["max_tokens"] == 4096


def test_anthropic_maps_tool_choice_to_native_vocabulary() -> None:
    adapter = AnthropicAdapter()
    assert adapter.map_tool_choice("required") == "any"
    assert adapter.map_tool_choice("auto") == "auto"
    assert adapter.map_tool_choice("function:search") == {"type": "tool", "name": "search"}
    assert adapter.map_tool_choice(None) is None


def test_azure_addresses_by_deployment_name() -> None:
    adapter = AzureAdapter()
    assert adapter.build_model_string("gpt-4o", "my-deployment") == "azure/my-deployment"
    assert adapter.build_model_string("gpt-4o") == "azure/gpt-4o"


def test_azure_uses_completion_tokens_for_reasoning_models() -> None:
    adapter = AzureAdapter()
    kwargs = adapter.map_params(_request(params=GenerationParams(max_tokens=100)), "o3-mini")
    assert kwargs["max_completion_tokens"] == 100
    assert "max_tokens" not in kwargs
    assert uses_completion_tokens("o3-mini") is True
    assert uses_completion_tokens("gpt-4o") is False


def test_qwen_caps_temperature_and_keeps_thinking_off_request() -> None:
    adapter = QwenAdapter()
    kwargs = adapter.map_params(_request(params=GenerationParams(temperature=5.0)), "qwen-plus")
    assert kwargs["temperature"] == 2.0
    assert is_thinking_model("qwen3-max") is True
    assert is_thinking_model("qwen-plus") is False
    assert "extra_body" not in kwargs


def test_qwen_disables_thinking_only_when_asked() -> None:
    adapter = QwenAdapter()
    request = _request(params=GenerationParams(extra={"disable_thinking": True}))
    kwargs = adapter.map_params(request, "qwen3-max")
    assert kwargs["extra_body"] == {"enable_thinking": False}
    plain = adapter.map_params(request, "qwen-plus")
    assert "extra_body" not in plain


def test_wenxin_uses_openai_compatible_prefix_and_narrow_temperature() -> None:
    adapter = WenxinAdapter()
    request = _request(
        params=GenerationParams(
            temperature=1.6, presence_penalty=0.3, frequency_penalty=0.3, seed=5
        )
    )
    kwargs = adapter.map_params(request, "ernie-4.0-8k")
    assert kwargs["temperature"] == 1.0
    assert "presence_penalty" not in kwargs
    assert "frequency_penalty" not in kwargs
    assert "seed" not in kwargs
    assert adapter.build_model_string("ernie-4.0-8k") == "openai/ernie-4.0-8k"


def test_response_normalization_extracts_text_tools_and_usage() -> None:
    class _Function:
        name = "search"
        arguments = '{"query":"雨夜"}'

    class _ToolCall:
        id = "call_1"
        function = _Function()

    class _Message:
        content = "第一镜：雨夜。"
        tool_calls = [_ToolCall()]

    class _Choice:
        message = _Message()
        finish_reason = "tool_calls"

    class _Raw:
        choices = [_Choice()]
        usage = {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40}
        model = "gpt-4o"

    response = OpenAIAdapter().normalize_response(_Raw(), "gpt-4o")
    assert response.text == "第一镜：雨夜。"
    assert response.finish_reason == "tool_calls"
    assert response.usage.total_tokens == 40
    assert response.tool_calls[0].name == "search"
    assert response.tool_calls[0].arguments == {"query": "雨夜"}
    assert response.has_tool_calls is True


def test_response_normalization_survives_broken_payload() -> None:
    class _Raw:
        choices = []

    response = OpenAIAdapter().normalize_response(_Raw(), "gpt-4o")
    assert response.text == ""
    assert response.tool_calls == ()


def test_tool_call_with_broken_arguments_keeps_raw_text() -> None:
    class _Function:
        name = "search"
        arguments = "{not json"

    class _ToolCall:
        id = "call_2"
        function = _Function()

    class _Message:
        content = ""
        tool_calls = [_ToolCall()]

    class _Choice:
        message = _Message()
        finish_reason = "tool_calls"

    class _Raw:
        choices = [_Choice()]
        usage = None

    response = OpenAIAdapter().normalize_response(_Raw(), "gpt-4o")
    assert response.tool_calls[0].arguments == {}
    assert response.tool_calls[0].raw_arguments == "{not json"


def test_custom_vendor_can_be_registered_without_touching_core_code() -> None:
    class _CustomAdapter(ProviderAdapter):
        name = "custom-vendor"
        model_prefix = "custom_vendor/"

    register_adapter(_CustomAdapter())
    assert get_adapter("custom-vendor") is not None
    assert get_adapter("custom-vendor").build_model_string("m1") == "custom_vendor/m1"


def test_stream_chunk_normalization_reads_delta() -> None:
    class _Delta:
        content = "片段"

    class _Choice:
        delta = _Delta()
        finish_reason = ""

    class _Raw:
        choices = [_Choice()]
        usage = None

    chunk = OpenAIAdapter().normalize_chunk(_Raw(), "gpt-4o")
    assert chunk.text == "片段"
    assert chunk.usage is None


@pytest.mark.parametrize("model", ["o1", "o3-mini", "o4-mini", "gpt-5"])
def test_reasoning_model_family_detection(model: str) -> None:
    assert uses_completion_tokens(model) is True
