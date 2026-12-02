"""SBD-11 角色视觉基线：把角色外观钉在某个素材或角色版本上，并逐集校验偏离。

设计取舍：基线不挂在镜头上，而是挂在“集”上。角色属于项目，同一角色在全剧共用一个脸，
集是排期与交付的最小单位，按集挂载既能回答“这一集按哪版脸拍”，也不会因为改分镜把引用冲掉。
偏离判定只依赖可查证的事实：基线素材是否换版、本集是否用了另一张素材、角色版本是否已升级。
三者任一变化都给出中文原因，不把“像不像”这种主观判断写成系统结论。
"""

import hashlib
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.assets.models import AssetVersion, MediaAsset
from app.domains.creation.models import (
    Character,
    CharacterBaselineLink,
    CharacterVersion,
    CharacterVisualBaseline,
)
from app.domains.projects.models import Project
from app.public.exceptions import ValidationError
from app.utils.datetime import utcnow

BASELINE_ACTIVE = "生效"
BASELINE_REPLACED = "已取代"

LINK_MATCH = "一致"
LINK_DEVIATION = "偏离"
LINK_PENDING = "待核"


def _digest(*parts: str) -> str:
    payload = "|".join(part or "" for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def latest_baseline(db: Session, character_id: UUID) -> CharacterVisualBaseline | None:
    return db.scalar(
        select(CharacterVisualBaseline)
        .where(
            CharacterVisualBaseline.character_id == character_id,
            CharacterVisualBaseline.status == BASELINE_ACTIVE,
        )
        .order_by(CharacterVisualBaseline.baseline_version.desc())
        .limit(1)
    )


def list_baselines(db: Session, character_id: UUID) -> list[CharacterVisualBaseline]:
    return list(
        db.scalars(
            select(CharacterVisualBaseline)
            .where(CharacterVisualBaseline.character_id == character_id)
            .order_by(CharacterVisualBaseline.baseline_version.desc())
        )
    )


def list_links(db: Session, baseline_id: UUID) -> list[CharacterBaselineLink]:
    return list(
        db.scalars(
            select(CharacterBaselineLink)
            .where(CharacterBaselineLink.baseline_id == baseline_id)
            .order_by(CharacterBaselineLink.episode_number)
        )
    )


def latest_character_version(db: Session, character_id: UUID) -> CharacterVersion | None:
    return db.scalar(
        select(CharacterVersion)
        .where(CharacterVersion.character_id == character_id)
        .order_by(CharacterVersion.version_number.desc())
        .limit(1)
    )


def _asset_checksum(db: Session, asset: MediaAsset) -> tuple[str, str]:
    """取素材当前有效版本的校验和：有正式版本用正式版本，否则用最新版本。"""
    version = None
    if asset.formal_version_id is not None:
        version = db.get(AssetVersion, asset.formal_version_id)
    if version is None:
        version = db.scalar(
            select(AssetVersion)
            .where(AssetVersion.asset_id == asset.id)
            .order_by(AssetVersion.version_number.desc())
            .limit(1)
        )
    if version is not None:
        return version.checksum, version.storage_key
    return asset.checksum, asset.storage_key


def upsert_baseline(
    db: Session,
    *,
    project_id: UUID,
    character: Character,
    character_version_id: UUID | None = None,
    asset_id: UUID | None = None,
    note: str = "",
    created_by: UUID | None = None,
) -> CharacterVisualBaseline:
    """建立新基线版本：旧版本转“已取代”，素材与角色版本必须归属本项目本角色。"""
    if character.project_id != project_id:
        raise ValidationError("角色不属于该项目", code="character_project_mismatch")

    asset: MediaAsset | None = None
    if asset_id is not None:
        asset = db.get(MediaAsset, asset_id)
        if asset is None or asset.project_id != project_id:
            raise ValidationError("基线素材不属于该项目", code="baseline_asset_mismatch")

    version: CharacterVersion | None = None
    if character_version_id is not None:
        version = db.get(CharacterVersion, character_version_id)
        if version is None or version.character_id != character.id:
            raise ValidationError("角色版本与角色不匹配", code="baseline_version_mismatch")
    else:
        version = latest_character_version(db, character.id)

    if version is None and asset is None:
        raise ValidationError(
            "角色还没有版本，先补一版参考图再定基线", code="baseline_reference_missing"
        )

    if asset is not None:
        checksum, reference_key = _asset_checksum(db, asset)
    elif version is not None:
        checksum = _digest(
            str(character.id), str(version.version_number), version.reference_storage_key or ""
        )
        reference_key = version.reference_storage_key or ""
    else:
        raise ValidationError(
            "角色还没有版本，先补一版参考图再定基线", code="baseline_reference_missing"
        )

    previous = db.scalars(
        select(CharacterVisualBaseline).where(
            CharacterVisualBaseline.character_id == character.id,
            CharacterVisualBaseline.status == BASELINE_ACTIVE,
        )
    ).all()
    for row in previous:
        row.status = BASELINE_REPLACED

    current_max = db.scalar(
        select(func.max(CharacterVisualBaseline.baseline_version)).where(
            CharacterVisualBaseline.character_id == character.id
        )
    )
    baseline = CharacterVisualBaseline(
        project_id=project_id,
        character_id=character.id,
        baseline_version=int(current_max or 0) + 1,
        character_version_id=version.id if version is not None else None,
        asset_id=asset.id if asset is not None else None,
        checksum=checksum,
        appearance=(version.appearance if version is not None else character.appearance) or "",
        prompt=(version.prompt if version is not None else "") or "",
        reference_key=reference_key,
        status=BASELINE_ACTIVE,
        note=note or "",
        created_by=created_by,
    )
    db.add(baseline)
    db.flush()
    return baseline


def _episode_range(project: Project, episodes: list[int] | None) -> list[int]:
    """挂载范围：给定集号按项目总集数校验，未给定则覆盖全剧。"""
    total = int(project.episodes or 0)
    if not episodes:
        if total <= 0:
            raise ValidationError(
                "项目未设置集数，请明确指定要挂基线的集", code="baseline_episodes_required"
            )
        return list(range(1, total + 1))
    picked = sorted({int(number) for number in episodes})
    for number in picked:
        if number < 1 or (total > 0 and number > total):
            raise ValidationError(
                f"集号 {number} 超出项目总集数 {total}", code="baseline_episode_out_of_range"
            )
    return picked


def apply_baseline(
    db: Session,
    *,
    project: Project,
    baseline: CharacterVisualBaseline,
    episodes: list[int] | None = None,
) -> list[CharacterBaselineLink]:
    """把基线挂到集：同一基线同一集只留一条，重复挂载只更新而不新建。"""
    picked = _episode_range(project, episodes)
    existing = {
        link.episode_number: link
        for link in db.scalars(
            select(CharacterBaselineLink).where(CharacterBaselineLink.baseline_id == baseline.id)
        )
    }
    links: list[CharacterBaselineLink] = []
    for number in picked:
        link = existing.get(number)
        if link is None:
            link = CharacterBaselineLink(
                baseline_id=baseline.id,
                project_id=project.id,
                character_id=baseline.character_id,
                episode_number=number,
                status=LINK_PENDING,
            )
            db.add(link)
        link.status = LINK_PENDING
        link.reason = ""
        links.append(link)
    db.flush()
    return links


def _judge(db: Session, baseline: CharacterVisualBaseline, link: CharacterBaselineLink) -> dict:
    """逐集判定：先把能查证的事实查出来，再给一条中文原因。"""
    if baseline.asset_id is not None:
        asset = db.get(MediaAsset, baseline.asset_id)
        if asset is None:
            return {"status": LINK_DEVIATION, "reason": "基线引用的素材已不存在，需重定基线"}
        current, _ = _asset_checksum(db, asset)
        if link.asset_id is not None and link.asset_id != baseline.asset_id:
            return {"status": LINK_DEVIATION, "reason": "本集用的是另一张角色素材，与基线不同源"}
        if current != baseline.checksum:
            return {
                "status": LINK_DEVIATION,
                "reason": f"基线素材已换版：基线 {baseline.checksum[:8]}，当前 {current[:8]}",
            }
        return {"status": LINK_MATCH, "reason": "与基线素材同一版本"}

    version = (
        db.get(CharacterVersion, baseline.character_version_id)
        if baseline.character_version_id is not None
        else None
    )
    if version is None:
        return {"status": LINK_DEVIATION, "reason": "基线引用的角色版本已删除，需重定基线"}
    latest = latest_character_version(db, baseline.character_id)
    if latest is None:
        return {"status": LINK_DEVIATION, "reason": "角色已无可用版本，需重做角色参考"}
    if latest.version_number != version.version_number:
        return {
            "status": LINK_PENDING,
            "reason": (
                f"角色版本已从 v{version.version_number} 升到 v{latest.version_number}，"
                "需确认基线是否沿用"
            ),
        }
    return {"status": LINK_MATCH, "reason": f"与当前角色版本 v{version.version_number} 一致"}


def check_baseline(
    db: Session, baseline: CharacterVisualBaseline, *, links: list[CharacterBaselineLink] | None
) -> dict:
    """校验钩子：逐集重判并落库，返回一致、偏离、待核三类计数与偏离清单。"""
    checked = links if links is not None else list_links(db, baseline.id)
    deviations: list[dict] = []
    counts = {LINK_MATCH: 0, LINK_DEVIATION: 0, LINK_PENDING: 0}
    for link in checked:
        verdict = _judge(db, baseline, link)
        link.status = verdict["status"]
        link.reason = verdict["reason"]
        link.checked_at = utcnow()
        counts[verdict["status"]] = counts.get(verdict["status"], 0) + 1
        if verdict["status"] != LINK_MATCH:
            deviations.append(
                {
                    "episode_number": link.episode_number,
                    "status": verdict["status"],
                    "reason": verdict["reason"],
                }
            )
    return {
        "checked": len(checked),
        "matched": counts.get(LINK_MATCH, 0),
        "deviated": counts.get(LINK_DEVIATION, 0),
        "pending": counts.get(LINK_PENDING, 0),
        "deviations": deviations,
    }


def serialize_baseline(
    db: Session, baseline: CharacterVisualBaseline, *, with_links: bool = False
) -> dict:
    character = db.get(Character, baseline.character_id)
    version = (
        db.get(CharacterVersion, baseline.character_version_id)
        if baseline.character_version_id is not None
        else None
    )
    data: dict[str, Any] = {
        "id": str(baseline.id),
        "project_id": str(baseline.project_id),
        "character_id": str(baseline.character_id),
        "character_name": character.name if character is not None else "",
        "baseline_version": baseline.baseline_version,
        "character_version": version.version_number if version is not None else None,
        "asset_id": str(baseline.asset_id) if baseline.asset_id is not None else None,
        "checksum": baseline.checksum,
        "appearance": baseline.appearance,
        "prompt": baseline.prompt,
        "reference_key": baseline.reference_key,
        "status": baseline.status,
        "note": baseline.note,
        "created_at": baseline.created_at.isoformat() if baseline.created_at else None,
    }
    if with_links:
        links = list_links(db, baseline.id)
        counts = {LINK_MATCH: 0, LINK_DEVIATION: 0, LINK_PENDING: 0}
        rows = []
        for link in links:
            counts[link.status] = counts.get(link.status, 0) + 1
            rows.append(
                {
                    "episode_number": link.episode_number,
                    "status": link.status,
                    "reason": link.reason,
                    "checked_at": link.checked_at.isoformat() if link.checked_at else None,
                }
            )
        data["links"] = rows
        data["coverage"] = {
            "episodes": len(links),
            "matched": counts.get(LINK_MATCH, 0),
            "deviated": counts.get(LINK_DEVIATION, 0),
            "pending": counts.get(LINK_PENDING, 0),
        }
    return data


def overview(db: Session, project_id: UUID) -> dict:
    """项目级概览：逐角色给当前基线、覆盖集数与偏离告警，供页面一眼看出谁还没定脸。"""
    characters = list(
        db.scalars(
            select(Character)
            .where(Character.project_id == project_id)
            .order_by(Character.name)
        )
    )
    rows = []
    totals = {"characters": len(characters), "covered": 0, "episodes": 0, "deviated": 0}
    for character in characters:
        baseline = latest_baseline(db, character.id)
        if baseline is None:
            rows.append(
                {
                    "character_id": str(character.id),
                    "character_name": character.name,
                    "baseline_version": None,
                    "checksum": "",
                    "coverage": {"episodes": 0, "matched": 0, "deviated": 0, "pending": 0},
                    "alert": "尚未建立视觉基线",
                }
            )
            continue
        links = list_links(db, baseline.id)
        counts = {LINK_MATCH: 0, LINK_DEVIATION: 0, LINK_PENDING: 0}
        for link in links:
            counts[link.status] = counts.get(link.status, 0) + 1
        totals["covered"] += 1
        totals["episodes"] += len(links)
        totals["deviated"] += counts.get(LINK_DEVIATION, 0)
        alert = ""
        if counts.get(LINK_DEVIATION, 0):
            alert = f"{counts[LINK_DEVIATION]} 集偏离基线"
        elif counts.get(LINK_PENDING, 0):
            alert = f"{counts[LINK_PENDING]} 集待确认"
        elif not links:
            alert = "基线已定，尚未挂到任何集"
        rows.append(
            {
                "baseline_id": str(baseline.id),
                "character_id": str(character.id),
                "character_name": character.name,
                "baseline_version": baseline.baseline_version,
                "checksum": baseline.checksum,
                "asset_id": str(baseline.asset_id) if baseline.asset_id is not None else None,
                "coverage": {
                    "episodes": len(links),
                    "matched": counts.get(LINK_MATCH, 0),
                    "deviated": counts.get(LINK_DEVIATION, 0),
                    "pending": counts.get(LINK_PENDING, 0),
                },
                "alert": alert,
            }
        )
    text = (
        f"{totals['characters']} 个角色，{totals['covered']} 个已定基线，"
        f"共挂 {totals['episodes']} 个集次"
        + (f"，{totals['deviated']} 集偏离基线" if totals["deviated"] else "，暂无偏离")
    )
    return {"characters": rows, "totals": totals, "text": text}
