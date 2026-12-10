"""OpenAI-compatible provider adapter: text, image and speech over HTTP.

The adapter only translates protocol. It never writes business state, never
creates assets and never resolves project permissions; inline bytes are returned
to the generation service, which owns storage and usage accounting.

Security boundaries kept here on purpose:

* the base URL is re-validated before every call (scheme, allowlist, DNS result),
  so a DNS rebinding or a redirected private host cannot slip through;
* credentials are supplied per call by the caller after decryption and never
  appear in errors, health details or logs;
* every response body is size-capped before it is decoded.
"""

import base64
import hashlib
import ipaddress
import socket
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from app.config.settings import get_settings
from app.infrastructure.http_client import get_http_client
from app.infrastructure.llm.adapters.openai import OpenAIAdapter
from app.infrastructure.llm.types import GenerationParams
from app.infrastructure.providers.base import (
    Capability,
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderHealth,
)

DEFAULT_PATHS: dict[str, str] = {
    "models": "/models",
    "chat": "/chat/completions",
    "images": "/images/generations",
    "speech": "/audio/speech",
    "videos": "/videos",
    "embeddings": "/embeddings",
}

# 文本生成的请求体与参数映射：与 LiteLLM 模块共用同一套 OpenAI 规则。
OPENAI_RULES = OpenAIAdapter()


@dataclass(frozen=True)
class RemoteProviderConfig:
    """Everything one adapter instance needs; the API key is already decrypted."""

    code: str
    base_url: str
    api_key: str = ""
    auth_type: str = "bearer"
    auth_header: str = "Authorization"
    auth_scheme: str = "Bearer"
    capabilities: frozenset[Capability] = frozenset()
    timeout_seconds: float = 30.0
    max_response_bytes: int = 32 * 1024 * 1024
    paths: dict[str, str] = field(default_factory=dict)


