"""B-08 post-production and delivery HTTP contract."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.assets import service as assets_service
from app.domains.audit import service as audit_service
from app.domains.delivery import consistency as consistency_service
from app.domains.delivery import covers as covers_service
from app.domains.delivery import repository as delivery_repo
from app.domains.delivery import service as delivery_service
from app.domains.delivery import traceability as traceability_service
from app.domains.delivery.constants import TRACK_KINDS
from app.domains.delivery.schemas import (
    CoverGenerateRequest,
    DeliveryCreate,
    EpisodeOutputBatchCreate,
    EpisodeOutputCreate,
    FinalReviewRequest,
    ManualQualityRequest,
    RenderRequest,
    TimelineCreate,
    TimelineFinecutUpdate,
)
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, not_found
from app.public.schemas import envelope
from app.utils.datetime import utcnow

router = APIRouter(tags=["post-production"])


def _timeline_by_ref(db: Session, ref: str):
    try:
        timeline = delivery_repo.get_timeline(db, UUID(ref))
    except ValueError:
        timeline = delivery_repo.get_timeline_by_code(db, ref)
    if timeline is None:
        raise not_found("Time line not found")
    return timeline


def _package_by_ref(db: Session, ref: str):
    try:
        package = delivery_repo.get_package(db, UUID(ref))
    except ValueError:
        package = delivery_repo.get_package_by_code(db, ref)
    if package is None:
        raise not_found("Delivery package not found")
    return package


def _project(
    db: Session,
    principal: Principal,
    project_id: UUID,
    *,
    need: str = "project.read",
    for_update: bool = False,
):
    return projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=need,
        for_update=for_update,
    )


@router.get("/projects/{project_id}/timelines")
def list_timelines(
    project_id: UUID,
    episode_number: int | None = None,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id)
    rows = delivery_repo.list_timelines(db, project_id, episode_number)
    delivery_service.annotate_source_stale(db, rows)
    return envelope(
        [delivery_service.serialize_timeline(row) for row in rows], {"total": len(rows)}
    )


@router.post("/projects/{project_id}/timelines", status_code=201)
def create_timeline(
    project_id: UUID,
    payload: TimelineCreate,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    timeline = delivery_service.create_timeline(
        db, project=project, payload=payload, actor_user_id=principal.user.id
    )
    db.commit()
    db.refresh(timeline)
    return envelope(delivery_service.serialize_timeline(timeline))


@router.get("/timelines/{ref}")
def read_timeline(
    ref: str,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """读时间线：路径参数既接受内部标识，也接受列表下发的业务编号。"""
    timeline = _timeline_by_ref(db, ref)
    _project(db, principal, timeline.project_id)
    return envelope(delivery_service.serialize_timeline(timeline))


@router.post("/timelines/{ref}/rebuild")
def rebuild_timeline(
    ref: str,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """重建时间线索引：按轨道内容重算片段数、失效片段与校验和。"""
    timeline = _timeline_by_ref(db, ref)
    _project(db, principal, timeline.project_id, need="post.write", for_update=True)
    delivery_service.rebuild_timeline(
        db, timeline=timeline, actor_user_id=principal.user.id
    )
    db.commit()
    db.refresh(timeline)
    return envelope(delivery_service.serialize_timeline(timeline))


@router.get("/tracks")
def track_kinds(
    principal: Principal = Depends(require_permission("project.read")),
) -> dict:
    rows = [
        {"kind": kind, "name": name, "tone": tone, "note": note}
        for kind, name, tone, note in TRACK_KINDS
    ]
    return envelope(rows, {"total": len(rows)})


@router.post("/timelines/{ref}/freeze")
def freeze_timeline(
    ref: str,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """冻结时间线：路径参数既接受内部标识，也接受列表下发的业务编号。"""
    timeline = _timeline_by_ref(db, ref)
    _project(db, principal, timeline.project_id, need="post.write", for_update=True)
    delivery_service.freeze_timeline(db, timeline=timeline, actor_user_id=principal.user.id)
    db.commit()
    db.refresh(timeline)
    return envelope(delivery_service.serialize_timeline(timeline))


@router.get("/timelines/{ref}/finecut")
def read_timeline_finecut(
    ref: str,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """读精剪卡：逐段变速、转场与调色参数，以及按效果时长重排后的时间轴。"""
    timeline = _timeline_by_ref(db, ref)
    _project(db, principal, timeline.project_id)
    return envelope(delivery_service.read_finecut(timeline))


@router.put("/timelines/{ref}/finecut")
def save_timeline_finecut(
    ref: str,
    payload: TimelineFinecutUpdate,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """保存精剪参数：只有编辑中的时间线可改，冻结后需出新版本。"""
    timeline = _timeline_by_ref(db, ref)
    _project(db, principal, timeline.project_id, need="post.write", for_update=True)
    result = delivery_service.save_finecut(
        db,
        timeline=timeline,
        items=[item.model_dump(exclude_none=True) for item in payload.items],
        actor_user_id=principal.user.id,
    )
    db.commit()
    return envelope(result)


@router.get("/projects/{project_id}/episodes/{episode_number}/cut-stage")
def cut_stage(
    project_id: UUID,
    episode_number: int,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """剪辑阶段聚合：时间线、片段、音频取源、台词与字幕一次取齐，无二次请求依赖。"""
    _project(db, principal, project_id)
    return envelope(
        delivery_service.cut_stage(db, project_id=project_id, episode_number=episode_number)
    )


@router.get("/projects/{project_id}/episode-outputs")
def list_outputs(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id)
    rows = delivery_repo.list_outputs(db, project_id)
    report = delivery_repo.latest_quality_report(db, project_id)
    quality = report.result if report is not None else None
    return envelope(
        [delivery_service.serialize_output(db, row, quality_result=quality) for row in rows],
        {"total": len(rows)},
    )


@router.post("/projects/{project_id}/episodes/{episode_number}/outputs", status_code=201)
def create_output(
    project_id: UUID,
    episode_number: int,
    payload: EpisodeOutputCreate,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    timeline = delivery_service.require_timeline(db, payload.timeline_version_id)
    asset = assets_service.get_asset_or_404(db, payload.asset_id)
    output = delivery_service.create_output(
        db,
        project=project,
        episode_number=episode_number,
        timeline=timeline,
        asset=asset,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(output)
    report = delivery_repo.latest_quality_report(db, project.id)
    return envelope(
        delivery_service.serialize_output(
            db, output, quality_result=report.result if report is not None else None
        )
    )


@router.post("/projects/{project_id}/episodes/{episode_number}/outputs/manual", status_code=201)
def upload_manual_output(
    project_id: UUID,
    episode_number: int,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    note: str | None = Form(default=None),
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """人工上传成片：来源标记为人工上传，必须独立质检通过才可参与交付。"""
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    output = delivery_service.create_manual_output(
        db,
        project=project,
        episode_number=episode_number,
        filename=file.filename or "manual-output.mp4",
        data=file.file.read(),
        mime_type=file.content_type or "video/mp4",
        title=title or "",
        note=note or "",
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(output)
    return envelope(delivery_service.serialize_output(db, output))


@router.post("/episode-outputs/{output_id}/quality", status_code=201)
def run_manual_output_quality(
    output_id: UUID,
    payload: ManualQualityRequest,
    principal: Principal = Depends(require_permission("quality.operate")),
    db: Session = Depends(get_db),
) -> dict:
    """人工成片独立质检：结论直接绑到这条成片上，未通过则交付被拦。"""
    output = delivery_service.require_output(db, output_id)
    _project(db, principal, output.project_id, need="quality.operate", for_update=True)
    output = delivery_service.run_manual_output_quality(
        db,
        output=output,
        checks=list(payload.checks),
        note=payload.note,
        permissions=principal.permissions,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(output)
    return envelope(delivery_service.serialize_output(db, output))


@router.post("/projects/{project_id}/episodes/{episode_number}/render", status_code=201)
def render_episode_output(
    project_id: UUID,
    episode_number: int,
    payload: RenderRequest,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按该集的冻结时间线渲染成片：不出片就不产生集输出，页面端据此判断是否可交付。"""
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    if payload.timeline_version_id is not None:
        timeline = delivery_service.require_timeline(db, payload.timeline_version_id)
    else:
        timeline = delivery_repo.latest_frozen_timeline(db, project.id, episode_number)
        if timeline is None:
            raise AppError(
                "时间线必须先冻结才能渲染成片",
                code=ErrorCode.TIMELINE_NOT_FROZEN,
                status_code=409,
                details={"episode": episode_number},
            )
    output, asset, probed = delivery_service.render_episode_output(
        db,
        project=project,
        episode_number=episode_number,
        timeline=timeline,
        note=payload.note,
        actor_user_id=principal.user.id,
        width=payload.width,
        height=payload.height,
        fps=payload.fps,
        profile_codes=payload.profile_codes,
    )
    db.commit()
    db.refresh(output)
    report = delivery_repo.latest_quality_report(db, project.id)
    body = delivery_service.serialize_output(
        db, output, quality_result=report.result if report is not None else None
    )
    body["render"] = {
        "asset": asset.code,
        "durationMs": probed.get("duration_ms"),
        "expectedDurationMs": probed.get("expectedDurationMs"),
        "hasAudio": probed.get("has_audio"),
        "audioSources": probed.get("audioSources"),
        "hasSubtitle": probed.get("has_subtitle"),
        "width": probed.get("width"),
        "height": probed.get("height"),
        "variants": probed.get("variants") or [],
    }
    return envelope(body)


