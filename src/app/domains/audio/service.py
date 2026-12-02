"""音频域业务规则：授权到期阻断、编号生成与回执序列化。"""

import difflib
import re
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.audio import repository as audio_repo
from app.domains.audio.models import AudioAsset, SubtitleLine, SubtitleTrack, VoiceProfile
from app.domains.creation import repository as creation_repo
from app.domains.creation.models import Episode
from app.domains.projects.models import Project
from app.public.exceptions import ConflictError, ValidationError, not_found


def _serialize_rights(row: VoiceProfile | AudioAsset) -> dict:
    expires = row.rights_expires_on
    blocked = expires is not None and expires < date.today()
    return {
        "rights_note": row.rights_note,
        "rights_expires_on": expires.isoformat() if expires else None,
        # 授权到期由后端统一判定，页面不再各自比较日期。
        "rights_blocked": blocked,
    }


def serialize_voice_profile(row: VoiceProfile) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "project_id": str(row.project_id),
        "character_name": row.character_name,
        "language": row.language,
        "timbre": row.timbre,
        "rate": row.rate,
        "emotion_range": row.emotion_range,
        "coverage": row.coverage,
        "status": row.status,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        **_serialize_rights(row),
    }


def serialize_audio_asset(row: AudioAsset) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "project_id": str(row.project_id),
        "kind": row.kind,
        "name": row.name,
        "source": row.source,
        "used_in": row.used_in,
        "mix_note": row.mix_note,
        "storage_key": row.storage_key,
        "duration_ms": row.duration_ms,
        "sample_rate": row.sample_rate,
        "origin": row.origin,
        "media_asset_id": str(row.media_asset_id) if row.media_asset_id else None,
        "file_missing": _file_missing(row),
        "status": row.status,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        **_serialize_rights(row),
    }


