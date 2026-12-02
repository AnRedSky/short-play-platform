"""Asset and export HTTP contract."""

import mimetypes
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.domains.assets import baseline, cross_project, lifecycle, upload_policy
from app.domains.assets import service as assets_service
from app.domains.assets.schemas import (
    AssetDetailRead,
    AssetQCCheckRead,
    AssetQCRequest,
    AssetReferenceCreate,
    AssetReferenceRead,
    AssetReuseCreate,
    AssetVersionRead,
    AuthorizationUpdate,
    DirectUploadComplete,
    DirectUploadCreate,
    DirectUploadRead,
    ExportJobRead,
    ExportRequest,
)
from app.domains.audio import ledger_sync as audio_ledger
from app.domains.audit import service as audit_service
from app.domains.projects import service as projects_service
from app.infrastructure import storage
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, not_found
from app.public.schemas import envelope

router = APIRouter(tags=["assets"])


def _project(
    db: Session,
    principal: Principal,
    project_id: UUID,
    *,
    need: str = "project.read",
):
    return projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=need,
    )


@router.post("/projects/{project_id}/assets", status_code=201)
def upload_asset(
    project_id: UUID,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    episode_number: int | None = Form(default=None),
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id, need="creation.write")
    asset = assets_service.create_from_upload(
        db,
        project_id=project_id,
        filename=file.filename or "upload.bin",
        data=file.file.read(),
        mime_type=file.content_type or "application/octet-stream",
        title=title or "",
        created_by=principal.user.id,
        episode_number=episode_number,
    )
    # 音频素材登记即建台账条目，两处指向同一文件。
    audio_ledger.ensure_entry(db, asset, created_by=principal.user.id)
    db.commit()
    return envelope(assets_service.serialize_asset(db, asset))


@router.get("/projects/{project_id}/assets")
def list_assets(
    project_id: UUID,
    kind: str | None = None,
    episode_number: int | None = None,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id)
    assets = assets_service.list_assets(
        db, project_id, kind=kind, episode_number=episode_number
    )
    return envelope([assets_service.serialize_asset(db, asset) for asset in assets])


@router.get("/assets/catalog")
def read_asset_catalog(
    principal: Principal = Depends(require_permission("project.read")),
) -> dict:
    """素材分类字典：种类、来源、状态、质检与授权口径。"""
    return envelope(assets_service.asset_catalog())


@router.get("/assets/upload-policy")
def read_upload_policy(
    principal: Principal = Depends(require_permission("project.read")),
) -> dict:
    """上传白名单与体积上限：前端提交前用同一份口径做校验与提示。"""
    return envelope(upload_policy.policy_payload())


