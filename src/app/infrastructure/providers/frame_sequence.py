"""多帧合成视频适配器：用图像端点逐帧出图，再合成为可入库的 mp4。

适用场景：网关只有图像模型、没有视频模型时，仍要产出真实成片资产。
适配器只回内联字节，落盘、校验和与候选选中仍由业务侧负责。
"""

from __future__ import annotations

import base64
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.infrastructure.providers.base import (
    Capability,
    GenerationRequest,
    GenerationResult,
    ProviderError,
)
from app.infrastructure.providers.openai_compatible import (
    OpenAICompatibleProvider,
    RemoteProviderConfig,
)

ADAPTER_CODE = "frame_sequence"
DEFAULT_FRAMES = 4
DEFAULT_FPS = 4
DEFAULT_SIZE = 256


class FrameSequenceProvider(OpenAICompatibleProvider):
    """视频能力 = N 张关键帧 + ffmpeg 合成；其余能力沿用兼容协议实现。"""

    def __init__(self, config: RemoteProviderConfig) -> None:
        super().__init__(config)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if request.capability is Capability.VIDEO_GENERATION:
            return self._generate_video(request)
        return super().generate(request)

    def _generate_video(self, request: GenerationRequest) -> GenerationResult:
        if shutil.which("ffmpeg") is None:
            return GenerationResult(
                status="failed",
                error=ProviderError.unsupported_capability(
                    "本机没有 ffmpeg，无法把关键帧合成为视频"
                ),
            )
        frames = int(request.parameters.get("frames", DEFAULT_FRAMES))
        fps = int(request.parameters.get("fps", DEFAULT_FPS))
        size = int(request.parameters.get("size", DEFAULT_SIZE))
        frames = max(2, min(frames, 24))
        fps = max(1, min(fps, 30))

        images: list[bytes] = []
        usage_quantity = 0
        for index in range(frames):
            frame_request = GenerationRequest(
                capability=Capability.IMAGE_GENERATION,
                prompt=f"{request.prompt}。关键帧 {index + 1}/{frames}，同一场景连续动作。",
                model_code=request.model_code,
                parameters={"width": size, "height": size},
            )
            result = super().generate(frame_request)
            if result.status != "succeeded":
                return GenerationResult(
                    status="failed",
                    error=result.error
                    or ProviderError.unavailable("关键帧生成失败，视频任务无法继续"),
                )
            encoded = (result.output or {}).get("content_base64")
            if not encoded:
                return GenerationResult(
                    status="failed",
                    error=ProviderError.invalid_request("关键帧缺少内联图像"),
                )
            try:
                images.append(base64.b64decode(str(encoded), validate=True))
            except ValueError:
                return GenerationResult(
                    status="failed",
                    error=ProviderError.invalid_request("关键帧图像编码无效"),
                )
            usage_quantity += 1

        try:
            video = _encode(images, fps=fps)
        except (OSError, subprocess.SubprocessError) as error:
            return GenerationResult(
                status="failed",
                error=ProviderError.unavailable(f"关键帧合成失败：{error}"),
            )
        return GenerationResult(
            status="succeeded",
            output={
                "kind": "video",
                "mime_type": "video/mp4",
                "width": size,
                "height": size,
                "frames": frames,
                "fps": fps,
                "duration_seconds": round(frames / fps, 3),
                "content_base64": base64.b64encode(video).decode(),
                "placeholder": False,
            },
            usage={
                "unit": "frame",
                "quantity": usage_quantity,
                "source": "provider",
            },
        )


def _encode(images: list[bytes], *, fps: int) -> bytes:
    """把同尺寸关键帧编码为 H.264 mp4，返回文件字节。"""
    with tempfile.TemporaryDirectory(prefix="frame-seq-") as workdir:
        root = Path(workdir)
        for index, payload in enumerate(images, start=1):
            (root / f"frame_{index:03d}.png").write_bytes(payload)
        output = root / "clip.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-framerate",
                str(fps),
                "-i",
                str(root / "frame_%03d.png"),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output),
            ],
            check=True,
            timeout=120,
            capture_output=True,
        )
        return output.read_bytes()