def serialize_subtitle(row: SubtitleTrack) -> dict:
    return {
        "id": str(row.id),
        "project_id": str(row.project_id),
        "episode_number": row.episode_number,
        "version": row.version,
        "line_count": row.line_count,
        "timeline_note": row.timeline_note,
        "review_status": row.review_status,
        "style_note": row.style_note,
        "status": row.status,
        "source_script_version_id": (
            str(row.source_script_version_id) if row.source_script_version_id else None
        ),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _ensure_future_rights(expires: date | None) -> None:
    if expires is not None and expires <= date.today():
        raise ValidationError("授权到期日必须晚于今天", code="rights_expiry_in_past")


def create_voice_profile(
    db: Session,
    *,
    project: Project,
    payload: dict,
    created_by,
) -> VoiceProfile:
    _ensure_future_rights(payload["rights_expires_on"])
    exists = audio_repo.find_voice_profile(
        db, project.id, payload["character_name"], payload["language"]
    )
    if exists is not None:
        raise ConflictError(
            f"项目内已有「{payload['character_name']}」的{payload['language']}音色档案",
            code="voice_profile_exists",
        )
    row = VoiceProfile(
        project_id=project.id,
        code=audio_repo.next_voice_code(db),
        created_by=created_by,
        status="启用",
        **payload,
    )
    db.add(row)
    db.flush()
    return row


def update_voice_profile(db: Session, *, row: VoiceProfile, payload: dict) -> VoiceProfile:
    if payload.get("rights_expires_on") is not None:
        _ensure_future_rights(payload["rights_expires_on"])
        row.rights_expires_on = payload["rights_expires_on"]
    if payload.get("rights_note") is not None:
        row.rights_note = payload["rights_note"]
    if payload.get("status") is not None:
        row.status = payload["status"]
    db.flush()
    return row


def create_audio_asset(
    db: Session,
    *,
    project: Project,
    payload: dict,
    created_by,
) -> AudioAsset:
    _ensure_future_rights(payload["rights_expires_on"])
    row = AudioAsset(
        project_id=project.id,
        code=audio_repo.next_audio_code(db),
        created_by=created_by,
        status="待审核",
        **payload,
    )
    db.add(row)
    db.flush()
    return row


def update_audio_asset(db: Session, *, row: AudioAsset, payload: dict) -> AudioAsset:
    if payload.get("rights_expires_on") is not None:
        _ensure_future_rights(payload["rights_expires_on"])
        row.rights_expires_on = payload["rights_expires_on"]
    for field in ("rights_note", "used_in", "mix_note", "status"):
        value = payload.get(field)
        if value is not None:
            setattr(row, field, value)
    # 补齐授权后自动进入复核：授权变更必须重新确认才能用于混音。
    if payload.get("rights_note") is not None and payload.get("status") is None:
        row.status = "待审核"
    db.flush()
    return row


def _file_missing(row: AudioAsset) -> bool:
    """文件丢失判定统一在后端做：没有键或磁盘上已不存在都算缺文件。"""
    from app.infrastructure import storage

    return not row.storage_key or not storage.exists(row.storage_key)


def attach_media_file(db: Session, *, row: AudioAsset, media) -> AudioAsset:
    """把素材域已登记的文件挂到音频条目，时长与采样率以素材事实为准。"""
    from app.infrastructure import storage

    if media.kind != "audio":
        raise ValidationError("只有音频素材可以挂到音频条目", code="audio_media_kind_mismatch")
    if not storage.exists(media.storage_key):
        raise ValidationError("素材文件已丢失，不能挂到音频条目", code="audio_media_file_missing")
    metadata = media.metadata_json or {}
    row.media_asset_id = media.id
    row.storage_key = media.storage_key
    row.duration_ms = int(media.duration_ms or 0)
    row.sample_rate = int(metadata.get("sample_rate") or 0)
    # 合成产物与人工上传来源不同，混音与结算按此区分。
    row.origin = "合成" if media.source == "generation" else "上传"
    db.flush()
    return row


def backfill_missing_audio(db: Session, *, project_ids: list | None = None) -> dict:
    """存量回填：没有文件的条目一律打标，可重复执行且结果幂等。"""
    rows = audio_repo.list_missing_files(db, project_ids=project_ids)
    for row in rows:
        row.origin = "存量待补"
    db.flush()
    return {"marked": len(rows), "codes": [row.code for row in rows]}


SUBTITLE_SOURCE_BLOCK_TYPE = "对白"


def _next_track_version(tracks: list[SubtitleTrack]) -> str:
    biggest = 0
    for row in tracks:
        matched = re.fullmatch(r"v(\d+)", str(row.version or ""))
        if matched:
            biggest = max(biggest, int(matched.group(1)))
    return f"v{biggest + 1}"


def _episode_of_track(db: Session, track: SubtitleTrack) -> Episode | None:
    return db.scalar(
        select(Episode).where(
            Episode.project_id == track.project_id,
            Episode.episode_number == track.episode_number,
        )
    )


def _latest_script_version_of_episode(db: Session, episode: Episode | None):
    if episode is None:
        return None
    script = creation_repo.latest_script_of_episode(db, episode.id)
    if script is None:
        return None
    return creation_repo.latest_script_version(db, script.id)


def generate_subtitle_track(
    db: Session, *, episode_id: UUID, script_version_id: UUID | None = None
) -> SubtitleTrack:
    """按台词生成字幕：只取对白段落，每句字幕都带出处，生成为新版本而非改写旧版。"""
    episode = creation_repo.get_episode(db, episode_id)
    if episode is None:
        raise not_found("Episode not found")
    script = creation_repo.latest_script_of_episode(db, episode.id)
    if script is None:
        raise ValidationError(
            "本集还没有剧本版本，字幕没有出处可依", code="SUBTITLE_SOURCE_REQUIRED"
        )
    if script_version_id is not None:
        version = creation_repo.get_script_version(db, script_version_id)
        if version is None or version.script_id != script.id:
            raise ValidationError(
                "指定的剧本版本不属于本集", code="SUBTITLE_SOURCE_REQUIRED"
            )
    else:
        version = creation_repo.latest_script_version(db, script.id)
    if version is None:
        raise ValidationError(
            "本集还没有剧本版本，字幕没有出处可依", code="SUBTITLE_SOURCE_REQUIRED"
        )
    blocks = [
        block
        for block in creation_repo.list_script_blocks(db, version.id)
        if block.block_type == SUBTITLE_SOURCE_BLOCK_TYPE and block.content.strip()
    ]
    if not blocks:
        raise ValidationError(
            "本集正文没有对白，无法生成字幕", code="SUBTITLE_SOURCE_REQUIRED"
        )
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=episode.project_id, episode_number=episode.episode_number
    )
    track = SubtitleTrack(
        project_id=episode.project_id,
        episode_number=episode.episode_number,
        version=_next_track_version(tracks),
        line_count=len(blocks),
        timeline_note="整数毫秒 · 待复核",
        style_note="",
        status="待校对",
        source_script_version_id=version.id,
    )
    db.add(track)
    db.flush()
    lines = [
        SubtitleLine(
            track_id=track.id,
            line_number=index,
            start_ms=0,
            end_ms=0,
            text=block.content.strip()[:500],
            speaker=block.speaker,
            source_script_version_id=version.id,
            source_block_number=block.block_number,
        )
        for index, block in enumerate(blocks, start=1)
    ]
    audio_repo.add_rows(db, lines)
    return track


