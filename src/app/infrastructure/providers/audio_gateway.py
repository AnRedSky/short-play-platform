"""音频生成网关适配器：配乐与音效两类能力共用一个文本到音频的调用约定。

与图像、视频适配器同一套边界：只做协议转换，回内联字节，落盘、校验和与
音频台账都由业务侧负责；密钥不落日志，端点每次调用前重新校验。

约定（网关侧）：

* ``POST {base_url}/audio/generations``
  body 至少含 ``model``、``capability``（music_generation / sound_effect）、
  ``prompt``、``seconds``、``response_format``；回 ``data[0].b64_json``。
* 只透传与本次生成有关的参数（风格、情绪、是否纯音乐、是否循环、音效类别、
  采样率、格式、参考素材键），内部字段（集号、镜号、试跑标记）不上行。

两类能力分开传 ``capability`` 而不是靠提示词猜：网关据此选模型与计费口径，
业务侧也据此决定落「配乐」还是「音效」条目。
"""

from __future__ import annotations

import base64
import hashlib

from app.infrastructure.providers.base import (
    Capability,
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderHealth,
)
from app.infrastructure.providers.openai_compatible import (
    OpenAICompatibleProvider,
    RemoteProviderConfig,
)

ADAPTER_CODE = "audio_gateway"
AUDIO_CAPABILITIES = frozenset({Capability.MUSIC_GENERATION, Capability.SOUND_EFFECT})

DEFAULT_PATHS: dict[str, str] = {
    "audio": "/audio/generations",
    "health": "/health",
}

# 上行白名单：只把网关真正需要的参数带过去，内部编排字段一律不出网。
PASSTHROUGH_KEYS = (
    "genre",
    "mood",
    "instrumental",
    "loop",
    "category",
    "sample_rate",
    "bitrate",
    "reference_storage_key",
)
DEFAULT_FORMAT = "mp3"


class AudioGatewayProvider(OpenAICompatibleProvider):
    """配乐与音效：文本进、音频字节出，其余能力不该路由到这里。"""

    def __init__(self, config: RemoteProviderConfig) -> None:
        super().__init__(config)
        self._paths = {**self._paths, **DEFAULT_PATHS}

    def health(self) -> ProviderHealth:
        """音频网关不一定实现 /models，健康检查按 /health 判。"""
        response, error = self._request("GET", "health")
        if error is not None:
            return ProviderHealth(code=self.code, healthy=False, detail=error.message)
        assert response is not None
        return ProviderHealth(code=self.code, healthy=True, detail="HTTP 200")

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.capability in AUDIO_CAPABILITIES:
            return self._generate_audio(request)
        return super().generate(request)

    def _generate_audio(self, request: GenerationRequest) -> GenerationResult:
        if request.capability not in self.capabilities:
            return GenerationResult(
                status="failed",
                error=ProviderError.unsupported_capability(
                    f"供应商 {self.code} 未声明能力 '{request.capability}'"
                ),
            )
        if not request.prompt.strip():
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request("配乐与音效生成需要提示词"),
            )
        parameters = request.parameters or {}
        seconds = float(parameters.get("duration_seconds") or 0)
        if seconds <= 0:
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request("缺少音频时长，无法生成"),
            )
        audio_format = str(parameters.get("format") or DEFAULT_FORMAT)
        body: dict = {
            "model": request.model_code,
            "capability": str(request.capability),
            "prompt": request.prompt,
            "seconds": seconds,
            "response_format": "b64_json",
            "format": audio_format,
        }
        for key in PASSTHROUGH_KEYS:
            if key in parameters and parameters[key] not in (None, ""):
                body[key] = parameters[key]

        response, error = self._request("POST", "audio", json_body=body)
        if error is not None or response is None:
            return GenerationResult(status="failed", error=error or ProviderError.unavailable())
        try:
            item = response.json()["data"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商音频响应结构无效")
            )
        encoded = item.get("b64_json")
        if not encoded:
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request(
                    "供应商未返回内联音频（仅支持 b64_json 响应；外链音频请先下载后走人工上传）"
                ),
            )
        try:
            data = base64.b64decode(str(encoded), validate=True)
        except ValueError:
            return GenerationResult(
                status="failed", error=ProviderError.invalid_request("供应商音频编码无效")
            )
        mime = str(item.get("mime_type") or "audio/mpeg")
        if not mime.startswith("audio/"):
            return GenerationResult(
                status="failed",
                error=ProviderError.invalid_request(f"供应商返回的不是音频（{mime}）"),
            )
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "audio",
                "mime_type": mime,
                "format": audio_format,
                "duration_seconds": seconds,
                "capability": str(request.capability),
                "content_base64": str(encoded),
                "checksum": hashlib.sha256(data).hexdigest(),
                "placeholder": False,
            },
            usage={
                # 配乐按首、音效按条：能力字典的计费单位决定账单口径，适配器只管如实上报。
                "unit": "track" if request.capability is Capability.MUSIC_GENERATION else "item",
                "quantity": 1,
                "source": "provider",
            },
            provider_task_id=str(item.get("id") or "") or None,
        )
