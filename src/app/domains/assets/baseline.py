"""S5·AST-09 资产就绪聚合与锁定基线。

分镜、生成、交付三处都要回答同一个问题：这一集的角色、场景、道具、参考素材
到底能不能用。答案必须只算一次——各域各算一套，迟早出现「分镜说齐全、生成说
缺角色」。

基线给出两样东西：
1. 逐项状态 —— 每项是否已锁定、生效版本号、未锁定的原因；
2. 指纹 —— 对「种类＋标识＋版本＋锁定」取摘要，任何一项变动都会换指纹，分镜
   阶段固化计划时把指纹一起存下，交付时即可核对当时的资产口径。
"""

import hashlib
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.assets import repository as assets_repo
from app.domains.assets.constants import (
    ASSET_FORMAL,
    AUTHORIZATION_RESTRICTED,
    VERSION_FORMAL,
)
from app.domains.creation import repository as creation_repo
from app.domains.creation.models import Character, ProductionScene, Prop

# 档案自带的确认状态：写明已确认或已锁定的档案，视为已被分镜与生成引用。
LOCKED_STATUSES = {"已确认", "已锁定", "approved"}
KIND_LABELS = {
    "character": "角色",
    "scene": "场景",
    "prop": "道具",
    "reference": "参考素材",
}
MISSING_LABELS = {
    "NO_VERSION": "尚无版本",
    "NOT_CONFIRMED": "档案未确认",
    "NOT_FORMAL": "素材未正式化",
    "RIGHTS_RESTRICTED": "授权受限",
}


def _version_statuses(versions: list) -> tuple[int | None, bool]:
    """取最高版本号与该档案是否存在正式化版本。"""
    if not versions:
        return None, False
    latest = max(versions, key=lambda row: row.version_number)
    formal = any(row.status in (VERSION_FORMAL, "approved") for row in versions)
    return latest.version_number, formal


def _entity_item(kind: str, row, versions: list) -> dict:
    version_number, formal_version = _version_statuses(versions)
    locked = row.status in LOCKED_STATUSES or formal_version
    reason = ""
    if not locked:
        reason = "NO_VERSION" if version_number is None else "NOT_CONFIRMED"
    return {
        "kind": kind,
        "id": str(row.id),
        "name": getattr(row, "name", ""),
        "status": row.status,
        "version": version_number,
        "locked": locked,
        "reason": reason,
        "reason_text": MISSING_LABELS.get(reason, ""),
    }


def _reference_item(asset) -> dict:
    locked = asset.formal_version_id is not None and asset.status == ASSET_FORMAL
    reason = "" if locked else "NOT_FORMAL"
    restricted = asset.authorization_status == AUTHORIZATION_RESTRICTED
    if asset.formal_version_id is not None and restricted:
        locked, reason = False, "RIGHTS_RESTRICTED"
    return {
        "kind": "reference",
        "id": str(asset.id),
        "name": asset.title or asset.code,
        "status": asset.status,
        "version": None,
        "locked": locked,
        "reason": reason,
        "reason_text": MISSING_LABELS.get(reason, ""),
        "asset_kind": asset.kind,
        "authorization": asset.authorization_status,
    }


def _fingerprint(groups: dict[str, list[dict]]) -> str:
    parts: list[str] = []
    for kind in sorted(groups):
        for item in sorted(groups[kind], key=lambda row: row["id"]):
            parts.append(f"{kind}:{item['id']}:{item.get('version')}:{int(item['locked'])}")
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def build(db: Session, project_id: UUID) -> dict:
    """聚合四类资产的锁定状态，形成可被分镜阶段引用的一份基线。"""
    characters = list(
        db.query(Character)
        .filter(Character.project_id == project_id)
        .order_by(Character.created_at)
        .all()
    )
    scenes = list(
        db.query(ProductionScene)
        .filter(ProductionScene.project_id == project_id)
        .order_by(ProductionScene.created_at)
        .all()
    )
    props = list(
        db.query(Prop).filter(Prop.project_id == project_id).order_by(Prop.created_at).all()
    )
    references = assets_repo.list_assets(db, project_id)

    groups = {
        "characters": [
            _entity_item("character", row, creation_repo.list_character_versions(db, row.id))
            for row in characters
        ],
        "scenes": [
            _entity_item("scene", row, creation_repo.list_scene_versions(db, row.id))
            for row in scenes
        ],
        "props": [
            _entity_item("prop", row, creation_repo.list_prop_versions(db, row.id)) for row in props
        ],
        "references": [_reference_item(row) for row in references],
    }

    missing = [
        {
            "kind": item["kind"],
            "kind_text": KIND_LABELS[item["kind"]],
            "id": item["id"],
            "name": item["name"],
            "reason": item["reason"],
            "reason_text": item["reason_text"],
        }
        for group in groups.values()
        for item in group
        if not item["locked"]
    ]
    summary = {
        key: {
            "total": len(group),
            "locked": sum(1 for item in group if item["locked"]),
            "missing": sum(1 for item in group if not item["locked"]),
        }
        for key, group in groups.items()
    }
    total = sum(entry["total"] for entry in summary.values())
    return {
        "project_id": str(project_id),
        "fingerprint": _fingerprint(groups),
        "ready": total == 0 or all(entry["missing"] == 0 for entry in summary.values()),
        "items": groups,
        "summary": summary,
        "missing": missing,
    }