def _source_blocks(db: Session, lines: list[SubtitleLine]) -> dict[tuple[UUID, int], str]:
    cache: dict[UUID, dict[int, str]] = {}
    result: dict[tuple[UUID, int], str] = {}
    for line in lines:
        version_id = line.source_script_version_id
        if version_id not in cache:
            cache[version_id] = {
                block.block_number: block.content.strip()
                for block in creation_repo.list_script_blocks(db, version_id)
            }
        result[(version_id, line.source_block_number)] = cache[version_id].get(
            line.source_block_number, ""
        )
    return result


def serialize_subtitle_line(line: SubtitleLine, *, source_text: str) -> dict:
    return {
        "id": str(line.id),
        "line_number": line.line_number,
        "start_ms": line.start_ms,
        "end_ms": line.end_ms,
        "text": line.text,
        "speaker": line.speaker,
        "source_script_version_id": str(line.source_script_version_id),
        "source_block_number": line.source_block_number,
        "source_text": source_text,
        # 校对改过字与台词不一致时如实标出，供逐句比对与一键重生成判断。
        "text_changed": source_text != "" and line.text.strip() != source_text,
        "revision": line.revision,
        "updated_at": line.updated_at.isoformat() if line.updated_at else None,
    }


def subtitle_track_detail(db: Session, track: SubtitleTrack) -> dict:
    """字幕轨明细：字条、出处与过期判定一并返回，页面不再自己算版本先后。"""
    lines = audio_repo.list_subtitle_lines(db, track.id)
    source_texts = _source_blocks(db, lines)
    episode = _episode_of_track(db, track)
    latest = _latest_script_version_of_episode(db, episode)
    source_version = (
        creation_repo.get_script_version(db, track.source_script_version_id)
        if track.source_script_version_id
        else None
    )
    stale = latest is not None and (
        track.source_script_version_id is None or latest.id != track.source_script_version_id
    )
    stale_reason = ""
    if stale:
        stale_reason = (
            f"台词已更新到第 {latest.version_number} 版，本字幕仍基于第 "
            f"{source_version.version_number if source_version else '未知'} 版"
        )
    return {
        "track": {
            **serialize_subtitle(track),
            "source_script_version_number": (
                source_version.version_number if source_version else None
            ),
        },
        "latest_script_version_number": latest.version_number if latest else None,
        "stale": stale,
        "stale_reason": stale_reason,
        "lines": [
            serialize_subtitle_line(
                line,
                source_text=source_texts.get(
                    (line.source_script_version_id, line.source_block_number), ""
                ),
            )
            for line in lines
        ],
    }


