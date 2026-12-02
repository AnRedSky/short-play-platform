"""S5·SBD-09/SBD-12 计划齐备度与集内时长校验。

固化是一次不可回退的动作，所以固化前要能回答两个问题：这一版每镜的契约是不是真的填齐了，
这一集的镜头时长合计是不是还在项目时长容差内。这里把两件事算成一份报告，
页面可以提前看、可以导出，固化动作也按同一份报告阻断，避免两套口径。
"""

import csv
import io
import re
from typing import Any

from sqlalchemy.orm import Session

from app.domains.creation import repository as creation_repo

# 单镜时长区间：短剧镜头通常 1 秒起、30 秒内，超出就说明拆分或录入有问题。
SHOT_MIN_SECONDS = 1
SHOT_MAX_SECONDS = 30
# 集内合计容差：按项目目标时长上下浮动一成，且不少于 5 秒，避免短集被卡死。
EPISODE_TOLERANCE_RATIO = 0.1
EPISODE_TOLERANCE_FLOOR = 5

CSV_HEADER = ["集号", "计划版本", "镜头号", "齐备", "缺失项", "时长（秒）"]

# 「时长未填」只提示不阻断：先排镜头后补时长是正常流程，暂停排期不该被卡死；
# 一旦填了时长就按区间与集内容差严格判定。
SOFT_MISSING = ("时长未填",)


def parse_target_seconds(text: str | None) -> int | None:
    """把项目时长口径解析成秒：支持「90 秒」「1 分 30 秒」「1.5 分钟」。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    minutes = re.search(r"(\d+(?:\.\d+)?)\s*分", raw)
    seconds = re.search(r"(\d+(?:\.\d+)?)\s*秒", raw)
    if minutes or seconds:
        total = 0.0
        if minutes:
            total += float(minutes.group(1)) * 60
        if seconds:
            total += float(seconds.group(1))
        return int(round(total))
    plain = re.search(r"\d+", raw)
    return int(plain.group(0)) if plain else None


def tolerance_for(target: int) -> int:
    """容差取目标时长的一成与 5 秒的较大值，短集不会被小数级偏差卡住。"""
    return max(EPISODE_TOLERANCE_FLOOR, int(round(target * EPISODE_TOLERANCE_RATIO)))


def _shot_missing(shot: Any, contract: Any) -> list[str]:
    """单镜缺什么：契约、画面描述、景别、时长，逐项点名而不是只报「不齐」。"""
    missing: list[str] = []
    if contract is None:
        missing.append("缺少镜头契约")
    if not str(shot.description or "").strip():
        missing.append("画面描述为空")
    if not str(shot.shot_size or "").strip():
        missing.append("景别未填")
    duration = int(shot.duration_seconds or 0)
    if duration <= 0:
        missing.append("时长未填")
    elif duration < SHOT_MIN_SECONDS or duration > SHOT_MAX_SECONDS:
        missing.append(f"时长超出单镜区间 {SHOT_MIN_SECONDS}–{SHOT_MAX_SECONDS} 秒")
    return missing


def _episode_and_project(db: Session, storyboard: Any) -> tuple[Any, Any]:
    """按标识现取集与项目：计划对象不带这两个关系，现取比加懒加载更省心。"""
    from app.domains.creation.models import Episode
    from app.domains.projects.models import Project

    episode = db.get(Episode, storyboard.episode_id)
    project = db.get(Project, episode.project_id) if episode is not None else None
    return episode, project


def build(db: Session, storyboard: Any) -> dict:
    """按集算齐备度与时长：镜头级明细 + 集级汇总 + 阻断清单，一份数据三处复用。"""
    shots = creation_repo.list_shots(db, storyboard.id)
    contracts = creation_repo.latest_contracts_by_shot(db, [shot.id for shot in shots])
    rows: list[dict] = []
    for shot in shots:
        missing = _shot_missing(shot, contracts.get(shot.id))
        blocking = [item for item in missing if item not in SOFT_MISSING]
        rows.append(
            {
                "shot": shot.shot_number,
                "ready": not blocking,
                "blocking": bool(blocking),
                "missing": missing,
                "duration": int(shot.duration_seconds or 0),
            }
        )

    total = sum(row["duration"] for row in rows)
    episode, project = _episode_and_project(db, storyboard)
    target = parse_target_seconds(getattr(project, "duration", None) if project else None)
    tolerance = tolerance_for(target) if target else 0
    # 全片都没填时长时不做合计判定：那是「还没开始排」，不是「排错了」。
    measured = any(row["duration"] > 0 for row in rows)
    delta = total - target if target else 0
    # 只在上溢时阻断：排超过目标时长会挤掉上线时长，排得少只是还没排满，属于提示项。
    overflow = (total - target - tolerance) if target else 0
    duration_ok = True if (target is None or not measured) else overflow <= 0

    contracted = len([row for row in rows if "缺少镜头契约" not in row["missing"]])
    ready = len([row for row in rows if row["ready"]])
    blockers: list[dict] = []
    for row in rows:
        if row["blocking"]:
            text = "、".join(item for item in row["missing"] if item not in SOFT_MISSING)
            blockers.append({"shot": row["shot"], "kind": "镜头齐备", "text": text})
    if not duration_ok:
        blockers.append(
            {
                "shot": None,
                "kind": "集内时长",
                "text": (
                    f"集内合计 {total} 秒，目标 {target} 秒，偏差 {delta:+d} 秒，"
                    f"已超出上限 {target + tolerance} 秒"
                ),
            }
        )

    return {
        "storyboard_id": str(storyboard.id),
        "version": f"v{storyboard.version_number}",
        "episode": episode.episode_number if episode is not None else None,
        "shots": len(rows),
        "contracted": contracted,
        "ready_shots": ready,
        "ready_ratio": f"{round(ready * 100 / len(rows))}%" if rows else "0%",
        "items": rows,
        "duration": {
            "total": total,
            "target": target or 0,
            "tolerance": tolerance,
            "delta": delta,
            "overflow": overflow,
            "measured": measured,
            "ok": duration_ok,
            "underfilled": bool(measured and target and delta < -tolerance),
        },
        "blockers": blockers,
        "ready": not blockers,
    }


def to_csv(report: dict) -> bytes:
    """齐备度清单导出：一镜一行，缺失项合并成一列，便于直接派活。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for row in report["items"]:
        writer.writerow(
            [
                report["episode"],
                report["version"],
                row["shot"],
                "是" if row["ready"] else "否",
                "、".join(row["missing"]),
                row["duration"],
            ]
        )
    return buffer.getvalue().encode("utf-8-sig")


def assert_ready(db: Session, storyboard: Any) -> dict:
    """固化前的统一判定：先按契约缺失报原错误码，再报齐备与时长问题。"""
    report = build(db, storyboard)
    missing_contracts = [row["shot"] for row in report["items"] if "缺少镜头契约" in row["missing"]]
    if missing_contracts:
        return report
    if report["blockers"]:
        from app.public.exceptions import ValidationError

        raise ValidationError(
            "计划版本还有未齐备的镜头或集内时长超出容差",
            code="storyboard_readiness_failed",
            details={
                "blockers": report["blockers"][:20],
                "duration": report["duration"],
                "ready_ratio": report["ready_ratio"],
            },
        )
    return report
