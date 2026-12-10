"""统一模型接入模块的错误契约。

上游 SDK 的异常类型按厂商不同，调用方不应该逐个捕获。这里把常见异常
归一成一套错误码，并标注是否可重试：限流、超时、连接失败、5xx 可重试；
鉴权失败、参数非法、上下文超限、内容拦截重试也不会自愈。
"""

from __future__ import annotations

from dataclasses import dataclass

ERROR_AUTH = "LLM_AUTH_FAILED"
ERROR_RATE_LIMIT = "LLM_RATE_LIMITED"
ERROR_TIMEOUT = "LLM_TIMEOUT"
ERROR_TIMEOUT_UPSTREAM = "LLM_UPSTREAM_TIMEOUT"
ERROR_CONTEXT_WINDOW = "LLM_CONTEXT_WINDOW_EXCEEDED"
ERROR_CONTENT_POLICY = "LLM_CONTENT_POLICY"
ERROR_INVALID_REQUEST = "LLM_INVALID_REQUEST"
ERROR_MODEL_NOT_FOUND = "LLM_MODEL_NOT_FOUND"
ERROR_UPSTREAM = "LLM_UPSTREAM_ERROR"
ERROR_CONNECTION = "LLM_CONNECTION_FAILED"
ERROR_UNSUPPORTED = "LLM_UNSUPPORTED_FEATURE"
ERROR_NOT_CONFIGURED = "LLM_NOT_CONFIGURED"
ERROR_UNKNOWN = "LLM_UNKNOWN_ERROR"


class LLMError(Exception):
    """所有接入错误的基类。"""

    code: str = ERROR_UNKNOWN
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        retryable: bool | None = None,
        provider: str = "",
        model: str = "",
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if retryable is not None:
            self.retryable = retryable
        self.provider = provider
        self.model = model
        self.status_code = status_code
        self.retry_after = retry_after

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


class LLMAuthError(LLMError):
    """凭据无效或权限不足。"""

    code = ERROR_AUTH
    retryable = False


class LLMRateLimitError(LLMError):
    """上游限流。"""

    code = ERROR_RATE_LIMIT
    retryable = True


class LLMTimeoutError(LLMError):
    """调用超时。"""

    code = ERROR_TIMEOUT
    retryable = True


class LLMContextWindowError(LLMError):
    """输入超出模型上下文窗口。"""

    code = ERROR_CONTEXT_WINDOW
    retryable = False


class LLMContentPolicyError(LLMError):
    """被上游内容策略拦截。"""

    code = ERROR_CONTENT_POLICY
    retryable = False


class LLMInvalidRequestError(LLMError):
    """参数或请求格式不被接受。"""

    code = ERROR_INVALID_REQUEST
    retryable = False


class LLMModelNotFoundError(LLMError):
    """模型或部署不存在。"""

    code = ERROR_MODEL_NOT_FOUND
    retryable = False


class LLMUpstreamError(LLMError):
    """上游服务异常（5xx）。"""

    code = ERROR_UPSTREAM
    retryable = True


class LLMConnectionError(LLMError):
    """与上游建立连接失败。"""

    code = ERROR_CONNECTION
    retryable = True


class LLMUnsupportedFeatureError(LLMError):
    """该模型不支持所请求的能力（例如流式或函数调用）。"""

    code = ERROR_UNSUPPORTED
    retryable = False


class LLMNotConfiguredError(LLMError):
    """模型未在注册表中配置或缺少凭据。"""

    code = ERROR_NOT_CONFIGURED
    retryable = False


@dataclass(frozen=True, slots=True)
class ErrorMapping:
    """一次异常翻译的结果：错误码、是否可重试、上游状态码。"""

    code: str
    retryable: bool
    status_code: int | None = None
    retry_after: float | None = None


# 异常类名关键字 → 统一错误码。命中第一个即返回。
_NAME_RULES: tuple[tuple[str, str, bool], ...] = (
    ("Authentication", ERROR_AUTH, False),
    ("PermissionDenied", ERROR_AUTH, False),
    ("BadRequest", ERROR_INVALID_REQUEST, False),
    ("InvalidRequest", ERROR_INVALID_REQUEST, False),
    ("UnsupportedParams", ERROR_UNSUPPORTED, False),
    ("ContextWindow", ERROR_CONTEXT_WINDOW, False),
    ("ContentPolicy", ERROR_CONTENT_POLICY, False),
    ("Guardrail", ERROR_CONTENT_POLICY, False),
    ("NotFound", ERROR_MODEL_NOT_FOUND, False),
    ("BudgetExceeded", ERROR_INVALID_REQUEST, False),
    ("RateLimit", ERROR_RATE_LIMIT, True),
    ("Timeout", ERROR_TIMEOUT, True),
    ("ServiceUnavailable", ERROR_UPSTREAM, True),
    ("InternalServer", ERROR_UPSTREAM, True),
    ("APIConnection", ERROR_CONNECTION, True),
    ("APIError", ERROR_UPSTREAM, True),
)

