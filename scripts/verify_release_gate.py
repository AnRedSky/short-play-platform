"""发布前门禁：演示数据不得进包，前端调用必须与后端路由全量对齐。

两条都是"曾经回退过、必须防回退"的红线，所以固化成脚本而不是口头约定：

    python scripts/verify_release_gate.py            # dist 存在时必须干净
    python scripts/verify_release_gate.py --skip-dist

退出码非零即阻断提交。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from app.main import app  # noqa: E402
from export_runtime_contracts import (  # noqa: E402
    _duplicate_route_methods,
    _frontend_api_inventory,
    _route_inventory,
)

# 演示层独有标记：演示项目编号、演示持久化键、演示兜底文案、演示错误类型。
DEMO_MARKERS = ("SP-26031", "sp_studio_mock_v3", "mock 未实现接口", "MockHttpError")


def check_contract_alignment() -> list[str]:
    routes = _route_inventory(app)
    frontend = _frontend_api_inventory(routes)
    problems: list[str] = []
    unmatched = frontend["unmatched_frontend_calls"]
    if unmatched:
        for call in unmatched:
            problems.append(f"前端调用未对齐后端路由：{call['method']} {call['paths']}")
    duplicates = _duplicate_route_methods(routes)
    if duplicates:
        problems.append(f"后端存在重复的方法/路径：{duplicates}")
    if frontend["frontend_call_count"] == 0:
        problems.append("未扫描到任何前端调用，契约盘点失效")
    return problems


def check_demo_boundary() -> list[str]:
    dist = ROOT / "web" / "dist"
    if not dist.exists():
        return ["web/dist 不存在：先执行 npm run build 再跑发布门禁"]
    problems: list[str] = []
    for file in dist.rglob("*"):
        if file.suffix not in {".js", ".css", ".html"}:
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        for marker in DEMO_MARKERS:
            if marker in text:
                problems.append(f"生产构建产物含演示数据：{file.relative_to(ROOT)} ← {marker}")
    entry = next(iter(dist.glob("assets/index-*.js")), None)
    if entry is not None:
        text = entry.read_text(encoding="utf-8", errors="ignore")
        mode = re.search(r'/api/v1[\s\S]{0,160}?=(\s*)"(mock|real)"', text)
        if mode is None:
            problems.append("生产构建未找到数据源常量：确认 dataMode 仍在入口依赖链上")
        elif mode.group(2) == "mock":
            problems.append("生产构建的数据源常量仍是 mock")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="发布前门禁")
    parser.add_argument("--skip-dist", action="store_true", help="跳过构建产物检查")
    arguments = parser.parse_args()

    problems = check_contract_alignment()
    if not arguments.skip_dist:
        problems.extend(check_demo_boundary())

    if problems:
        print("发布门禁未通过：")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("发布门禁通过：前端调用与后端路由全量对齐，生产包不含演示数据")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

