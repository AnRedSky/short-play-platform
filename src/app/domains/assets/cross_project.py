"""跨项目素材检索、收藏与复用引用（S7·AST-11）。

复用的口径是「只建引用、不复制文件」：目标项目多出一条指向源素材的引用关系，
文件、质检结论与授权状态仍然挂在源项目的那一条素材上，避免同一份文件出现两个副本、
两套质检结论与两份存储计费。
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.dependencies.auth import Principal
from app.domains.assets import repository as assets_repo
from app.domains.assets import service as assets_service
from app.domains.assets.constants import KIND_LABELS
from app.domains.assets.models import AssetReference, MediaAsset
from app.domains.projects import repository as projects_repo
from app.public.constants import MAX_PAGE_SIZE, ErrorCode
from app.public.exceptions import AppError, not_found

REUSE_REF_TYPE = "project_reuse"
KIND_LABELS_MAP = dict(KIND_LABELS)


def visible_project_ids(db: Session, principal: Principal) -> list[UUID]:
    """当前用户可读的项目集合：跨项目检索与复用都以此为准。"""
    if principal.organization_id is None:
        return []
    return projects_repo.list_accessible_project_ids(
        db, principal.organization_id, user_id=principal.user.id, manage=False
    )


def _assert_asset_visible(db: Session, principal: Principal, asset: MediaAsset) -> None:
    if asset.project_id not in set(visible_project_ids(db, principal)):
        raise not_found("Asset")


def project_brief(db: Session, project_id: UUID) -> dict:
    from app.domains.projects.models import Project

    project = db.get(Project, project_id)
    if project is None:
        return {"id": str(project_id), "code": "", "name": "（项目已缺失）"}
    return {"id": str(project.id), "code": project.code, "name": project.title}


def _search_item(
    db: Session,
    asset: MediaAsset,
    *,
    favorited: bool,
    owner: dict,
) -> dict:
    data = assets_service.serialize_asset(db, asset)
    data["kind_label"] = KIND_LABELS_MAP.get(asset.kind, asset.kind)
    data["favorited"] = favorited
    # 被多少个别的项目复用：源项目据此判断这条素材是不是公共底料。
    data["reuse_count"] = assets_repo.count_references_of_type(
        db, asset_id=asset.id, ref_type=REUSE_REF_TYPE
    )
    data["owner_project"] = owner
    return data


def search(
    db: Session,
    *,
    principal: Principal,
    query: str = "",
    kind: str | None = None,
    project_id: UUID | None = None,
    favorites_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """按可见范围跨项目检索；只给总数与当前页，不整库回传。"""
    project_ids = visible_project_ids(db, principal)
    if project_id is not None:
        if project_id not in set(project_ids):
            raise not_found("Project")
        project_ids = [project_id]
    current = max(1, page)
    size = max(1, min(page_size, MAX_PAGE_SIZE))
    if not project_ids:
        return {
            "items": [],
            "total": 0,
            "page": current,
            "page_size": size,
            "scope_project_count": 0,
            "favorites_only": favorites_only,
        }
    rows, total = assets_repo.search_assets(
        db,
        project_ids=project_ids,
        query=(query or "").strip(),
        kind=kind,
        user_id=principal.user.id,
        favorites_only=favorites_only,
        offset=(current - 1) * size,
        limit=size,
    )
    favorites = assets_repo.favorite_asset_ids(
        db, user_id=principal.user.id, asset_ids=[row.id for row in rows]
    )
    owners = {
        project.id: project
        for project in projects_repo.list_by_ids(
            db, list({row.project_id for row in rows})
        )
    }
    items = []
    for row in rows:
        owner = owners.get(row.project_id)
        items.append(
            _search_item(
                db,
                row,
                favorited=row.id in favorites,
                owner={
                    "id": str(row.project_id),
                    "code": owner.code if owner is not None else "",
                    "name": owner.title if owner is not None else "",
                },
            )
        )
    return {
        "items": items,
        "total": total,
        "page": current,
        "page_size": size,
        "scope_project_count": len(project_ids),
        "favorites_only": favorites_only,
    }


def set_favorite(
    db: Session, *, principal: Principal, asset: MediaAsset, favorited: bool
) -> dict:
    _assert_asset_visible(db, principal, asset)
    existing = assets_repo.get_favorite(
        db, user_id=principal.user.id, asset_id=asset.id
    )
    if favorited and existing is None:
        assets_repo.add_favorite_row(
            db, user_id=principal.user.id, asset_id=asset.id
        )
    elif not favorited and existing is not None:
        assets_repo.delete_favorite(db, existing)
    return {"asset_id": str(asset.id), "favorited": favorited}


def list_reuse(db: Session, *, project_id: UUID) -> dict:
    """本项目复用来的素材：引用仍指着源项目那条素材，缺失时点名而不是静默丢弃。"""
    references = assets_repo.list_references_of_type(
        db, ref_type=REUSE_REF_TYPE, ref_id=project_id
    )
    items = []
    for reference in references:
        asset = assets_repo.get_asset(db, reference.asset_id)
        if asset is None:
            items.append(
                {
                    "reference_id": str(reference.id),
                    "note": reference.note or "",
                    "created_at": reference.created_at,
                    "missing": True,
                    "asset": None,
                    "owner_project": None,
                }
            )
            continue
        data = assets_service.serialize_asset(db, asset)
        data["kind_label"] = KIND_LABELS_MAP.get(asset.kind, asset.kind)
        items.append(
            {
                "reference_id": str(reference.id),
                "note": reference.note or "",
                "created_at": reference.created_at,
                "missing": False,
                "asset": data,
                "owner_project": project_brief(db, asset.project_id),
            }
        )
    return {"project_id": str(project_id), "total": len(items), "items": items}


def _sync_reference_count(db: Session, asset: MediaAsset) -> None:
    asset.reference_count = len(assets_repo.list_references(db, asset.id))
    db.flush()


def add_reuse(
    db: Session,
    *,
    principal: Principal,
    project_id: UUID,
    asset: MediaAsset,
    note: str = "",
) -> tuple[AssetReference, bool]:
    """建立复用引用；重复提交按幂等返回既有引用，不重复计数。"""
    if asset.project_id == project_id:
        raise AppError(
            "素材已属于本项目，直接使用即可，无需复用",
            code=ErrorCode.ASSET_REUSE_SELF,
            status_code=400,
        )
    _assert_asset_visible(db, principal, asset)
    existing = assets_repo.find_reference(
        db, asset_id=asset.id, ref_type=REUSE_REF_TYPE, ref_id=project_id
    )
    if existing is not None:
        if note and not existing.note:
            existing.note = note
            db.flush()
        _sync_reference_count(db, asset)
        return existing, False
    reference = assets_repo.add_reference_row(
        db,
        asset_id=asset.id,
        ref_type=REUSE_REF_TYPE,
        ref_id=project_id,
        note=note or None,
    )
    _sync_reference_count(db, asset)
    return reference, True


def remove_reuse(db: Session, *, project_id: UUID, reference_id: UUID) -> dict:
    reference = assets_repo.get_reference(db, reference_id)
    if (
        reference is None
        or reference.ref_type != REUSE_REF_TYPE
        or reference.ref_id != project_id
    ):
        raise not_found("Asset reuse")
    asset = assets_repo.get_asset(db, reference.asset_id)
    asset_id = reference.asset_id
    db.delete(reference)
    db.flush()
    if asset is not None:
        _sync_reference_count(db, asset)
    return {
        "project_id": str(project_id),
        "removed_reference_id": str(reference_id),
        "asset_id": str(asset_id),
    }


def reuse_payload(db: Session, asset: MediaAsset, reference: AssetReference) -> dict:
    return {
        "reference": {
            "id": str(reference.id),
            "asset_id": str(asset.id),
            "ref_type": reference.ref_type,
            "ref_id": str(reference.ref_id),
            "note": reference.note or "",
        },
        "asset": assets_service.serialize_asset(db, asset),
        "reuse_count": assets_repo.count_references_of_type(
            db, asset_id=asset.id, ref_type=REUSE_REF_TYPE
        ),
    }
