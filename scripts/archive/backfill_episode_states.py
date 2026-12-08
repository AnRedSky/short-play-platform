"""按集状态新口径重算存量项目（S6·DAT-05）。

集状态是派生值，不落库：历史项目不需要改数据，需要的是按统一口径全部重算一遍，
确认存量项目在新口径下的集状态分布可以解释、页面与报表读到的也是同一份结果。可重复执行。

    uv run python scripts/archive/backfill_episode_states.py --json docs/04-接口与契约/contracts/episode-states.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.domains.projects import episode_state  # noqa: E402
from app.domains.projects.models import Project  # noqa: E402
from app.infrastructure.db import session_scope  # noqa: E402


def collect(db: Session) -> list[dict[str, Any]]:
    projects = db.scalars(select(Project).order_by(Project.created_at)).all()
    report: list[dict[str, Any]] = []
    for project in projects:
        rows = episode_state.build_episode_states(db, project)
        summary = episode_state.episode_state_summary(rows)
        report.append(
            {
                "project": str(project.id),
                "name": project.title,
                "status": project.status,
                "episodes": summary["episodes"],
                "counts": summary["counts"],
                "blocked": summary["blocked"],
                "done": summary["done"],
            }
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="按集状态口径重算存量项目")
    parser.add_argument("--json", type=Path, default=None, help="明细报告写入路径")
    args = parser.parse_args()

    with session_scope() as db:
        report = collect(db)

    total = sum(item["episodes"] for item in report)
    blocked = sum(len(item["blocked"]) for item in report)
    done = sum(len(item["done"]) for item in report)
    print(
        f"已按集状态口径重算项目 {len(report)} 个、集 {total} 个："
        f"已完成 {done} 个，已阻塞 {blocked} 个"
    )
    for item in report:
        print(f"  - {item['name']}（{item['status']}）：集 {item['episodes']} 个，{item['counts']}")
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"明细已写入 {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