@router.get("/assets/search")
def search_assets(
    q: str = Query(default=""),
    kind: str | None = Query(default=None),
    project_id: UUID | None = Query(default=None),
    favorites: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """跨项目检索：只在本人可见项目内查，编号与标题都可匹配，可按收藏过滤。"""
    return envelope(
        cross_project.search(
            db,
            principal=principal,
            query=q,
            kind=kind,
            project_id=project_id,
            favorites_only=favorites,
            page=page,
            page_size=page_size,
        )
    )


@router.post("/assets/{asset_id}/favorite", status_code=201)
def favorite_asset(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """收藏是个人的常用标记：只记「我」，不改素材归属与项目统计。"""
    asset = assets_service.get_asset_or_404(db, asset_id)
    result = cross_project.set_favorite(
        db, principal=principal, asset=asset, favorited=True
    )
    db.commit()
    return envelope(result)


@router.delete("/assets/{asset_id}/favorite")
def unfavorite_asset(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    result = cross_project.set_favorite(
        db, principal=principal, asset=asset, favorited=False
    )
    db.commit()
    return envelope(result)


@router.get("/projects/{project_id}/asset-baseline")
def read_asset_baseline(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """资产就绪聚合：四类资产的锁定状态、缺失清单与基线指纹，供分镜阶段引用。"""
    _project(db, principal, project_id)
    return envelope(baseline.build(db, project_id))


@router.get("/projects/{project_id}/storage-usage")
def read_storage_usage(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id)
    return envelope(lifecycle.project_usage(db, project_id))


@router.get("/media")
def read_signed_media(
    key: str = Query(min_length=1),
    expires: int = Query(gt=0),
    signature: str = Query(min_length=1),
    db: Session = Depends(get_db),
) -> FileResponse:
    """签名下载：链接自带过期时间与签名，过期即失效，不需要登录态。"""
    if not storage.verify_download(key, expires_at=expires, signature=signature):
        raise AppError(
            "Signed link is invalid or has expired",
            code=ErrorCode.STORAGE_SIGNATURE_INVALID,
            status_code=403,
        )
    if not storage.exists(key):
        raise AppError(
            "The requested file is missing from storage",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=404,
        )
    path = storage.path_of(key)
    return FileResponse(
        path=path,
        media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
        filename=path.name,
    )


@router.get("/assets/{asset_id}")
def read_asset(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id)
    versions = [
        AssetVersionRead.model_validate(version)
        for version in assets_service.get_versions(db, asset.id)
    ]
    detail = AssetDetailRead(
        **assets_service.serialize_asset(db, asset),
        versions=versions,
        references=assets_service.list_reference_projection(db, asset),
        quality_checks=assets_service.list_quality_checks(db, asset),
    )
    return envelope(detail.model_dump(mode="json"))


@router.get("/assets/{asset_id}/download")
def download_asset(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> FileResponse:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id)
    if not storage.exists(asset.storage_key):
        raise AppError(
            "The stored file for this asset is missing",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=409,
        )
    return FileResponse(
        path=storage.path_of(asset.storage_key),
        media_type=asset.mime_type,
        filename=f"{asset.id}{storage.path_of(asset.storage_key).suffix}",
    )


@router.get("/assets/{asset_id}/signed-url")
def read_asset_signed_url(
    asset_id: UUID,
    ttl_seconds: int | None = Query(default=None, ge=1, le=86400),
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """签发限时下载链接；签发动作留痕，链接本身不再携带登录态。"""
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id)
    if not storage.exists(asset.storage_key):
        raise AppError(
            "The stored file for this asset is missing",
            code=ErrorCode.ASSET_FILE_MISSING,
            status_code=409,
        )
    signed = lifecycle.build_signed_download(asset.storage_key, ttl_seconds=ttl_seconds)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="asset.download.sign",
        resource_type="media_asset",
        resource_id=str(asset.id),
        details={"expires_at": signed["expires_at"]},
    )
    db.commit()
    return envelope({"asset_id": str(asset.id), **signed})


@router.post("/assets/{asset_id}/versions", status_code=201)
def upload_asset_version(
    asset_id: UUID,
    file: UploadFile = File(...),
    note: str | None = Form(default=None),
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="creation.write")
    version = assets_service.add_version(db, asset, file.file.read(), note=note)
    db.commit()
    return envelope(AssetVersionRead.model_validate(version).model_dump(mode="json"))


@router.post("/projects/{project_id}/asset-uploads", status_code=201)
def create_asset_upload(
    project_id: UUID,
    payload: DirectUploadCreate,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id, need="creation.write")
    settings = get_settings()
    session, upload_url = assets_service.create_direct_upload(
        db,
        project_id=project_id,
        payload=payload,
        created_by=principal.user.id,
        public_base_url=settings.public_base_url,
        api_prefix=settings.api_v1_prefix,
    )
    db.commit()
    return envelope(
        DirectUploadRead(
            upload_id=session.id,
            upload_url=upload_url,
            storage_key=session.storage_key,
            filename=session.filename,
            mime_type=session.mime_type,
            expires_at=session.expires_at,
            max_bytes=session.max_bytes,
            status=session.status,
            episode_number=session.episode_number,
        ).model_dump(mode="json")
    )


@router.put("/asset-uploads/{upload_id}/content")
async def put_asset_upload_content(
    upload_id: UUID,
    request: Request,
    token: str = Query(min_length=1),
    db: Session = Depends(get_db),
) -> dict:
    body = await request.body()
    session = assets_service.upload_direct_content(
        db,
        upload_id=upload_id,
        token=token,
        data=body,
        mime_type=request.headers.get("content-type"),
    )
    db.commit()
    return envelope(
        {
            "upload_id": str(session.id),
            "status": session.status,
            "checksum": session.checksum,
            "size_bytes": session.size_bytes,
        }
    )


@router.post("/projects/{project_id}/asset-uploads/{upload_id}/complete", status_code=201)
def complete_asset_upload(
    project_id: UUID,
    upload_id: UUID,
    payload: DirectUploadComplete,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, principal, project_id, need="creation.write")
    session = assets_service.get_upload_session_or_404(db, upload_id)
    if session.project_id != project.id:
        raise not_found("Asset upload session")
    asset = assets_service.complete_direct_upload(
        db,
        project=project,
        session=session,
        checksum=payload.checksum,
        title=payload.title,
        actor_user_id=principal.user.id,
    )
    audio_ledger.ensure_entry(db, asset, created_by=principal.user.id)
    db.commit()
    return envelope(assets_service.serialize_asset(db, asset))


@router.post("/assets/{asset_id}/qc", status_code=201)
def run_asset_qc(
    asset_id: UUID,
    payload: AssetQCRequest,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="asset.manage")
    check = assets_service.run_asset_qc(
        db,
        asset=asset,
        result=payload.result,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    db.commit()
    return envelope(
        {
            "asset": assets_service.serialize_asset(db, asset),
            "check": AssetQCCheckRead.model_validate(check).model_dump(mode="json"),
        }
    )


@router.patch("/assets/{asset_id}/authorization")
def update_asset_authorization(
    asset_id: UUID,
    payload: AuthorizationUpdate,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="asset.manage")
    assets_service.update_authorization(
        db,
        asset=asset,
        status=payload.status,
        scope=payload.scope,
        note=payload.note,
        actor_user_id=principal.user.id,
        expires_at=payload.expires_at,
    )
    # 授权变化同步到音频台账，避免台账显示还能用、素材侧已受限。
    audio_ledger.pull_from_media(db, asset)
    db.commit()
    return envelope(assets_service.serialize_asset(db, asset))


@router.post("/assets/{asset_id}/formalize")
def formalize_asset(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="asset.manage")
    asset, version = assets_service.formalize_asset(
        db, asset=asset, actor_user_id=principal.user.id
    )
    db.commit()
    return envelope(
        {
            "asset": assets_service.serialize_asset(db, asset),
            "version": AssetVersionRead.model_validate(version).model_dump(mode="json"),
        }
    )


@router.get("/assets/{asset_id}/references")
def list_asset_references(
    asset_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id)
    references = assets_service.list_reference_projection(db, asset)
    return envelope(
        {
            "asset_id": str(asset.id),
            "asset_code": asset.code,
            "reference_count": asset.reference_count,
            "items": references,
        }
    )


@router.post("/assets/{asset_id}/references", status_code=201)
def add_asset_reference(
    asset_id: UUID,
    payload: AssetReferenceCreate,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="asset.manage")
    reference = assets_service.add_reference(
        db,
        asset=asset,
        ref_type=payload.ref_type,
        ref_id=payload.ref_id,
        note=payload.note,
    )
    db.commit()
    return envelope(
        {
            "asset_id": str(asset.id),
            "reference_count": asset.reference_count,
            "reference": AssetReferenceRead.model_validate(reference).model_dump(mode="json"),
        }
    )


@router.delete("/assets/{asset_id}/references/{reference_id}")
def delete_asset_reference(
    asset_id: UUID,
    reference_id: UUID,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    asset = assets_service.get_asset_or_404(db, asset_id)
    _project(db, principal, asset.project_id, need="asset.manage")
    reference = assets_service.get_reference_or_404(
        db, asset=asset, reference_id=reference_id
    )
    assets_service.remove_reference(db, asset=asset, reference=reference)
    db.commit()
    return envelope({"asset_id": str(asset.id), "reference_count": asset.reference_count})


@router.get("/projects/{project_id}/asset-reuse")
def list_project_asset_reuse(
    project_id: UUID,
    principal: Principal = Depends(require_permission("project.read")),
    db: Session = Depends(get_db),
) -> dict:
    """本项目复用来的素材：引用只指向源素材，文件与质检结论都留在源项目。"""
    _project(db, principal, project_id)
    return envelope(cross_project.list_reuse(db, project_id=project_id))


@router.post("/projects/{project_id}/asset-reuse", status_code=201)
def add_project_asset_reuse(
    project_id: UUID,
    payload: AssetReuseCreate,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """建立跨项目复用：只加一条引用关系，不复制文件、不新建素材行。"""
    _project(db, principal, project_id, need="asset.manage")
    asset = assets_service.get_asset_or_404(db, payload.asset_id)
    reference, created = cross_project.add_reuse(
        db,
        principal=principal,
        project_id=project_id,
        asset=asset,
        note=payload.note,
    )
    db.commit()
    data = cross_project.reuse_payload(db, asset, reference)
    data["created"] = created
    return envelope(data)


@router.delete("/projects/{project_id}/asset-reuse/{reference_id}")
def delete_project_asset_reuse(
    project_id: UUID,
    reference_id: UUID,
    principal: Principal = Depends(require_permission("asset.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """解除复用：只删引用，源素材文件与版本原样保留。"""
    _project(db, principal, project_id, need="asset.manage")
    result = cross_project.remove_reuse(
        db, project_id=project_id, reference_id=reference_id
    )
    db.commit()
    return envelope(result)


@router.post("/projects/{project_id}/exports", status_code=201)
def create_export(
    project_id: UUID,
    payload: ExportRequest,
    principal: Principal = Depends(require_permission("creation.write")),
    db: Session = Depends(get_db),
) -> dict:
    _project(db, principal, project_id, need="creation.write")
    job, asset = assets_service.export_slideshow(
        db,
        project_id=project_id,
        asset_ids=payload.asset_ids,
        width=payload.width,
        height=payload.height,
        fps=payload.fps,
        seconds_per_image=payload.seconds_per_image,
        requested_by=principal.user.id,
        title=payload.title,
    )
    db.commit()
    return envelope(
        {
            "job": ExportJobRead.model_validate(job).model_dump(mode="json"),
            "asset": assets_service.serialize_asset(db, asset),
        }
    )

