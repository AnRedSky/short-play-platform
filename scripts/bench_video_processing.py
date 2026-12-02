"""视频处理能力基准：超分、降噪锐化、去抖的耗时与画质对照，供接入取舍使用。

做法：造一条竖版一千零八十乘一千九百二十的参考源，先降采样到五百四十乘九百六十当作「低清原片」，
再分别用三种处理路径拉回原分辨率，逐条量墙钟耗时、倍速与相对参考源的峰值信噪比、结构相似度。
所有对比都以同一条参考源为基准，避免拿不同素材比较。

    uv run python scripts/bench_video_processing.py
    uv run python scripts/bench_video_processing.py --seconds 20 --work .bench-vp
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.infrastructure.media import MediaBinaries  # noqa: E402

WIDTH_HD, HEIGHT_HD = 1080, 1920
WIDTH_SD, HEIGHT_SD = 540, 960


def _run(command: list[str]) -> str:
    done = subprocess.run(command, check=True, capture_output=True, text=True)  # noqa: S603
    return done.stderr


def build_reference(ffmpeg: str, work: Path, seconds: int) -> Path:
    """参考源带高频细节与轻微噪声：纯色块会把超分差异抹平，测不出处理增益。"""
    work.mkdir(parents=True, exist_ok=True)
    target = work / f"reference_{WIDTH_HD}x{HEIGHT_HD}_{seconds}s.mp4"
    if target.is_file() and target.stat().st_size > 0:
        return target
    _run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size={WIDTH_HD}x{HEIGHT_HD}:rate=25:duration={seconds}",
            "-vf",
            "noise=alls=8:allf=t",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ]
    )
    return target


def build_lowres(ffmpeg: str, work: Path, reference: Path) -> Path:
    target = work / f"lowres_{WIDTH_SD}x{HEIGHT_SD}.mp4"
    if target.is_file() and target.stat().st_size > 0:
        return target
    _run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(reference),
            "-vf",
            f"scale={WIDTH_SD}:{HEIGHT_SD}:flags=bicubic",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ]
    )
    return target


def measure(ffmpeg: str, reference: Path, source: Path, work: Path, name: str, vf: str) -> dict:
    output = work / f"{name}.mp4"
    filters = f"{vf},scale={WIDTH_HD}:{HEIGHT_HD}:flags=lanczos" if vf else (
        f"scale={WIDTH_HD}:{HEIGHT_HD}:flags=lanczos"
    )
    started = time.perf_counter()
    _run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(source),
            "-vf",
            filters,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(output),
        ]
    )
    elapsed = time.perf_counter() - started

    report = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(output),
            "-i",
            str(reference),
            "-lavfi",
            "[0:v][1:v]psnr;[0:v][1:v]ssim",
            "-f",
            "null",
            "-",
        ]
    )
    psnr = re.search(r"average:([0-9.]+|inf)", report)
    ssim = re.search(r"All:([0-9.]+)", report)
    return {
        "name": name,
        "filter": vf or "仅上采样",
        "seconds": round(elapsed, 2),
        "sizeMb": round(output.stat().st_size / 1024 / 1024, 2),
        "psnr": None if psnr is None or psnr.group(1) == "inf" else float(psnr.group(1)),
        "ssim": float(ssim.group(1)) if ssim else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--work", default=".bench-vp")
    args = parser.parse_args()

    ffmpeg = MediaBinaries().require_ffmpeg()
    work = (ROOT / args.work).resolve()
    reference = build_reference(ffmpeg, work, args.seconds)
    lowres = build_lowres(ffmpeg, work, reference)

    rows = [
        measure(ffmpeg, reference, lowres, work, "upscale_only", ""),
        measure(
            ffmpeg,
            reference,
            lowres,
            work,
            "upscale_denoise_sharpen",
            "hqdn3d=4:3:6:4.5,unsharp=5:5:0.8:5:5:0.0",
        ),
        measure(ffmpeg, reference, lowres, work, "upscale_deshake", "deshake=rx=16:ry=16"),
    ]

    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    print(json.dumps({"seconds": args.seconds, "source": str(lowres.name)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
