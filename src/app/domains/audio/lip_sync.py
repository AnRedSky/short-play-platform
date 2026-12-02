"""口型校验单：按集提交、按次留档，未通过的结论阻断该集成片。

口型同步是独立能力（视频加音频到视频），不并入视频生成计费与路由。这里只做三件事：
按集提交时锁定当次使用的字幕版本、把回执结论原样留档、结论为未通过时给出阻断原因。
"""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.audio import repository as audio_repo
from app.domains.audio import service as audio_service
from app.domains.audio.models import LIP_SYNC_STATUSES, LipSyncCheck, SubtitleTrack
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, ValidationError
from app.utils.datetime import utcnow

LIP_SYNC_PENDING = "待校验"
LIP_SYNC_RUNNING = "校验中"
LIP_SYNC_PASSED = "通过"
LIP_SYNC_FAILED = "未通过"
ACTIVE_STATUSES = (LIP_SYNC_PENDING, LIP_SYNC_RUNNING)

CONCLUSION_SOURCES = ("人工回执", "外部回执")


def _latest_subtitle(db: Session, project_id: UUID, episode_number: int) -> SubtitleTrack | None:
    tracks = audio_repo.list_subtitle_tracks(
        db, project_id=project_id, episode_number=episode_number
    )
    return tracks[0] if tracks else None


def _next_submission_no(db: Session, project_id: UUID, episode_number: int) -> int:
    current = db.scalar(
        select(func.max(LipSyncCheck.submission_no)).where(
            LipSyncCheck.project_id == project_id,
            LipSyncCheck.episode_number == episode_number,
        )
    )
    return int(current or 0) + 1


def serialize(check: LipSyncCheck) -> dict:
    return {
        "id": str(check.id),
        "episode_number": check.episode_number,
        "submission_no": check.submission_no,
        "code": f"LS-{check.episode_number:02d}-{check.submission_no:02d}",
        "subtitle_track_id": str(check.subtitle_track_id) if check.subtitle_track_id else None,
        "subtitle_version": check.subtitle_version,
        "status": check.status,
        "passed": check.status == LIP_SYNC_PASSED,
        "failed": check.status == LIP_SYNC_FAILED,
        "offset_ms": check.offset_ms,
        "failed_shots": list(check.failed_shots or []),
        "detail": check.detail,
        "note": check.note,
        "conclusion_source": check.conclusion_source,
        "submitted_at": check.created_at.isoformat() if check.created_at else None,
        "concluded_at": check.concluded_at.isoformat() if check.concluded_at else None,
    }


def submit(
    db: Session,
    *,
    project_id: UUID,
    episode_number: int,
    note: str,
    actor_user_id: UUID,
) -> LipSyncCheck:
    """按集提交：字幕缺失或已过期不许提交，同集已有进行中的校验单不许重复提交。"""
    track = _latest_subtitle(db, project_id, episode_number)
    if track is None:
        raise ValidationError(
            "本集还没有字幕版本，不能提交口型校验；请先生成并校对本集字幕",
            code=ErrorCode.LIP_SYNC_SUBTITLE_REQUIRED,
        )
    detail = audio_service.subtitle_track_detail(db, track)
    if detail["stale"]:
        raise ValidationError(
            detail["stale_reason"] or "台词已更新，当前字幕已过期，不能提交口型校验",
            code=ErrorCode.LIP_SYNC_SUBTITLE_STALE,
        )
    active = db.scalars(
        select(LipSyncCheck).where(
            LipSyncCheck.project_id == project_id,
            LipSyncCheck.episode_number == episode_number,
            LipSyncCheck.status.in_(ACTIVE_STATUSES),
        )
    ).first()
    if active is not None:
        raise AppError(
            f"第 {episode_number} 集已有进行中的口型校验 {active.submission_no}，不能重复提交",
            code=ErrorCode.LIP_SYNC_ALREADY_RUNNING,
            status_code=409,
            details={"episode": episode_number, "check": str(active.id)},
        )
    check = LipSyncCheck(
        project_id=project_id,
        episode_number=episode_number,
        submission_no=_next_submission_no(db, project_id, episode_number),
        subtitle_track_id=track.id,
        subtitle_version=track.version,
        status=LIP_SYNC_PENDING,
        note=note,
        submitted_by=actor_user_id,
    )
    db.add(check)
    db.flush()
    return check


