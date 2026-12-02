"""封面与宣传图：按集与整剧从成片抽帧出图，登记素材并可自动挂入交付包。

封面不依赖外部图像供应商：源图来自该项目最新成片的真实画面，文字由本地字体
叠加，档位只有竖版、横版与方图三种，接收方拿到的是与成片同源的宣传物料。
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.assets import service as assets_service
from app.domains.assets.models import MediaAsset
from app.domains.delivery import repository as delivery_repo
from app.domains.delivery.constants import (
    COVER_LAYOUTS,
    COVER_PREFIX,
    COVER_SCOPE_EPISODE,
    COVER_SCOPE_PROJECT,
)
from app.infrastructure import media, storage
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, validation_error


def plan_layouts(codes: list[str] | None = None) -> list[dict]:
    """决定出哪几种宣传图：默认竖版封面、横版宣传图与方图各一张。"""
    if not codes:
        return [dict(item) for item in COVER_LAYOUTS]
    known = {item["code"]: item for item in COVER_LAYOUTS}
    selected: list[dict] = []
    for code in codes:
        item = known.get(code)
        if item is None:
            raise validation_error(f"未知的封面档位：{code}")
        if all(existing["code"] != code for existing in selected):
            selected.append(dict(item))
    return selected


def latest_outputs(db: Session, project_id: UUID) -> dict[int, Any]:
    """每集取最新一条成片：封面只从最新成片取画面，旧版成片不参与宣传物料。"""
    latest: dict[int, Any] = {}
    for row in delivery_repo.list_outputs(db, project_id):
        latest.setdefault(row.episode_number, row)
    return latest


def _pick_output(outputs: dict[int, Any], *, scope: str, episode_number: int | None) -> Any:
    if not outputs:
        raise AppError(
            "该项目还没有成片，先渲染成片再生成封面",
            code=ErrorCode.COVER_SOURCE_MISSING,
            status_code=409,
            details={"scope": scope, "episode": episode_number},
        )
    if scope == COVER_SCOPE_EPISODE:
        if not episode_number:
            raise validation_error("按集生成封面必须指定集号")
        output = outputs.get(int(episode_number))
        if output is None:
            raise AppError(
                "该集还没有成片，先渲染成片再生成封面",
                code=ErrorCode.COVER_SOURCE_MISSING,
                status_code=409,
                details={"episode": episode_number},
            )
        return output
    return outputs[min(outputs)]


def _cover_key(project: Any, name_part: str, layout_code: str, token: str) -> str:
    """封面存储键按项目、集号、档位与源成片校验和固定：换版出图不会覆盖旧封面。"""
    digest = (token or "none")[:8]
    return f"{COVER_PREFIX}/{project.id}/{name_part}-{layout_code}-{digest}.png"


def _caption(
    project: Any, output: Any, *, scope: str, episode_count: int
) -> tuple[str, str]:
    """封面文字只用剧名与集号：宣传物料上的文字要能被接收方一眼对上集。"""
    title = str(project.title or project.code)
    if scope == COVER_SCOPE_EPISODE:
        return f"第 {output.episode_number} 集", title
    return title, f"全 {episode_count} 集"


def _parse_name(name: str) -> tuple[str, int | None]:
    """从文件名还原用途：按集封面带集号，整剧封面记项目级，页面据此分开铺开。"""
    head = name.split("-", 1)[0]
    if head.startswith("ep") and head[2:].isdigit():
        return COVER_SCOPE_EPISODE, int(head[2:])
    return COVER_SCOPE_PROJECT, None


def list_covers(db: Session, project: Any) -> list[dict]:
    """按存储前缀取本项目已生成的封面：同一张图不会因为重复点击而出现多条。"""
    prefix = f"{COVER_PREFIX}/{project.id}/"
    rows = db.scalars(
        select(MediaAsset)
        .where(MediaAsset.project_id == project.id, MediaAsset.storage_key.like(f"{prefix}%"))
        .order_by(MediaAsset.created_at.desc())
    ).all()
    items: list[dict] = []
    for row in rows:
        name = row.storage_key.rsplit("/", 1)[-1]
        layout = next(
            (item for item in COVER_LAYOUTS if f"-{item['code']}-" in name), None
        )
        scope, episode = _parse_name(name)
        items.append(
            {
                "asset": row.code,
                "asset_id": str(row.id),
                "title": row.title,
                "layout_code": layout["code"] if layout else "",
                "label": layout["label"] if layout else "",
                "scope": scope,
                "episode": episode,
                "width": row.width or 0,
                "height": row.height or 0,
                "size_bytes": row.size_bytes or 0,
                "storage_key": row.storage_key,
                "at": row.created_at.isoformat() if row.created_at else "",
            }
        )
    return items


def generate(
    db: Session,
    *,
    project: Any,
    scope: str,
    episode_number: int | None,
    layout_codes: list[str] | None,
    actor_user_id: UUID,
) -> dict:
    """生成一组封面：已存在的档位直接复用，缺失档位从最新成片抽帧补齐。"""
    outputs = latest_outputs(db, project.id)
    output = _pick_output(outputs, scope=scope, episode_number=episode_number)
    asset = output.asset
    if asset is None:
        raise AppError(
            "成片缺少素材记录，先重新出片",
            code=ErrorCode.COVER_SOURCE_MISSING,
            status_code=409,
            details={"episode": output.episode_number},
        )
    source = storage.resolve(asset.storage_key)
    if not source.is_file():
        raise AppError(
            "成片文件不在存储中，无法抽帧出封面",
            code="ASSET_FILE_MISSING",
            status_code=409,
            details={"storage_key": asset.storage_key},
        )
    probed = media.probe(source)
    duration_ms = int(probed.get("duration_ms") or 0)
    # 抽帧点取成片两成处的画面，避开片头黑场；成片过短时退到片尾之前。
    at_ms = min(max(int(duration_ms * 0.2), 300), 5000)
    if duration_ms > 0:
        at_ms = min(at_ms, max(duration_ms - 200, 0))

    layouts = plan_layouts(layout_codes)
    existing = {item["layout_code"]: item for item in list_covers(db, project)}
    name_part = (
        f"ep{int(output.episode_number):02d}" if scope == COVER_SCOPE_EPISODE else "project"
    )
    title, subtitle = _caption(
        project, output, scope=scope, episode_count=len(outputs)
    )
    items: list[dict] = []
    for layout in layouts:
        key = _cover_key(project, name_part, layout["code"], asset.checksum or "")
        known = existing.get(layout["code"])
        if known is not None and known["storage_key"] == key:
            items.append({**known, "text_rendered": True, "status": "existing"})
            continue
        target = storage.resolve(key)
        cover_probe = media.render_cover_image(
            source,
            target,
            width=int(layout["width"]),
            height=int(layout["height"]),
            at_ms=at_ms,
            title=title,
            subtitle=subtitle,
        )
        size_bytes = target.stat().st_size
        checksum = storage.checksum_of(target.read_bytes())
        cover_asset = assets_service.ensure_generated_asset(
            db,
            project=project,
            storage_key=key,
            mime_type="image/png",
            size_bytes=size_bytes,
            checksum=checksum,
            label=f"{title}{layout['label']}",
            actor_user_id=actor_user_id,
            episode_number=output.episode_number if scope == COVER_SCOPE_EPISODE else None,
        )
        items.append(
            {
                "asset": cover_asset.code,
                "asset_id": str(cover_asset.id),
                "title": cover_asset.title,
                "layout_code": layout["code"],
                "label": layout["label"],
                "scope": scope,
                "episode": output.episode_number if scope == COVER_SCOPE_EPISODE else None,
                "width": int(cover_probe.get("width") or layout["width"]),
                "height": int(cover_probe.get("height") or layout["height"]),
                "size_bytes": size_bytes,
                "storage_key": key,
                "checksum": checksum,
                "text_rendered": bool(cover_probe.get("text_rendered")),
                "status": "created",
            }
        )
    created = sum(1 for item in items if item["status"] == "created")
    font_hint = (
        ""
        if all(item.get("text_rendered") for item in items)
        else "未找到中文字体，封面仅保留画面与压暗条"
    )
    return {
        "scope": scope,
        "episode": output.episode_number,
        "source_asset": asset.code,
        "source_duration_ms": duration_ms,
        "frame_at_ms": at_ms,
        "title": title,
        "subtitle": subtitle,
        "created": created,
        "reused": len(items) - created,
        "items": items,
        "font_hint": font_hint,
        "summary": f"共 {len(items)} 张，新生成 {created} 张，复用 {len(items) - created} 张",
    }


def covers_for_delivery(db: Session, project: Any) -> list[dict]:
    """交付包要挂的封面：本项目全部封面图，按用途排序，供打包时随包附带。"""
    items = list_covers(db, project)
    order = {item["code"]: index for index, item in enumerate(COVER_LAYOUTS)}
    items.sort(key=lambda item: order.get(item["layout_code"], 9))
    return items
