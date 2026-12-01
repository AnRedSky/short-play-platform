"""音频域业务规则：授权到期阻断、编号生成与回执序列化。"""

from datetime import date

from sqlalchemy.orm import Session

from app.domains.audio import repository as audio_repo
from app.domains.audio.models import AudioAsset, SubtitleTrack, VoiceProfile
from app.domains.projects.models import Project
from app.public.exceptions import ConflictError, ValidationError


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
        kind="对白" if capability == "tts" else "配乐",
        name=f"{project.title}·合成音频",
        source="平台合成",
        rights_note="平台内部合成，不涉及第三方授权",
        status="已通过",
        storage_key=asset.storage_key,
        duration_ms=int(asset.duration_ms or 0),
        sample_rate=int((asset.metadata_json or {}).get("sample_rate") or 0),
        origin="合成",
        media_asset_id=asset.id,
    )
    db.add(row)
    db.flush()
    return row
