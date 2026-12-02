"""B-34 音频域 HTTP 契约：音色档案、音频资产与字幕轨。"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audio import audio_gate, ledger_sync, lip_sync
from app.domains.audio import repository as audio_repo
from app.domains.audio import service as audio_service
from app.domains.audio import sources as audio_sources
from app.domains.audio.schemas import (
    AudioAssetCreate,
    AudioAssetUpdate,
    AudioFileAttach,
    AudioGenerationCreate,
    LipSyncConclusion,
    LipSyncSubmit,
    SubtitleLineUpdate,
    SubtitleTrackCreate,
    VoiceProfileCreate,
    VoiceProfileUpdate,
)
from app.domains.audit import service as audit_service
from app.domains.creation import repository as creation_repo
from app.domains.delivery import repository as delivery_repo
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["audio"])
READ = "project.read"
WRITE = "production.write"


def _accessible_ids(db: Session, principal: Principal) -> list[UUID]:
    return projects_repo.list_accessible_project_ids(
        db,
        principal.organization_id,
        user_id=principal.user.id,
        manage="project.manage" in principal.permissions,
    )


def _project_filter(db: Session, principal: Principal, project: str | None) -> UUID | None:
    if not project:
        return None
    try:
        project_id = UUID(project)
    except ValueError:
        row = projects_repo.get_project_by_code(db, principal.organization_id, project)
        if row is None:
            raise not_found("Project not found") from None
        project_id = row.id
    if project_id not in _accessible_ids(db, principal):
        raise not_found("Project not found")
    return project_id


def _project_for_write(db: Session, principal: Principal, code: str):
    """按业务码解析项目并校验写入权限：页面只认项目编号，后端只认实体。"""
    row = projects_repo.get_project_by_code(db, principal.organization_id, code)
    if row is None:
        raise not_found("Project not found")
    return projects_service.get_accessible_project(
        db,
        row.id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=WRITE,
    )


def _track_or_404(db: Session, principal: Principal, track_id: UUID):
    row = audio_repo.get_subtitle_track(db, track_id)
    if row is None or row.project_id not in _accessible_ids(db, principal):
        raise not_found("Subtitle track not found")
    return row


def _voice_or_404(db: Session, principal: Principal, code: str):
    row = audio_repo.get_voice_profile(db, code)
    if row is None or row.project_id not in _accessible_ids(db, principal):
        raise not_found("Voice profile not found")
    return row


def _audio_or_404(db: Session, principal: Principal, code: str):
    row = audio_repo.get_audio_asset(db, code)
    if row is None or row.project_id not in _accessible_ids(db, principal):
        raise not_found("Audio asset not found")
    return row


@router.get("/voice-profiles")
def list_voice_profiles(
    project: str | None = None,
    status: str | None = None,
    q: str | None = Query(default=None, max_length=60),
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = audio_repo.list_voice_profiles(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        status=status,
        q=q,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope(
        [audio_service.serialize_voice_profile(row) for row in rows], pagination.meta(total)
    )


@router.post("/voice-profiles", status_code=201)
def create_voice_profile(
    payload: VoiceProfileCreate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_for_write(db, principal, payload.project)

    row = audio_service.create_voice_profile(
        db,
        project=project,
        payload=payload.model_dump(exclude={"project"}),
        created_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="voice_profile.created",
        resource_type="voice_profile",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"code": row.code, "project_id": str(project.id)},
    )
    db.commit()
    db.refresh(row)
    return envelope(audio_service.serialize_voice_profile(row))


@router.patch("/voice-profiles/{code}")
def update_voice_profile(
    code: str,
    payload: VoiceProfileUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    row = _voice_or_404(db, principal, code)
    row = audio_service.update_voice_profile(
        db, row=row, payload=payload.model_dump(exclude_none=True)
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="voice_profile.rights_updated",
        resource_type="voice_profile",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"code": row.code},
    )
    db.commit()
    db.refresh(row)
    return envelope(audio_service.serialize_voice_profile(row))


@router.get("/audio-assets")
def list_audio_assets(
    project: str | None = None,
    status: str | None = None,
    q: str | None = Query(default=None, max_length=60),
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = audio_repo.list_audio_assets(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        status=status,
        q=q,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope(
        [audio_service.serialize_audio_asset(row) for row in rows], pagination.meta(total)
    )


@router.post("/projects/{project_id}/audio-generations", status_code=201)
def submit_audio_generation(
    project_id: UUID,
    payload: AudioGenerationCreate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """提交配乐或音效生成：按类别校验参数，未集成能力在提交阶段即拒绝。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=WRITE,
    )
    result = audio_service.submit_audio_generation(
        db,
        project=project,
        kind=payload.kind,
        prompt=payload.prompt,
        parameters=payload.parameters,
        provider_code=payload.provider_code,
        model_code=payload.model_code,
        max_attempts=payload.max_attempts,
        requested_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="audio.generation.submitted",
        resource_type="project",
        resource_id=str(project.id),
        request_id=request.headers.get("x-request-id"),
        details={
            "kind": payload.kind,
            "capability": result["capability"],
            "duration_seconds": result["duration_seconds"],
            "task_id": result["task"]["id"],
            "created": result["created"],
        },
    )
    db.commit()
    return envelope(result)