_STATUS_RULES: tuple[tuple[int, str, bool], ...] = (
    (401, ERROR_AUTH, False),
    (403, ERROR_AUTH, False),
    (404, ERROR_MODEL_NOT_FOUND, False),
    (408, ERROR_TIMEOUT, True),
    (429, ERROR_RATE_LIMIT, True),
    (500, ERROR_UPSTREAM, True),
    (502, ERROR_UPSTREAM, True),
    (503, ERROR_UPSTREAM, True),
    (504, ERROR_TIMEOUT, True),
)


def _status_mapping(status_code: int | None) -> ErrorMapping | None:
    if status_code is None:
        return None
    for threshold, code, retryable in _STATUS_RULES:
        if status_code == threshold:
            return ErrorMapping(code=code, retryable=retryable, status_code=status_code)
    if status_code >= 500:
        return ErrorMapping(code=ERROR_UPSTREAM, retryable=True, status_code=status_code)
    if status_code >= 400:
        return ErrorMapping(code=ERROR_INVALID_REQUEST, retryable=False, status_code=status_code)
    return None


def _retry_after(exc: object) -> float | None:
    value = getattr(exc, "retry_after", None)
    if isinstance(value, (int, float)) and value >= 0:
        return float(value)
    headers = getattr(exc, "headers", None)
    if isinstance(headers, dict):
        raw = headers.get("retry-after") or headers.get("Retry-After")
        try:
            if raw is not None:
                return float(raw)
        except (TypeError, ValueError):
            return None
    return None


def _status_code_of(exc: object) -> int | None:
    """取异常携带的 HTTP 状态码。

    httpx 的 ``HTTPStatusError`` 把状态码放在 ``response`` 上，
    LiteLLM 的异常则直接放在 ``status_code`` 属性上，两处都要看。
    """
    value = getattr(exc, "status_code", None)
    if isinstance(value, int):
        return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def translate_exception(exc: Exception) -> ErrorMapping:
    """把上游异常翻译成统一错误码。

    先看异常类名里的语义关键字，再看 HTTP 状态码；两个线索都缺失时归为未知错误，
    不重试，避免把参数错误反复打给上游。

    已经是本模块的统一错误时原样保留：它的错误码比类名更准确。
    """
    if isinstance(exc, LLMError):
        return ErrorMapping(
            code=exc.code,
            retryable=exc.retryable,
            status_code=exc.status_code,
            retry_after=exc.retry_after,
        )
    status_code = _status_code_of(exc)
    retry_after = _retry_after(exc)
    name = type(exc).__name__
    for keyword, code, retryable in _NAME_RULES:
        if keyword in name:
            return ErrorMapping(
                code=code, retryable=retryable, status_code=status_code, retry_after=retry_after
            )
    mapped = _status_mapping(status_code)
    if mapped is not None:
        mapped = ErrorMapping(
            code=mapped.code,
            retryable=mapped.retryable,
            status_code=status_code,
            retry_after=retry_after,
        )
        return mapped
    return ErrorMapping(code=ERROR_UNKNOWN, retryable=False, status_code=status_code)


def _redact(message: str, secrets: tuple[str, ...]) -> str:
    """把消息里的凭据替换成掩码。"""
    text = message
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "***")
    return text


def build_error(
    exc: Exception,
    *,
    provider: str = "",
    model: str = "",
    fallback_message: str = "模型调用失败",
    secrets: tuple[str, ...] = (),
) -> LLMError:
    """按翻译结果构造对应错误对象。

    ``secrets`` 里给出的凭据会从错误消息中抹掉：上游报错常把请求头原样带回来，
    不脱敏就会把密钥写进任务记录、接口响应与日志。
    """
    mapping = translate_exception(exc)
    message = _redact(str(exc).strip() or fallback_message, secrets)
    error_class: type[LLMError] = {
        ERROR_AUTH: LLMAuthError,
        ERROR_RATE_LIMIT: LLMRateLimitError,
        ERROR_TIMEOUT: LLMTimeoutError,
        ERROR_CONTEXT_WINDOW: LLMContextWindowError,
        ERROR_CONTENT_POLICY: LLMContentPolicyError,
        ERROR_INVALID_REQUEST: LLMInvalidRequestError,
        ERROR_MODEL_NOT_FOUND: LLMModelNotFoundError,
        ERROR_UPSTREAM: LLMUpstreamError,
        ERROR_CONNECTION: LLMConnectionError,
        ERROR_UNSUPPORTED: LLMUnsupportedFeatureError,
        ERROR_NOT_CONFIGURED: LLMNotConfiguredError,
    }.get(mapping.code, LLMError)
    return error_class(
        message,
        code=mapping.code,
        retryable=mapping.retryable,
        provider=provider,
        model=model,
        status_code=mapping.status_code,
        retry_after=mapping.retry_after,
    )
