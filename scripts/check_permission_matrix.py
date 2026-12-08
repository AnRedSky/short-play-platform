#!/usr/bin/env python3
"""权限矩阵门禁（BAS-09）。

用法：

    python scripts/check_permission_matrix.py            # 校验，漂移即失败
    python scripts/check_permission_matrix.py --update   # 审核通过后重新冻结快照

校验三件事：

1. 目录里的每个权限点都在矩阵里，且状态可解释（route / alias / unused）；
2. 受控接口没有漏网：除公共入口外，每条路由都必须声明权限；
3. 当前代码生成的矩阵与冻结快照一致——新增动作没补矩阵，这一步就会失败。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from app.domains.roles import permission_matrix  # noqa: E402

SNAPSHOT = REPO_ROOT / "docs" / "04-接口与契约" / "contracts" / "permission-matrix.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="校验权限矩阵与代码一致性")
    parser.add_argument("--update", action="store_true", help="重新生成快照文件")
    args = parser.parse_args()

    actual = permission_matrix.build_matrix()
    if args.update:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(
            json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"[permission-matrix] 已写入快照：{SNAPSHOT.relative_to(REPO_ROOT)}")
        return 0

    problems: list[str] = []
    for row in actual["permissions"]:
        if row["enforcement"] == "unused":
            problems.append(f"{row['code']} 既没有受控接口，也没有登记别名")
        if row["enforcement"] == "alias" and not row.get("alias_of"):
            problems.append(f"{row['code']} 标记为别名但缺少目标权限")
        if not row["summary"]:
            problems.append(f"{row['code']} 缺少业务口径说明")
    for record in actual["unguarded"]:
        where = f"{record['domain']}/{record['handler']}"
        problems.append(
            f"未受控接口：{record['method']} {record['path']}（{where}）"
        )

    if not SNAPSHOT.is_file():
        problems.append(f"快照缺失：{SNAPSHOT.relative_to(REPO_ROOT)}，先执行 --update")
        expected = {"permissions": []}
    else:
        expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        diff = permission_matrix.matrix_diff(expected, actual)
        for code in diff["missing"]:
            problems.append(f"矩阵缺失权限点：{code}")
        for code in diff["extra"]:
            problems.append(f"矩阵多出权限点：{code}")
        for code in diff["drifted"]:
            problems.append(f"权限点动作漂移：{code}（接口增减未更新矩阵）")
        if expected.get("unguarded") != actual["unguarded"]:
            problems.append("未受控接口清单与快照不一致")

    if problems:
        print("[permission-matrix] 失败：")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(
        f"[permission-matrix] 通过：{len(actual['permissions'])} 个权限点、"
        f"{actual['route_count']} 条路由，无未受控接口"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
