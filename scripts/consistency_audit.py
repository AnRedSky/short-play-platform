"""跨对象一致性巡检（S5·DAT-08）。

可重复执行，适合交给定时任务按天跑：
巡检所有项目的成片、时间线、终审与交付包，打印汇总与差异明细，
需要留存差异清单时用 --csv 指定输出路径。

    uv run python scripts/consistency_audit.py
    uv run python scripts/consistency_audit.py --csv storage/巡检/一致性-20261202.csv
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import select  # noqa: E402

from app.domains.delivery import consistency  # noqa: E402
from app.domains.projects.models import Project  # noqa: E402
from app.infrastructure.db import session_scope  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="成片、时间线、终审与交付包一致性巡检")
    parser.add_argument("--csv", help="差异清单输出路径（UTF-8 带 BOM，表格可直接打开）")
    parser.add_argument("--project", help="只巡检指定项目编号")
    args = parser.parse_args()

    with session_scope() as db:
        query = select(Project)
        if args.project:
            query = query.where(Project.code == args.project)
        projects = list(db.scalars(query.order_by(Project.created_at.desc())).all())
        report = consistency.audit(db, projects)
        summary = report["summary"]
        print(
            f"巡检项目 {summary['projects']} 个，差异 {summary['findings']} 条"
            f"（阻断 {summary['blockers']}，告警 {summary['warnings']}）"
        )
        for item in report["items"]:
            episode = f"第 {item['episode']} 集" if item["episode"] is not None else "整项目"
            print(f"  [{item['level']}] {item['project']} {episode} {item['code']}：{item['text']}")
        if args.csv:
            path = Path(args.csv)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(consistency.to_csv(report))
            print(f"差异清单已写入 {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