def conclude(
    db: Session,
    *,
    check: LipSyncCheck,
    passed: bool,
    offset_ms: int,
    failed_shots: list[str],
    detail: str,
    source: str,
) -> LipSyncCheck:
    """登记结论：只允许对进行中的校验单下结论，未通过必须点名失败镜头。"""
    if check.status not in ACTIVE_STATUSES:
        raise AppError(
            f"该口型校验已结论为「{check.status}」，不能再次下结论",
            code=ErrorCode.LIP_SYNC_ALREADY_CONCLUDED,
            status_code=409,
            details={"check": str(check.id), "status": check.status},
        )
    if not passed and not failed_shots:
        raise ValidationError(
            "未通过的结论必须点名失败镜头，否则无法定位要重做的镜头",
            code=ErrorCode.LIP_SYNC_FAILED,
        )
    if source and source not in CONCLUSION_SOURCES:
        raise ValidationError(
            f"结论来源只能是{'、'.join(CONCLUSION_SOURCES)}",
            code=ErrorCode.VALIDATION_ERROR,
        )
    check.status = LIP_SYNC_PASSED if passed else LIP_SYNC_FAILED
    check.offset_ms = max(0, int(offset_ms or 0))
    check.failed_shots = list(failed_shots)
    check.detail = detail
    check.conclusion_source = source or "人工回执"
    check.concluded_at = utcnow()
    db.flush()
    return check


def latest(db: Session, *, project_id: UUID, episode_number: int) -> LipSyncCheck | None:
    return db.scalars(
        select(LipSyncCheck)
        .where(
            LipSyncCheck.project_id == project_id,
            LipSyncCheck.episode_number == episode_number,
        )
        .order_by(LipSyncCheck.submission_no.desc())
    ).first()


def list_checks(db: Session, *, project_id: UUID, episode_number: int) -> list[LipSyncCheck]:
    return list(
        db.scalars(
            select(LipSyncCheck)
            .where(
                LipSyncCheck.project_id == project_id,
                LipSyncCheck.episode_number == episode_number,
            )
            .order_by(LipSyncCheck.submission_no.desc())
        ).all()
    )


def latest_by_episode(db: Session, tracks: list[Any]) -> dict[tuple[UUID, int], LipSyncCheck]:
    """一次取回多集最新校验单，供字幕列表按集带出口型结论，避免逐行查库。"""
    keys = {(track.project_id, track.episode_number) for track in tracks}
    if not keys:
        return {}
    rows = db.scalars(
        select(LipSyncCheck).where(LipSyncCheck.project_id.in_({key[0] for key in keys}))
    ).all()
    latest: dict[tuple[UUID, int], LipSyncCheck] = {}
    for row in rows:
        key = (row.project_id, row.episode_number)
        if key not in keys:
            continue
        if key not in latest or row.submission_no > latest[key].submission_no:
            latest[key] = row
    return latest


def blocking_reason(db: Session, *, project_id: UUID, episode_number: int) -> str:
    """成片前的口型闸门：只有「最新一次结论为未通过」才阻断，未提交不算失败。"""
    row = latest(db, project_id=project_id, episode_number=episode_number)
    if row is None or row.status != LIP_SYNC_FAILED:
        return ""
    shots = "、".join(str(shot) for shot in (row.failed_shots or [])) or "未点名镜头"
    return (
        f"第 {episode_number} 集口型校验未通过（最大偏移 {row.offset_ms} 毫秒，"
        f"失败镜头：{shots}），需重做后再输出成片"
    )


def assert_output_allowed(db: Session, *, project_id: UUID, episode_number: int) -> None:
    reason = blocking_reason(db, project_id=project_id, episode_number=episode_number)
    if not reason:
        return
    raise AppError(
        reason,
        code=ErrorCode.LIP_SYNC_FAILED,
        status_code=409,
        details={"episode": episode_number, "check": "lip_sync"},
    )


def status_options() -> tuple[str, ...]:
    return LIP_SYNC_STATUSES
