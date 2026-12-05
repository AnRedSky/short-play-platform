"""预热本机模型服务：服务重启后第一枪不必再等装载。

用法（本机 LocalAI 起在 11435 时）::

    uv run python scripts/warm_model.py
    uv run python scripts/warm_model.py --model qwen3.5-9b-deepseek-v4-flash --timeout 420

为什么需要它：模型权重在容器首次被请求时才读进内存，本机实测冷启动 20 秒级（放慢盘时要
数分钟）。工作区的生成按钮是同步等待的，用户点到「第一枪」就会以为系统坏了。部署或重启
模型服务后先跑一遍这个脚本，把装载成本挪到没人等的时候。

脚本只发一次极短补全（输出上限 1 个词元），不写业务库、不产生工作区数据；用量记在模型
服务自己的日志里，不进入平台计费台账。
"""

from __future__ import annotations

import argparse
import time

import httpx

DEFAULT_BASE_URL = "http://localhost:11435/v1"
DEFAULT_MODEL = "gemma-4-e4b-it-artemis-q4-0"


def warm(base_url: str, model: str, timeout: float, thinking: bool) -> tuple[bool, str]:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "预热，请只回一个字。"}],
        "max_tokens": 1,
        "temperature": 0,
        "stream": False,
    }
    # 关掉思考链：开着思考时输出上限 1 会让正文为空，等于没预热到解码路径。
    payload["chat_template_kwargs"] = {"enable_thinking": thinking}
    try:
        response = httpx.post(f"{base_url.rstrip('/')}/chat/completions", json=payload, timeout=timeout)
    except httpx.HTTPError as error:
        return False, f"请求失败：{error}"
    if response.status_code != 200:
        return False, f"上游返回 {response.status_code}：{response.text[:200]}"
    return True, "未装载完成"


def wait_ready(base_url: str, timeout: float) -> bool:
    """先等服务端口起来：容器刚重建时直接发补全只会拿到连接被拒。"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{base_url.rstrip('/')}/models", timeout=5)
            if response.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(2)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="预热本机模型服务，避免用户第一次点击就在等装载")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="模型服务地址，默认本机 11435")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="要预热的模型标识")
    parser.add_argument("--timeout", type=float, default=420, help="单次等待上限（秒），慢盘冷启动要放宽")
    parser.add_argument("--attempts", type=int, default=3, help="失败重试次数")
    parser.add_argument("--thinking", action="store_true", help="保留思考链（默认关闭，与工作区生成口径一致）")
    args = parser.parse_args()

    if not wait_ready(args.base_url, min(args.timeout, 60)):
        print(f"[预热] 模型服务没有在 {min(args.timeout, 60):.0f} 秒内就绪，检查容器是否启动")
        return 2

    for attempt in range(1, args.attempts + 1):
        started = time.monotonic()
        ok, detail = warm(args.base_url, args.model, args.timeout, args.thinking)
        elapsed = time.monotonic() - started
        if ok:
            print(f"[预热] {args.model} 就绪，本次请求 {elapsed:.1f} 秒（首次包含装载，之后应降到个位数）")
            return 0
        print(f"[预热] 第 {attempt} 次失败（{elapsed:.1f} 秒）：{detail}")
        if attempt < args.attempts:
            time.sleep(3)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