def update_subtitle_line(
    db: Session, *, track: SubtitleTrack, line_number: int, payload: dict
) -> SubtitleLine:
    """逐句校对：可改字与时间轴，不许把字条改成没有出处的空文本。"""
    line = audio_repo.get_subtitle_line(db, track_id=track.id, line_number=line_number)
    if line is None:
        raise not_found("Subtitle line not found")
    if "text" in payload and payload["text"] is not None:
        text = str(payload["text"]).strip()
        if not text:
            raise ValidationError("字幕文本不能为空", code="SUBTITLE_TEXT_REQUIRED")
        line.text = text[:500]
    start = payload.get("start_ms")
    end = payload.get("end_ms")
    if start is not None:
        line.start_ms = int(start)
    if end is not None:
        line.end_ms = int(end)
    if line.end_ms and line.end_ms < line.start_ms:
        raise ValidationError("字幕结束时间不能早于开始时间", code="SUBTITLE_TIME_INVALID")
    line.revision += 1
    db.flush()
    return line


def snapshot_subtitle_version(db: Session, track: SubtitleTrack) -> SubtitleTrack:
    """另存新版本：逐句改动先在小版本里试，确定后再固化，旧版本原样保留。"""
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=track.project_id, episode_number=track.episode_number
    )
    lines = audio_repo.list_subtitle_lines(db, track.id)
    copy = SubtitleTrack(
        project_id=track.project_id,
        episode_number=track.episode_number,
        version=_next_track_version(tracks),
        line_count=len(lines),
        timeline_note=track.timeline_note,
        style_note=track.style_note,
        status="待校对",
        source_script_version_id=track.source_script_version_id,
    )
    db.add(copy)
    db.flush()
    audio_repo.add_rows(
        db,
        [
            SubtitleLine(
                track_id=copy.id,
                line_number=line.line_number,
                start_ms=line.start_ms,
                end_ms=line.end_ms,
                text=line.text,
                speaker=line.speaker,
                source_script_version_id=line.source_script_version_id,
                source_block_number=line.source_block_number,
                revision=line.revision,
            )
            for line in lines
        ],
    )
    return copy


