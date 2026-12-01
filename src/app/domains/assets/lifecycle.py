"""Storage lifecycle: expired direct-upload reclamation and usage accounting (SUP-08).

生命周期只有两条链路，都由这里收口，避免各入口各写一套清理逻辑：

1. 直传会话过期：超过 ``expires_at`` 仍未登记的会话置为 ``expired``，且删除已写入的
   临时对象（未登记的内容永远不会成为素材，留着只是占盘）。
2. 中断写入残留：``*.tmp`` / ``*.part`` 超过一小时未落盘完成，直接回收。

两条链路都写审计，反复执行结果一致：清理过的对象不会再被第二条记录引用。
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.assets import repository as assets_repo
from app.domains.audit import service as audit_service
from app.infrastructure import storage
from app.utils.datetime import utcnow

STATUS_EXPIRED = "expired"


def project_usage(db: Session, project_id: UUID) -> dict:
    """素材占用与配额余量：前端在提交前用它给出「还能传多少」。"""
    from app.config.settings import get_settings

    occupied = assets_repo.project_occupied_bytes(db, project_id)
    quota = get_settings().project_storage_quota_bytes
    return {
        "project_id": str(project_id),
        "occupied_bytes": occupied,
        "quota_bytes": quota,
        "remaining_bytes": max(quota - occupied, 0) if quota > 0 else None,
        "unlimited": quota <= 0,
    }


def expire_upload_sessions(
    db: Session,
    *,
    now: datetime | None = None,
    actor_user_id: UUID | None = None,
    limit: int = 500,
) -> dict:
    """回收过期直传会话；返回本次处理的会话数与释放的字节数。"""
    reference = now or utcnow()
    sessions = assets_repo.list_expired_upload_sessions(db, now=reference, limit=limit)
    released = 0
    expired_ids: list[str] = []
    for session in sessions:
        if session.status == "uploaded" and storage.exists(session.storage_key):
            released += storage.size_of(session.storage_key)
            storage.delete(session.storage_key)
        session.status = STATUS_EXPIRED
        session.size_bytes = 0
        expired_ids.append(str(session.id))
    if expired_ids:
        audit_service.record(
            db,
            actor_user_id=actor_user_id,
            action="storage.upload_session.expire",
            resource_type="asset_upload_session",
            result="success",
            details={
                "count": len(expired_ids),
                "released_bytes": released,
                "session_ids": expired_ids[:50],
            },
        )
    db.flush()
    return {
        "expired_sessions": len(expired_ids),
        "released_bytes": released,
        "remaining_expired": max(len(sessions) - len(expired_ids), 0),
    }


def purge_temp_files(*, max_age_seconds: int = 3600) -> int:
    return storage.purge_temp_files(max_age_seconds=max_age_seconds)


def run_cleanup(
    db: Session, *, actor_user_id: UUID | None = None, max_age_seconds: int = 3600
) -> dict:
    """一次完整巡检：过期会话 + 残留临时文件；可重复执行，第二次不会再有可回收对象。"""
    sessions = expire_upload_sessions(db, actor_user_id=actor_user_id)
    temp_removed = purge_temp_files(max_age_seconds=max_age_seconds)
    usage = assets_repo.count_sessions_by_status(db)
    return {
        "expired_sessions": sessions["expired_sessions"],
        "released_bytes": sessions["released_bytes"],
        "temp_files_removed": temp_removed,
        "upload_sessions_by_status": usage,
    }


def build_signed_download(storage_key: str, *, ttl_seconds: int | None = None) -> dict:
    """生成带过期时间的下载链接；链接本身即凭证，不再要求登录态。"""
    from app.config.settings import get_settings

    expires_at = storage.signed_download_expiry(ttl_seconds)
    signature = storage.sign_download(storage_key, expires_at=expires_at)
    settings = get_settings()
    base = settings.public_base_url.rstrip("/") + settings.api_v1_prefix.rstrip("/")
    url = f"{base}/media?key={storage_key}&expires={expires_at}&signature={signature}"
    return {
        "url": url,
        "expires_at": expires_at,
        "expires_in": max(expires_at - int(utcnow().timestamp()), 0),
    }


def storage_overview(db: Session) -> dict:
    """全平台存储视图：素材体积、直传会话分布、单文件与配额上限。"""
    from sqlalchemy import func, select

    from app.config.settings import get_settings
    from app.domains.assets.models import AssetVersion, MediaAsset

    settings = get_settings()
    asset_bytes = int(db.scalar(select(func.coalesce(func.sum(MediaAsset.size_bytes), 0))) or 0)
    version_bytes = int(db.scalar(select(func.coalesce(func.sum(AssetVersion.size_bytes), 0))) or 0)
    return {
        "storage_root": str(storage.storage_root()),
        "asset_bytes": asset_bytes,
        "version_bytes": version_bytes,
        "total_bytes": asset_bytes + version_bytes,
        "asset_count": int(db.scalar(select(func.count()).select_from(MediaAsset)) or 0),
        "upload_sessions_by_status": assets_repo.count_sessions_by_status(db),
        "max_upload_size": settings.max_upload_size,
        "project_quota_bytes": settings.project_storage_quota_bytes,
        "signed_url_ttl_seconds": settings.storage_signed_url_ttl_seconds,
    }
