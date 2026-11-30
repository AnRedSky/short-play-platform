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

