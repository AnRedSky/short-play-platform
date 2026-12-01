"""剧本正文结构迁移：补齐缺失段落，并逐集对账输出一致性报告。

用法::

    python scripts/migrate_script_body.py --verify
    python scripts/migrate_script_body.py --backfill --project SH-001

``--verify`` 只对账，发现不一致以非零码退出，可直接接进发版前的检查；``--backfill``
先把还没有段落的版本补齐，再对账。补齐本身可重复执行，已有段落的版本不会被改写。
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.config.settings import get_settings  # noqa: E402
from app.domains.creation import migration  # noqa: E402
from app.domains.projects.models import Project  # noqa: E402


def _project_id(session: Session, code: str | None):
    if not code:
        return None
    project = session.scalar(
        select(Project).where(Project.code == code).order_by(Project.created_at.desc()).limit(1)
    )
    if project is None:
        print(f"找不到项目 {code}，请确认业务编号")
        raise SystemExit(2)
    return project.id


def _print_report(report: list[dict]) -> int:
    if not report:
        print("没有任何剧本版本可对账")
        return 0
    unmatched = [row for row in report if not row["matched"]]
    print(f"逐集对账：{len(report)} 个剧本版本，{len(unmatched)} 个不一致")
    for row in report:
        mark = "一致" if row["matched"] else "不一致"
        print(
            f"  {row['project']} 第 {row['episode']} 集 第 {row['version']} 版："
            f"存量应迁 {row['legacyBlocks']} 段、实有 {row['blocks']} 段，{mark}"
            + (f"（{row['note']}）" if row["note"] else "")
        )
    return 1 if unmatched else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="剧本正文结构迁移与逐集对账")
    parser.add_argument("--backfill", action="store_true", help="先补齐缺失段落再对账")
    parser.add_argument("--project", default=None, help="只处理指定项目业务编号")
    parser.add_argument("--verify", action="store_true", help="只对账（默认行为）")
    args = parser.parse_args()

    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        project_id = _project_id(session, args.project)
        if args.backfill:
            result = migration.backfill_missing_blocks(session, project_id=project_id)
            session.commit()
            print(
                f"补齐完成：{result['versions']} 个版本、{result['blocks']} 段，"
                f"跳过 {result['skipped']} 个已有段落或无存量正文的版本"
            )
        report = migration.compare_versions(session, project_id=project_id)
    engine.dispose()
    return _print_report(report)


if __name__ == "__main__":
    sys.exit(main())
