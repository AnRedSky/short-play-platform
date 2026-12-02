"""音频域查询与编号：业务编号由库内序列生成，并发入库不重号。"""

from uuid import UUID

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy.orm import Session

from app.domains.audio.models import AudioAsset, SubtitleLine, SubtitleTrack, VoiceProfile


def next_voice_code(db: Session) -> str:
    value = db.execute(text("SELECT nextval('voice_profile_code_seq')")).scalar_one()
    return f"VO-{int(value):04d}"


def next_audio_code(db: Session) -> str:
    value = db.execute(text("SELECT nextval('audio_asset_code_seq')")).scalar_one()
    return f"AU-{int(value):04d}"


def _apply_filters(
    query: Select,
    model: type,
    *,
    project_ids: list[UUID],
    project_id: UUID | None,
    status: str | None,
    q: str | None,
    search_fields: tuple[str, ...],
) -> Select:
    if project_id is not None:
        query = query.where(model.project_id == project_id)
    else:
        query = query.where(model.project_id.in_(project_ids))
    if status:
        query = query.where(model.status == status)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(*(getattr(model, field).ilike(pattern) for field in search_fields)))
    return query


def _paginate(db: Session, query: Select, model: type, offset: int, limit: int):
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(
        query.order_by(model.created_at.desc(), model.code.desc()).offset(offset).limit(limit)
    ).all()
    return list(rows), total


def list_voice_profiles(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    status: str | None = None,
    q: str | None = None,
    offset: int = 0,
    limit: int = 200,
) -> tuple[list[VoiceProfile], int]:
    query = _apply_filters(
        select(VoiceProfile),
        VoiceProfile,
        project_ids=project_ids,
        project_id=project_id,
        status=status,
        q=q,
        search_fields=("code", "character_name", "timbre"),
    )
    return _paginate(db, query, VoiceProfile, offset, limit)


def list_audio_assets(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    status: str | None = None,
    q: str | None = None,
    offset: int = 0,
    limit: int = 200,
) -> tuple[list[AudioAsset], int]:
    query = _apply_filters(
        select(AudioAsset),
        AudioAsset,
        project_ids=project_ids,
        project_id=project_id,
        status=status,
        q=q,
        search_fields=("code", "name", "source"),
    )
    return _paginate(db, query, AudioAsset, offset, limit)


def list_subtitles(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    offset: int = 0,
    limit: int = 200,
) -> tuple[list[SubtitleTrack], int]:
    query = _apply_filters(
        select(SubtitleTrack),
        SubtitleTrack,
        project_ids=project_ids,
        project_id=project_id,
        status=None,
        q=None,
        search_fields=(),
    )
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(
        query.order_by(SubtitleTrack.episode_number.asc(), SubtitleTrack.version.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total


def get_voice_profile(db: Session, code: str) -> VoiceProfile | None:
    return db.scalar(select(VoiceProfile).where(VoiceProfile.code == code))


def get_audio_asset(db: Session, code: str) -> AudioAsset | None:
    return db.scalar(select(AudioAsset).where(AudioAsset.code == code))


def find_voice_profile(db: Session, project_id: UUID, character_name: str, language: str):
    return db.scalar(
        select(VoiceProfile).where(
            VoiceProfile.project_id == project_id,
            VoiceProfile.character_name == character_name,
            VoiceProfile.language == language,
        )
    )



def get_subtitle_track(db: Session, track_id: UUID) -> SubtitleTrack | None:
    return db.get(SubtitleTrack, track_id)


def latest_tts_tasks(db: Session, *, project_id: UUID, episode_number: int) -> dict[str, object]:
    """本集逐句配音的最近一次任务：按对白引用取最新，试听与失败原因都以它为准。"""
    from app.domains.generation.models import GenerationTask

    prefix = f"E{episode_number:02d}-"
    rows = db.scalars(
        select(GenerationTask)
        .where(
            GenerationTask.project_id == project_id,
            GenerationTask.capability == "tts",
        )
        .order_by(GenerationTask.created_at.desc())
    ).all()
    latest: dict[str, object] = {}
    for row in rows:
        ref = str((row.request_payload.get("parameters") or {}).get("dialogue_ref") or "")
        if not ref.startswith(prefix) or ref in latest:
            continue
        latest[ref] = row
    return latest



def list_subtitle_tracks(
    db: Session, *, project_id: UUID, episode_number: int
) -> list[SubtitleTrack]:
    """一集的全部字幕版本，新的在前，供过期判定与版本切换共用。"""
    return list(
        db.scalars(
            select(SubtitleTrack)
            .where(
                SubtitleTrack.project_id == project_id,
                SubtitleTrack.episode_number == episode_number,
            )
            .order_by(SubtitleTrack.created_at.desc())
        ).all()
    )


def list_subtitle_lines(db: Session, track_id: UUID) -> list[SubtitleLine]:    return list(
        db.scalars(
            select(SubtitleLine)
            .where(SubtitleLine.track_id == track_id)
            .order_by(SubtitleLine.line_number)
        ).all()
    )


def get_subtitle_line(
    db: Session, *, track_id: UUID, line_number: int
) -> SubtitleLine | None:
    return db.scalar(
        select(SubtitleLine).where(
            SubtitleLine.track_id == track_id,
            SubtitleLine.line_number == line_number,
        )
    )


def add_rows(db: Session, rows: list[object]) -> None:
    db.add_all(rows)
    db.flush()


def get_media_asset(db: Session, code: str):
    """按业务码取素材：音频条目只认素材域已登记的文件。"""
    from app.domains.assets.models import MediaAsset

    return db.scalar(select(MediaAsset).where(MediaAsset.code == code))


def get_audio_by_media(db: Session, media_asset_id: UUID) -> AudioAsset | None:
    """按素材反查音频台账条目：时间线片段写素材编号时也能取到台账事实。

    同一素材可能有多条台账（上传自动建账一条、人工按同一文件补登一条），一律取最新。
    创建时间在同一事务里可能完全相同，所以再用编号倒序兜住并列，避免取哪条看运气。
    """
    return db.scalar(
        select(AudioAsset)
        .where(AudioAsset.media_asset_id == media_asset_id)
        .order_by(AudioAsset.created_at.desc(), AudioAsset.code.desc())
    )


def list_missing_files(
    db: Session, *, project_ids: list[UUID] | None, project_id: UUID | None = None
) -> list[AudioAsset]:
    """待补清单：没有文件键的音频条目，存量回填与页面提示共用同一口径。"""
    stmt = select(AudioAsset).where(AudioAsset.storage_key == "")
    if project_id is not None:
        stmt = stmt.where(AudioAsset.project_id == project_id)
    elif project_ids is not None:
        stmt = stmt.where(AudioAsset.project_id.in_(project_ids))
    return list(db.scalars(stmt.order_by(AudioAsset.code)))