@router.post("/projects/{project_id}/episodes/outputs/batch")
def create_outputs_batch(
    project_id: UUID,
    payload: EpisodeOutputBatchCreate,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """一次输出多集：未指定时间线与素材时由后端按集配对，逐集回执成功与失败原因。"""
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    created, failed = delivery_service.create_outputs_batch(
        db,
        project=project,
        items=payload.items,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    db.commit()
    report = delivery_repo.latest_quality_report(db, project.id)
    quality = report.result if report is not None else None
    return envelope(
        {
            "requested": len(payload.items),
            "created": len(created),
            "failed_count": len(failed),
            "items": [
                delivery_service.serialize_output(db, output, quality_result=quality)
                for output in created
            ],
            "failed": failed,
        }
    )


@router.post("/projects/{project_id}/covers", status_code=201)
def generate_covers(
    project_id: UUID,
    payload: CoverGenerateRequest,
    principal: Principal = Depends(require_permission("post.write")),
    db: Session = Depends(get_db),
) -> dict:
    """按集或整剧从最新成片抽帧出封面：竖版、横版与方图三档，已存在的档位复用。"""
    project = _project(db, principal, project_id, need="post.write", for_update=True)
    result = covers_service.generate(
        db,
        project=project,
        scope=payload.scope,
        episode_number=payload.episode_number,
        layout_codes=payload.layouts,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="post.cover.generated",
        resource_type="project",
        resource_id=str(project.id),
        details={
            "scope": payload.scope,
            "episode": result["episode"],
            "created": result["created"],
            "reused": result["reused"],
            "layouts": [item["layout_code"] for item in result["items"]],
        },
    )
    db.commit()
    return envelope(result)


@router.get("/projects/{project_id}/covers")
def list_covers(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """本项目已生成的封面：按用途排序，页面据此判断哪些档位可以直接用来投放。"""
    project = _project(db, principal, project_id)
    items = covers_service.covers_for_delivery(db, project)
    return envelope(items, {"total": len(items)})


@router.get("/projects/{project_id}/reviews")
def list_reviews(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id)
    rows = delivery_repo.list_reviews(db, project_id)
    return envelope(
        [delivery_service.serialize_review(db, row) for row in rows], {"total": len(rows)}
    )


@router.post("/projects/{project_id}/reviews", status_code=201)
def create_review(
    project_id: UUID,
    payload: FinalReviewRequest,
    principal: Principal = Depends(require_permission("final.review")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="final.review", for_update=True)
    review = delivery_service.create_final_review(
        db,
        project=project,
        payload=payload,
        permissions=principal.permissions,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(review)
    return envelope(delivery_service.serialize_review(db, review))


@router.get("/projects/{project_id}/delivery-checklist")
def delivery_checklist(
    project_id: UUID,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="delivery.read")
    rows = delivery_service.delivery_checklist(db, project)
    return envelope(
        rows,
        {
            "total": len(rows),
            "ready": all(
                not row["required"] or row["status"] == "已就绪" for row in rows
            ),
        },
    )


@router.get("/projects/{project_id}/delivery-consistency")
def delivery_consistency(
    project_id: UUID,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    """交付前一致性：逐集给出成片、时间线与终审快照的差异，交付动作据此硬拦。"""
    project = _project(db, principal, project_id, need="delivery.read")
    report = delivery_service.delivery_consistency(db, project)
    return envelope(report["items"], report["summary"])


def _accessible_project_ids(db: Session, principal: Principal) -> list[UUID]:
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
    if project_id not in _accessible_project_ids(db, principal):
        raise not_found("Project not found")
    return project_id


@router.get("/deliveries")
def list_deliveries(
    project: str | None = None,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows = delivery_repo.list_packages(
        db,
        _accessible_project_ids(db, principal),
        project_id=_project_filter(db, principal, project),
    )
    return envelope(
        [delivery_service.serialize_package(db, row) for row in rows], {"total": len(rows)}
    )


@router.post("/projects/{project_id}/deliveries", status_code=201)
def create_delivery(
    project_id: UUID,
    payload: DeliveryCreate,
    principal: Principal = Depends(require_permission("delivery.execute")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="delivery.execute", for_update=True)
    package = delivery_service.create_delivery(
        db,
        project=project,
        payload=payload,
        permissions=principal.permissions,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(package)
    return envelope(delivery_service.serialize_package(db, package))


@router.get("/deliveries/{ref}")
def read_delivery(
    ref: str,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    package = _package_by_ref(db, ref)
    _project(db, principal, package.project_id, need="delivery.read")
    return envelope(delivery_service.serialize_package(db, package))


@router.get("/deliveries/{ref}/download")
def download_delivery(
    ref: str,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> FileResponse:
    """下载交付包：路径参数既接受内部标识，也接受列表下发的业务编号。"""
    package = _package_by_ref(db, ref)
    _project(db, principal, package.project_id, need="delivery.read")
    path = delivery_service.verify_package_file(package)
    return FileResponse(
        path=path,
        media_type="application/zip",
        filename=f"{package.code}.zip",
    )


@router.get("/projects/{project_id}/delivery-trace")
def project_delivery_trace(
    project_id: UUID,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    """追溯索引：逐集给出成片→时间线→计划版本→剧本版本→质检报告→终审的完整链。"""
    project = _project(db, principal, project_id, need="delivery.read")
    report = traceability_service.project_trace(db, project)
    return envelope(report["episodes"], report["summary"])


@router.get("/deliveries/{ref}/trace")
def read_delivery_trace(
    ref: str,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    """按已冻结的交付包回放追溯链：包内每集都能展开，成片已查不到时直接点名。"""
    package = _package_by_ref(db, ref)
    _project(db, principal, package.project_id, need="delivery.read")
    report = traceability_service.package_trace(db, package)
    return envelope(report["episodes"], report["summary"])


@router.post("/consistency-audits")
def run_consistency_audit(
    project: str | None = None,
    notify: bool = False,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> dict:
    """跨对象一致性巡检：可整组织跑，也可带 project 只核对一个项目。

    有阻断项时可按 notify 给项目负责人发通知；同一项目同一轮只发一条。
    """
    project_id = _project_filter(db, principal, project)
    if project_id is None:
        rows = projects_repo.list_by_ids(db, _accessible_project_ids(db, principal))
    else:
        rows = [_project(db, principal, project_id, need="delivery.read")]
    report = consistency_service.audit(db, rows)
    sent = (
        consistency_service.notify_findings(
            db, report=report, actor_user_id=principal.user.id
        )
        if notify
        else 0
    )
    if sent:
        db.commit()
    return envelope(
        report["items"],
        {**report["summary"], "notified": sent},
    )


@router.get("/consistency-audits/export")
def export_consistency_audit(
    project: str | None = None,
    principal: Principal = Depends(require_permission("delivery.read")),
    db: Session = Depends(get_db),
) -> Response:
    """差异清单导出：列固定为项目、集号、检查项、等级与说明，便于表格复核。"""
    project_id = _project_filter(db, principal, project)
    if project_id is None:
        rows = projects_repo.list_by_ids(db, _accessible_project_ids(db, principal))
    else:
        rows = [_project(db, principal, project_id, need="delivery.read")]
    report = consistency_service.audit(db, rows)
    stamp = utcnow().strftime("%Y%m%d%H%M")
    return Response(
        content=consistency_service.to_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="consistency-audit-{stamp}.csv"'},
    )
