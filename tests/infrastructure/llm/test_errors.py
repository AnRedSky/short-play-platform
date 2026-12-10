"""错误翻译测试：上游异常到统一错误码的映射。"""

import pytest

from app.infrastructure.llm.errors import (
    ERROR_AUTH,
    ERROR_CONNECTION,
    ERROR_CONTENT_POLICY,
    ERROR_CONTEXT_WINDOW,
    ERROR_INVALID_REQUEST,
    ERROR_MODEL_NOT_FOUND,
    ERROR_RATE_LIMIT,
    ERROR_TIMEOUT,
    ERROR_UNKNOWN,
    ERROR_UPSTREAM,
    LLMError,
    build_error,
    translate_exception,
)


class _WithStatus(Exception):
    def __init__(self, message: str = "boom", status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code


class AuthenticationError(_WithStatus):
    pass


class RateLimitError(_WithStatus):
    pass


class Timeout(_WithStatus):
    pass


class ContextWindowExceededError(_WithStatus):
    pass


class ContentPolicyViolationError(_WithStatus):
    pass


class BadRequestError(_WithStatus):
    pass


class NotFoundError(_WithStatus):
    pass


class ServiceUnavailableError(_WithStatus):
    pass


class APIConnectionError(_WithStatus):
    pass


class SomeOtherError(_WithStatus):
    pass


@pytest.mark.parametrize(
    ("exc", "code", "retryable"),
    [
        (AuthenticationError(), ERROR_AUTH, False),
        (RateLimitError(), ERROR_RATE_LIMIT, True),
        (Timeout(), ERROR_TIMEOUT, True),
        (ContextWindowExceededError(), ERROR_CONTEXT_WINDOW, False),
        (ContentPolicyViolationError(), ERROR_CONTENT_POLICY, False),
        (BadRequestError(), ERROR_INVALID_REQUEST, False),
        (NotFoundError(), ERROR_MODEL_NOT_FOUND, False),
        (ServiceUnavailableError(), ERROR_UPSTREAM, True),
        (APIConnectionError(), ERROR_CONNECTION, True),
    ],
)
def test_exception_class_name_drives_mapping(exc, code, retryable) -> None:
    mapping = translate_exception(exc)
    assert mapping.code == code
    assert mapping.retryable is retryable


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (401, ERROR_AUTH, False),
        (403, ERROR_AUTH, False),
        (404, ERROR_MODEL_NOT_FOUND, False),
        (408, ERROR_TIMEOUT, True),
        (429, ERROR_RATE_LIMIT, True),
        (500, ERROR_UPSTREAM, True),
        (502, ERROR_UPSTREAM, True),
        (503, ERROR_UPSTREAM, True),
        (504, ERROR_TIMEOUT, True),
        (400, ERROR_INVALID_REQUEST, False),
        (422, ERROR_INVALID_REQUEST, False),
    ],
)
def test_status_code_drives_mapping_when_class_name_is_unhelpful(status, code, retryable) -> None:
    mapping = translate_exception(_WithStatus(status_code=status))
    assert mapping.code == code
    assert mapping.retryable is retryable


def test_unrecognised_error_is_not_retried() -> None:
    mapping = translate_exception(SomeOtherError())
    assert mapping.code == ERROR_UNKNOWN
    assert mapping.retryable is False


def test_retry_after_header_is_read() -> None:
    class _WithHeaders(Exception):
        status_code = 429
        headers = {"retry-after": "3"}

    mapping = translate_exception(_WithHeaders())
    assert mapping.retry_after == 3.0


def test_retry_after_attribute_is_read() -> None:
    class _WithAttribute(Exception):
        status_code = 429
        retry_after = 5

    mapping = translate_exception(_WithAttribute())
    assert mapping.retry_after == 5.0


def test_build_error_keeps_context_and_code() -> None:
    error = build_error(RateLimitError("too fast"), provider="openai", model="gpt-4o")
    assert error.code == ERROR_RATE_LIMIT
    assert error.provider == "openai"
    assert error.model == "gpt-4o"
    assert "too fast" in str(error)


def test_build_error_falls_back_to_message_when_empty() -> None:
    error = build_error(SomeOtherError(""))
    assert error.message == "模型调用失败"


def test_build_error_maps_to_specific_class() -> None:
    assert isinstance(build_error(AuthenticationError()), LLMError)
    assert type(build_error(AuthenticationError())).__name__ == "LLMAuthError"
    assert type(build_error(RateLimitError())).__name__ == "LLMRateLimitError"
    assert type(build_error(SomeOtherError())).__name__ == "LLMError"


def test_default_error_message_is_used_when_empty() -> None:
    error = build_error(Exception(), fallback_message="备用说明")
    assert error.message == "备用说明"
