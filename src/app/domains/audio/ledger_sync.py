"""S5·AST-10 音频素材与音频台账双向对齐。

同一条音频会出现在两个地方：素材库里是「素材」，混音与授权核对时是「音频台账
条目」。两处各写一套字段，迟早出现素材已换文件、台账还指着旧路径，或者素材授权
已过期、台账仍显示可用。

对齐口径：
1. 上传即建账 —— 音频类素材登记时自动建台账条目，并指向同一文件；
2. 素材改则台账改 —— 文件、时长、采样率、标题、授权到期与范围从素材流向台账；
3. 台账改则素材改 —— 台账补齐的授权信息回写素材，避免两边各说一套。
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.assets.models import MediaAsset
from app.domains.audio import repository as audio_repo
from app.domains.audio.models import AudioAsset

UPLOAD_ORIGIN = "上传"
UPLOAD_SOURCE = "素材库上传"


def _sample_rate(media: MediaAsset) -> int:
    return int((media.metadata_json or {}).get("sample_rate") or 0)


def find_entry(db: Session, media: MediaAsset) -> AudioAsset | None:
    """同一素材的台账条目：先按外键找，再按文件键兜住历史数据。"""
    entry = audio_repo.get_audio_by_media(db, media.id)
    if entry is not None:
        return entry
    return db.scalar(
        select(AudioAsset).where(
            AudioAsset.project_id == media.project_id,
            AudioAsset.storage_key == media.storage_key,
        )
    )


def pull_from_media(
    db: Session, media: MediaAsset, *, entry: AudioAsset | None = None
) -> AudioAsset | None:
    """素材事实流向台账：文件、时长、采样率、标题与授权都以素材为准。"""
    entry = entry or find_entry(db, media)
    if entry is None:
        return None
    entry.media_asset_id = media.id
    entry.storage_key = media.storage_key
    entry.duration_ms = int(media.duration_ms or 0)
    rate = _sample_rate(media)
    if rate:
        entry.sample_rate = rate
    if media.title:
        entry.name = media.title
    if media.authorization_expires_at is not None:
        entry.rights_expires_on = media.authorization_expires_at.date()
    note = (media.authorization_scope or media.authorization_note or "").strip()
    if note:
        entry.rights_note = note
    db.flush()
    return entry


def push_to_media(db: Session, entry: AudioAsset) -> MediaAsset | None:
    """台账补齐的授权信息回写素材，任一侧更新另一侧都看得到。"""
    if entry.media_asset_id is None:
        return None
    media = db.get(MediaAsset, entry.media_asset_id)
    if media is None:
        return None
    if entry.rights_expires_on is not None and media.authorization_expires_at is None:
        media.authorization_expires_at = datetime.combine(
            entry.rights_expires_on, datetime.min.time(), tzinfo=UTC
        )
    note = (entry.rights_note or "").strip()
    if note and not (media.authorization_scope or "").strip():
        media.authorization_scope = note[:200]
    db.flush()
    return media


def ensure_entry(
    db: Session, media: MediaAsset, *, created_by: UUID | None = None
) -> AudioAsset | None:
    """音频素材登记后立刻有台账条目；非音频素材不建账。"""
    if media.kind != "audio":
        return None
    entry = find_entry(db, media)
    if entry is None:
        entry = AudioAsset(
            project_id=media.project_id,
            code=audio_repo.next_audio_code(db),
            kind="配乐",
            name=media.title or media.code,
            source=UPLOAD_SOURCE,
            status="待审核",
            storage_key=media.storage_key,
            duration_ms=int(media.duration_ms or 0),
            sample_rate=_sample_rate(media),
            origin=UPLOAD_ORIGIN,
            media_asset_id=media.id,
            created_by=created_by,
        )
        db.add(entry)
        db.flush()
    return pull_from_media(db, media, entry=entry)


def backfill(db: Session, *, project_ids: list[UUID] | None = None) -> dict:
    """存量回填：已登记的音频素材若没有台账条目，补一条并指向同一文件。"""
    query = select(MediaAsset).where(MediaAsset.kind == "audio")
    if project_ids:
        query = query.where(MediaAsset.project_id.in_(project_ids))
    created: list[str] = []
    for media in db.scalars(query).all():
        if find_entry(db, media) is not None:
            continue
        entry = ensure_entry(db, media)
        if entry is not None:
            created.append(entry.code)
    return {"created": len(created), "codes": created}