def subtitle_diff(db: Session, track: SubtitleTrack) -> dict:
    """字幕与台词的逐句差异：按顺序对齐台词序列，分清新增、删除、改写与一致。

    台词段落一经改写，段落号会整体重排，按段落号逐条比对会把「删一句、加一句」误报成两条
    改写。这里按台词原文做保序对齐：先认原文完全相同的句子，再在剩余区间按位置配对成改写，
    多出来的旧句算删除、多出来的新句算新增。
    """
    detail = subtitle_track_detail(db, track)
    episode = _episode_of_track(db, track)
    latest = _latest_script_version_of_episode(db, episode)
    if latest is None:
        raise ValidationError(
            "本集还没有剧本版本，字幕没有可比对的台词", code="SUBTITLE_SOURCE_REQUIRED"
        )
    blocks = [
        block
        for block in creation_repo.list_script_blocks(db, latest.id)
        if block.block_type == SUBTITLE_SOURCE_BLOCK_TYPE and block.content.strip()
    ]
    old_rows = [
        line
        for line in detail["lines"]
        if line["source_script_version_id"] == str(track.source_script_version_id)
    ]
    old_texts = [str(row["source_text"] or "").strip() for row in old_rows]
    new_texts = [block.content.strip() for block in blocks]
    items: list[dict] = []
    counts = {"新增": 0, "删除": 0, "改写": 0, "一致": 0}

    def push(kind: str, old: dict | None, block, new_text: str) -> None:
        counts[kind] += 1
        items.append(
            {
                "block_number": (
                    block.block_number
                    if block is not None
                    else old.get("source_block_number", 0)
                ),
                "speaker": (block.speaker if block is not None else "") or old.get("speaker", ""),
                "kind": kind,
                "old_text": str((old or {}).get("source_text") or ""),
                "new_text": new_text,
                "edited_text": str((old or {}).get("text") or ""),
                "line_number": (old or {}).get("line_number"),
                "start_ms": (old or {}).get("start_ms"),
                "end_ms": (old or {}).get("end_ms"),
            }
        )

    matcher = difflib.SequenceMatcher(a=old_texts, b=new_texts, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(old_end - old_start):
                block = blocks[new_start + offset]
                push("一致", old_rows[old_start + offset], block, block.content.strip())
            continue
        if tag in ("replace", "delete"):
            old_count = old_end - old_start
            new_count = new_end - new_start
            paired = min(old_count, new_count)
            for offset in range(paired):
                block = blocks[new_start + offset]
                push("改写", old_rows[old_start + offset], block, block.content.strip())
            for offset in range(paired, old_count):
                push("删除", old_rows[old_start + offset], None, "")
            for offset in range(paired, new_count):
                block = blocks[new_start + offset]
                push("新增", None, block, block.content.strip())
            continue
        for offset in range(new_end - new_start):
            block = blocks[new_start + offset]
            push("新增", None, block, block.content.strip())

    return {
        "track": detail["track"],
        "stale": detail["stale"],
        "stale_reason": detail["stale_reason"],
        "latest_script_version_number": detail["latest_script_version_number"],
        "summary": counts,
        "changed": counts["新增"] + counts["删除"] + counts["改写"],
        "items": items,
    }


def regenerate_subtitle_track(db: Session, track: SubtitleTrack) -> tuple[SubtitleTrack, int]:
    """按当前台词重生成一版字幕：新轨新建，旧轨原样保留，已有时间轴按出处段落继承。"""
    detail = subtitle_track_detail(db, track)
    if not detail["stale"]:
        raise ValidationError(
            "字幕已对应当前台词版本，无需重新生成", code="SUBTITLE_SOURCE_FRESH"
        )
    episode = _episode_of_track(db, track)
    if episode is None:
        raise not_found("Episode not found")
    old_lines = audio_repo.list_subtitle_lines(db, track.id)
    ranges = {
        line.source_block_number: (line.start_ms, line.end_ms)
        for line in old_lines
        if line.end_ms > line.start_ms
    }
    fresh = generate_subtitle_track(db, episode_id=episode.id)
    inherited = 0
    for line in audio_repo.list_subtitle_lines(db, fresh.id):
        span = ranges.get(line.source_block_number)
        if span is None:
            continue
        line.start_ms, line.end_ms = span
        inherited += 1
    fresh.timeline_note = f"由 {track.version} 重生成 · 继承 {inherited} 句时间轴"
    return fresh, inherited


def register_synthesis_result(db: Session, *, task, output: dict) -> AudioAsset | None:
    """合成成功回写：先登记素材，再落一行音频台账；无文件或非音频一律不建行。"""
    from app.domains.assets import service as assets_service

    key = str(output.get("storage_key") or "")
    mime = str(output.get("mime_type") or "")
    if not key or not mime.startswith("audio/"):
        return None
    project = db.get(Project, task.project_id)
    if project is None:
        return None
    capability = getattr(task.capability, "value", str(task.capability))
    parameters = (getattr(task, "request_payload", {}) or {}).get("parameters") or {}
    asset = assets_service.ensure_generated_asset(
        db,
        project=project,
        storage_key=key,
        mime_type=mime,
        size_bytes=int(output.get("size_bytes") or 0),
        checksum=str(output.get("checksum") or ""),
        label=f"{capability} 合成音频",
        actor_user_id=None,
    )
    row = AudioAsset(
        project_id=project.id,
        code=audio_repo.next_audio_code(db),
        # 三类合成落三类条目：对白配音、配乐、音效各自进台账，混音与授权校验才能分轨取源。
        kind={"tts": "对白", "music_generation": "配乐", "sound_effect": "音效"}.get(
            capability, "配乐"
        ),
        name=f"{project.title}·合成音频",
        source="平台合成",
        rights_note="平台内部合成，不涉及第三方授权",
        status="已通过",
        storage_key=asset.storage_key,
        # 时长优先取素材探测结果；探测不到（占位产物或供应商只回秒数）时用任务输出兜底，
        # 否则台账时长记 0，时间线取源算不出终点，混音阶段会被判「时长未知」挡下。
        duration_ms=int(asset.duration_ms or 0)
        or int(output.get("duration_seconds") or 0) * 1000,
        sample_rate=int((asset.metadata_json or {}).get("sample_rate") or 0),
        origin="合成",
        media_asset_id=asset.id,
        # 合成任务带上对白引用时登记回去，试听才能按句找回这一条产物。
        used_in=str(parameters.get("dialogue_ref") or ""),
    )
    db.add(row)
    db.flush()
    # 配音完成即联动字幕：本集还没有字幕就生成草稿，台词改过就再生成一版草稿。
    if capability == "tts":
        episode_number = int(parameters.get("episode_number") or 0)
        if episode_number:
            try:
                sync_subtitle_draft(
                    db, project_id=project.id, episode_number=episode_number
                )
            except ValidationError:
                # 剧本还没对白时字幕无从生成，不因联动失败回滚已成功的音频回写。
                pass
    return row


# --- 配乐与音效生成（S7·AUD-16）---------------------------------------------
#
# 两类能力同一条提交路径，但口径分开：
# * 能力不同：music_generation 与 sound_effect 各有自己的适配器声明与路由，
#   未集成时提交阶段就拒绝，不落到「调了才知道」；
# * 时长不同：配乐是整段铺底（默认三十秒，上限三分钟），音效是短促拟音
#   （默认五秒，上限三十秒），共用一个上限会让音效一次按分钟级计费；
# * 参数不同：纯音乐与风格只对配乐有意义，循环与类别只对音效有意义，
#   交叉传入按校验错误拒绝，而不是悄悄忽略。
#
# 生成成功后由任务回写进音频台账（配乐一条「配乐」、音效一条「音效」），
# 授权口径为「平台内部合成」，与人工上传条目分开，混音取源仍按轨类型取。

AUDIO_GENERATION_KINDS: dict[str, dict] = {
    "配乐": {
        "capability": "music_generation",
        "default_seconds": 30,
        "max_seconds": 180,
        "allowed": ("genre", "mood", "instrumental", "reference_storage_key"),
        "unit": "首",
    },
    "音效": {
        "capability": "sound_effect",
        "default_seconds": 5,
        "max_seconds": 30,
        "allowed": ("category", "loop"),
        "unit": "条",
    },
}


def _kind_rule(kind: str) -> dict:
    rule = AUDIO_GENERATION_KINDS.get(kind)
    if rule is None:
        raise ValidationError(
            f"音频生成只支持 {'、'.join(AUDIO_GENERATION_KINDS)} 两类",
            details={"kind": kind},
        )
    return rule


def submit_audio_generation(
    db: Session,
    *,
    project: Project,
    kind: str,
    prompt: str,
    parameters: dict,
    provider_code: str,
    model_code: str,
    max_attempts: int,
    requested_by: UUID | None,
) -> dict:
    """提交一条配乐或音效生成：先按类别校验参数，再交给统一任务入口路由。"""
    import hashlib
    import json

    from app.domains.generation import service as generation_service

    rule = _kind_rule(kind)
    text = (prompt or "").strip()
    if not text:
        raise ValidationError(
            f"{kind}生成需要描述这一段的用途或氛围", details={"kind": kind}
        )
    if len(text) > 800:
        raise ValidationError("描述过长，请压到 800 字以内", details={"length": len(text)})

    payload = dict(parameters or {})
    unknown = sorted(
        key for key in payload if key not in rule["allowed"] and key != "duration_seconds"
    )
    if unknown:
        raise ValidationError(
            f"{kind}不接受的参数：{'、'.join(unknown)}",
            details={"kind": kind, "unknown": unknown, "allowed": list(rule["allowed"])},
        )
    raw_seconds = payload.get("duration_seconds")
    try:
        seconds = int(raw_seconds) if raw_seconds not in (None, "") else rule["default_seconds"]
    except (TypeError, ValueError):
        raise ValidationError(
            "时长必须是整数秒", details={"duration_seconds": raw_seconds}
        ) from None
    if seconds < 1 or seconds > rule["max_seconds"]:
        raise ValidationError(
            f"{kind}时长需在 1 到 {rule['max_seconds']} 秒之间",
            details={"duration_seconds": seconds, "max_seconds": rule["max_seconds"]},
        )

    merged = {key: value for key, value in payload.items() if value not in (None, "")}
    merged["duration_seconds"] = seconds
    capability = generation_service.resolve_capability(rule["capability"])
    # 幂等键按「类别 + 描述 + 参数」取摘要：同一段描述重复点击沿用原任务，
    # 改一个字就是另一条需求，不该被旧键命中。
    digest = hashlib.sha256(
        json.dumps(
            {"kind": kind, "prompt": text, "parameters": merged},
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:20]
    task, created = generation_service.create_task(
        db,
        project_id=project.id,
        capability=capability,
        prompt=text,
        parameters=merged,
        model_code=model_code,
        provider_code=provider_code,
        idempotency_key=f"audio:{rule['capability']}:{digest}",
        requested_by=requested_by,
        max_attempts=max_attempts,
    )
    return {
        "kind": kind,
        "capability": rule["capability"],
        "unit": rule["unit"],
        "created": created,
        "duration_seconds": seconds,
        "task": generation_service.serialize_task(task),
        "summary": (
            f"已提交{kind}生成：{seconds} 秒，按{rule['unit']}计量"
            if created
            else f"同样的{kind}需求已在队列里，沿用原任务"
        ),
        "hint": (
            "生成完成后自动写入音频台账；配乐记「配乐」、音效记「音效」，"
            "授权口径为平台内部合成"
        ),
    }


def sync_subtitle_draft(
    db: Session, *, project_id: UUID, episode_number: int
) -> tuple[SubtitleTrack | None, str]:
    """配音完成后对齐字幕草稿：没有字幕就建一版，过期就按当前台词再建一版。

    返回（字幕轨，动作），动作为 created / refreshed / current / missing 四种：
    current 表示现有字幕已对应当前台词，不再重复建版；missing 表示本集或剧本缺失。
    """
    episode = db.scalar(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == episode_number
        )
    )
    if episode is None:
        return None, "missing"
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=project_id, episode_number=episode_number
    )
    if not tracks:
        draft = generate_subtitle_track(db, episode_id=episode.id)
        draft.timeline_note = "配音完成后自动生成 · 待校对"
        db.flush()
        return draft, "created"
    latest = tracks[0]
    detail = subtitle_track_detail(db, latest)
    if not detail["stale"]:
        return latest, "current"
    fresh, inherited = regenerate_subtitle_track(db, latest)
    fresh.timeline_note = (
        f"配音完成后按台词自动更新 · 待校对 · 由 {latest.version} 递进，继承 {inherited} 句时间轴"
    )
    db.flush()
    return fresh, "refreshed"


