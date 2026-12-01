"""剧本正文结构的存量搬迁与逐集对账。

迁移脚本只在升级瞬间跑一次；历史库导入、旧数据补录之后仍会有版本没有段落，所以这里
提供可重复执行的补齐口径，并给出逐集对账明细，让「迁移后内容一致」可被第三方复算。
旧结构（场次、对白、纯文本原文）在回退时原样保留，不因新表建立而丢失。
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.creation.models import (
    Episode,
    Script,
    ScriptBlock,
    ScriptDialogue,
    ScriptScene,
    ScriptVersion,
)
from app.domains.creation.script_body import legacy_block_rows, render_blocks_text
from app.domains.projects.models import Project


def _legacy_rows(db: Session, version_id: UUID) -> tuple[list[dict], list[dict]]:
    scenes = [
        {
            "id": str(scene.id),
            "scene_number": scene.scene_number,
            "location": scene.location,
            "time_of_day": scene.time_of_day,
            "summary": scene.summary,
        }
        for scene in db.scalars(
            select(ScriptScene)
            .where(ScriptScene.script_version_id == version_id)
            .order_by(ScriptScene.scene_number)
        ).all()
    ]
    scene_ids = [UUID(scene["id"]) for scene in scenes]
    dialogues: list[dict] = []
    if scene_ids:
        dialogues = [
            {
                "script_scene_id": str(row.script_scene_id),
                "order_number": row.order_number,
                "character_name": row.character_name,
                "content": row.content,
            }
            for row in db.scalars(
                select(ScriptDialogue)
                .where(ScriptDialogue.script_scene_id.in_(scene_ids))
                .order_by(ScriptDialogue.script_scene_id, ScriptDialogue.order_number)
            ).all()
        ]
    return scenes, dialogues


def _version_query(project_id: UUID | None):
    query = (
        select(ScriptVersion, Script, Episode, Project)
        .join(Script, Script.id == ScriptVersion.script_id)
        .join(Episode, Episode.id == Script.episode_id)
        .join(Project, Project.id == Episode.project_id)
        .order_by(Episode.episode_number, ScriptVersion.version_number)
    )
    if project_id is not None:
        query = query.where(Episode.project_id == project_id)
    return query


def backfill_missing_blocks(db: Session, *, project_id: UUID | None = None) -> dict:
    """给还没有段落的版本按存量场次与对白补齐段落，可重复执行。

    已有段落的版本一律跳过，不动用户在正文工作台里改过的内容；既没场次也没对白的版本
    同样跳过，不制造空段落。返回本次补了几版、几段、跳过几版，便于运维复核。
    """
    versions = db.execute(_version_query(project_id)).all()
    has_blocks = set(db.scalars(select(ScriptBlock.script_version_id).distinct()).all())
    moved = blocks = skipped = 0
    for version, _script, _episode, _project in versions:
        if version.id in has_blocks:
            skipped += 1
            continue
        scenes, dialogues = _legacy_rows(db, version.id)
        rows = legacy_block_rows(scenes, dialogues)
        if not rows:
            skipped += 1
            continue
        scene_map = {UUID(scene["id"]): scene for scene in scenes}
        created: list[ScriptBlock] = []
        for row in rows:
            block = ScriptBlock(
                script_version_id=version.id,
                script_scene_id=UUID(row["script_scene_id"]),
                block_number=row["block_number"],
                block_type=row["block_type"],
                speaker=row["speaker"],
                content=row["content"],
                note=row["note"],
            )
            db.add(block)
            created.append(block)
        db.flush()
        version.content = render_blocks_text(created, scene_map)
        moved += 1
        blocks += len(created)
    db.flush()
    return {"versions": moved, "blocks": blocks, "skipped": skipped}


def compare_versions(db: Session, *, project_id: UUID | None = None) -> list[dict]:
    """逐集对账：存量场次与对白应能逐段还原成段落，返回每版的一致性与差异说明。"""
    versions = db.execute(_version_query(project_id)).all()
    by_version: dict[UUID, list[ScriptBlock]] = {}
    for block in db.scalars(select(ScriptBlock).order_by(ScriptBlock.block_number)).all():
        by_version.setdefault(block.script_version_id, []).append(block)

    report: list[dict] = []
    for version, _script, episode, project in versions:
        scenes, dialogues = _legacy_rows(db, version.id)
        expected = legacy_block_rows(scenes, dialogues)
        actual = by_version.get(version.id, [])
        note = ""
        if not expected and not actual:
            note = "无存量正文，也无需迁移"
            matched = True
        elif not expected and actual:
            note = "版本只有新写段落，无存量正文可对账"
            matched = True
        elif len(expected) != len(actual):
            matched = False
            note = f"段落数不符：应迁 {len(expected)} 段，实有 {len(actual)} 段"
            if not actual:
                note = f"尚未搬迁：应迁 {len(expected)} 段，实有 0 段"
        else:
            matched = True
            for index, (want, have) in enumerate(zip(expected, actual, strict=True), start=1):
                same_scene = str(have.script_scene_id) == want["script_scene_id"]
                same = (
                    same_scene
                    and want["block_type"] == have.block_type
                    and want["speaker"] == have.speaker
                    and want["content"] == have.content
                )
                if not same:
                    matched = False
                    note = (
                        f"第 {index} 段与存量不一致："
                        f"期望「{want['content']}」实为「{have.content}」"
                    )
                    break
        report.append(
            {
                "project": project.code,
                "episode": episode.episode_number,
                "version": version.version_number,
                "legacyBlocks": len(expected),
                "blocks": len(actual),
                "matched": matched,
                "note": note,
            }
        )
    return report
