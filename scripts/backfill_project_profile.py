"""把历史项目的画像字段从简报里补回来（S7·DAT-06）。

只填空白字段、从不覆盖已有值，可重复执行；解析不出的项目会连同缺失维度一起
打印出来，进人工清单。

    uv run python scripts/backfill_project_profile.py --dry-run
    uv run python scripts/backfill_project_profile.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.domains.projects import profile_backfill  # noqa: E402
from app.infrastructure.db import session_scope  # noqa: E402

FIELD_LABELS = dict(profile_backfill.PROFILE_FIELDS)


def main(argv: list[str]) -> int:
    dry_run = "--dry-run" in argv
    with session_scope() as db:
        result = profile_backfill.backfill(db, dry_run=dry_run)
        report = profile_backfill.coverage(db) if not dry_run else None

    prefix = "预演：将补" if dry_run else "已补"
    print(f"扫描项目 {result['scanned']} 个，{prefix}画像字段 {result['filledTotal']} 处")
    for field, label in profile_backfill.PROFILE_FIELDS:
        count = result["filled"][field]
        if count:
            print(f"  - {label}：{count} 处")
    for item in result["projects"]:
        fields = "、".join(FIELD_LABELS.get(key, key) for key in item["filled"])
        print(f"  · {item['id']} {item['name']}：{fields}")
    if result["manual"]:
        print(f"解析不出、待人工补齐 {len(result['manual'])} 个项目：")
        for item in result["manual"]:
            fields = "、".join(FIELD_LABELS.get(key, key) for key in item["missing"])
            print(f"  ! {item['id']} {item['name']}：缺 {fields}")
    if report is not None:
        print("回填覆盖率：")
        for dimension in report["dimensions"]:
            print(
                f"  - {dimension['label']}：{dimension['labeled']} / {dimension['total']}"
                f"（{dimension['coverage']}%）"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
