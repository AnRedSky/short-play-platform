"""时间线音频轨取源：对白、音乐、音效三类轨道只认音频台账里已落盘且授权有效的条目。

取源结果同时服务两件事：页面要知道每条音频轨能否取到真实音频、缺在哪一项；渲染要拿到
可直接混音的输入清单。两边共用同一套判定，避免出现「页面显示可用、出片却没有声音」。
"""

from datetime import date

from sqlalchemy.orm import Session

from app.domains.audio import repository as audio_repo
from app.domains.audio.models import AudioAsset
from app.infrastructure import storage

# 轨道类型到混音角色的映射：只有这三类轨道参与混音，视频轨原声由渲染侧按片段处理。
AUDIO_TRACK_KINDS = {"dialogue": "对白轨", "music": "音乐轨", "sfx": "音效轨"}

# 混音增益：对白保持原样，音乐与音效压低，避免盖住人声。
TRACK_GAIN = {"dialogue": 1.0, "music": 0.3, "sfx": 0.55}

ITEM_READY = "已就绪"
ITEM_UNBOUND = "未绑定"
ITEM_MISSING = "缺源"
ITEM_RIGHTS = "授权无效"
ITEM_DISABLED = "已停用"
BLOCKING_STATES = (ITEM_MISSING, ITEM_RIGHTS, ITEM_DISABLED)

_REF_FIELDS = ("audio", "audioCode", "asset", "assetCode")


def _ref(item: dict) -> str:
    for field in _REF_FIELDS:
        value = item.get(field)
        if value:
            return str(value)
    return ""


def _lookup(db: Session, project_id, ref: str) -> AudioAsset | None:
    """按音频台账编号取条目；也接受音频素材编号，反查挂在该素材上的台账条目。"""
    row = audio_repo.get_audio_asset(db, ref)
    if row is not None:
        return row if row.project_id == project_id else None
    media = audio_repo.get_media_asset(db, ref)
    if media is None or media.project_id != project_id:
        return None
    return audio_repo.get_audio_by_media(db, media.id)


def _rights_blocked(row: AudioAsset) -> bool:
    if not str(row.rights_note or "").strip():
        return True
    expires = row.rights_expires_on
    return expires is not None and expires < date.today()


def _span(item: dict) -> tuple[int, int]:
    start = max(int(item.get("start") or 0), 0)
    end = int(item.get("end") or 0)
    return start, max(end, start)


def _evaluate(db: Session, *, project_id, item: dict, kind: str) -> dict:
    """判定一个片段的取源结果：状态、授权、文件三关都过才算已就绪。"""
    ref = _ref(item)
    start, end = _span(item)
    span = max(end - start, 0)
    entry = {
        "id": str(item.get("id") or ""),
        "label": str(item.get("label") or ""),
        "track": kind,
        "ref": ref,
        "start": start,
        "end": end,
        "duration": span,
        "code": "",
        "name": "",
        "assetKind": "",
        "origin": "",
        "state": ITEM_UNBOUND,
        "reason": "",
    }
    if not ref:
        entry["reason"] = "片段未绑定音频源，先在音频台账选择条目"
        return entry

    row = _lookup(db, project_id, ref)
    if row is None:
        entry["state"] = ITEM_MISSING
        entry["reason"] = f"音频台账里没有 {ref}"
        return entry

    entry.update(
        {
            "code": row.code,
            "name": row.name,
            "assetKind": row.kind,
            "origin": row.origin,
            "storageKey": row.storage_key,
        }
    )
    if row.status == "已停用":
        entry["state"] = ITEM_DISABLED
        entry["reason"] = f"{row.code} 已停用，不能进入混音"
        return entry
    if row.status != "已通过":
        entry["state"] = ITEM_RIGHTS
        entry["reason"] = f"{row.code} 状态为{row.status}，未通过不能进入混音"
        return entry
    if _rights_blocked(row):
        entry["state"] = ITEM_RIGHTS
        entry["reason"] = f"{row.code} 授权依据缺失或已到期，不能进入混音"
        return entry
    if not row.storage_key or not storage.exists(row.storage_key):
        entry["state"] = ITEM_MISSING
        entry["reason"] = f"{row.code} 没有可用的音频文件，先补传"
        return entry

    entry["state"] = ITEM_READY
    if span <= 0:
        duration = int(row.duration_ms or 0)
        entry["duration"] = duration
        entry["end"] = start + duration
    return entry


def _track_reason(entries: list[dict], blocked: list[dict], unbound: list[dict]) -> str:
    if not entries:
        return "轨道还没有片段"
    if not blocked and not unbound:
        return ""
    parts: list[str] = []
    for state in BLOCKING_STATES:
        count = sum(1 for entry in entries if entry["state"] == state)
        if count:
            parts.append(f"{count} 个片段{state}")
    if unbound:
        parts.append(f"{len(unbound)} 个片段未绑定音频源")
    return "；".join(parts) + "，轨道不可用"


