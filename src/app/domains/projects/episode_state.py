"""S6·DAT-05 集状态口径：集级七步进度由真实对象派生，不另存一份状态。

集状态不是一个可以随便写的字段：它等于「这一集做到哪一步」的派生物。这里按剧本、分镜、
素材、剪辑、声音、质检、出片七步逐集判定，同时给出与项目阶段的对应关系（项目还没进到
该段，集状态不得越过项目段），页面与报表都读同一份结果。
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.creation.models import Episode, Script, ScriptVersion, Shot, Storyboard
from app.domains.delivery.models import EpisodeOutput, FinalReview, TimelineVersion
from app.domains.projects.models import Project
from app.domains.projects.state_machine import (
    normalize_status,
    stage_index_of,
    stage_name_of,
)
from app.domains.quality.models import QualityReport

# 集级七步执行链：与项目七段阶段是「集内怎么做」与「项目在哪一段」两套口径。
EPISODE_STEPS: tuple[tuple[str, str], ...] = (
    ("script", "剧本"),
    ("storyboard", "分镜"),
    ("asset", "素材"),
    ("cut", "剪辑"),
    ("voice", "声音"),
    ("qc", "质检"),
    ("output", "出片"),
)
STEP_KEYS: tuple[str, ...] = tuple(key for key, _ in EPISODE_STEPS)
STEP_NAMES: dict[str, str] = dict(EPISODE_STEPS)

# 集状态五档：与项目状态一样只表达进度，不表达情绪或原因。
EPISODE_STATES: tuple[str, ...] = ("未开始", "进行中", "待成片", "已完成", "已阻塞")

BLOCKING_PROJECT_STATUSES = frozenset({"已暂停", "异常中", "已终止"})


def _latest_script_versions(db: Session, project_id: UUID) -> dict[int, Any]:
    """每集最新一版剧本：有正文才算这一步完成，空版本当没写。"""
    rows = db.execute(
        select(Episode.episode_number, ScriptVersion)
        .join(Script, Script.episode_id == Episode.id)
        .join(ScriptVersion, ScriptVersion.script_id == Script.id)
        .where(Episode.project_id == project_id)
        .order_by(Episode.episode_number, ScriptVersion.version_number)
    ).all()
    latest: dict[int, Any] = {}
    for number, version in rows:
        latest[number] = version
    return latest


def _frozen_storyboards(db: Session, project_id: UUID) -> dict[int, Storyboard]:
    rows = db.execute(
        select(Episode.episode_number, Storyboard)
        .join(Storyboard, Storyboard.episode_id == Episode.id)
        .where(Episode.project_id == project_id, Storyboard.locked_at.is_not(None))
        .order_by(Episode.episode_number, Storyboard.version_number)
    ).all()
    latest: dict[int, Storyboard] = {}
    for number, board in rows:
        latest[number] = board
    return latest


def _shot_progress(db: Session, project_id: UUID) -> dict[int, dict[str, int]]:
    """逐集统计镜头数与已选产物数：素材这一步看的是「有没有可用的镜头产物」。"""
    rows = db.execute(
        select(Episode.episode_number, Shot.selected_task_id)
        .join(Storyboard, Shot.storyboard_id == Storyboard.id)
        .join(Episode, Storyboard.episode_id == Episode.id)
        .where(Episode.project_id == project_id)
    ).all()
    result: dict[int, dict[str, int]] = {}
    for number, selected in rows:
        bucket = result.setdefault(number, {"shots": 0, "selected": 0})
        bucket["shots"] += 1
        if selected is not None:
            bucket["selected"] += 1
    return result


def _frozen_timelines(db: Session, project_id: UUID) -> dict[int, TimelineVersion]:
    rows = db.scalars(
        select(TimelineVersion)
        .where(TimelineVersion.project_id == project_id, TimelineVersion.frozen_at.is_not(None))
        .order_by(TimelineVersion.episode_number, TimelineVersion.version_number)
    ).all()
    latest: dict[int, TimelineVersion] = {}
    for row in rows:
        latest[row.episode_number] = row
    return latest


def _audio_ready(timeline: TimelineVersion | None) -> bool:
    """声音这一步认时间线里的音频轨：有音频条目才算挂上，不按「有没有音频资产」猜。"""
    if timeline is None:
        return False
    for track in timeline.tracks or []:
        if not isinstance(track, dict):
            continue
        if str(track.get("kind") or "") != "audio":
            continue
        if track.get("items"):
            return True
    return False


def _latest_outputs(db: Session, project_id: UUID) -> dict[int, EpisodeOutput]:
    rows = db.scalars(
        select(EpisodeOutput)
        .where(EpisodeOutput.project_id == project_id)
        .order_by(EpisodeOutput.episode_number, EpisodeOutput.created_at)
    ).all()
    latest: dict[int, EpisodeOutput] = {}
    for row in rows:
        latest[row.episode_number] = row
    return latest


def _quality(db: Session, project_id: UUID) -> tuple[bool, dict[int, str]]:
    """整剧质检是否通过，以及每集人工成片的质检结论。"""
    reports = db.scalars(
        select(QualityReport)
        .where(QualityReport.project_id == project_id)
        .order_by(QualityReport.created_at)
    ).all()
    whole_passed = any(row.level == "整剧级" and row.result == "PASS" for row in reports)
    review = db.scalars(
        select(FinalReview)
        .where(FinalReview.project_id == project_id)
        .order_by(FinalReview.created_at.desc())
    ).first()
    if review is not None and review.decision == "approved":
        whole_passed = True
    manual: dict[int, str] = {}
    outputs = db.scalars(
        select(EpisodeOutput).where(EpisodeOutput.project_id == project_id)
    ).all()
    for output in outputs:
        if output.quality_report_id is None:
            continue
        report = db.get(QualityReport, output.quality_report_id)
        if report is not None:
            manual[output.episode_number] = report.result
    return whole_passed, manual


def build_episode_states(db: Session, project: Project) -> list[dict[str, Any]]:
    """逐集派生七步进度与集状态：项目没走到该段时，集进度不越段。"""
    project_status = normalize_status(project.status)
    project_stage_index = stage_index_of(project_status)
    blocked_by_project = project_status in BLOCKING_PROJECT_STATUSES

    episodes = db.scalars(
        select(Episode)
        .where(Episode.project_id == project.id)
        .order_by(Episode.episode_number)
    ).all()
    scripts = _latest_script_versions(db, project.id)
    boards = _frozen_storyboards(db, project.id)
    shots = _shot_progress(db, project.id)
    timelines = _frozen_timelines(db, project.id)
    outputs = _latest_outputs(db, project.id)
    whole_passed, manual_qc = _quality(db, project.id)

    rows: list[dict[str, Any]] = []
    for episode in episodes:
        number = episode.episode_number
        version = scripts.get(number)
        board = boards.get(number)
        shot_bucket = shots.get(number, {"shots": 0, "selected": 0})
        timeline = timelines.get(number)
        output = outputs.get(number)
        manual = manual_qc.get(number)

        done_map = {
            "script": bool(version is not None and (version.content or "").strip()),
            "storyboard": board is not None,
            "asset": bool(shot_bucket["shots"] and shot_bucket["selected"] >= shot_bucket["shots"]),
            "cut": timeline is not None,
            "voice": _audio_ready(timeline),
            "qc": bool(manual == "PASS" or (manual is None and whole_passed)),
            "output": output is not None,
        }
        steps = [
            {"key": key, "name": STEP_NAMES[key], "done": done_map[key], "index": index}
            for index, key in enumerate(STEP_KEYS)
        ]
        first_open = next((step for step in steps if not step["done"]), None)
        done_count = sum(1 for step in steps if step["done"])

        reasons: list[str] = []
        if blocked_by_project:
            reasons.append(f"项目当前为{project_status}")
        if output is not None and timeline is not None and timeline.source_digest:
            from app.domains.delivery import service as delivery_service

            if delivery_service.timeline_source_stale(db, timeline):
                reasons.append("成片所在时间线的上游已变更，需要重出")

        if output is not None and not reasons:
            state = "已完成"
        elif reasons:
            state = "已阻塞"
        elif timeline is not None:
            state = "待成片"
        elif done_count:
            state = "进行中"
        else:
            state = "未开始"

        # 项目阶段与集进度的自洽：项目还停在剧本段时，任何集都不该声称自己已到剪辑。
        stage_index = min(
            project_stage_index,
            _stage_index_for_step(first_open["key"] if first_open else "output"),
        )
        rows.append(
            {
                "no": number,
                "record_id": str(episode.id),
                "title": episode.title,
                "summary": episode.synopsis,
                "status": state,
                "projectStatus": episode.status,
                "stage": stage_name_of(project_status),
                "stageIndex": stage_index,
                "step": first_open["key"] if first_open else "output",
                "stepName": STEP_NAMES[first_open["key"]] if first_open else "出片",
                "doneSteps": done_count,
                "totalSteps": len(steps),
                "progress": f"{done_count} / {len(steps)}",
                "steps": steps,
                "blocked": bool(reasons),
                "blocks": reasons,
                "output": str(output.id) if output is not None else "",
            }
        )
    return rows


# 集内步骤与项目阶段的对应：集做到哪一步，项目理论上至多到哪一段。
STEP_STAGE_INDEX: dict[str, int] = {
    "script": 0,
    "storyboard": 1,
    "asset": 2,
    "cut": 4,
    "voice": 3,
    "qc": 5,
    "output": 6,
}


def _stage_index_for_step(step: str) -> int:
    return STEP_STAGE_INDEX.get(step, 0)


def episode_state_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {state: 0 for state in EPISODE_STATES}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "episodes": len(rows),
        "counts": counts,
        "blocked": [row["no"] for row in rows if row["status"] == "已阻塞"],
        "done": [row["no"] for row in rows if row["status"] == "已完成"],
    }
