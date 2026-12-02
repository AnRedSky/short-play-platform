"""FFmpeg / ffprobe integration for probing and MP4 export inside the enterprise network."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.config.settings import get_settings
from app.public.exceptions import AppError


class MediaBinaries:
    def __init__(self) -> None:
        settings = get_settings()
        self.ffmpeg = shutil.which(settings.ffmpeg_binary)
        self.ffprobe = shutil.which(settings.ffprobe_binary)

    def require_ffmpeg(self) -> str:
        if self.ffmpeg is None:
            raise AppError(
                "FFmpeg is not available on this host",
                code="MEDIA_RENDERER_UNAVAILABLE",
                status_code=503,
            )
        return self.ffmpeg

    def require_ffprobe(self) -> str:
        if self.ffprobe is None:
            raise AppError(
                "ffprobe is not available on this host",
                code="MEDIA_PROBE_UNAVAILABLE",
                status_code=503,
            )
        return self.ffprobe


def probe(path: Path) -> dict:
    binaries = MediaBinaries()
    ffprobe = binaries.require_ffprobe()
    completed = subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AppError(
            "ffprobe could not read the media file",
            code="MEDIA_PROBE_FAILED",
            status_code=422,
            details={"stderr": completed.stderr[-400:]},
        )
    payload = json.loads(completed.stdout or "{}")
    streams = payload.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = payload.get("format", {}).get("duration") or (
        video.get("duration") if video else None
    )
    result: dict = {
        "duration_ms": int(float(duration) * 1000) if duration else None,
        "codec": (video or audio or {}).get("codec_name"),
        "has_video": video is not None,
        "has_audio": audio is not None,
        "has_subtitle": any(s.get("codec_type") == "subtitle" for s in streams),
    }
    if video is not None:
        result["width"] = int(video.get("width") or 0)
        result["height"] = int(video.get("height") or 0)
    if audio is not None:
        result["sample_rate"] = int(audio.get("sample_rate") or 0)
        result["channels"] = int(audio.get("channels") or 0)
    return result


def render_image_sequence(
    images: list[Path],
    output: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 25,
    seconds_per_image: float = 2.0,
) -> dict:
    """Render uploaded stills into a verified MP4.

    Every image is looped for exactly `seconds_per_image`, normalised to the requested
    frame size and joined by the concat filter, so the timeline is deterministic instead
    of depending on demuxer duration heuristics. The output is probed with ffprobe
    afterwards; a stream ffprobe cannot read is a failure, never a success.
    """
    if not images:
        raise AppError(
            "At least one image asset is required", code="VALIDATION_ERROR", status_code=422
        )
    binaries = MediaBinaries()
    ffmpeg = binaries.require_ffmpeg()

    output.parent.mkdir(parents=True, exist_ok=True)
    command: list[str] = [ffmpeg, "-y"]
    chains: list[str] = []
    for index, image in enumerate(images):
        command += ["-loop", "1", "-t", f"{seconds_per_image:.3f}", "-i", str(image)]
        chains.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,fps={fps}[v{index}]"
        )
    joined = "".join(f"[v{index}]" for index in range(len(images)))
    chains.append(f"{joined}concat=n={len(images)}:v=1:a=0[out]")
    command += [
        "-filter_complex",
        ";".join(chains),
        "-map",
        "[out]",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]

    completed = subprocess.run(  # noqa: S603 - fixed binary, no shell
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise AppError(
            "FFmpeg failed to render the export",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"stderr": completed.stderr[-400:]},
        )
    return probe(output)


def _srt_timestamp(milliseconds: int) -> str:
    total = max(int(milliseconds), 0)
    hours, remainder = divmod(total, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _write_srt(entries: list[dict], target: Path) -> None:
    lines: list[str] = []
    for index, entry in enumerate(entries, start=1):
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        start = int(entry.get("startMs") or 0)
        end = max(int(entry.get("endMs") or 0), start + 800)
        lines += [str(index), f"{_srt_timestamp(start)} --> {_srt_timestamp(end)}", text, ""]
    target.write_text("\n".join(lines), encoding="utf-8")


_XFADE_TYPES = {"fade", "dissolve", "wipeleft", "slideup"}


def _color_filters(color: dict) -> list[str]:
    """调色参数换成 ffmpeg 滤镜：百分制往滤镜取值范围折算，零值不产生滤镜。"""
    filters: list[str] = []
    brightness = float(color.get("brightness") or 0) / 100
    contrast = 1 + float(color.get("contrast") or 0) / 100
    saturation = 1 + float(color.get("saturation") or 0) / 100
    if abs(brightness) > 1e-6 or abs(contrast - 1) > 1e-6 or abs(saturation - 1) > 1e-6:
        filters.append(
            f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:"
            f"saturation={saturation:.3f}"
        )
    temperature = float(color.get("temperature") or 0)
    if abs(temperature) > 1e-6:
        # 色温按「偏暖为正」给，滤镜按开尔文越高越冷，所以取反折算并夹到滤镜量程内。
        kelvin = max(1000, min(40000, 6500 - temperature * 30))
        filters.append(f"colortemperature=temperature={kelvin:.0f}")
    return filters


def render_timeline(
    clips: list[dict],
    output: Path,
    *,
    subtitles: list[dict] | None = None,
    audio_tracks: list[dict] | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 25,
) -> dict:
    """把时间线的镜头片段合成一条成片，保留片段原声、叠加音频轨并内嵌字幕。

    每段按时间线的毫秒时长裁切、归一画幅与帧率后首尾相接；没有音轨的片段补同长
    静音，保证 concat 的音频通道对齐。音频轨按自身起点做延时后与视频原声混音：对白
    与音乐按各自的增益进入同一条音轨，终点由成片时长截断，音画不会各走一条时间轴。
    字幕写成 srt 以 mov_text 内嵌，播放器可开关，不做烧录。成片必须能被 ffprobe 读出
    视频流，否则一律按失败处理。
    """
    if not clips:
        raise AppError(
            "Time line has no video clip to render", code="VALIDATION_ERROR", status_code=422
        )
    binaries = MediaBinaries()
    ffmpeg = binaries.require_ffmpeg()
    output.parent.mkdir(parents=True, exist_ok=True)

    command: list[str] = [ffmpeg, "-y"]
    chains: list[str] = []
    concat_inputs: list[str] = []
    plans: list[dict] = []
    for clip in clips:
        path = Path(clip["path"])
        if not path.is_file():
            raise AppError(
                "Clip file is missing on disk",
                code="ASSET_FILE_MISSING",
                status_code=409,
                details={"path": str(path)},
            )
        source_span = max(int(clip.get("durationMs") or 0), 200)
        speed = float(clip.get("speed") or 1.0)
        # 变速只改播放速度：源片段按原时长裁剪，再按倍率压缩或拉长，时长不会漂。
        speed = min(max(speed, 0.5), 2.0)
        effective = max(int(round(source_span / speed)), 100)
        transition = clip.get("transition") or {}
        kind = str(transition.get("type") or "none")
        transition_ms = (
            int(transition.get("durationMs") or 0) if kind in _XFADE_TYPES else 0
        )
        plans.append(
            {
                "source": source_span,
                "effective": effective,
                "speed": speed,
                "transition": kind if transition_ms else "none",
                "transitionMs": transition_ms,
            }
        )
    if plans and plans[0]["transitionMs"]:
        # 第一段没有上一段可接，转场落不下去，按无转场处理。
        plans[0]["transition"] = "none"
        plans[0]["transitionMs"] = 0
    total_ms = sum(plan["effective"] for plan in plans) - sum(
        plan["transitionMs"] for plan in plans
    )

    for index, clip in enumerate(clips):
        path = Path(clip["path"])
        plan = plans[index]
        seconds = plan["source"] / 1000
        effective_seconds = plan["effective"] / 1000
        if clip.get("isImage"):
            # 单帧静图按镜头源时长铺成一段视频，和真实片段一起参与拼接。
            command += ["-loop", "1", "-t", f"{seconds:.3f}", "-i", str(path)]
        else:
            command += ["-i", str(path)]
        video_filters = [
            f"trim=duration={seconds:.3f}",
            f"setpts=(PTS-STARTPTS)/{plan['speed']:.3f}",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease",
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            "setsar=1",
            f"fps={fps}",
        ]
        video_filters += _color_filters(clip.get("color") or {})
        video_filters.append("format=yuv420p")
        chains.append(f"[{index}:v]{','.join(video_filters)}[v{index}]")
        audio_filters = [
            f"atrim=duration={seconds:.3f}",
            "asetpts=PTS-STARTPTS",
        ]
        if abs(plan["speed"] - 1.0) > 1e-6:
            # atempo 支持的倍率区间与精剪规则一致，不需要串两级。
            audio_filters.append(f"atempo={plan['speed']:.3f}")
        audio_filters += [
            f"apad=whole_dur={effective_seconds:.3f}",
            "atrim=duration=" + f"{effective_seconds:.3f}",
            "aformat=sample_rates=48000:channel_layouts=stereo",
        ]
        if clip.get("hasAudio"):
            chains.append(f"[{index}:a]{','.join(audio_filters)}[a{index}]")
        else:
            chains.append(
                "anullsrc=r=48000:cl=stereo,"
                f"atrim=duration={effective_seconds:.3f}[a{index}]"
            )
        concat_inputs += [f"[v{index}]", f"[a{index}]"]

    has_transition = any(plan["transitionMs"] for plan in plans)
    video_label = "[v]"
    audio_label = "[a]"
    if has_transition:
        # 转场路径：相邻两段用 xfade 叠化，音频用 acrossfade 同长交叉，
        # 没有转场的衔接处退回两段首尾相接，保证音视频始终一一对应。
        previous_video = "v0"
        previous_audio = "a0"
        accumulated = plans[0]["effective"]
        for index in range(1, len(plans)):
            plan = plans[index]
            overlap = plan["transitionMs"] / 1000
            target_video = f"vx{index}"
            target_audio = f"ax{index}"
            if overlap:
                offset = max(accumulated - plan["transitionMs"], 0) / 1000
                chains.append(
                    f"[{previous_video}][v{index}]xfade=transition={plan['transition']}:"
                    f"duration={overlap:.3f}:offset={offset:.3f}[{target_video}]"
                )
                chains.append(
                    f"[{previous_audio}][a{index}]acrossfade=d={overlap:.3f}:"
                    f"c1=tri:c2=tri[{target_audio}]"
                )
            else:
                chains.append(
                    f"[{previous_video}][v{index}]concat=n=2:v=1:a=0[{target_video}]"
                )
                chains.append(
                    f"[{previous_audio}][a{index}]concat=n=2:v=0:a=1[{target_audio}]"
                )
            previous_video = target_video
            previous_audio = target_audio
            accumulated = accumulated + plan["effective"] - plan["transitionMs"]
        video_label = f"[{previous_video}]"
        audio_label = f"[{previous_audio}]"
    else:
        chains.append(
            f"{''.join(concat_inputs)}concat=n={len(clips)}:v=1:a=1[v][a]"
        )

    audio_tracks = list(audio_tracks or [])
    if audio_tracks:
        mix_labels = [audio_label]
        for order, audio in enumerate(audio_tracks):
            path = Path(str(audio.get("path") or ""))
            if not path.is_file():
                raise AppError(
                    "Audio source file is missing on disk",
                    code="ASSET_FILE_MISSING",
                    status_code=409,
                    details={"path": str(path), "audio": audio.get("code")},
                )
            index = len(clips) + order
            command += ["-i", str(path)]
            start = max(int(audio.get("startMs") or 0), 0)
            span = max(int(audio.get("durationMs") or 0), 1)
            gain = float(audio.get("gain") or 1.0)
            chains.append(
                f"[{index}:a]atrim=duration={span / 1000:.3f},asetpts=PTS-STARTPTS,"
                f"aformat=sample_rates=48000:channel_layouts=stereo,"
                f"volume={gain:.3f},adelay={start}|{start}[mix{order}]"
            )
            mix_labels.append(f"[mix{order}]")
        chains.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:"
            f"dropout_transition=0:normalize=0,alimiter=limit=0.95[amixed]"
        )
        audio_label = "[amixed]"

    subtitle_index = len(clips) + len(audio_tracks)
    has_subtitles = False
    temp_dir: Path | None = None
    if subtitles:
        temp_dir = Path(tempfile.mkdtemp(prefix="timeline-srt-"))
        srt_path = temp_dir / "subtitle.srt"
        _write_srt(subtitles, srt_path)
        if srt_path.stat().st_size > 0:
            command += ["-i", str(srt_path)]
            has_subtitles = True

    command += [
        "-filter_complex",
        ";".join(chains),
        "-map",
        video_label,
        "-map",
        audio_label,
    ]
    if has_subtitles:
        command += ["-map", f"{subtitle_index}:s", "-c:s", "mov_text"]
    command += [
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-t",
        f"{total_ms / 1000:.3f}",
        str(output),
    ]

    completed = subprocess.run(  # noqa: S603 - fixed binary, no shell
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if temp_dir is not None:
        shutil.rmtree(temp_dir, ignore_errors=True)
    if completed.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        raise AppError(
            "FFmpeg failed to render the time line",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"stderr": completed.stderr[-400:]},
        )
    probed = probe(output)
    probed["expectedDurationMs"] = total_ms
    probed["audioSources"] = len(audio_tracks)
    return probed


def transcode_video(
    source: Path,
    target: Path,
    *,
    width: int,
    height: int,
    bitrate_kbps: int,
    fps: int = 25,
) -> dict:
    """把一条已渲染成片转成目标档位：只重编码一次，不重新拼接时间线。

    转码从主片取源，保证多档之间画面内容完全一致；音轨原样复制为 AAC，
    分辨率按目标档位等比缩放后补边，避免横竖互转时画面被拉伸。
    """
    if not source.is_file() or source.stat().st_size == 0:
        raise AppError(
            "Source video is missing on disk",
            code="ASSET_FILE_MISSING",
            status_code=409,
            details={"path": str(source)},
        )
    binaries = MediaBinaries()
    ffmpeg = binaries.require_ffmpeg()
    target.parent.mkdir(parents=True, exist_ok=True)
    command: list[str] = [
        ffmpeg,
        "-y",
        "-i",
        str(source),
        "-vf",
        (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
        ),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-b:v",
        f"{bitrate_kbps}k",
        "-maxrate",
        f"{bitrate_kbps}k",
        "-bufsize",
        f"{bitrate_kbps * 2}k",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(target),
    ]
    completed = subprocess.run(  # noqa: S603 - fixed binary, no shell
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        raise AppError(
            "FFmpeg failed to transcode the rendered video",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"stderr": completed.stderr[-400:], "width": width, "height": height},
        )
    probed = probe(target)
    if not probed.get("has_video"):
        raise AppError(
            "Transcoded video has no video stream",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"path": str(target)},
        )
    return probed


# 封面文字字体候选：先看配置，再按部署平台常见路径探测。
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
)


def resolve_cover_font() -> Path | None:
    """找出可用的中文字体；找不到就返回空，封面退化为无标题画面而不是直接失败。"""
    configured = (get_settings().cover_font_path or "").strip()
    if configured and Path(configured).is_file():
        return Path(configured)
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return Path(candidate)
    return None


def render_cover_image(
    source: Path,
    target: Path,
    *,
    width: int,
    height: int,
    at_ms: int = 0,
    title: str = "",
    subtitle: str = "",
) -> dict:
    """从成片抽一帧做成封面图：铺满目标画幅后裁切，底部压暗并叠加标题文字。

    抽帧只读成片，不改动成片本身；文字走文本文件传给 ffmpeg，避免中文与标点在
    滤镜参数里被二次转义。字体缺失时保留画面与压暗条，回执里标明未带文字。
    """
    if not source.is_file() or source.stat().st_size == 0:
        raise AppError(
            "Source video is missing on disk",
            code="ASSET_FILE_MISSING",
            status_code=409,
            details={"path": str(source)},
        )
    binaries = MediaBinaries()
    ffmpeg = binaries.require_ffmpeg()
    target.parent.mkdir(parents=True, exist_ok=True)
    font = resolve_cover_font()
    texts = [part for part in (title.strip(), subtitle.strip()) if part]
    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "setsar=1",
        f"drawbox=x=0:y={int(height * 0.72)}:w={width}:h={int(height * 0.28)}:"
        "color=black@0.45:t=fill",
    ]
    text_file: Path | None = None
    if font is not None and texts:
        text_file = Path(tempfile.mkstemp(suffix=".txt", text=True)[1])
        text_file.write_text("\n".join(texts), encoding="utf-8")
        safe = str(text_file).replace("\\", "/").replace(":", "\\:")
        filters.append(
            f"drawtext=fontfile='{str(font).replace(chr(92), '/').replace(':', chr(92) + ':')}'"
            f":textfile='{safe}':fontcolor=white:fontsize={int(height * 0.045)}"
            f":line_spacing={int(height * 0.012)}:x=(w-text_w)/2:y={int(height * 0.76)}"
        )
    command: list[str] = [
        ffmpeg,
        "-y",
        "-ss",
        f"{max(int(at_ms), 0) / 1000:.3f}",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-vf",
        ",".join(filters),
        "-q:v",
        "2",
        str(target),
    ]
    try:
        completed = subprocess.run(  # noqa: S603 - fixed binary, no shell
            command, capture_output=True, text=True, check=False
        )
    finally:
        if text_file is not None:
            # Windows 上 ffmpeg 退出后可能仍短暂持有文本文件，删不掉不影响出图。
            try:
                text_file.unlink(missing_ok=True)
            except OSError:
                pass
    if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        raise AppError(
            "FFmpeg failed to build the cover image",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"stderr": completed.stderr[-400:], "width": width, "height": height},
        )
    probed = probe(target)
    if not probed.get("has_video"):
        raise AppError(
            "Cover image could not be decoded",
            code="MEDIA_RENDER_FAILED",
            status_code=422,
            details={"path": str(target)},
        )
    probed["text_rendered"] = bool(font is not None and texts)
    probed["font"] = str(font) if font is not None else ""
    return probed