def _track_report(db: Session, *, project_id, track: dict) -> dict:
    kind = str(track.get("kind") or "")
    items = [item for item in (track.get("items") or []) if isinstance(item, dict)]
    entries = [_evaluate(db, project_id=project_id, item=item, kind=kind) for item in items]
    blocked = [entry for entry in entries if entry["state"] in BLOCKING_STATES]
    unbound = [entry for entry in entries if entry["state"] == ITEM_UNBOUND]
    available = bool(entries) and not blocked and not unbound
    return {
        "kind": kind,
        "name": str(track.get("name") or AUDIO_TRACK_KINDS.get(kind, kind)),
        "itemCount": len(entries),
        "readyCount": sum(1 for entry in entries if entry["state"] == ITEM_READY),
        "available": available,
        "state": "可用" if available else "不可用",
        "reason": _track_reason(entries, blocked, unbound),
        "gain": TRACK_GAIN.get(kind, 1.0),
        "items": entries,
    }


def resolve_timeline(db: Session, *, timeline) -> dict:
    """整条时间线的音频取源报告：逐轨可用性、逐片段状态与缺源原因。"""
    tracks = [
        _track_report(db, project_id=timeline.project_id, track=track)
        for track in (timeline.tracks or [])
        if isinstance(track, dict) and str(track.get("kind") or "") in AUDIO_TRACK_KINDS
    ]
    entries = [entry for track in tracks for entry in track["items"]]
    return {
        "episode": timeline.episode_number,
        "timeline": timeline.code,
        "durationMs": int(timeline.duration_ms or 0),
        "tracks": tracks,
        "summary": {
            "tracks": len(tracks),
            "availableTracks": sum(1 for track in tracks if track["available"]),
            "items": len(entries),
            "ready": sum(1 for entry in entries if entry["state"] == ITEM_READY),
            "blocked": sum(1 for entry in entries if entry["state"] in BLOCKING_STATES),
            "unbound": sum(1 for entry in entries if entry["state"] == ITEM_UNBOUND),
        },
    }


def build_render_sources(
    db: Session, *, timeline, video_duration_ms: int
) -> tuple[list[dict], list[dict]]:
    """把音频轨翻译成混音输入，并单列必须阻断出片的问题清单。

    未绑定音频源的占位片段直接跳过（前端新建时间线时会给每条轨铺一段占位），声明了引用却
    取不到文件的片段一律进问题清单：调用方据此拒绝出片，不能静默产出一版没声音的成片。
    音频片段超出成片时长时按剩余时长截断，保证音画终点对齐。
    """
    sources: list[dict] = []
    problems: list[dict] = []
    for track in timeline.tracks or []:
        if not isinstance(track, dict):
            continue
        kind = str(track.get("kind") or "")
        if kind not in AUDIO_TRACK_KINDS:
            continue
        for item in track.get("items") or []:
            if not isinstance(item, dict):
                continue
            entry = _evaluate(db, project_id=timeline.project_id, item=item, kind=kind)
            if entry["state"] == ITEM_UNBOUND:
                continue
            if entry["state"] != ITEM_READY:
                problems.append(
                    {
                        "track": kind,
                        "id": entry["id"],
                        "code": entry["code"],
                        "ref": entry["ref"],
                        "state": entry["state"],
                        "reason": entry["reason"],
                    }
                )
                continue
            start = int(entry["start"] or 0)
            duration = int(entry["duration"] or 0)
            if duration <= 0:
                problems.append(
                    {
                        "track": kind,
                        "id": entry["id"],
                        "code": entry["code"],
                        "ref": entry["ref"],
                        "state": ITEM_MISSING,
                        "reason": f"{entry['code']} 时长未知，无法确定音轨终点",
                    }
                )
                continue
            if video_duration_ms and start >= video_duration_ms:
                problems.append(
                    {
                        "track": kind,
                        "id": entry["id"],
                        "code": entry["code"],
                        "ref": entry["ref"],
                        "state": ITEM_MISSING,
                        "reason": f"{entry['code']} 起点超出成片时长，混音后听不到",
                    }
                )
                continue
            if video_duration_ms:
                duration = min(duration, video_duration_ms - start)
            sources.append(
                {
                    "code": entry["code"],
                    "track": kind,
                    "path": str(storage.resolve(entry["storageKey"])),
                    "startMs": start,
                    "durationMs": duration,
                    "gain": TRACK_GAIN.get(kind, 1.0),
                }
            )
    sources.sort(key=lambda source: (source["startMs"], source["track"]))
    return sources, problems
