"""媒体转码能力基准：逐档实测耗时、体积与码率偏差，供设备规格与并发决策。

造一条测试源（默认竖版一千零八十乘一千九百二十、三十秒、约一万二千千比特每秒），
按交付域的档位矩阵逐档转码，记录墙钟耗时、倍速、输出体积与实测码率；再并发两档，
观察多核争用后的增益。

    uv run python scripts/bench_transcode.py
    uv run python scripts/bench_transcode.py --seconds 90 --work .bench
"""

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.domains.delivery.constants import TRANSCODE_PROFILES  # noqa: E402
from app.infrastructure.media import MediaBinaries, probe, transcode_video  # noqa: E402


def build_source(work: Path, seconds: int) -> Path:
    """造一条以画面噪声与正弦音为主的测试源，码率高于最高档，便于观察降码率行为。"""
    work.mkdir(parents=True, exist_ok=True)
    source = work / f"source_1080x1920_{seconds}s.mp4"
    if source.is_file() and source.stat().st_size > 0:
        return source
    ffmpeg = MediaBinaries().require_ffmpeg()
    command = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size=1080x1920:rate=25:duration={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-b:v",
        "12000k",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        str(source),
    ]
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603 - fixed binary
    return source


def measure(source: Path, work: Path, profile: dict) -> dict:
    target = work / f"{profile['code']}.mp4"
    if target.exists():
        target.unlink()
    started = time.perf_counter()
    probed = transcode_video(
        source,
        target,
        width=profile["width"],
        height=profile["height"],
        bitrate_kbps=profile["bitrate_kbps"],
    )
    elapsed = time.perf_counter() - started
    size = target.stat().st_size
    seconds = float(probed.get("duration_ms") or 30000) / 1000
    actual_kbps = size * 8 / seconds / 1000
    return {
        "code": profile["code"],
        "label": profile["label"],
        "target": f"{profile['width']}x{profile['height']}",
        "target_kbps": profile["bitrate_kbps"],
        "actual": f"{probed.get('width')}x{probed.get('height')}",
        "seconds": round(seconds, 2),
        "elapsed": round(elapsed, 2),
        "speed": round(seconds / elapsed, 2) if elapsed else 0,
        "size_kb": round(size / 1024, 1),
        "actual_kbps": round(actual_kbps),
        "deviation": round(
            (actual_kbps - profile["bitrate_kbps"]) / profile["bitrate_kbps"] * 100, 1
        ),
        "has_audio": bool(probed.get("has_audio")),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="媒体转码能力基准")
    parser.add_argument("--seconds", type=int, default=30, help="测试源时长，单位秒")
    parser.add_argument("--work", default=".bench", help="工作目录，相对仓库根")
    args = parser.parse_args()

    work = ROOT / args.work
    source = build_source(work, args.seconds)
    version = (
        subprocess.run(  # noqa: S603 - fixed binary
            [MediaBinaries().require_ffmpeg(), "-version"], capture_output=True, text=True
        )
        .stdout.splitlines()[0]
    )
    source_probe = probe(source)
    print(f"编码器 {version}")
    print(f"逻辑核数 {os.cpu_count()}")

    serial = [measure(source, work, profile) for profile in TRANSCODE_PROFILES]
    for row in serial:
        print(
            f"{row['code']:<20} {row['actual']:<10} 目标 {row['target_kbps']:>5}k "
            f"实测 {row['actual_kbps']:>5}k 偏差 {row['deviation']:>5}% "
            f"耗时 {row['elapsed']:>5}s 倍速 {row['speed']:>5}x 体积 {row['size_kb']:>8}KB"
        )

    started = time.perf_counter()
    busy = [TRANSCODE_PROFILES[0], TRANSCODE_PROFILES[3]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda item: measure(source, work, item), busy))
    parallel = time.perf_counter() - started

    vertical = {"master_vertical", "horizontal_1080", "preview_vertical"}
    picked = [row for row in serial if row["code"] in vertical]
    summary = {
        "encoder": version,
        "cpu": os.cpu_count(),
        "source": {
            "width": source_probe.get("width"),
            "height": source_probe.get("height"),
            "seconds": round((source_probe.get("duration_ms") or 0) / 1000, 2),
            "size_kb": round(source.stat().st_size / 1024, 1),
        },
        "serial": serial,
        "vertical_three": {
            "elapsed": round(sum(row["elapsed"] for row in picked), 2),
            "size_kb": round(sum(row["size_kb"] for row in picked), 1),
        },
        "parallel_two_1080": round(parallel, 2),
        "serial_two_1080": round(
            next(row["elapsed"] for row in serial if row["code"] == "master_vertical")
            + next(row["elapsed"] for row in serial if row["code"] == "horizontal_1080"),
            2,
        ),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
