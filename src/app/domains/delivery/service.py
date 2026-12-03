"""B-08 timeline freeze, episode output, final review and delivery package."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domains.assets import repository as assets_repo
from app.domains.assets import service as assets_service
from app.domains.audio import lip_sync as lip_sync_service
from app.domains.audio import repository as audio_repo
from app.domains.audio import sources as audio_sources
from app.domains.audit import service as audit_service
from app.domains.creation import repository as creation_repo
from app.domains.creation import service as creation_service
from app.domains.creation.models import Episode, Script, ScriptVersion, Shot, Storyboard
from app.domains.delivery import finecut
from app.domains.delivery import repository as delivery_repo
from app.domains.delivery.constants import (
    FINAL_APPROVED,
    FINAL_LABELS,
    FINAL_REJECTED,
    MANUAL_QC_PASSED_RESULTS,
    OUTPUT_STATUS,
    PACKAGE_FROZEN,
    POST_STATUSES,
    PROFILE_LABELS,
    QC_FAILED,
    QC_PASSED,
    QC_PENDING,
    SOURCE_LABELS,
    SOURCE_MANUAL,
    TIMELINE_DRAFT,
    TIMELINE_FROZEN,
    TIMELINE_LABELS,
    TIMELINE_SUPERSEDED,
    TRANSCODE_PROFILES,
    VARIANT_ROLE_ORDER,
    profiles_for_project,
)
from app.domains.delivery.models import (
    DeliveryPackage,
    EpisodeOutput,
    EpisodeOutputVariant,
    FinalReview,
    TimelineVersion,
)
from app.domains.delivery.schemas import DeliveryCreate, FinalReviewRequest, TimelineCreate
from app.domains.projects import service as projects_service
from app.domains.projects.state_machine import normalize_status
from app.domains.users.models import User
from app.infrastructure import media, storage
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, not_found, validation_error
from app.utils.datetime import utcnow


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _checksum(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _stamp(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def _duration_label(duration_ms: int) -> str:
    seconds = round(duration_ms / 1000)
    if seconds < 60:
        return f"{seconds} 秒"
    return f"{seconds // 60} 分 {seconds % 60} 秒"


def _size_label(size_bytes: int) -> str:
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _actor_name(db: Session, user_id: UUID | None) -> str:
    if user_id is None:
        return ""
    user = db.get(User, user_id)
    return user.full_name if user is not None else ""


def _ensure_post_state(project: Any) -> None:
    if normalize_status(project.status) not in POST_STATUSES:
        raise AppError(
            "项目当前不在后期制作中，不能修改时间线或输出分集",
            code=ErrorCode.TIMELINE_PROJECT_NOT_IN_POST,
            status_code=409,
            details={"status": project.status},
        )


def attach_shot_artifact(
    db: Session,
    *,
    project: Any,
    episode_number: int,
    shot_number: int,
    shot_label: str,
    asset_code: str,
    duration_ms: int,
    actor_user_id: UUID | None,
) -> dict:
    """把选中的镜头产物挂到该集草稿时间线，让「选完就能剪」成为默认结果。

    只动草稿：该集已有草稿就更新或追加视频轨片段，没有就自动建一版；已冻结的
    时间线不动（冻结代表已对外定版），项目还没进后期也不硬造时间线。任何一步
    不满足都只是「不回填」，不阻断候选选中本身。
    """
    if normalize_status(project.status) not in POST_STATUSES:
        return {"applied": False, "reason": "项目尚未进入后期制作，暂时不回填时间线"}

    latest = delivery_repo.latest_timeline(db, project.id, episode_number)
    if latest is not None and latest.status == TIMELINE_FROZEN:
        return {
            "applied": False,
            "reason": f"第 {episode_number} 集时间线已冻结（{latest.code}），未自动回填",
        }

    if latest is None:
        tracks = _tracks_with_shot([], shot_number, shot_label, asset_code, duration_ms)
        timeline = create_timeline(
            db,
            project=project,
            payload=TimelineCreate(
                episode_number=episode_number,
                tracks=tracks,
                duration_ms=max(duration_ms, 0),
                note="选中镜头产物后自动建版",
            ),
            actor_user_id=actor_user_id,
        )
        return {
            "applied": True,
            "created": True,
            "timeline": timeline.code,
            "version": timeline.version_number,
        }

    tracks = _tracks_with_shot(
        latest.tracks or [], shot_number, shot_label, asset_code, duration_ms
    )
    latest.tracks = tracks
    latest.duration_ms = max(int(latest.duration_ms or 0), _tracks_duration(tracks))
    rebuild_timeline(db, timeline=latest, actor_user_id=actor_user_id)
    return {
        "applied": True,
        "created": False,
        "timeline": latest.code,
        "version": latest.version_number,
    }


def _tracks_with_shot(
    tracks: list,
    shot_number: int,
    shot_label: str,
    asset_code: str,
    duration_ms: int,
) -> list:
    """在视频轨里按镜号定位片段：已有就换成新素材，没有就补一条并按镜号重排。"""
    normalized: list[dict] = []
    found_video = False
    for track in tracks or []:
        if not isinstance(track, dict):
            continue
        item = dict(track)
        if str(item.get("kind") or "") == "video" and not found_video:
            found_video = True
            item["items"] = _upsert_shot_clip(
                list(item.get("items") or []), shot_number, shot_label, asset_code, duration_ms
            )
        normalized.append(item)
    clip = _shot_clip(shot_number, shot_label, asset_code, duration_ms)
    if not found_video:
        normalized.insert(
            0,
            {"kind": "video", "name": "视频轨", "items": [clip]},
        )
        return normalized
    # 没有该镜头时 _upsert_shot_clip 已经追加，这里只需保证尾部轨道覆盖整集时长。
    tail = _tracks_duration(normalized)
    for track in normalized:
        if str(track.get("kind") or "") == "video":
            continue
        items = track.get("items") or []
        for entry in items:
            if isinstance(entry, dict) and duration_ms and not entry.get("asset"):
                entry["end"] = max(int(entry.get("end") or 0), tail)
    return normalized


def _upsert_shot_clip(
    items: list, shot_number: int, shot_label: str, asset_code: str, duration_ms: int
) -> list:
    clip = _shot_clip(shot_number, shot_label, asset_code, duration_ms)
    replaced = False
    output: list[dict] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        same_shot = str(entry.get("shot") or "") == str(shot_number) or str(
            entry.get("id") or ""
        ) == shot_label
        if same_shot and not replaced:
            merged = dict(entry)
            merged.update({"asset": asset_code, "label": shot_label, "selected": True})
            merged["end"] = int(merged.get("start") or 0) + duration_ms
            output.append(merged)
            replaced = True
            continue
        output.append(dict(entry))
    if not replaced:
        output.append(clip)
    return _resequence_video(output)


def _shot_clip(shot_number: int, shot_label: str, asset_code: str, duration_ms: int) -> dict:
    return {
        "id": shot_label,
        "label": shot_label,
        "shot": shot_number,
        "asset": asset_code,
        "selected": True,
        "start": 0,
        "end": max(int(duration_ms), 0),
    }


def _resequence_video(items: list[dict]) -> list[dict]:
    """视频轨按镜号顺序首尾相接，避免自动回填后片段重叠或留空。"""
    ordered = sorted(
        items,
        key=lambda entry: (
            int(entry.get("shot") or 0) or 10**6,
            str(entry.get("id") or ""),
        ),
    )
    cursor = 0
    for entry in ordered:
        span = max(int(entry.get("end") or 0) - int(entry.get("start") or 0), 0)
        if span <= 0:
            span = max(int(entry.get("end") or 0), 0) or 3000
        entry["start"] = cursor
        entry["end"] = cursor + span
        cursor = entry["end"]
    return ordered


def _tracks_duration(tracks: list) -> int:
    total = 0
    for track in tracks or []:
        if not isinstance(track, dict):
            continue
        if str(track.get("kind") or "") != "video":
            continue
        for entry in track.get("items") or []:
            if isinstance(entry, dict):
                total = max(total, int(entry.get("end") or 0))
    return total


def _timeline_checksum(timeline: TimelineVersion) -> str:
    return _checksum(
        {
            "episode": timeline.episode_number,
            "version": timeline.version_number,
            "timebase": timeline.timebase,
            "duration_ms": timeline.duration_ms,
            "tracks": timeline.tracks,
        }
    )


def serialize_timeline(timeline: TimelineVersion) -> dict:
    return {
        "id": timeline.code,
        "record_id": str(timeline.id),
        "project": timeline.project.code if timeline.project is not None else "",
        "ep": timeline.episode_number,
        "version": timeline.code,
        "versionNumber": timeline.version_number,
        "tracks": timeline.track_count,
        "trackItems": timeline.tracks,
        "clips": timeline.clip_count,
        "duration": _duration_label(timeline.duration_ms),
        "timebase": f"PTS + 1/{timeline.timebase} 时基",
        "status": TIMELINE_LABELS.get(timeline.status, timeline.status),
        "stale": timeline.stale_clips,
        "sourceStale": bool(getattr(timeline, "source_stale", False)),
        "source": {
            "script": (timeline.source_snapshot or {}).get("script"),
            "storyboard": (timeline.source_snapshot or {}).get("storyboard"),
            "digest": (timeline.source_digest or "")[:12],
        },
        "sourceNow": {
            "script": (getattr(timeline, "source_now", None) or {}).get("script"),
            "storyboard": (getattr(timeline, "source_now", None) or {}).get("storyboard"),
        },
        "checksum": timeline.checksum,
        "note": timeline.note,
        "frozenAt": _stamp(timeline.frozen_at),
        "at": _stamp(timeline.created_at),
    }


def _episode_source(db: Session, project_id: UUID, episode_number: int) -> dict:
    """该集时间线上游的现状：剧本最新版本与分镜（含镜头与契约条数）。"""
    episode = db.scalars(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == episode_number
        )
    ).first()
    if episode is None:
        return {"script": None, "storyboard": None}

    script = db.scalars(select(Script).where(Script.episode_id == episode.id)).first()
    script_part = None
    if script is not None:
        version = db.scalars(
            select(ScriptVersion)
            .where(ScriptVersion.script_id == script.id)
            .order_by(ScriptVersion.version_number.desc())
        ).first()
        if version is not None:
            script_part = {
                "version": version.version_number,
                "status": version.status,
                "digest": hashlib.sha256((version.content or "").encode("utf-8")).hexdigest()[:12],
            }

    board = db.scalars(
        select(Storyboard)
        .where(Storyboard.episode_id == episode.id)
        .order_by(Storyboard.version_number.desc())
    ).first()
    board_part = None
    if board is not None:
        shots = list(
            db.scalars(
                select(Shot).where(Shot.storyboard_id == board.id).order_by(Shot.shot_number)
            ).all()
        )
        contract_count = 0
        if shots:
            contracts = creation_repo.latest_contracts_by_shot(db, [shot.id for shot in shots])
            contract_count = len(contracts)
        board_part = {
            "version": board.version_number,
            "status": board.status,
            "shots": [shot.shot_number for shot in shots],
            "selected": [str(shot.selected_task_id) for shot in shots if shot.selected_task_id],
            "contracts": contract_count,
        }

    return {"script": script_part, "storyboard": board_part}


def _source_digest(source: dict) -> str:
    return _checksum(source)


def _source_state(db: Session, timeline: TimelineVersion) -> tuple[dict, bool]:
    current = _episode_source(db, timeline.project_id, timeline.episode_number)
    stale = bool(timeline.source_digest) and (
        _source_digest(current) != timeline.source_digest
    )
    return current, stale


def timeline_source_stale(db: Session, timeline: TimelineVersion) -> bool:
    """上游是否在建版后被改过：剧本换了版本、分镜解冻或镜头契约变化。"""
    return _source_state(db, timeline)[1]


def annotate_source_stale(db: Session, rows: list[TimelineVersion]) -> None:
    for row in rows:
        current, stale = _source_state(db, row)
        row.source_now = current
        row.source_stale = stale


def create_timeline(
    db: Session,
    *,
    project: Any,
    payload: TimelineCreate,
    actor_user_id: UUID,
) -> TimelineVersion:
    _ensure_post_state(project)
    if payload.episode_number > int(project.episodes or 1):
        raise validation_error(
            "集号超出项目已规划的集数",
            {"episode_number": payload.episode_number, "episodes": project.episodes},
        )
    # 剪辑能针对这一集立起时间线，就说明这一集已经开工：分集清单里必须能看见它。
    creation_service.ensure_episode(
        db, project_id=project.id, episode_number=payload.episode_number
    )
    latest = delivery_repo.latest_timeline(db, project.id, payload.episode_number)
    if latest is not None and latest.status == TIMELINE_DRAFT:
        latest.status = TIMELINE_SUPERSEDED
        db.flush()

    version_number = delivery_repo.next_timeline_version(db, project.id, payload.episode_number)
    clip_count = sum(
        len(track.get("items") or []) if isinstance(track, dict) else 0
        for track in payload.tracks
    )
    source = _episode_source(db, project.id, payload.episode_number)
    timeline = TimelineVersion(
        project_id=project.id,
        episode_number=payload.episode_number,
        version_number=version_number,
        code=f"TL-{project.code}-E{payload.episode_number:02d}-V{version_number}",
        status=TIMELINE_DRAFT,
        timebase=payload.timebase,
        duration_ms=payload.duration_ms,
        track_count=len(payload.tracks),
        clip_count=clip_count,
        stale_clips=0,
        tracks=payload.tracks,
        note=payload.note,
        source_snapshot=source,
        source_digest=_source_digest(source),
        created_by=actor_user_id,
    )
    timeline.checksum = _timeline_checksum(timeline)
    db.add(timeline)
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.timeline.create",
        resource_type="timeline_version",
        resource_id=str(timeline.id),
        details={"code": timeline.code, "episode": timeline.episode_number},
    )
    return timeline


def _timeline_refs(tracks: list) -> list[str]:
    """收集轨道片段引用的素材编号，用于重建时判断片段是否失效。"""
    refs: list[str] = []
    for track in tracks or []:
        if not isinstance(track, dict):
            continue
        for item in track.get("items") or []:
            if not isinstance(item, dict):
                continue
            ref = item.get("asset") or item.get("assetCode") or item.get("assetId")
            if ref:
                refs.append(str(ref))
    return refs


def _as_uuids(refs: list[str]) -> list[UUID]:
    values: list[UUID] = []
    for ref in refs:
        try:
            values.append(UUID(ref))
        except ValueError:
            continue
    return values


def rebuild_timeline(
    db: Session, *, timeline: TimelineVersion, actor_user_id: UUID
) -> TimelineVersion:
    """按当前轨道内容重建索引：重算轨道数、片段数、失效片段与校验和。"""
    if timeline.status != TIMELINE_DRAFT:
        raise AppError(
            "只允许重建编辑中的时间线版本",
            code=ErrorCode.TIMELINE_NOT_DRAFT,
            status_code=409,
            details={"timeline": timeline.code, "status": timeline.status},
        )
    project_id = timeline.project_id
    tracks = timeline.tracks or []
    track_count = sum(1 for track in tracks if isinstance(track, dict))
    clip_count = 0
    for track in tracks:
        if isinstance(track, dict):
            clip_count += len(track.get("items") or [])

    refs = _timeline_refs(tracks)
    known: set[str] = set()
    if refs:
        from app.domains.assets.models import MediaAsset

        for asset in db.scalars(
            select(MediaAsset).where(
                MediaAsset.project_id == project_id,
                or_(MediaAsset.code.in_(refs), MediaAsset.id.in_(_as_uuids(refs))),
            )
        ).all():
            known.add(asset.code)
            known.add(str(asset.id))
    stale = sum(1 for ref in refs if ref not in known)

    timeline.track_count = track_count
    timeline.clip_count = clip_count
    timeline.stale_clips = stale
    source = _episode_source(db, project_id, timeline.episode_number)
    timeline.source_snapshot = source
    timeline.source_digest = _source_digest(source)
    timeline.checksum = _timeline_checksum(timeline)
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.timeline.rebuild",
        resource_type="timeline_version",
        resource_id=str(timeline.id),
        details={
            "code": timeline.code,
            "tracks": track_count,
            "clips": clip_count,
            "stale": stale,
        },
    )
    return timeline


def _video_track_items(timeline: TimelineVersion) -> list[dict]:
    for track in timeline.tracks or []:
        if isinstance(track, dict) and str(track.get("kind") or "") == "video":
            return [item for item in (track.get("items") or []) if isinstance(item, dict)]
    return []


def _finecut_payload(timeline: TimelineVersion) -> list[dict]:
    """把已保存的编辑参数还原成精剪入参，供读取与保存两处共用同一套归一。"""
    payload: list[dict] = []
    for item in _video_track_items(timeline):
        key = (
            item.get("asset")
            or item.get("assetCode")
            or item.get("assetId")
            or item.get("id")
            or ""
        )
        if not key:
            continue
        edits = item.get("edits") or {}
        payload.append(
            {
                "asset": str(key),
                "speed": edits.get("speed"),
                "transition": edits.get("transition"),
                "color": edits.get("color"),
            }
        )
    return payload


def read_finecut(timeline: TimelineVersion) -> dict:
    """读精剪卡：逐段当前参数、源时长与效果时长、重排后的起止毫秒与汇总。"""
    video_items = _video_track_items(timeline)
    normalized = finecut.normalize(_finecut_payload(timeline), video_items=video_items)
    totals = normalized["totals"]
    items = [
        {
            "asset": plan["asset"],
            "label": _item_label(video_items, plan["asset"]),
            "speed": plan["speed"],
            "transition": {
                **plan["transition"],
                "typeName": finecut.TRANSITIONS.get(plan["transition"]["type"], ""),
            },
            "color": plan["color"],
            "sourceDurationMs": plan["sourceDurationMs"],
            "effectiveDurationMs": plan["effectiveDurationMs"],
            "start": plan["start"],
            "end": plan["end"],
            "plain": plan["plain"],
        }
        for plan in normalized["items"]
    ]
    sync = finecut.sync_card(timeline.finecut_sync, total_ms=totals["durationMs"])
    return {
        "timeline": timeline.code,
        "status": TIMELINE_LABELS.get(timeline.status, timeline.status),
        "editable": timeline.status == TIMELINE_DRAFT,
        "items": items,
        "totals": totals,
        "digest": finecut.digest(totals, normalized["items"]),
        "summary": finecut.summary(totals),
        "sync": sync,
        "hints": finecut.hints(totals, sync),
        "rules": {
            "speeds": {"min": finecut.SPEED_MIN, "max": finecut.SPEED_MAX, "step": 0.05},
            "transitions": [
                {"code": code, "name": name} for code, name in finecut.TRANSITIONS.items()
            ],
            "transitionMs": {
                "min": finecut.TRANSITION_MIN_MS,
                "max": finecut.TRANSITION_MAX_MS,
            },
            "color": {
                "fields": [
                    {"field": field, "name": name}
                    for field, name in finecut.COLOR_FIELDS.items()
                ],
                "min": finecut.COLOR_MIN,
                "max": finecut.COLOR_MAX,
            },
        },
    }


def _item_label(items: list[dict], key: str) -> str:
    for item in items:
        if str(item.get("asset") or item.get("assetCode") or item.get("id") or "") == key:
            return str(item.get("label") or item.get("name") or "")
    return ""


def save_finecut(
    db: Session,
    *,
    timeline: TimelineVersion,
    items: list[dict],
    actor_user_id: UUID,
) -> dict:
    """保存精剪参数：只允许编辑中的版本，按视频轨真实片段校验后整轨重写。"""
    if timeline.status != TIMELINE_DRAFT:
        raise AppError(
            "只有编辑中的时间线能改精剪参数，冻结后请出新版本",
            code=ErrorCode.TIMELINE_NOT_DRAFT,
            status_code=409,
            details={"timeline": timeline.code, "status": timeline.status},
        )
    video_items = _video_track_items(timeline)
    if not video_items:
        raise validation_error(
            "视频轨还没有绑定素材的片段，先在镜头清单选定产物",
            {"timeline": timeline.code},
        )
    try:
        normalized = finecut.normalize(items, video_items=video_items)
    except finecut.FinecutError as error:
        raise validation_error(error.message, error.details) from None

    plans = normalized["items"]
    # 先按重排前的视频轨建好旧→新时间点映射：视频轨一旦写回，旧起点就取不到了。
    segments = finecut.build_time_map(video_items, plans)
    tracks: list = []
    for track in timeline.tracks or []:
        if not isinstance(track, dict) or str(track.get("kind") or "") != "video":
            tracks.append(track)
            continue
        source_items = track.get("items") or []
        editable = [item for item in source_items if isinstance(item, dict)]
        rebuilt = finecut.apply_to_items(editable, plans)
        # 非对象条目理论上不存在；万一有也原样附在末尾，保存时不能悄悄丢数据。
        rebuilt += [item for item in source_items if not isinstance(item, dict)]
        tracks.append({**track, "items": rebuilt})
    # 视频轨重排后音频与字幕必须一起走，否则成片就是「人在动、声音落后半拍」。
    tracks, sync_stats = finecut.remap_tracks(tracks, segments, normalized["totals"]["durationMs"])
    timeline.tracks = tracks
    timeline.duration_ms = normalized["totals"]["durationMs"]
    timeline.finecut_sync = sync_stats
    # 片段起止与编辑参数都进了轨道内容，校验和必须跟着重算，冻结时才不会判成被篡改。
    timeline.checksum = _timeline_checksum(timeline)
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.timeline.finecut",
        resource_type="timeline_version",
        resource_id=str(timeline.id),
        details={
            "code": timeline.code,
            "changed": normalized["totals"]["changed"],
            "duration_ms": normalized["totals"]["durationMs"],
            "digest": finecut.digest(normalized["totals"], plans),
            "audio_moved": sync_stats["audioMoved"],
            "subtitle_moved": sync_stats["subtitleMoved"],
            "trimmed": sync_stats["trimmed"],
        },
    )
    return read_finecut(timeline)


def freeze_timeline(
    db: Session, *, timeline: TimelineVersion, actor_user_id: UUID
) -> TimelineVersion:
    if timeline.status == TIMELINE_FROZEN:
        return timeline
    if timeline.status == TIMELINE_SUPERSEDED:
        raise AppError(
            "时间线版本已被新版本取代，请改用最新一版",
            code=ErrorCode.TIMELINE_SUPERSEDED,
            status_code=409,
            details={"timeline": timeline.code},
        )
    if timeline_source_stale(db, timeline):
        raise AppError(
            "上游剧本或分镜已变更，请先重建时间线",
            code=ErrorCode.TIMELINE_SOURCE_STALE,
            status_code=409,
            details={"timeline": timeline.code, "source": timeline.source_snapshot},
        )
    checksum = _timeline_checksum(timeline)
    if checksum != timeline.checksum:
        raise AppError(
            "时间线内容与校验和不一致，请重建后重新冻结",
            code=ErrorCode.TIMELINE_CHECKSUM_MISMATCH,
            status_code=409,
            details={"timeline": timeline.code},
        )
    timeline.status = TIMELINE_FROZEN
    timeline.frozen_at = utcnow()
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.timeline.freeze",
        resource_type="timeline_version",
        resource_id=str(timeline.id),
        details={"code": timeline.code, "checksum": timeline.checksum},
    )
    return timeline


def cut_stage(db: Session, *, project_id: UUID, episode_number: int) -> dict:
    """剪辑阶段一次读完：时间线、片段、音频轨取源、台词与字幕现状。

    页面据此一次渲染剪辑页：片段来自时间线视频轨，音频可用性与缺源原因来自取源报告，
    字幕与台词各自给出最新版本与条数；能否冻结、能否出片的问题单列，不用页面再算。
    """
    episode = db.scalars(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == episode_number
        )
    ).first()
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    timelines = delivery_repo.list_timelines(db, project_id, episode_number)
    timeline = timelines[0] if timelines else None
    annotate_source_stale(db, timelines[:1])
    clips: list[dict] = []
    audio: dict = {
        "tracks": [],
        "summary": {
            "tracks": 0,
            "availableTracks": 0,
            "items": 0,
            "ready": 0,
            "blocked": 0,
            "unbound": 0,
        },
    }
    if timeline is not None:
        for track in timeline.tracks or []:
            if not isinstance(track, dict):
                continue
            if str(track.get("kind") or "") == "video":
                clips = [
                    {
                        "shot": item.get("shot"),
                        "label": item.get("name") or item.get("label") or "",
                        "asset": item.get("asset") or item.get("assetCode") or "",
                        "start": int(item.get("start") or 0),
                        "end": int(item.get("end") or 0),
                    }
                    for item in (track.get("items") or [])
                    if isinstance(item, dict)
                ]
                break
        audio = audio_sources.resolve_timeline(db, timeline=timeline)

    subtitles = audio_repo.list_subtitle_tracks(
        db, project_id=project_id, episode_number=episode_number
    )
    subtitle = subtitles[0] if subtitles else None
    dialogue_count = len(
        [
            block
            for block in _latest_blocks(db, episode)
            if block.block_type == "对白" and block.content.strip()
        ]
    )
    blockers: list[dict] = []
    if timeline is not None:
        if getattr(timeline, "source_stale", False):
            blockers.append(
                {
                    "code": "SOURCE_CHANGED",
                    "message": "剧本或分镜在本版时间线之后改过，先重建再冻结",
                }
            )
        if timeline.stale_clips:
            blockers.append(
                {
                    "code": "CLIP_STALE",
                    "message": f"有 {timeline.stale_clips} 个片段引用的素材已失效，先重建",
                }
            )
        if audio["summary"]["blocked"]:
            blockers.append(
                {
                    "code": "AUDIO_SOURCE_MISSING",
                    "message": (
                        f"有 {audio['summary']['blocked']} 个音频片段缺源或授权无效，"
                        "不能进入混音"
                    ),
                }
            )
    if subtitle is None:
        blockers.append(
            {"code": "SUBTITLE_REQUIRED", "message": "本集还没有字幕版本，出片前需要生成"}
        )
    return {
        "project_id": str(project_id),
        "episode_number": episode_number,
        "timeline": None if timeline is None else serialize_timeline(timeline),
        "clips": clips,
        "audio": audio,
        "subtitle": None
        if subtitle is None
        else {
            "track_id": str(subtitle.id),
            "version": subtitle.version,
            "status": subtitle.status,
            "line_count": subtitle.line_count,
        },
        "summary": {
            "clips": len(clips),
            "audio_items": audio["summary"]["items"],
            "audio_blocked": audio["summary"]["blocked"],
            "dialogues": dialogue_count,
            "frozen": bool(timeline is not None and timeline.status == "frozen"),
        },
        "blockers": blockers,
    }


def _latest_blocks(db: Session, episode) -> list:
    script = creation_repo.latest_script_of_episode(db, episode.id)
    if script is None:
        return []
    version = creation_repo.latest_script_version(db, script.id)
    if version is None:
        return []
    return creation_repo.list_script_blocks(db, version.id)


def _episode_title(db: Session, project_id: UUID, episode_number: int) -> str:
    title = db.scalar(
        select(Episode.title).where(
            Episode.project_id == project_id,
            Episode.episode_number == episode_number,
        )
    )
    return str(title or f"第 {episode_number} 集")


def serialize_output(
    db: Session,
    output: EpisodeOutput,
    *,
    quality_result: str | None = None,
) -> dict:
    timeline = output.timeline
    return {
        "id": f"EO-{output.project.code}-E{output.episode_number:02d}",
        "record_id": str(output.id),
        "project": output.project.code,
        "no": output.episode_number,
        "title": _episode_title(db, output.project_id, output.episode_number),
        "scenes": "",
        "shots": timeline.clip_count if timeline is not None else 0,
        "duration": _duration_label(timeline.duration_ms) if timeline is not None else "",
        "timeline": timeline.code if timeline is not None else "",
        "timelineChecksum": timeline.checksum if timeline is not None else "",
        "qc": quality_result or "待检",
        "source": output.source,
        "source_text": SOURCE_LABELS.get(output.source, output.source),
        "qc_result": output.qc_result or QC_PENDING,
        "quality_report": str(output.quality_report_id) if output.quality_report_id else "",
        "status": output.status,
        "checksum": output.checksum,
        "size_bytes": output.size_bytes,
        # 多规格产物：一条成片可能有主片、横竖适配与预览多档，页面按档位展示。
        "variants": list_output_variants(db, output),
        "at": _stamp(output.created_at),
    }


def list_output_variants(db: Session, output: EpisodeOutput) -> list[dict]:
    rows = db.scalars(
        select(EpisodeOutputVariant)
        .where(EpisodeOutputVariant.output_id == output.id)
        .order_by(EpisodeOutputVariant.width.desc())
    ).all()
    ordered = sorted(
        rows, key=lambda row: (VARIANT_ROLE_ORDER.get(row.role, 9), -int(row.width or 0))
    )
    return [
        {
            "id": str(row.id),
            "profile_code": row.profile_code,
            "label": row.label,
            "role": row.role,
            "width": row.width,
            "height": row.height,
            "fps": row.fps,
            "bitrate_kbps": row.bitrate_kbps,
            "asset_id": str(row.asset_id),
            "storage_key": row.storage_key,
            "checksum": row.checksum,
            "size_bytes": row.size_bytes,
            "status": row.status,
            "note": row.note,
        }
        for row in ordered
    ]


def register_variant(
    db: Session,
    *,
    output: EpisodeOutput,
    profile: dict,
    asset: Any,
    storage_key: str,
    checksum: str,
    size_bytes: int,
    fps: int,
    width: int | None = None,
    height: int | None = None,
    note: str = "",
) -> EpisodeOutputVariant:
    """登记一档产物：同一档位重复登记返回既有行，避免一条成片出现两行同档。"""
    existing = db.scalar(
        select(EpisodeOutputVariant).where(
            EpisodeOutputVariant.output_id == output.id,
            EpisodeOutputVariant.profile_code == profile["code"],
        )
    )
    if existing is not None:
        return existing
    variant = EpisodeOutputVariant(
        output_id=output.id,
        project_id=output.project_id,
        episode_number=output.episode_number,
        profile_code=str(profile["code"]),
        label=str(profile.get("label") or PROFILE_LABELS.get(profile["code"], profile["code"])),
        role=str(profile.get("role") or "variant"),
        width=int(width if width is not None else profile.get("width") or 0),
        height=int(height if height is not None else profile.get("height") or 0),
        fps=fps,
        bitrate_kbps=int(profile.get("bitrate_kbps") or 0),
        asset_id=asset.id,
        storage_key=storage_key,
        checksum=checksum,
        size_bytes=size_bytes,
        status="已产出",
        note=note,
    )
    db.add(variant)
    db.flush()
    return variant


def create_output(
    db: Session,
    *,
    project: Any,
    episode_number: int,
    timeline: TimelineVersion,
    asset: Any,
    note: str,
    actor_user_id: UUID,
) -> EpisodeOutput:
    _ensure_post_state(project)
    lip_sync_service.assert_output_allowed(
        db, project_id=project.id, episode_number=episode_number
    )
    if timeline.project_id != project.id or timeline.episode_number != episode_number:
        raise validation_error("该时间线不属于这一集")
    if timeline.status != TIMELINE_FROZEN:
        raise AppError(
            "时间线必须先冻结才能输出成片",
            code=ErrorCode.TIMELINE_NOT_FROZEN,
            status_code=409,
            details={"timeline": timeline.code, "status": timeline.status},
        )
    if timeline.checksum != _timeline_checksum(timeline):
        raise AppError(
            "时间线内容与校验和不一致，请重建后重新冻结",
            code=ErrorCode.TIMELINE_CHECKSUM_MISMATCH,
            status_code=409,
            details={"timeline": timeline.code},
        )
    if asset.project_id != project.id:
        raise validation_error("Asset does not belong to this project")
    if asset.kind != "video":
        raise validation_error("Episode output must reference a video asset")
    if not storage.exists(asset.storage_key):
        raise AppError(
            "该素材的存储文件已丢失，请重新上传或重新生成",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=409,
            details={"asset_id": str(asset.id)},
        )
    if delivery_repo.find_output(db, project.id, episode_number, timeline.id) is not None:
        raise AppError(
            "该集已为这条冻结时间线生成过成片，如需重出请先出新版本",
            code=ErrorCode.OUTPUT_ALREADY_EXISTS,
            status_code=409,
            details={"episode": episode_number, "timeline": timeline.code},
        )

    output = EpisodeOutput(
        project_id=project.id,
        episode_number=episode_number,
        timeline_version_id=timeline.id,
        asset_id=asset.id,
        status=OUTPUT_STATUS,
        checksum=asset.checksum,
        size_bytes=asset.size_bytes,
        note=note,
        created_by=actor_user_id,
    )
    db.add(output)
    db.flush()
    assets_service.add_reference(
        db,
        asset=asset,
        ref_type="episode_output",
        ref_id=output.id,
        note=f"E{episode_number:02d} 分集成片",
    )
    episodes_done = len({row.episode_number for row in delivery_repo.list_outputs(db, project.id)})
    project.done_episodes = episodes_done
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.episode.output",
        resource_type="episode_output",
        resource_id=str(output.id),
        details={
            "episode": episode_number,
            "timeline": timeline.code,
            "asset": str(asset.id),
            "checksum": output.checksum,
        },
    )
    return output


def create_manual_output(
    db: Session,
    *,
    project: Any,
    episode_number: int,
    filename: str,
    data: bytes,
    mime_type: str,
    title: str,
    note: str,
    actor_user_id: UUID,
) -> EpisodeOutput:
    """人工上传成片：必须挂在已冻结的时间线上，并打上「人工上传」来源标记。"""
    _ensure_post_state(project)
    lip_sync_service.assert_output_allowed(
        db, project_id=project.id, episode_number=episode_number
    )
    timeline = delivery_repo.latest_frozen_timeline(db, project.id, episode_number)
    if timeline is None:
        raise AppError(
            "该集还没有冻结的时间线，人工成片无法对应到交付口径",
            code=ErrorCode.TIMELINE_NOT_FROZEN,
            status_code=409,
            details={"episode": episode_number},
        )
    if delivery_repo.find_output(db, project.id, episode_number, timeline.id) is not None:
        raise AppError(
            "该集已为这条冻结时间线生成过成片，如需替换请先出新版本",
            code=ErrorCode.OUTPUT_ALREADY_EXISTS,
            status_code=409,
            details={"episode": episode_number, "timeline": timeline.code},
        )
    asset = assets_service.create_from_upload(
        db,
        project_id=project.id,
        filename=filename,
        data=data,
        mime_type=mime_type,
        title=title or f"第 {episode_number} 集人工成片",
        created_by=actor_user_id,
        episode_number=episode_number,
    )
    if asset.kind != "video":
        raise validation_error("人工成片必须是视频文件")
    output = EpisodeOutput(
        project_id=project.id,
        episode_number=episode_number,
        timeline_version_id=timeline.id,
        asset_id=asset.id,
        status=OUTPUT_STATUS,
        checksum=asset.checksum,
        size_bytes=asset.size_bytes,
        note=note or "人工上传成片，需独立质检通过后参与交付",
        source=SOURCE_MANUAL,
        qc_result=QC_PENDING,
        created_by=actor_user_id,
    )
    db.add(output)
    db.flush()
    assets_service.add_reference(
        db,
        asset=asset,
        ref_type="episode_output",
        ref_id=output.id,
        note=f"E{episode_number:02d} 人工成片",
    )
    project.done_episodes = len(
        {row.episode_number for row in delivery_repo.list_outputs(db, project.id)}
    )
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.episode.manual_output",
        resource_type="episode_output",
        resource_id=str(output.id),
        details={
            "episode": episode_number,
            "timeline": timeline.code,
            "asset": str(asset.id),
            "source": SOURCE_MANUAL,
        },
    )
    return output


def run_manual_output_quality(
    db: Session,
    *,
    output: EpisodeOutput,
    checks: list[dict],
    note: str,
    permissions: frozenset[str],
    actor_user_id: UUID,
) -> EpisodeOutput:
    """人工成片的独立质检：结论绑到这条成片上，未通过不得参与交付。"""
    from app.domains.quality import service as quality_service

    if output.source != SOURCE_MANUAL:
        raise validation_error("只有人工上传的成片需要独立质检，系统渲染走整剧质检")
    timeline = output.timeline
    report = quality_service.run_quality(
        db,
        project=output.project,
        level="单集级",
        version=timeline.code if timeline is not None else "",
        object_label=f"第 {output.episode_number} 集人工成片",
        checks=checks,
        note=note or "人工成片独立质检",
        permissions=permissions,
        actor_user_id=actor_user_id,
    )
    output.quality_report_id = report.id
    output.qc_result = QC_PASSED if report.result == "PASS" else QC_FAILED
    db.flush()
    return output


def manual_output_blockers(outputs: dict[int, EpisodeOutput]) -> list[int]:
    """人工成片未通过独立质检的集号：交付前必须为空。"""
    return [
        number
        for number, output in sorted(outputs.items())
        if output.source == SOURCE_MANUAL
        and (output.qc_result or "") not in MANUAL_QC_PASSED_RESULTS
    ]


def _auto_output_asset(db: Session, project_id: UUID, episode_number: int) -> Any:
    """按集自动挑成片素材：本集优先，其次未归属分集的；正式版优先，其余取最新入库。"""
    candidates = [
        row
        for row in assets_service.list_assets(db, project_id, kind="video")
        if row.episode_number in (episode_number, None)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda row: (row.episode_number is None, row.formal_version_id is None))
    return candidates[0]


def _file_checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timeline_clips(db: Session, project: Any, timeline: TimelineVersion) -> list[dict]:
    """把时间线视频轨的片段翻译成渲染输入：素材文件、镜头时长、是否带原声。"""
    entries: list[dict] = []
    for track in timeline.tracks or []:
        if not isinstance(track, dict) or str(track.get("kind") or "") != "video":
            continue
        for item in track.get("items") or []:
            if isinstance(item, dict) and item.get("asset"):
                entries.append(item)
    if not entries:
        raise AppError(
            "视频轨没有绑定素材的片段，请先在镜头清单选定产物",
            code=ErrorCode.TIMELINE_NO_CLIP,
            status_code=409,
            details={"hint": "先在镜头清单选中该镜头的产物，片段才会带上素材编号"},
        )

    entries.sort(key=lambda item: int(item.get("start") or 0))
    clips: list[dict] = []
    missing: list[str] = []
    for item in entries:
        code = str(item.get("asset"))
        asset = assets_repo.get_asset_by_code(db, project_id=project.id, code=code)
        if asset is None:
            missing.append(code)
            continue
        path = storage.resolve(asset.storage_key)
        if not path.is_file():
            missing.append(code)
            continue
        try:
            probed = media.probe(path)
        except AppError:
            discovered = {"duration_ms": None, "has_audio": False}
        else:
            discovered = probed
        span = int(item.get("sourceDurationMs") or 0)
        if span <= 0:
            span = int(item.get("end") or 0) - int(item.get("start") or 0)
        if span <= 0:
            span = int(discovered.get("duration_ms") or 0)
        if span <= 0:
            span = 3000
        edits = item.get("edits") or {}
        clip = {
            "path": path,
            "durationMs": span,
            "hasAudio": bool(discovered.get("has_audio")),
            "isImage": asset.kind == "image",
            "code": code,
        }
        # 精剪参数随片段进渲染：变速、入点转场与调色都在媒体层落到 ffmpeg 滤镜上。
        speed = float(edits.get("speed") or 1.0)
        if abs(speed - 1.0) > 1e-6:
            clip["speed"] = speed
        transition = edits.get("transition") or {}
        if str(transition.get("type") or "none") != "none":
            clip["transition"] = transition
        color = edits.get("color") or {}
        if any(int(value or 0) for value in color.values()):
            clip["color"] = color
        clips.append(clip)
    if missing:
        raise AppError(
            "时间线引用的素材缺少文件，请补齐后再渲染",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=409,
            details={"assets": missing},
        )
    if not clips:
        raise AppError(
            "视频轨没有绑定素材的片段，请先在镜头清单选定产物",
            code=ErrorCode.TIMELINE_NO_CLIP,
            status_code=409,
            details={"hint": "先在镜头清单选中该镜头的产物，片段才会带上素材编号"},
        )
    return clips


def _finecut_duration_ms(clips: list[dict]) -> int:
    """精剪后的成片时长：逐段按倍率折成效果时长，相邻转场按叠加扣除。

    第一段没有上一段可接，转场不计；其余都按保存时校验过的时长扣减，
    与媒体层的 xfade 串行口径保持一致。
    """
    total = 0
    for index, clip in enumerate(clips):
        speed = float(clip.get("speed") or 1.0)
        effective = int(round(int(clip["durationMs"]) / speed))
        transition = clip.get("transition") or {}
        overlap = int(transition.get("durationMs") or 0) if index else 0
        total += effective - overlap
    return max(total, 0)


def _timeline_subtitles(timeline: TimelineVersion) -> list[dict]:
    """字幕轨里带文本的片段转成字幕条目；只有占位名的轨道不生成字幕流。"""
    entries: list[dict] = []
    for track in timeline.tracks or []:
        if not isinstance(track, dict) or str(track.get("kind") or "") != "subtitle":
            continue
        for item in track.get("items") or []:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            start = int(item.get("start") or 0)
            end = int(item.get("end") or 0)
            entries.append({"startMs": start, "endMs": max(end, start + 800), "text": text})
    entries.sort(key=lambda entry: entry["startMs"])
    return entries


def _plan_profiles(project: Any, *, profile_codes: list[str] | None = None) -> list[dict]:
    """按项目画幅排出本次要出的档位，主档必须排第一。

    显式传入档位时只出指定档，但仍把主档提到首位：主片始终由时间线直出，
    其余档位一律从主片转码，避免同一集出现两份以上互不对齐的主片。
    """
    available = profiles_for_project(getattr(project, "ratio", None))
    by_code = {item["code"]: item for item in TRANSCODE_PROFILES}
    master = next(item for item in available if item["role"] == "master")
    if not profile_codes:
        return available
    wanted: list[dict] = [master]
    for code in profile_codes:
        profile = by_code.get(code) or next(
            (item for item in available if item["code"] == code), None
        )
        if profile is None:
            raise validation_error(f"未知的转码档位：{code}")
        if profile["code"] == master["code"]:
            continue
        if all(item["code"] != profile["code"] for item in wanted):
            wanted.append(profile)
    return wanted


def render_episode_output(
    db: Session,
    *,
    project: Any,
    episode_number: int,
    timeline: TimelineVersion,
    note: str,
    actor_user_id: UUID,
    width: int = 1080,
    height: int = 1920,
    fps: int = 25,
    profile_codes: list[str] | None = None,
) -> tuple[EpisodeOutput, Any, dict]:
    """把冻结时间线渲染成一条成片，并按项目画幅补齐多规格档位。

    这是「时间线 → 可校验 MP4」的唯一入口：先校验冻结与校验和，再按视频轨顺序取
    素材文件拼接，保留片段原声、补齐静音、内嵌字幕轨文本，最后用 ffprobe 复核
    时长偏差与视频流，才允许登记成品；主片登记后按档位矩阵转码其余规格。
    """
    _ensure_post_state(project)
    planned = _plan_profiles(project, profile_codes=profile_codes)
    master_profile = planned[0]
    extra_profiles = planned[1:]
    lip_sync_service.assert_output_allowed(
        db, project_id=project.id, episode_number=episode_number
    )
    if timeline.project_id != project.id or timeline.episode_number != episode_number:
        raise validation_error("该时间线不属于这一集")
    if timeline.status != TIMELINE_FROZEN:
        raise AppError(
            "时间线必须先冻结才能渲染成片",
            code=ErrorCode.TIMELINE_NOT_FROZEN,
            status_code=409,
            details={"timeline": timeline.code, "status": timeline.status},
        )
    if timeline.checksum != _timeline_checksum(timeline):
        raise AppError(
            "时间线内容与校验和不一致，请重建后重新冻结",
            code=ErrorCode.TIMELINE_CHECKSUM_MISMATCH,
            status_code=409,
            details={"timeline": timeline.code},
        )
    if delivery_repo.find_output(db, project.id, episode_number, timeline.id) is not None:
        raise AppError(
            "该集已为这条冻结时间线生成过成片，如需重出请先出新版本",
            code=ErrorCode.OUTPUT_ALREADY_EXISTS,
            status_code=409,
            details={"episode": episode_number, "timeline": timeline.code},
        )

    clips = _timeline_clips(db, project, timeline)
    subtitles = _timeline_subtitles(timeline)
    video_ms = _finecut_duration_ms(clips)
    # 音频轨取源与混音同源：先按台账判定每条片段能否取到真实文件，取不到就不出片。
    audio_inputs, audio_problems = audio_sources.build_render_sources(
        db, timeline=timeline, video_duration_ms=video_ms
    )
    if audio_problems:
        raise AppError(
            "时间线音频轨取不到可用音频，先把缺源片段补齐",
            code=ErrorCode.AUDIO_TRACK_UNAVAILABLE,
            status_code=409,
            details={"items": audio_problems},
        )
    output_key = storage.build_key(
        project.id, f"episode-{episode_number:02d}-render.mp4", prefix="renders"
    )
    output_path = storage.resolve(output_key)
    probed = media.render_timeline(
        clips,
        output_path,
        subtitles=subtitles,
        audio_tracks=audio_inputs,
        width=width,
        height=height,
        fps=fps,
    )
    expected_ms = int(probed.get("expectedDurationMs") or 0)
    actual_ms = int(probed.get("duration_ms") or 0)
    if not probed.get("has_video"):
        raise AppError(
            "渲染产物没有视频流，请检查片段素材",
            code=ErrorCode.MEDIA_RENDER_FAILED,
            status_code=422,
            details={"output": output_key},
        )
    if audio_inputs and not probed.get("has_audio"):
        raise AppError(
            "渲染产物没有音频流，请检查片段原声",
            code=ErrorCode.MEDIA_RENDER_FAILED,
            status_code=422,
            details={"output": output_key, "audio": len(audio_inputs)},
        )
    if expected_ms and actual_ms and abs(actual_ms - expected_ms) > max(1500, expected_ms * 0.2):
        raise AppError(
            "渲染时长与时间线偏差过大，请核对片段时长",
            code=ErrorCode.MEDIA_RENDER_FAILED,
            status_code=422,
            details={"expectedMs": expected_ms, "actualMs": actual_ms},
        )

    asset = assets_service.ensure_generated_asset(
        db,
        project=project,
        storage_key=output_key,
        mime_type="video/mp4",
        size_bytes=output_path.stat().st_size,
        checksum=_file_checksum(output_path),
        label=f"第 {episode_number} 集成片（时间线渲染）",
        actor_user_id=actor_user_id,
        episode_number=episode_number,
    )
    output = create_output(
        db,
        project=project,
        episode_number=episode_number,
        timeline=timeline,
        asset=asset,
        note=note or f"时间线 {timeline.code} 渲染成片",
        actor_user_id=actor_user_id,
    )
    # 多规格输出：主片登记为项目画幅的主档，其余档位从主片转码，内容与时间线一一对应。
    variants = [
        register_variant(
            db,
            output=output,
            profile=master_profile,
            asset=asset,
            storage_key=output_key,
            checksum=_file_checksum(output_path),
            size_bytes=output_path.stat().st_size,
            fps=fps,
            width=int(probed.get("width") or width),
            height=int(probed.get("height") or height),
            note="时间线直出主片",
        )
    ]
    for profile in extra_profiles:
        variant_key = storage.build_key(
            project.id, f"episode-{episode_number:02d}-{profile['code']}.mp4", prefix="renders"
        )
        variant_path = storage.resolve(variant_key)
        variant_probed = media.transcode_video(
            output_path,
            variant_path,
            width=int(profile["width"]),
            height=int(profile["height"]),
            bitrate_kbps=int(profile["bitrate_kbps"]),
            fps=fps,
        )
        variant_asset = assets_service.ensure_generated_asset(
            db,
            project=project,
            storage_key=variant_key,
            mime_type="video/mp4",
            size_bytes=variant_path.stat().st_size,
            checksum=_file_checksum(variant_path),
            label=f"第 {episode_number} 集 {profile['label']}",
            actor_user_id=actor_user_id,
            episode_number=episode_number,
        )
        variants.append(
            register_variant(
                db,
                output=output,
                profile=profile,
                asset=variant_asset,
                storage_key=variant_key,
                checksum=_file_checksum(variant_path),
                size_bytes=variant_path.stat().st_size,
                fps=fps,
                width=int(variant_probed.get("width") or profile["width"]),
                height=int(variant_probed.get("height") or profile["height"]),
                note="由主片转码",
            )
        )
    probed["variants"] = [
        {
            "profile_code": item.profile_code,
            "label": item.label,
            "role": item.role,
            "width": item.width,
            "height": item.height,
            "bitrate_kbps": item.bitrate_kbps,
        }
        for item in variants
    ]
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.episode.render",
        resource_type="episode_output",
        resource_id=str(output.id),
        details={
            "episode": episode_number,
            "timeline": timeline.code,
            "clips": len(clips),
            "subtitles": len(subtitles),
            "audio": len(audio_inputs),
            "duration_ms": actual_ms,
            "width": width,
            "height": height,
            "fps": fps,
            "asset": asset.code,
        },
    )
    return output, asset, probed



def create_outputs_batch(
    db: Session,
    *,
    project: Any,
    items: list[Any],
    note: str,
    actor_user_id: UUID,
) -> tuple[list[EpisodeOutput], list[dict]]:
    """一次提交多集输出：逐集落在独立保存点，单集失败只回执该集原因，不影响其他集。"""
    _ensure_post_state(project)
    created: list[EpisodeOutput] = []
    failed: list[dict] = []
    for item in items:
        episode_number = int(item.episode_number)
        try:
            with db.begin_nested():
                if item.timeline_version_id is not None:
                    timeline = require_timeline(db, item.timeline_version_id)
                else:
                    timeline = delivery_repo.latest_timeline(db, project.id, episode_number)
                if timeline is None:
                    raise AppError(
                        "该集还没有时间线，先冻结一版时间线再输出",
                        code=ErrorCode.CONFLICT,
                        status_code=409,
                        details={"episode": episode_number},
                    )
                if item.asset_id is not None:
                    asset = assets_service.get_asset_or_404(db, item.asset_id)
                else:
                    asset = _auto_output_asset(db, project.id, episode_number)
                if asset is None:
                    raise AppError(
                        "该集没有可用的成片素材，先在素材库登记渲染产物",
                        code=ErrorCode.ASSET_FILE_MISSING,
                        status_code=409,
                        details={"episode": episode_number},
                    )
                created.append(
                    create_output(
                        db,
                        project=project,
                        episode_number=episode_number,
                        timeline=timeline,
                        asset=asset,
                        note=item.note or note,
                        actor_user_id=actor_user_id,
                    )
                )
        except AppError as exc:
            failed.append(
                {
                    "episode_number": episode_number,
                    "code": str(exc.code),
                    "message": exc.message,
                }
            )
    db.flush()
    return created, failed


def serialize_review(db: Session, review: FinalReview) -> dict:    return {
        "id": f"FR-{review.project.code}-{str(review.id)[:4].upper()}",
        "record_id": str(review.id),
        "project": review.project.code,
        "node": "最终审核",
        "result": FINAL_LABELS.get(review.decision, review.decision),
        "auditor": _actor_name(db, review.actor_user_id),
        "note": review.note,
        "at": _stamp(review.created_at),
        "episodes": len(review.reviewed_outputs or []),
        "digest": (review.outputs_digest or "")[:12],
    }


def create_final_review(
    db: Session,
    *,
    project: Any,
    payload: FinalReviewRequest,
    permissions: frozenset[str],
    actor_user_id: UUID,
    request_id: str | None = None,
) -> FinalReview:
    if normalize_status(project.status) != "待最终审核":
        raise AppError(
            "项目当前不在终审环节，不能提交终审",
            code=ErrorCode.FINAL_REVIEW_PROJECT_NOT_READY,
            status_code=409,
            details={"status": project.status},
        )
    report = delivery_repo.latest_quality_report(db, project.id)
    if report is None or report.result != "PASS":
        raise AppError(
            "终审要求先有通过的质检结论",
            code=ErrorCode.FINAL_REVIEW_QUALITY_NOT_PASSED,
            status_code=409,
            details={"result": report.result if report is not None else None},
        )

    decision = FINAL_APPROVED if payload.result == "通过" else FINAL_REJECTED
    snapshot = _output_snapshot(_latest_outputs(delivery_repo.list_outputs(db, project.id)))
    review = FinalReview(
        project_id=project.id,
        decision=decision,
        note=payload.note,
        quality_report_id=report.id,
        actor_user_id=actor_user_id,
        reviewed_outputs=snapshot,
        outputs_digest=_outputs_digest(snapshot),
    )
    db.add(review)
    db.flush()

    action = "finalApprove" if decision == FINAL_APPROVED else "finalReject"
    projects_service.transition_project(
        db,
        project,
        action=action,
        reason=payload.note,
        expected_state=None,
        permissions=permissions,
        actor_user_id=actor_user_id,
        request_id=request_id,
    )
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action=f"post.final_review.{decision}",
        resource_type="final_review",
        resource_id=str(review.id),
        request_id=request_id,
        details={
            "project": project.code,
            "decision": decision,
            "quality_report": report.code,
        },
    )
    return review


def _output_rank(output: EpisodeOutput) -> tuple[int, datetime]:
    """同一集里判断哪一版输出最新：先看时间线版本号，再看创建时间。

    只按创建时间排会在同一事务里失效（``now()`` 是事务开始时间，两次出片会撞同一时刻）。
    """
    timeline = output.timeline
    version = int(timeline.version_number) if timeline is not None else 0
    return (version, output.created_at)


def _latest_outputs(outputs: list[EpisodeOutput]) -> dict[int, EpisodeOutput]:
    latest: dict[int, EpisodeOutput] = {}
    for output in outputs:
        current = latest.get(output.episode_number)
        if current is None or _output_rank(output) > _output_rank(current):
            latest[output.episode_number] = output
    return latest


def _output_snapshot(outputs: dict[int, EpisodeOutput]) -> list[dict]:
    """终审要绑定的成片快照：集号、输出、时间线与校验和，逐集留痕。"""
    return [
        {
            "episode": number,
            "output": str(output.id),
            "timeline": str(output.timeline_version_id),
            "checksum": output.checksum,
        }
        for number, output in sorted(outputs.items())
    ]


def _outputs_digest(snapshot: list[dict]) -> str:
    return _checksum(snapshot)


def review_matches_outputs(review: FinalReview | None, outputs: dict[int, EpisodeOutput]) -> bool:
    """终审是否仍然对得上当前成片：换一版输出后旧终审自动失效。"""
    if review is None or review.decision != FINAL_APPROVED:
        return False
    return review.outputs_digest == _outputs_digest(_output_snapshot(outputs))


def delivery_consistency(db: Session, project: Any) -> dict:
    """交付前一致性格：逐集比对成片、时间线与终审快照，差异逐项点名。

    三项都要对得上才允许交付：成片挂的是该集最新冻结时间线；成片校验和与素材一致；
    终审快照里的成片与时间线就是当前这一版。人工成片的独立质检也在这一处复核。
    """
    outputs = _latest_outputs(delivery_repo.list_outputs(db, project.id))
    review = delivery_repo.latest_review(db, project.id)
    reviewed = {
        int(item.get("episode") or 0): item
        for item in ((review.reviewed_outputs if review is not None else None) or [])
        if isinstance(item, dict)
    }
    manual_blocked = set(manual_output_blockers(outputs))
    items: list[dict] = []
    for number in sorted(outputs):
        output = outputs[number]
        timeline = output.timeline
        latest_frozen = delivery_repo.latest_frozen_timeline(db, project.id, number)
        diffs: list[dict] = []

        if timeline is None:
            diffs.append(
                {
                    "field": "timeline",
                    "expected": "",
                    "actual": "",
                    "text": "成片没有关联的时间线记录",
                }
            )
        else:
            if timeline.episode_number != number:
                diffs.append(
                    {
                        "field": "timeline_episode",
                        "expected": number,
                        "actual": timeline.episode_number,
                        "text": "成片挂的时间线不属于这一集",
                    }
                )
            if timeline.status != TIMELINE_FROZEN:
                diffs.append(
                    {
                        "field": "timeline_status",
                        "expected": "已冻结",
                        "actual": TIMELINE_LABELS.get(timeline.status, timeline.status),
                        "text": "成片所依据的时间线已不是冻结状态",
                    }
                )
            if latest_frozen is not None and timeline.id != latest_frozen.id:
                diffs.append(
                    {
                        "field": "timeline_latest",
                        "expected": latest_frozen.code,
                        "actual": timeline.code,
                        "text": "成片仍挂在旧版时间线上，最新冻结版本已换",
                    }
                )

        asset = output.asset
        if asset is None:
            diffs.append(
                {"field": "asset", "expected": "", "actual": "", "text": "成片没有关联素材"}
            )
        elif asset.checksum != output.checksum:
            diffs.append(
                {
                    "field": "checksum",
                    "expected": asset.checksum,
                    "actual": output.checksum,
                    "text": "成片校验和与素材不一致",
                }
            )

        if review is None or review.decision != FINAL_APPROVED:
            diffs.append(
                {
                    "field": "review",
                    "expected": "通过",
                    "actual": FINAL_LABELS.get(
                        review.decision if review is not None else "", "未终审"
                    ),
                    "text": "该集还没有通过的终审结论",
                }
            )
        else:
            snapshot = reviewed.get(number)
            if snapshot is None:
                diffs.append(
                    {
                        "field": "review",
                        "expected": "已纳入终审",
                        "actual": "未纳入",
                        "text": "终审没有覆盖这一集",
                    }
                )
            else:
                if str(snapshot.get("output") or "") != str(output.id):
                    diffs.append(
                        {
                            "field": "review_output",
                            "expected": str(output.id),
                            "actual": str(snapshot.get("output") or ""),
                            "text": "终审绑定的不是当前这条成片",
                        }
                    )
                if str(snapshot.get("timeline") or "") != str(output.timeline_version_id):
                    diffs.append(
                        {
                            "field": "review_timeline",
                            "expected": str(output.timeline_version_id),
                            "actual": str(snapshot.get("timeline") or ""),
                            "text": "终审绑定的时间线与成片当前版本不一致",
                        }
                    )

        if number in manual_blocked:
            diffs.append(
                {
                    "field": "manual_quality",
                    "expected": "通过",
                    "actual": output.qc_result or QC_PENDING,
                    "text": "人工成片独立质检未通过",
                }
            )

        items.append(
            {
                "episode": number,
                "ok": not diffs,
                "output": str(output.id),
                "timeline": timeline.code if timeline is not None else "",
                "source": SOURCE_LABELS.get(output.source, output.source),
                "diffs": diffs,
            }
        )

    diff_count = sum(len(item["diffs"]) for item in items)
    return {
        "items": items,
        "summary": {
            "checked": len(items),
            "consistent": len(items) - sum(1 for item in items if not item["ok"]),
            "diff_count": diff_count,
        },
    }


def delivery_checklist(db: Session, project: Any) -> list[dict]:
    outputs = delivery_repo.list_outputs(db, project.id)
    latest_outputs = _latest_outputs(outputs)
    expected = int(project.episodes or 1)
    missing = [number for number in range(1, expected + 1) if number not in latest_outputs]
    frozen = bool(latest_outputs) and all(
        output.timeline is not None and output.timeline.status == TIMELINE_FROZEN
        for output in latest_outputs.values()
    )
    files_ready = bool(latest_outputs) and all(
        output.asset is not None and storage.exists(output.asset.storage_key)
        for output in latest_outputs.values()
    )
    checksums = bool(latest_outputs) and all(
        bool(output.checksum) and bool(output.asset and output.asset.checksum == output.checksum)
        for output in latest_outputs.values()
    )
    report = delivery_repo.latest_quality_report(db, project.id)
    quality_ok = report is not None and report.result == "PASS"
    review = delivery_repo.latest_review(db, project.id)
    review_ok = review is not None and review.decision == FINAL_APPROVED
    review_current = review_matches_outputs(review, latest_outputs)
    completed = normalize_status(project.status) == "已完成"
    manual_blocked = manual_output_blockers(latest_outputs)

    return [
        {
            "item": "完整短剧成片（整剧打包）",
            "required": True,
            "status": "已就绪" if not missing else f"缺 {len(missing)} 集",
        },
        {
            "item": "分集视频文件",
            "required": True,
            "status": "已就绪" if files_ready and not missing else "待补齐",
        },
        {
            "item": "时间线已冻结",
            "required": True,
            "status": "已就绪" if frozen and not missing else "存在未冻结版本",
        },
        {
            "item": "质检报告 PASS",
            "required": True,
            "status": "已就绪" if quality_ok else "未通过",
        },
        {
            "item": "终审通过",
            "required": True,
            "status": (
                "已就绪"
                if review_ok and completed and review_current
                else "终审已过期（成片已换版）"
                if review_ok and not review_current
                else "未通过"
            ),
        },
        {
            "item": "校验和留存",
            "required": True,
            "status": "已就绪" if checksums and not missing else "待补齐",
        },
        {
            "item": "人工成片独立质检",
            "required": True,
            "status": (
                "已就绪"
                if not manual_blocked
                else "待质检：" + "、".join(f"第 {number} 集" for number in manual_blocked)
            ),
        },
        {
            "item": "字幕与音轨合成",
            "required": False,
            "status": "按时间线口径",
        },
        {
            "item": "封面与宣传素材",
            "required": False,
            "status": "待补充",
        },
        {
            "item": "交付清单与校验摘要",
            "required": False,
            "status": "交付时生成",
        },
    ]


def _delivery_covers(db: Session, project: Any) -> list[dict]:
    """交付包附带本项目已生成的封面；没有生成过就不附带，不因缺封面阻断交付。"""
    from app.domains.delivery import covers as covers_service

    return covers_service.covers_for_delivery(db, project)


def _write_delivery_archive(
    *,
    project: Any,
    package_code: str,
    outputs: dict[int, EpisodeOutput],
    generated_at: str,
    trace: list[dict] | None = None,
    covers: list[dict] | None = None,
) -> tuple[bytes, dict, int]:
    items: list[dict] = []
    cover_items: list[dict] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for episode_number in sorted(outputs):
            output = outputs[episode_number]
            asset = output.asset
            timeline = output.timeline
            if asset is None or timeline is None:
                raise AppError(
                    "该集成片缺少素材或时间线记录，请重新出片",
                    code=ErrorCode.DELIVERY_CHECKLIST_INCOMPLETE,
                    status_code=409,
                    details={"episode": episode_number},
                )
            source = storage.path_of(asset.storage_key)
            data = source.read_bytes()
            actual = storage.checksum_of(data)
            if actual != output.checksum or actual != asset.checksum:
                raise AppError(
                    "成片文件与冻结输出的校验和不一致",
                    code=ErrorCode.DELIVERY_CHECKSUM_MISMATCH,
                    status_code=409,
                    details={"episode": episode_number, "expected": output.checksum},
                )
            suffix = Path(asset.storage_key).suffix or ".bin"
            arcname = f"EP{episode_number:02d}{suffix}"
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
            items.append(
                {
                    "episode": episode_number,
                    "file": arcname,
                    "size_bytes": len(data),
                    "checksum": actual,
                    "timeline": {
                        "code": timeline.code,
                        "version": timeline.version_number,
                        "checksum": timeline.checksum,
                        "frozen_at": _stamp(timeline.frozen_at),
                    },
                    "output_id": str(output.id),
                    "asset_id": str(asset.id),
                    # 来源随包留存：接收方与审计都能看出这一集是系统渲染还是人工上传。
                    "source": output.source,
                    "source_text": SOURCE_LABELS.get(output.source, output.source),
                    "quality": output.qc_result or QC_PENDING,
                }
            )
        # 封面随包附带：同一集的宣传物料与成片出自同一份画面，接收方不必再向平台索取。
        for index, cover in enumerate(covers or [], start=1):
            source = storage.resolve(str(cover.get("storage_key") or ""))
            if not source.is_file():
                raise AppError(
                    "封面文件不在存储中，无法打进交付包",
                    code=ErrorCode.DELIVERY_CHECKLIST_INCOMPLETE,
                    status_code=409,
                    details={"asset": cover.get("asset"), "storage_key": cover.get("storage_key")},
                )
            data = source.read_bytes()
            actual = storage.checksum_of(data)
            arcname = f"COVERS/{index:02d}-{str(cover.get('layout_code') or 'cover')}.png"
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
            cover_items.append(
                {
                    "file": arcname,
                    "asset": cover.get("asset"),
                    "layout_code": cover.get("layout_code"),
                    "label": cover.get("label"),
                    "width": cover.get("width"),
                    "height": cover.get("height"),
                    "size_bytes": len(data),
                    "checksum": actual,
                }
            )
        manifest = {
            "package": package_code,
            "project": {
                "code": project.code,
                "name": project.title,
                "episodes": int(project.episodes or 1),
            },
            "generated_at": generated_at,
            "items": items,
            # 追溯索引随包冻结：每集成片回到剧本、计划、时间线与报告，接收方可逐集展开。
            "trace": trace or [],
            "covers": cover_items,
        }
        manifest_info = zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0))
        manifest_info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(manifest_info, _canonical(manifest))
    return buffer.getvalue(), manifest, len(items) + len(cover_items)


def create_delivery(
    db: Session,
    *,
    project: Any,
    payload: DeliveryCreate,
    permissions: frozenset[str],
    actor_user_id: UUID,
    request_id: str | None = None,
) -> DeliveryPackage:
    if delivery_repo.find_package_for_project(db, project.id) is not None:
        raise AppError(
            "该项目已有冻结的交付包，不能重复冻结",
            code=ErrorCode.DELIVERY_ALREADY_FROZEN,
            status_code=409,
            details={"project": project.code},
        )
    if normalize_status(project.status) != "已完成":
        raise AppError(
            "项目须先通过终审才能交付",
            code=ErrorCode.DELIVERY_PROJECT_NOT_COMPLETED,
            status_code=409,
            details={"status": project.status},
        )
    latest = _latest_outputs(delivery_repo.list_outputs(db, project.id))
    review = delivery_repo.latest_review(db, project.id)
    if review is not None and review.decision == FINAL_APPROVED and not review_matches_outputs(
        review, latest
    ):
        raise AppError(
            "终审结论与当前成片不一致，请重新提交终审",
            code=ErrorCode.REVIEW_OUTDATED,
            status_code=409,
            details={"review": str(review.id), "reviewed": len(review.reviewed_outputs or [])},
        )

    checklist = delivery_checklist(db, project)
    # 人工成片未质检先单独点名：比笼统的「三者不一致」更便于直接处理。
    manual_blocked = manual_output_blockers(latest)
    if manual_blocked:
        raise AppError(
            "人工上传的成片尚未通过独立质检，不能参与交付",
            code=ErrorCode.DELIVERY_CHECKLIST_INCOMPLETE,
            status_code=409,
            details={"episodes": manual_blocked},
        )
    consistency = delivery_consistency(db, project)
    if consistency["summary"]["diff_count"]:
        raise AppError(
            "成片、时间线与终审快照存在不一致，请先按差异清单处理",
            code=ErrorCode.DELIVERY_OUTPUT_INCONSISTENT,
            status_code=409,
            details={
                "items": [
                    {"episode": item["episode"], "diffs": [diff["text"] for diff in item["diffs"]]}
                    for item in consistency["items"]
                    if not item["ok"]
                ]
            },
        )
    missing = [row for row in checklist if row["required"] and row["status"] != "已就绪"]
    if missing:
        raise AppError(
            "交付清单不完整，请按缺项补齐",
            code=ErrorCode.DELIVERY_CHECKLIST_INCOMPLETE,
            status_code=409,
            details={"missing": [row["item"] for row in missing]},
        )

    outputs = latest
    package_code = f"DP-{project.code}-01"
    generated_at = utcnow()
    from app.domains.delivery import traceability as traceability_service

    trace = traceability_service.index_for_manifest(db, project, outputs)
    archive_bytes, manifest, file_count = _write_delivery_archive(
        project=project,
        package_code=package_code,
        outputs=outputs,
        generated_at=generated_at.isoformat(),
        trace=trace,
        covers=_delivery_covers(db, project),
    )
    package_checksum = storage.checksum_of(archive_bytes)
    storage_key = f"deliveries/{project.id}/{package_code}.zip"
    storage.write_bytes(storage_key, archive_bytes)

    package = DeliveryPackage(
        project_id=project.id,
        code=package_code,
        version_number=1,
        status=PACKAGE_FROZEN,
        episode_count=len(outputs),
        file_count=file_count,
        size_bytes=len(archive_bytes),
        checksum=package_checksum,
        receiver=payload.receiver,
        manifest=manifest,
        storage_key=storage_key,
        frozen_at=generated_at,
        created_by=actor_user_id,
    )
    db.add(package)
    db.flush()

    projects_service.transition_project(
        db,
        project,
        action="deliver",
        reason=payload.note or f"交付包 {package_code} 已冻结",
        expected_state=None,
        permissions=permissions,
        actor_user_id=actor_user_id,
        request_id=request_id,
    )
    project.delivered_episodes = len(outputs)
    db.flush()
    audit_service.record(
        db,
        actor_user_id=actor_user_id,
        action="post.delivery.freeze",
        resource_type="delivery_package",
        resource_id=str(package.id),
        request_id=request_id,
        details={
            "code": package_code,
            "episodes": package.episode_count,
            "checksum": package_checksum,
            "storage_key": storage_key,
        },
    )
    return package


def serialize_package(db: Session, package: DeliveryPackage) -> dict:
    return {
        "id": package.code,
        "record_id": str(package.id),
        "project": package.project.code,
        "version": f"V{package.version_number}",
        "episodes": package.episode_count,
        "files": package.file_count,
        "size": _size_label(package.size_bytes),
        "size_bytes": package.size_bytes,
        "checksum": package.checksum,
        "reviewer": _actor_name(db, package.created_by),
        "at": _stamp(package.created_at),
        "status": package.status,
        "receiver": package.receiver,
        "frozen": package.frozen_at is not None,
        "manifest": package.manifest,
    }


def verify_package_file(package: DeliveryPackage) -> Path:
    path = storage.path_of(package.storage_key)
    if not path.is_file():
        raise AppError(
            "交付包文件已丢失，请重新打包",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=409,
            details={"package": package.code},
        )
    checksum = storage.checksum_of(path.read_bytes())
    if checksum != package.checksum:
        raise AppError(
            "交付包与冻结清单的校验和不一致",
            code=ErrorCode.DELIVERY_CHECKSUM_MISMATCH,
            status_code=409,
            details={"package": package.code, "expected": package.checksum},
        )
    return path


def require_timeline(db: Session, timeline_id: UUID) -> TimelineVersion:
    timeline = delivery_repo.get_timeline(db, timeline_id)
    if timeline is None:
        raise not_found("Timeline version not found")
    annotate_source_stale(db, [timeline])
    return timeline


def require_output(db: Session, output_id: UUID) -> EpisodeOutput:
    output = delivery_repo.get_output(db, output_id)
    if output is None:
        raise not_found("Episode output not found")
    return output


def require_package(db: Session, package_id: UUID) -> DeliveryPackage:
    package = delivery_repo.get_package(db, package_id)
    if package is None:
        raise not_found("Delivery package not found")
    return package
