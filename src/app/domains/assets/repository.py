"""Media asset data access: assets, versions, references and export jobs."""

from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.domains.assets.models import (
    AssetFavorite,
    AssetQualityCheck,
    AssetReference,
    AssetUploadSession,
    AssetVersion,
    ExportJob,
    MediaAsset,
)


def get_asset(db: Session, asset_id: UUID) -> MediaAsset | None:
    return db.get(MediaAsset, asset_id)


def get_asset_by_code(db: Session, *, project_id: UUID, code: str) -> MediaAsset | None:
    """按业务编号在项目内找素材：时间线片段存的是编号，渲染时据此定位文件。"""
    return db.scalar(
        select(MediaAsset).where(
            MediaAsset.project_id == project_id, MediaAsset.code == code
        )
    )


def list_assets(
    db: Session, project_id: UUID, kind: str | None = None, episode_number: int | None = None
) -> list[MediaAsset]:
    query = select(MediaAsset).where(MediaAsset.project_id == project_id)
    if kind:
        query = query.where(MediaAsset.kind == kind)
    if episode_number is not None:
        query = query.where(MediaAsset.episode_number == episode_number)
    return list(db.scalars(query.order_by(MediaAsset.created_at.desc())).all())


def list_versions(db: Session, asset_id: UUID) -> list[AssetVersion]:
    return list(
        db.scalars(
            select(AssetVersion)
            .where(AssetVersion.asset_id == asset_id)
            .order_by(AssetVersion.version_number)
        ).all()
    )


def project_occupied_bytes(db: Session, project_id: UUID) -> int:
    """项目已占用的落盘体积：当前素材 + 全部历史版本，不含导出产物。"""
    assets_total = db.scalar(
        select(func.coalesce(func.sum(MediaAsset.size_bytes), 0)).where(
            MediaAsset.project_id == project_id
        )
    )
    versions_total = db.scalar(
        select(func.coalesce(func.sum(AssetVersion.size_bytes), 0))
        .join(MediaAsset, MediaAsset.id == AssetVersion.asset_id)
        .where(MediaAsset.project_id == project_id)
    )
    return int(assets_total or 0) + int(versions_total or 0)


def list_expired_upload_sessions(db: Session, *, now, limit: int = 500) -> list[AssetUploadSession]:
    """待写入或已写入但未登记的会话，超过有效期即视为可回收。"""
    return list(
        db.scalars(
            select(AssetUploadSession)
            .where(
                AssetUploadSession.expires_at <= now,
                AssetUploadSession.status.in_(("pending", "uploaded")),
            )
            .order_by(AssetUploadSession.expires_at)
            .limit(limit)
        ).all()
    )


def count_sessions_by_status(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(AssetUploadSession.status, func.count()).group_by(AssetUploadSession.status)
    ).all()
    return {str(status): int(count) for status, count in rows}


def next_version_number(db: Session, asset_id: UUID) -> int:
    latest = db.scalar(
        select(func.max(AssetVersion.version_number)).where(AssetVersion.asset_id == asset_id)
    )
    return int(latest or 0) + 1


def count_versions(db: Session, asset_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count(AssetVersion.id)).where(AssetVersion.asset_id == asset_id)
        )
        or 0
    )


def next_asset_code(db: Session) -> str:
    """按库内序列取业务编号：并发入库不重号，删除后不复用。"""
    value = db.execute(text("SELECT nextval('asset_code_seq')")).scalar_one()
    return f"素材-{int(value):06d}"


def create_asset_row(db: Session, **fields) -> MediaAsset:
    fields.setdefault("code", next_asset_code(db))
    asset = MediaAsset(**fields)
    db.add(asset)
    db.flush()
    return asset


def add_version_row(
    db: Session,
    *,
    asset_id: UUID,
    version_number: int,
    storage_key: str,
    checksum: str,
    size_bytes: int,
    mime_type: str,
    note: str | None,
) -> AssetVersion:
    version = AssetVersion(
        asset_id=asset_id,
        version_number=version_number,
        storage_key=storage_key,
        checksum=checksum,
        size_bytes=size_bytes,
        mime_type=mime_type,
        note=note,
    )
    db.add(version)
    db.flush()
    return version


def add_reference_row(
    db: Session, *, asset_id: UUID, ref_type: str, ref_id: UUID, note: str | None = None
) -> AssetReference:
    reference = AssetReference(asset_id=asset_id, ref_type=ref_type, ref_id=ref_id, note=note)
    db.add(reference)
    db.flush()
    return reference


def create_export_job(
    db: Session, *, project_id: UUID, spec: dict, requested_by: UUID | None
) -> ExportJob:
    job = ExportJob(project_id=project_id, status="running", spec=spec, requested_by=requested_by)
    db.add(job)
    db.flush()
    return job


