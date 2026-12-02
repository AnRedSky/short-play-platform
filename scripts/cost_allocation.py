"""成本分摊演算：按项目把用量台账归集到集，打印逐集成本、逐能力对账与折算人天。

只读，不写库、不改口径。用于 RND-09 方案的可行性验证与对外报价前的口径复核。

    uv run python scripts/cost_allocation.py --project CUT12CHECK
    uv run python scripts/cost_allocation.py --project CUT12CHECK --json
"""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.domains.costs.allocation import EpisodeWeight, allocate, labor_days  # noqa: E402
from app.domains.creation.models import Episode, ScriptReview, Shot, Storyboard  # noqa: E402
from app.domains.delivery.models import DeliveryPackage, EpisodeOutput, FinalReview  # noqa: E402
from app.domains.generation.models import UsageRecord  # noqa: E402
from app.domains.projects.models import Project  # noqa: E402
from app.infrastructure.db import SessionFactory  # noqa: E402


def _weights(db: Session, project_id) -> dict[int, EpisodeWeight]:
    episodes = list(
        db.scalars(
            select(Episode)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_number)
        )
    )
    outputs = {
        row.episode_number: (row.timeline.duration_ms or 0) / 1000
        if row.timeline is not None
        else 0.0
        for row in db.scalars(select(EpisodeOutput).where(EpisodeOutput.project_id == project_id))
    }
    weights: dict[int, EpisodeWeight] = {}
    for episode in episodes:
        storyboard = db.scalar(
            select(Storyboard)
            .where(Storyboard.episode_id == episode.id)
            .order_by(Storyboard.version_number.desc())
            .limit(1)
        )
        shots = 0
        shot_seconds = 0.0
        if storyboard is not None:
            counted = select(
                func.count(Shot.id), func.coalesce(func.sum(Shot.duration_seconds), 0)
            ).where(Shot.storyboard_id == storyboard.id)
            rows = db.execute(counted).one()
            shots, shot_seconds = int(rows[0] or 0), float(rows[1] or 0)
        weights[episode.episode_number] = EpisodeWeight(
            episode_number=episode.episode_number,
            output_seconds=float(outputs.get(episode.episode_number, 0.0)),
            shot_seconds=shot_seconds,
            shots=shots,
        )
    return weights


def _records(db: Session, project_id) -> list[dict]:
    shot_episode: dict = {}
    for shot_id, number in db.execute(
        select(Shot.id, Episode.episode_number)
        .join(Storyboard, Storyboard.id == Shot.storyboard_id)
        .join(Episode, Episode.id == Storyboard.episode_id)
        .where(Episode.project_id == project_id)
    ):
        shot_episode[shot_id] = number
    rows = []
    for record in db.scalars(select(UsageRecord).where(UsageRecord.project_id == project_id)):
        rows.append(
            {
                "capability": record.capability,
                "amount": Decimal(str(record.amount or 0)),
                "episode_number": record.episode_number,
                "shot_episode": shot_episode.get(record.shot_id),
            }
        )
    return rows


def _labor(db: Session, project_id) -> dict:
    events = {
        "script_review": db.scalar(
            select(func.count(ScriptReview.id)).where(ScriptReview.project_id == project_id)
        )
        or 0,
        "storyboard_lock": db.scalar(
            select(func.count(Storyboard.id))
            .join(Episode, Episode.id == Storyboard.episode_id)
            .where(Episode.project_id == project_id, Storyboard.locked_at.is_not(None))
        )
        or 0,
        "final_review": db.scalar(
            select(func.count(FinalReview.id)).where(FinalReview.project_id == project_id)
        )
        or 0,
        "delivery_pack": db.scalar(
            select(func.count(DeliveryPackage.id)).where(DeliveryPackage.project_id == project_id)
        )
        or 0,
    }
    return labor_days(events)


def main() -> int:
    parser = argparse.ArgumentParser(description="成本分摊演算")
    parser.add_argument("--project", required=True, help="项目业务编号")
    parser.add_argument("--json", action="store_true", help="输出结构化结果")
    args = parser.parse_args()

    with SessionFactory() as db:
        project = db.scalar(select(Project).where(Project.code == args.project))
        if project is None:
            print(f"未找到项目 {args.project}")
            return 1
        weights = _weights(db, project.id)
        records = _records(db, project.id)
        data = allocate(records, weights)
        data["project"] = {"code": project.code, "title": project.title}
        data["labor"] = _labor(db, project.id)

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return 0 if data["reconciliation"]["ok"] else 2

    print(f"项目 {data['project']['code']} {data['project']['title']}")
    print("集号  成片秒  镜头数  直接      分摊      合计      占比     单分钟")
    for row in data["episodes"]:
        print(
            f"{row['episode_number']:>3}  {weights[row['episode_number']].output_seconds:>6.1f} "
            f"{weights[row['episode_number']].shots:>6}  {row['direct']:>8} {row['allocated']:>8} "
            f"{row['total']:>8} {row['share']:>7.2f}%  {row['cost_per_minute']}"
        )
    print("能力对账")
    for row in data["capabilities"]:
        print(
            f"{row['capability']:<20} {row['basis']:<6} 账单 {row['bill']:>8} "
            f"直接 {row['direct']:>8} 分摊 {row['allocated']:>8} 差额 {row['gap']}"
        )
    totals = data["totals"]
    print(
        f"合计 账单 {totals['bill']} 直接 {totals['direct']} 分摊 {totals['allocated']} "
        f"未分摊 {totals['unassigned']}"
    )
    print("守恒", "通过" if data["reconciliation"]["ok"] else "不平")
    for note in data["reconciliation"]["basis_notes"]:
        print("说明", note)
    print("折算人天", data["labor"]["total_days"], "天", data["labor"]["items"])
    return 0 if data["reconciliation"]["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