@router.post("/audio-assets", status_code=201)
def create_audio_asset(
    payload: AudioAssetCreate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    project = _project_for_write(db, principal, payload.project)

    row = audio_service.create_audio_asset(
        db,
        project=project,
        payload=payload.model_dump(exclude={"project"}),
        created_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="audio_asset.created",
        resource_type="audio_asset",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"code": row.code, "project_id": str(project.id)},
    )
    db.commit()
    db.refresh(row)
    return envelope(audio_service.serialize_audio_asset(row))


@router.patch("/audio-assets/{code}")
def update_audio_asset(
    code: str,
    payload: AudioAssetUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    row = _audio_or_404(db, principal, code)
    row = audio_service.update_audio_asset(
        db, row=row, payload=payload.model_dump(exclude_none=True)
    )
    # 台账补齐的授权信息回写素材，两侧口径保持一致。
    ledger_sync.push_to_media(db, row)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="audio_asset.rights_updated",
        resource_type="audio_asset",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"code": row.code},
    )
    db.commit()
    db.refresh(row)
    return envelope(audio_service.serialize_audio_asset(row))


@router.get("/subtitles")
def list_subtitles(
    project: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = audio_repo.list_subtitles(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        offset=pagination.offset,
        limit=pagination.limit,
    )
    lip_map = lip_sync.latest_by_episode(db, rows)
    items = []
    for row in rows:
        item = audio_service.serialize_subtitle(row)
        check = lip_map.get((row.project_id, row.episode_number))
        item["lip_sync"] = lip_sync.serialize(check) if check else None
        items.append(item)
    return envelope(items, pagination.meta(total))



@router.post("/episodes/{episode_id}/subtitle-tracks", status_code=201)
def create_subtitle_track(
    episode_id: UUID,
    payload: SubtitleTrackCreate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """按台词生成一版字幕：只取对白段落，每句都带出处，旧版本原样保留。"""
    episode = creation_repo.get_episode(db, episode_id)
    if episode is None or episode.project_id not in _accessible_ids(db, principal):
        raise not_found("Episode not found")
    track = audio_service.generate_subtitle_track(
        db,
        episode_id=episode_id,
        script_version_id=UUID(payload.script_version_id) if payload.script_version_id else None,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="subtitle_track.generated",
        resource_type="subtitle_track",
        resource_id=str(track.id),
        request_id=request.headers.get("x-request-id"),
        details={
            "project_id": str(track.project_id),
            "episode_number": track.episode_number,
            "version": track.version,
            "lines": track.line_count,
        },
    )
    db.commit()
    db.refresh(track)
    return envelope(audio_service.subtitle_track_detail(db, track))


@router.get("/subtitle-tracks/{track_id}")
def get_subtitle_track(
    track_id: UUID,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    row = _track_or_404(db, principal, track_id)
    return envelope(audio_service.subtitle_track_detail(db, row))


@router.patch("/subtitle-tracks/{track_id}/lines/{line_number}")
def update_subtitle_line(
    track_id: UUID,
    line_number: int,
    payload: SubtitleLineUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """逐句校对：可改字与时间轴，空文本与倒挂时间一并不许落库。"""
    row = _track_or_404(db, principal, track_id)
    line = audio_service.update_subtitle_line(
        db, track=row, line_number=line_number, payload=payload.model_dump(exclude_none=True)
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="subtitle_line.updated",
        resource_type="subtitle_track",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"line_number": line.line_number, "revision": line.revision},
    )
    db.commit()
    return envelope(audio_service.subtitle_track_detail(db, row))


@router.get("/subtitle-tracks/{track_id}/diff")
def subtitle_track_diff(
    track_id: UUID,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """字幕与台词的逐句差异：新增、删除、改写与一致都点名到出处段落。"""
    row = _track_or_404(db, principal, track_id)
    return envelope(audio_service.subtitle_diff(db, row))


@router.post("/subtitle-tracks/{track_id}/regenerate", status_code=201)
def regenerate_subtitle_track(
    track_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """一键重生成：按当前台词新建一版，旧版原样保留，已有时间轴按出处继承。"""
    row = _track_or_404(db, principal, track_id)
    fresh, inherited = audio_service.regenerate_subtitle_track(db, row)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="subtitle_track.regenerated",
        resource_type="subtitle_track",
        resource_id=str(fresh.id),
        request_id=request.headers.get("x-request-id"),
        details={"from": row.version, "to": fresh.version, "inherited": inherited},
    )
    db.commit()
    db.refresh(fresh)
    return envelope(
        {
            "track": audio_service.subtitle_track_detail(db, fresh),
            "inherited": inherited,
        }
    )


@router.get("/projects/{project_id}/audio-gate")
def read_audio_gate(
    project_id: UUID,
    episode: int | None = Query(default=None, ge=1),
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """音频字幕阶段门禁：不传集号即整项目逐集校验，逐项给出所属集与对象。"""
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=READ,
    )
    return envelope(audio_gate.evaluate(db, project_id=project_id, episode_number=episode))


@router.get("/projects/{project_id}/episodes/{episode_number}/lip-sync-checks")
def list_lip_sync_checks(
    project_id: UUID,
    episode_number: int,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """按集读取口型校验单：提交号倒序，最近一条即当前结论。"""
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=READ,
    )
    rows = lip_sync.list_checks(db, project_id=project_id, episode_number=episode_number)
    return envelope(
        [lip_sync.serialize(row) for row in rows],
        {
            "total": len(rows),
            "latest": lip_sync.serialize(rows[0]) if rows else None,
            "blocking": lip_sync.blocking_reason(
                db, project_id=project_id, episode_number=episode_number
            ),
        },
    )


@router.post("/projects/{project_id}/episodes/{episode_number}/lip-sync-checks", status_code=201)
def submit_lip_sync_check(
    project_id: UUID,
    episode_number: int,
    payload: LipSyncSubmit,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """按集提交口型校验：字幕缺失、过期或同集已有进行中的校验单一律拒绝。"""
    projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=WRITE,
    )
    row = lip_sync.submit(
        db,
        project_id=project_id,
        episode_number=episode_number,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="lip_sync.submitted",
        resource_type="lip_sync_check",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={
            "episode": episode_number,
            "submission_no": row.submission_no,
            "subtitle": row.subtitle_version,
        },
    )
    db.commit()
    db.refresh(row)
    return envelope(lip_sync.serialize(row))


@router.post("/lip-sync-checks/{check_id}/conclusion")
def conclude_lip_sync_check(
    check_id: UUID,
    payload: LipSyncConclusion,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """登记结论：通过即解除阻断，未通过必须点名失败镜头并阻断该集成片。"""
    row = db.get(lip_sync.LipSyncCheck, check_id)
    if row is None:
        raise not_found("Lip sync check not found")
    projects_service.get_accessible_project(
        db,
        row.project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=WRITE,
    )
    lip_sync.conclude(
        db,
        check=row,
        passed=payload.passed,
        offset_ms=payload.offset_ms,
        failed_shots=payload.failed_shots,
        detail=payload.detail,
        source=payload.source,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="lip_sync.concluded",
        resource_type="lip_sync_check",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={
            "episode": row.episode_number,
            "passed": payload.passed,
            "offset_ms": row.offset_ms,
            "failed_shots": row.failed_shots,
        },
    )
    db.commit()
    db.refresh(row)
    return envelope(lip_sync.serialize(row))


@router.post("/subtitle-tracks/{track_id}/versions", status_code=201)
def snapshot_subtitle_track(
    track_id: UUID,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """另存新版本：校对定稿后固化一版，旧版本与其字条原样保留。"""
    row = _track_or_404(db, principal, track_id)
    copy = audio_service.snapshot_subtitle_version(db, row)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="subtitle_version.created",
        resource_type="subtitle_track",
        resource_id=str(copy.id),
        request_id=request.headers.get("x-request-id"),
        details={"from": row.version, "to": copy.version},
    )
    db.commit()
    db.refresh(copy)
    return envelope(audio_service.subtitle_track_detail(db, copy))


@router.get("/audio-assets/pending-file")
def list_pending_audio_files(
    project: str | None = None,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """待补清单：没有真实文件的音频条目，页面据此提示补传。"""
    rows = audio_repo.list_missing_files(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
    )
    return envelope(
        [audio_service.serialize_audio_asset(row) for row in rows], {"total": len(rows)}
    )


@router.post("/audio-assets/{code}/file")
def attach_audio_file(
    code: str,
    payload: AudioFileAttach,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    """挂接真实音频文件：只认同项目、已落盘、类型为音频的素材。"""
    row = _audio_or_404(db, principal, code)
    media = audio_repo.get_media_asset(db, payload.media)
    if media is None or media.project_id != row.project_id:
        raise not_found("Media asset not found")
    row = audio_service.attach_media_file(db, row=row, media=media)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="audio_asset.file_attached",
        resource_type="audio_asset",
        resource_id=str(row.id),
        request_id=request.headers.get("x-request-id"),
        details={"code": row.code, "media": media.code, "origin": row.origin},
    )
    db.commit()
    db.refresh(row)
    return envelope(audio_service.serialize_audio_asset(row))


@router.get("/projects/{project_id}/episodes/{episode_number}/voice-stage")
def voice_stage(
    project_id: str,
    episode_number: int,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """配音阶段聚合：逐句对白、配音档案、最近合成与字幕校对现状一次取齐。"""
    project = _project_filter(db, principal, project_id)
    return envelope(
        audio_service.voice_stage(db, project_id=project, episode_number=episode_number)
    )


@router.get("/timelines/{ref}/audio-tracks")
def timeline_audio_tracks(
    ref: str,
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    """时间线音频轨取源：逐轨给出能否取到真实音频，缺源时标明原因。"""
    try:
        timeline = delivery_repo.get_timeline(db, UUID(ref))
    except ValueError:
        timeline = delivery_repo.get_timeline_by_code(db, ref)
    if timeline is None or timeline.project_id not in _accessible_ids(db, principal):
        raise not_found("Time line not found")
    return envelope(audio_sources.resolve_timeline(db, timeline=timeline))