def latest_version(db: Session, asset_id: UUID) -> AssetVersion | None:
    return db.scalar(
        select(AssetVersion)
        .where(AssetVersion.asset_id == asset_id)
        .order_by(AssetVersion.version_number.desc())
        .limit(1)
    )


def list_references(db: Session, asset_id: UUID) -> list[AssetReference]:
    return list(
        db.scalars(
            select(AssetReference)
            .where(AssetReference.asset_id == asset_id)
            .order_by(AssetReference.created_at)
        ).all()
    )


def find_reference(
    db: Session, *, asset_id: UUID, ref_type: str, ref_id: UUID
) -> AssetReference | None:
    return db.scalar(
        select(AssetReference).where(
            AssetReference.asset_id == asset_id,
            AssetReference.ref_type == ref_type,
            AssetReference.ref_id == ref_id,
        )
    )


def get_reference(db: Session, reference_id: UUID) -> AssetReference | None:
    return db.get(AssetReference, reference_id)


def list_quality_checks(db: Session, asset_id: UUID) -> list[AssetQualityCheck]:
    return list(
        db.scalars(
            select(AssetQualityCheck)
            .where(AssetQualityCheck.asset_id == asset_id)
            .order_by(AssetQualityCheck.created_at.desc())
        ).all()
    )


def get_upload_session(db: Session, upload_id: UUID) -> AssetUploadSession | None:
    return db.get(AssetUploadSession, upload_id)


def find_upload_by_token_hash(db: Session, token_hash: str) -> AssetUploadSession | None:
    return db.scalar(
        select(AssetUploadSession).where(AssetUploadSession.token_hash == token_hash)
    )


def search_assets(
    db: Session,
    *,
    project_ids: list[UUID],
    query: str = "",
    kind: str | None = None,
    user_id: UUID | None = None,
    favorites_only: bool = False,
    offset: int = 0,
    limit: int = 20,
) -> tuple[list[MediaAsset], int]:
    """跨项目检索：可见范围由调用方给定，编号与标题都参与匹配。"""
    conditions = [MediaAsset.project_id.in_(project_ids)]
    if query:
        pattern = f"%{query}%"
        conditions.append(
            or_(MediaAsset.title.ilike(pattern), MediaAsset.code.ilike(pattern))
        )
    if kind:
        conditions.append(MediaAsset.kind == kind)
    if favorites_only and user_id is not None:
        conditions.append(
            select(AssetFavorite.id)
            .where(
                AssetFavorite.asset_id == MediaAsset.id,
                AssetFavorite.user_id == user_id,
            )
            .exists()
        )
    total = int(db.scalar(select(func.count(MediaAsset.id)).where(*conditions)) or 0)
    rows = list(
        db.scalars(
            select(MediaAsset)
            .where(*conditions)
            .order_by(MediaAsset.updated_at.desc(), MediaAsset.code.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return rows, total


def favorite_asset_ids(
    db: Session, *, user_id: UUID, asset_ids: list[UUID]
) -> set[UUID]:
    if not asset_ids:
        return set()
    return set(
        db.scalars(
            select(AssetFavorite.asset_id).where(
                AssetFavorite.user_id == user_id,
                AssetFavorite.asset_id.in_(asset_ids),
            )
        ).all()
    )


def get_favorite(db: Session, *, user_id: UUID, asset_id: UUID) -> AssetFavorite | None:
    return db.scalar(
        select(AssetFavorite).where(
            AssetFavorite.user_id == user_id, AssetFavorite.asset_id == asset_id
        )
    )


def add_favorite_row(db: Session, *, user_id: UUID, asset_id: UUID) -> AssetFavorite:
    favorite = AssetFavorite(user_id=user_id, asset_id=asset_id)
    db.add(favorite)
    db.flush()
    return favorite


def delete_favorite(db: Session, favorite: AssetFavorite) -> None:
    db.delete(favorite)
    db.flush()


def list_references_of_type(
    db: Session, *, ref_type: str, ref_id: UUID
) -> list[AssetReference]:
    """按被引用对象反查：目标项目据此列出「本项目复用了哪些素材」。"""
    return list(
        db.scalars(
            select(AssetReference)
            .where(AssetReference.ref_type == ref_type, AssetReference.ref_id == ref_id)
            .order_by(AssetReference.created_at)
        ).all()
    )


def count_references_of_type(db: Session, *, asset_id: UUID, ref_type: str) -> int:
    return int(
        db.scalar(
            select(func.count(AssetReference.id)).where(
                AssetReference.asset_id == asset_id, AssetReference.ref_type == ref_type
            )
        )
        or 0
    )