def _is_private(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved


def assert_outbound_url(
    url: str, *, allow_private: bool, allowed_hosts: list[str]
) -> str:
    """Reject URLs that could reach the deployment's own network.

    Raises ``ValueError`` with a message safe to surface to an administrator.
    Returns the URL unchanged so callers can validate inline.
    """
    parts = urlsplit(url or "")
    if parts.scheme not in ("http", "https"):
        raise ValueError("供应商端点必须是 http(s) 地址")
    if not parts.hostname:
        raise ValueError("供应商端点缺少主机名")
    if parts.username or parts.password:
        raise ValueError("供应商端点不能内嵌账号密码")
    host = parts.hostname.lower()
    if allowed_hosts:
        matched = any(
            host == allowed or (allowed.startswith("*.") and host.endswith(allowed[1:]))
            for allowed in allowed_hosts
        )
        if not matched:
            raise ValueError(f"供应商主机 {host} 不在发信白名单内")
    if allow_private:
        return url
    if host in {"localhost", "localhost.localdomain"}:
        raise ValueError("生产环境不允许访问本机地址")
    # Resolve so a name pointing at a private range is rejected as well.
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror as error:
        raise ValueError(f"供应商主机 {host} 无法解析") from error
    for info in infos:
        if _is_private(str(info[4][0])):
            raise ValueError("生产环境不允许访问内网或本机地址")
    return url


class OpenAICompatibleProvider:
    """Chat completions, image generations and speech synthesis."""

    def __init__(self, config: RemoteProviderConfig) -> None:
        settings = get_settings()
        self.code = config.code
        self.capabilities = config.capabilities
        self._config = config
        self._base_url = config.base_url.rstrip("/")
        self._timeout = config.timeout_seconds or settings.provider_timeout_seconds
        self._max_bytes = config.max_response_bytes or settings.provider_max_response_bytes
        self._paths = {**DEFAULT_PATHS, **(config.paths or {})}
        self._allow_private = settings.private_provider_networks_allowed
        self._allowed_hosts = settings.allowed_provider_hosts

    # ------------------------------------------------------------------ helpers

    def _url(self, key: str) -> str:
        return f"{self._base_url}{self._paths[key]}"

    def _headers(self, *, accept: str = "application/json") -> dict[str, str]:
        headers = {"Accept": accept, "User-Agent": "short-play-platform"}
        key = self._config.api_key
        if key and self._config.auth_type == "bearer":
            scheme = (self._config.auth_scheme or "Bearer").strip()
            headers[self._config.auth_header or "Authorization"] = f"{scheme} {key}".strip()
        elif key and self._config.auth_type == "header":
            headers[self._config.auth_header or "X-Api-Key"] = key
        return headers

    def _guard(self, url: str) -> None:
        assert_outbound_url(
            url, allow_private=self._allow_private, allowed_hosts=self._allowed_hosts
        )

    @staticmethod
    def _status_error(status: int, body: str) -> ProviderError:
        snippet = (body or "").strip()[:200]
        if status == 429:
            return ProviderError("PROVIDER_RATE_LIMITED", "供应商限流", retryable=True)
        if status in (401, 403):
            return ProviderError("PROVIDER_AUTH_FAILED", "供应商凭据无效或权限不足")
        if status >= 500:
            return ProviderError.unavailable(f"供应商服务异常 HTTP {status}")
        return ProviderError.invalid_request(f"供应商拒绝了请求 HTTP {status} {snippet}".strip())

    def _request(
        self,
        method: str,
        key: str,
        *,
        json_body: dict | None = None,
        accept: str = "application/json",
    ) -> tuple[httpx.Response | None, ProviderError | None]:
        url = self._url(key)
        try:
            self._guard(url)
        except ValueError as error:
            return None, ProviderError("PROVIDER_NOT_CONFIGURED", str(error))
        client = get_http_client()
        try:
            response = client.request(
                method,
                url,
                json=json_body,
                headers=self._headers(accept=accept),
                timeout=self._timeout,
            )
        except httpx.TimeoutException:
            return None, ProviderError.timeout("供应商调用超时")
        except httpx.HTTPError as error:
            return None, ProviderError.unavailable(f"供应商连接失败: {type(error).__name__}")
        if response.status_code >= 400:
            return None, self._status_error(response.status_code, response.text)
        if len(response.content) > self._max_bytes:
            return None, ProviderError.invalid_request("供应商响应体超出大小限制")
        return response, None

    # ------------------------------------------------------------------- health

    def health(self) -> ProviderHealth:
        response, error = self._request("GET", "models")
        if error is not None:
            return ProviderHealth(code=self.code, healthy=False, detail=error.message)
        assert response is not None
        return ProviderHealth(code=self.code, healthy=True, detail="HTTP 200")

    def list_models(self) -> tuple[list[str], ProviderError | None]:
        """读取上游模型标识：OpenAI 兼容网关的 ``GET /v1/models`` 口径。

        接入界面用它把可选模型列出来直接勾选，不必手抄模型名。失败时把错误
        一并返回，由调用方决定是提示重试还是标记供应商不可用。
        """
        response, error = self._request("GET", "models")
        if error is not None:
            return [], error
        assert response is not None
        try:
            payload = response.json()
        except ValueError:
            return [], ProviderError("PROVIDER_BAD_RESPONSE", "上游返回的不是合法 JSON")
        rows = payload.get("data") if isinstance(payload, dict) else None
        models: list[str] = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            model_id = str(row.get("id") or "").strip()
            if model_id and model_id not in models:
                models.append(model_id)
        return models, None

    # ----------------------------------------------------------------- generate

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.capability not in self.capabilities:
            return GenerationResult(
                status="failed",
                error=ProviderError.unsupported_capability(
                    f"供应商 {self.code} 未声明能力 '{request.capability}'"
                ),
            )
        if request.capability is Capability.TEXT_GENERATION:
            return self._generate_text(request)
        if request.capability is Capability.IMAGE_GENERATION:
            return self._generate_image(request)
        if request.capability is Capability.TTS:
            return self._generate_speech(request)
        if request.capability is Capability.EMBEDDING:
            return self._generate_embedding(request)
        if request.capability is Capability.VIDEO_GENERATION:
            return self._generate_video(request)
        return GenerationResult(
            status="failed",
            error=ProviderError.unsupported_capability(
                f"适配器尚未实现 '{request.capability}' 的调用约定"
            ),
        )

    def _generate_text(self, request: GenerationRequest) -> GenerationResult:
        """文本生成：请求体与参数映射复用统一模块的 OpenAI 规则。

        直连 HTTP 与 LiteLLM SDK 两条链路对「平台参数怎么翻译成上游参数」
        必须给出同一个答案，否则同一份档案在两种接入方式下行为不一致。
        """
        params = GenerationParams.from_mapping(request.parameters)
        body = OPENAI_RULES.build_chat_body(request.prompt, params, request.model_code)
        # 本机推理型小模型默认先输出思考再给正文：只要结构化结果时必须能关掉，
        # 否则正文会被思考挤空、解析只能降级成原文。
        if request.parameters.get("disable_thinking"):
            body["chat_template_kwargs"] = {"enable_thinking": False}
        response, error = self._request("POST", "chat", json_body=body)
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        try:
            payload = response.json()
            text = payload["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商文本响应结构无效")
            )
        usage = payload.get("usage") or {}
        total = int(usage.get("total_tokens") or 0)
        return GenerationResult(
            status="succeeded",
            output={"kind": "text", "text": str(text), "checksum": _sha(text)},
            usage={
                "unit": "token",
                "quantity": total or 1,
                "source": "provider",
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
            },
            provider_task_id=str(payload.get("id") or "") or None,
        )

    def _generate_image(self, request: GenerationRequest) -> GenerationResult:
        width = int(request.parameters.get("width", 1024))
        height = int(request.parameters.get("height", 1024))
        body = {
            "model": request.model_code,
            "prompt": request.prompt,
            "n": 1,
            "size": f"{width}x{height}",
            "response_format": "b64_json",
        }
        response, error = self._request("POST", "images", json_body=body)
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        try:
            item = response.json()["data"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商图像响应结构无效")
            )
        encoded = item.get("b64_json")
        if not encoded:
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request(
                    "供应商未返回内联图像（仅支持 b64_json 响应）"
                ),
            )
        try:
            base64.b64decode(encoded, validate=True)
        except ValueError:
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商图像编码无效")
            )
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "image",
                "mime_type": "image/png",
                "width": width,
                "height": height,
                "content_base64": encoded,
                "placeholder": False,
            },
            usage={"unit": "image", "quantity": 1, "source": "provider"},
        )

    def _generate_video(self, request: GenerationRequest) -> GenerationResult:
        """视频能力按网关约定取内联字节：POST /videos 回 data[0].b64_json。

        与图像同一套思路——适配器不碰存储，只把字节交回业务侧落盘。
        """
        width = int(request.parameters.get("width", 720))
        height = int(request.parameters.get("height", 1280))
        seconds = float(request.parameters.get("duration_seconds", 5))
        body = {
            "model": request.model_code,
            "prompt": request.prompt,
            "seconds": seconds,
            "size": f"{width}x{height}",
            "response_format": "b64_json",
        }
        response, error = self._request("POST", "videos", json_body=body)
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        try:
            item = response.json()["data"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商视频响应结构无效")
            )
        encoded = item.get("b64_json")
        if not encoded:
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request(
                    "供应商未返回内联视频（仅支持 b64_json 响应）"
                ),
            )
        try:
            base64.b64decode(encoded, validate=True)
        except ValueError:
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商视频编码无效")
            )
        mime = str(item.get("mime_type") or "video/mp4")
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "video",
                "mime_type": mime,
                "width": width,
                "height": height,
                "duration_seconds": seconds,
                "content_base64": encoded,
                "placeholder": False,
            },
            usage={"unit": "video", "quantity": 1, "source": "provider"},
        )

    def _generate_embedding(self, request: GenerationRequest) -> GenerationResult:
        """OpenAI 兼容嵌入：POST /embeddings，回传向量与用量。

        向量不落素材库，业务侧按自己的知识库结构决定存储位置；适配器只保证
        协议转换、尺寸上限与错误口径一致。
        """
        body = {"model": request.model_code, "input": request.prompt}
        response, error = self._request("POST", "embeddings", json_body=body)
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        try:
            payload = response.json()
            vector = payload["data"][0]["embedding"]
        except (ValueError, KeyError, IndexError, TypeError):
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request("供应商嵌入响应结构无效"),
            )
        if not isinstance(vector, list) or not vector:
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request("供应商未返回有效向量"),
            )
        usage = payload.get("usage") or {}
        total = int(usage.get("total_tokens") or usage.get("prompt_tokens") or 0)
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "embedding",
                "dimensions": len(vector),
                "vector": vector,
            },
            usage={
                "unit": "token",
                "quantity": total or 1,
                "source": "provider",
                "prompt_tokens": int(usage.get("prompt_tokens") or total or 0),
            },
            provider_task_id=str(payload.get("id") or "") or None,
        )

    def _generate_speech(self, request: GenerationRequest) -> GenerationResult:
        audio_format = str(request.parameters.get("format", "mp3"))
        body = {
            "model": request.model_code,
            "input": request.prompt,
            "voice": str(request.parameters.get("voice", "alloy")),
            "response_format": audio_format,
        }
        response, error = self._request(
            "POST", "speech", json_body=body, accept="audio/mpeg"
        )
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        if not response.content:
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商未返回音频内容")
            )
        mime = response.headers.get("content-type", "audio/mpeg").split(";")[0].strip()
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "audio",
                "mime_type": mime or "audio/mpeg",
                "format": audio_format,
                "content_base64": base64.b64encode(response.content).decode("ascii"),
                "checksum": _sha_bytes(response.content),
                "placeholder": False,
            },
            usage={
                "unit": "character",
                "quantity": max(len(request.prompt), 1),
                "source": "provider",
            },
        )


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
