"""音频字幕阶段门禁：对白齐备、授权有效、字幕挂轨一次校验，逐项给出结论。

门禁不做新判定口径，只把三件事按对象逐条摊开：一句对白有没有可用音频、一个角色
音色或一条音频资产的授权是否仍然有效、一集字幕有没有真的挂进冻结时间线的字幕轨。
未通过项一律点明所属集与对象，避免只回一句「本阶段未通过」。
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.audio import repository as audio_repo
from app.domains.audio import service as audio_service
from app.domains.creation.models import Episode
from app.domains.delivery import repository as delivery_repo
from app.public.exceptions import not_found

GATE_DIALOGUE = "对白齐备"
GATE_RIGHTS = "授权有效"
GATE_SUBTITLE = "字幕挂轨"
GATE_GROUPS = (GATE_DIALOGUE, GATE_RIGHTS, GATE_SUBTITLE)


def _item(
    *,
    group: str,
    code: str,
    episode: int | None,
    obj: str,
    ok: bool,
    detail: str = "",
) -> dict:
    return {
        "group": group,
        "code": code,
        "episode": episode,
        "object": obj,
        "ok": ok,
        "detail": detail,
    }


def _episodes(db: Session, project_id: UUID, episode_number: int | None) -> list[Episode]:
    statement = select(Episode).where(Episode.project_id == project_id)
    if episode_number is not None:
        statement = statement.where(Episode.episode_number == episode_number)
    rows = list(db.scalars(statement.order_by(Episode.episode_number)).all())
    if episode_number is not None and not rows:
        raise not_found("该集不存在，请先创建分集")
    return rows


def _dialogue_items(db: Session, episode: Episode, assets: list) -> list[dict]:
    """逐句对白：只有真正带上文件的对白音频才算齐备，任务排队中不算。"""
    items, _ = audio_service.dialogue_items(db, episode)
    voiced = {
        str(row.used_in): row
        for row in assets
        if row.kind == "对白" and row.storage_key and str(row.used_in or "")
    }
    results = []
    if not items:
        results.append(
            _item(
                group=GATE_DIALOGUE,
                code="DIALOGUE_REQUIRED",
                episode=episode.episode_number,
                obj=f"第 {episode.episode_number} 集台词",
                ok=False,
                detail="本集最新剧本版本里还没有对白台词，配音无从开始",
            )
        )
        return results
    for line in items:
        label = f"{line['ref']} · {line['speaker'] or '旁白'}"
        asset = voiced.get(line["ref"])
        if asset is None:
            results.append(
                _item(
                    group=GATE_DIALOGUE,
                    code="DIALOGUE_UNVOICED",
                    episode=episode.episode_number,
                    obj=label,
                    ok=False,
                    detail="该句还没有带文件的配音产物，先合成再进入阶段门禁",
                )
            )
            continue
        results.append(
            _item(
                group=GATE_DIALOGUE,
                code="DIALOGUE_VOICED",
                episode=episode.episode_number,
                obj=label,
                ok=True,
                detail=f"已配音 · {asset.code}",
            )
        )
    return results


def _rights_items(
    episode_number: int, dialogues: list[dict], profiles: list, assets: list
) -> list[dict]:
    """授权逐对象核对：本集出现的角色音色与本集用到的音频资产都要仍然有效。

    口径与页面一致：授权依据为空、已到期、已停用或阻断都算不通过，不只看日期。
    """
    results = []
    speakers = {line["speaker"] for line in dialogues if line.get("speaker")}
    by_character = {row.character_name: row for row in profiles}
    for speaker in sorted(speakers):
        profile = by_character.get(speaker)
        if profile is None:
            results.append(
                _item(
                    group=GATE_RIGHTS,
                    code="VOICE_PROFILE_MISSING",
                    episode=episode_number,
                    obj=f"{speaker} · 音色档案",
                    ok=False,
                    detail="该角色还没有音色档案，配音与授权都无从核对",
                )
            )
            continue
        materials = audio_service.serialize_voice_profile(profile)
        reason = _rights_reason(
            profile,
            materials,
            disabled=str(profile.status or "") != "启用",
            label="音色档案",
        )
        results.append(
            _item(
                group=GATE_RIGHTS,
                code="VOICE_RIGHTS",
                episode=episode_number,
                obj=f"{speaker} · {profile.code}",
                ok=not reason,
                detail=reason or "授权有效",
            )
        )
    used = {
        str(row.used_in)
        for row in assets
        if row.kind == "对白" and row.storage_key and str(row.used_in or "")
    }
    for row in assets:
        scoped = (
            str(row.used_in or "") in used
            if row.kind == "对白"
            else str(row.status or "") == "阻断"
        )
        if not scoped:
            continue
        materials = audio_service.serialize_audio_asset(row)
        reason = _rights_reason(
            row,
            materials,
            disabled=str(row.status or "") in ("已停用", "阻断"),
            label="音频资产",
        )
        results.append(
            _item(
                group=GATE_RIGHTS,
                code="AUDIO_ASSET_RIGHTS",
                episode=episode_number,
                obj=f"{row.code} · {row.name}",
                ok=not reason,
                detail=reason or "授权有效",
            )
        )
    return results


def _rights_reason(row: Any, materials: dict, *, disabled: bool, label: str) -> str:
    """授权不通过的具体原因：依据、到期、停用三类分开说，便于直接指明补什么。"""
    if disabled:
        return f"该{label}已停用或阻断，不能进入阶段门禁"
    if not str(getattr(row, "rights_note", "") or "").strip():
        return f"{label}缺授权依据，需补齐来源与授权编号"
    if materials.get("rights_blocked"):
        expires = materials.get("rights_expires_on") or ""
        return f"{label}授权已于 {expires} 到期，需续期后再用"
    return ""


def _subtitle_items(db: Session, project_id: UUID, episode_number: int) -> list[dict]:
    """字幕挂轨：字幕存在、未过期、且冻结时间线里确实有一条带文本的字幕轨。"""
    results = []
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=project_id, episode_number=episode_number
    )
    track = tracks[0] if tracks else None
    if track is None:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_REQUIRED",
                episode=episode_number,
                obj=f"第 {episode_number} 集字幕",
                ok=False,
                detail="本集还没有字幕版本，先按台词生成字幕",
            )
        )
        return results
    detail = audio_service.subtitle_track_detail(db, track)
    label = f"第 {episode_number} 集 · 字幕 {track.version}"
    if detail["stale"]:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_STALE",
                episode=episode_number,
                obj=label,
                ok=False,
                detail=detail["stale_reason"] or "台词已更新，字幕需重生成",
            )
        )
    timeline = delivery_repo.latest_timeline(db, project_id, episode_number)
    if timeline is None:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_TIMELINE_MISSING",
                episode=episode_number,
                obj=f"第 {episode_number} 集时间线",
                ok=False,
                detail="本集还没有时间线，字幕没有可挂的轨道",
            )
        )
        return results
    entries = 0
    for row in timeline.tracks or []:
        if not isinstance(row, dict) or str(row.get("kind") or "") != "subtitle":
            continue
        entries += len(
            [
                item
                for item in (row.get("items") or [])
                if isinstance(item, dict) and str(item.get("text") or "").strip()
            ]
        )
    line_count = int(track.line_count or 0)
    if entries == 0:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_NOT_ON_TRACK",
                episode=episode_number,
                obj=f"{label} → 时间线 {timeline.code}",
                ok=False,
                detail="冻结时间线里没有带文本的字幕轨条目，成片不会带字幕",
            )
        )
    elif entries < line_count:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_TRACK_INCOMPLETE",
                episode=episode_number,
                obj=f"{label} → 时间线 {timeline.code}",
                ok=False,
                detail=f"字幕共 {line_count} 句，时间线字幕轨只有 {entries} 句",
            )
        )
    else:
        results.append(
            _item(
                group=GATE_SUBTITLE,
                code="SUBTITLE_ON_TRACK",
                episode=episode_number,
                obj=f"{label} → 时间线 {timeline.code}",
                ok=True,
                detail=f"字幕轨 {entries} 句，时长 {int(timeline.duration_ms or 0)} 毫秒",
            )
        )
    return results


def evaluate(db: Session, *, project_id: UUID, episode_number: int | None = None) -> dict:
    """一次校验：不传集号即整项目逐集跑一遍，返回逐项结论与按组汇总。"""
    episodes = _episodes(db, project_id, episode_number)
    profiles, _ = audio_repo.list_voice_profiles(db, project_ids=[project_id], limit=500)
    assets, _ = audio_repo.list_audio_assets(db, project_ids=[project_id], limit=500)
    items: list[dict] = []
    for episode in episodes:
        dialogues, _ = audio_service.dialogue_items(db, episode)
        items.extend(_dialogue_items(db, episode, assets))
        items.extend(_rights_items(episode.episode_number, dialogues, profiles, assets))
        items.extend(_subtitle_items(db, project_id, episode.episode_number))
    failed = [row for row in items if not row["ok"]]
    by_group = [
        {
            "group": group,
            "items": len([row for row in items if row["group"] == group]),
            "passed": len([row for row in items if row["group"] == group and row["ok"]]),
            "failed": len([row for row in items if row["group"] == group and not row["ok"]]),
        }
        for group in GATE_GROUPS
    ]
    return {
        "project_id": str(project_id),
        "episode_number": episode_number,
        "episodes": [episode.episode_number for episode in episodes],
        "items": items,
        "failed": failed,
        "by_group": by_group,
        "summary": {
            "episodes": len(episodes),
            "items": len(items),
            "passed": len(items) - len(failed),
            "failed": len(failed),
            "blocking": bool(failed),
        },
    }
