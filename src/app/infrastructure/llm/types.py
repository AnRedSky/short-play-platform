"""统一模型接入模块的数据契约。

对外只暴露一套与厂商无关的结构：请求、消息、工具、响应、流式增量、用量。
业务层拿到的是同一份类型，不区分调用的是 OpenAI、Anthropic 还是国内厂商。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

ROLE_SYSTEM = "system"
ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"
ROLE_TOOL = "tool"
ROLES: tuple[str, ...] = (ROLE_SYSTEM, ROLE_USER, ROLE_ASSISTANT, ROLE_TOOL)

FINISH_REASON_STOP = "stop"
FINISH_REASON_LENGTH = "length"
FINISH_REASON_TOOL_CALLS = "tool_calls"
FINISH_REASON_ERROR = "error"


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """一条对话消息。content 允许为空串：纯工具调用的助手消息正文为空。"""

    role: str
    content: str = ""
    name: str | None = None
    tool_call_id: str | None = None

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise ValueError(f"未知的消息角色 '{self.role}'")

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name:
            payload["name"] = self.name
        if self.tool_call_id:
            payload["tool_call_id"] = self.tool_call_id
        return payload


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """工具声明。parameters 用 JSON Schema 描述入参，各厂商由适配规则转换。"""

    name: str
    description: str = ""
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters or {"type": "object", "properties": {}},
            },
        }


@dataclass(frozen=True, slots=True)
class ToolCall:
    """模型请求调用工具的结果。arguments 解析失败时保留原始字符串。"""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    raw_arguments: str = ""


@dataclass(frozen=True, slots=True)
class Usage:
    """一次调用的令牌用量。各厂商字段口径不同，统一在此归一。"""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    @classmethod
    def from_payload(cls, payload: Any) -> Usage:
        """从上游用量对象解析。兼容字典与 LiteLLM 的对象式响应。"""
        if payload is None:
            return cls()

        def read(key: str) -> Any:
            if isinstance(payload, dict):
                return payload.get(key)
            return getattr(payload, key, None)

        prompt = int(read("prompt_tokens") or 0)
        completion = int(read("completion_tokens") or 0)
        total = int(read("total_tokens") or 0)
        return cls(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total or (prompt + completion),
        )


@dataclass(frozen=True, slots=True)
class GenerationParams:
    """统一生成参数。字段为 None 表示不传，由适配规则决定是否补默认值。

    ``extra`` 只放适配规则自己认得的提示（例如通义千问的 ``disable_thinking``），
    它不会透传给上游 SDK；需要原样透传给上游的参数由适配规则显式处理。
    """

    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    stop: tuple[str, ...] = ()
    seed: int | None = None
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    response_format: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    #: 平台参数字典到统一参数的映射表：只有这张表里的键才可能发给上游，
    #: 其余是业务自己的键（例如辅助域的任务代号），一律不带出去。
    FROM_MAPPING_KEYS: ClassVar[dict[str, str]] = {
        "temperature": "temperature",
        "top_p": "top_p",
        "max_tokens": "max_tokens",
        "stop": "stop",
        "seed": "seed",
        "presence_penalty": "presence_penalty",
        "frequency_penalty": "frequency_penalty",
        "response_format": "response_format",
    }
    #: 平台内部提示键：交给适配规则判断，不直接外发。
    HINT_KEYS: ClassVar[tuple[str, ...]] = ("disable_thinking",)

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> GenerationParams:
        """从平台参数字典读取统一参数。

        未在映射表里的键一律忽略：平台的请求体里混着业务键，它们不是模型参数。
        """
        values = mapping or {}
        stop = values.get("stop")
        extra = {key: values[key] for key in cls.HINT_KEYS if key in values}
        max_tokens = values.get("max_tokens")
        return cls(
            temperature=values.get("temperature"),
            top_p=values.get("top_p"),
            # 非正数的输出上限没有意义，等同于没设：不下发，避免上游直接报错。
            max_tokens=max_tokens if isinstance(max_tokens, int) and max_tokens > 0 else None,
            stop=tuple(stop) if isinstance(stop, (list, tuple)) else (),
            seed=values.get("seed"),
            presence_penalty=values.get("presence_penalty"),
            frequency_penalty=values.get("frequency_penalty"),
            response_format=values.get("response_format"),
            extra=extra,
        )


@dataclass(frozen=True, slots=True)
class ChatRequest:
    """一次非流式或流式调用的完整输入。"""

    messages: tuple[ChatMessage, ...]
    model: str
    params: GenerationParams = field(default_factory=GenerationParams)
    tools: tuple[ToolSpec, ...] = ()
    tool_choice: str | None = None
    timeout: float | None = None
    max_retries: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.messages:
            raise ValueError("请求至少要有一条消息")
        if not self.model.strip():
            raise ValueError("请求必须指定模型")


@dataclass(frozen=True, slots=True)
class ChatResponse:
    """一次调用的统一结果。"""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    finish_reason: str = ""
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    raw: Any = None

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """流式输出的一帧。text 为本帧新增正文，tool_calls 为本帧的工具调用增量。"""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    finish_reason: str = ""
    usage: Usage | None = None
    model: str = ""