def dialogue_items(db: Session, episode: Episode) -> tuple[list[dict], object]:
    """本集最新剧本版本里的对白：编号与出处以正文段落为准，台词改动即刻可见。"""
    script = creation_repo.latest_script_of_episode(db, episode.id)
    version = creation_repo.latest_script_version(db, script.id) if script is not None else None
    if version is None:
        return [], None
    blocks = [
        block
        for block in creation_repo.list_script_blocks(db, version.id)
        if block.block_type == SUBTITLE_SOURCE_BLOCK_TYPE and block.content.strip()
    ]
    items = [
        {
            "ref": f"E{episode.episode_number:02d}-B{block.block_number:02d}",
            "block_number": block.block_number,
            "speaker": block.speaker,
            "text": block.content.strip(),
            "script_version_number": version.version_number,
            "revision": block.revision,
        }
        for block in blocks
    ]
    return items, version


def voice_stage(db: Session, *, project_id: UUID, episode_number: int) -> dict:
    """配音阶段一次读完：逐句对白、配音档案、最近合成与字幕轨现状。

    试听与重配都按同一份对白清单定位，页面不再自己拼任务参数；字幕轨带上
    过期判定与逐句字条，校对可以直接落库。
    """
    episode = db.scalar(
        select(Episode).where(
            Episode.project_id == project_id, Episode.episode_number == episode_number
        )
    )
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    items, version = dialogue_items(db, episode)
    profiles, _ = audio_repo.list_voice_profiles(db, project_ids=[project_id], limit=200)
    profile_by_character = {row.character_name: row for row in profiles if row.status == "启用"}
    assets, _ = audio_repo.list_audio_assets(db, project_ids=[project_id], limit=200)
    asset_by_ref = {
        row.used_in: row
        for row in assets
        if row.kind == "对白" and row.storage_key and row.used_in
    }
    tasks = audio_repo.latest_tts_tasks(db, project_id=project_id, episode_number=episode_number)
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=project_id, episode_number=episode_number
    )
    track = tracks[0] if tracks else None
    lines = []
    stale = False
    stale_reason = ""
    if track is not None:
        detail = subtitle_track_detail(db, track)
        lines = detail["lines"]
        stale = detail["stale"]
        stale_reason = detail["stale_reason"]
    dialogues = []
    for item in items:
        profile = profile_by_character.get(item["speaker"])
        task = tasks.get(item["ref"])
        asset = asset_by_ref.get(item["ref"])
        dialogues.append(
            {
                **item,
                "voice_profile": None
                if profile is None
                else {
                    "code": profile.code,
                    "timbre": profile.timbre,
                    "language": profile.language,
                    "rate": profile.rate,
                    "rights_blocked": _serialize_rights(profile)["rights_blocked"],
                },
                "audition_asset_id": (
                    str(asset.media_asset_id) if asset and asset.media_asset_id else None
                ),
                "latest_task": None
                if task is None
                else {
                    "id": str(task.id),
                    "status": task.status,
                    "capability": str(getattr(task.capability, "value", task.capability)),
                    "error_code": task.error_code,
                    "error_message": task.error_message,
                    "updated_at": task.updated_at.isoformat() if task.updated_at else None,
                },
            }
        )
    blockers = [
        {
            "ref": row["ref"],
            "code": (row["latest_task"] or {}).get("error_code") or "VOICE_PROFILE_REQUIRED",
            "message": (row["latest_task"] or {}).get("error_message")
            or "该角色还没有启用的配音档案，先建档案再配音",
        }
        for row in dialogues
        if row["voice_profile"] is None or (row["latest_task"] or {}).get("status") == "failed"
    ]
    return {
        "project_id": str(project_id),
        "episode_number": episode_number,
        "script_version_number": version.version_number if version is not None else None,
        "dialogues": dialogues,
        "profiles": [serialize_voice_profile(row) for row in profiles],
        "subtitle": None
        if track is None
        else {
            "track_id": str(track.id),
            "version": track.version,
            "status": track.status,
            "line_count": track.line_count,
            "source_script_version_number": (
                creation_repo.get_script_version(db, track.source_script_version_id).version_number
                if track.source_script_version_id
                else None
            ),
            "stale": stale,
            "stale_reason": stale_reason,
            "lines": lines,
        },
        "summary": {
            "dialogues": len(dialogues),
            "voiced": sum(1 for row in dialogues if row["audition_asset_id"]),
            "failed": len(blockers),
        },
        "blockers": blockers,
    }
