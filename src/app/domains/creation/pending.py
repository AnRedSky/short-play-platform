"""S3·SCR-18：提交审核前的待处理项清单。

审核前要能一眼看出正文哪里还欠东西：谁在说话没写清、哪一场整段空白、整集念下来会不会超时。
清单项自带定位信息（第几场、第几段），前端据此直接跳到那一格改，不用翻整篇找。

时长口径按「字/秒」估算，常量集中在文件头部，产品口径变化时只改这一处：
对白与旁白按念白速度算，动作与说明按阅读速度算，均按字数向上取整到秒。
"""

from typing import Any

from sqlalchemy.orm import Session

from app.domains.creation import repository as creation_repo
from app.domains.creation.models import ScriptVersion

SPEECH_CHARS_PER_SECOND = 4.5
READING_CHARS_PER_SECOND = 6.0
EPISODE_SECONDS_LIMIT = 300

_SPEECH_TYPES = ("对白", "旁白")


def estimate_seconds(text: str, *, block_type: str) -> int:
    """按段落类型估算这一段的时长（秒），空段记 0。"""
    chars = len((text or "").strip())
    if chars == 0:
        return 0
    speed = SPEECH_CHARS_PER_SECOND if block_type in _SPEECH_TYPES else READING_CHARS_PER_SECOND
    return max(int(round(chars / speed)), 1)


def _block_item(
    row: Any,
    scenes: dict[Any, Any],
    *,
    code: str,
    title: str,
    detail: str,
) -> dict:
    scene = scenes.get(row.script_scene_id)
    return {
        "code": code,
        "level": "阻断",
        "title": title,
        "detail": detail,
        "target": {
            "kind": "block",
            "block_number": row.block_number,
            "block_id": str(row.id),
            "scene_number": scene.scene_number if scene is not None else None,
            "scene_id": str(scene.id) if scene is not None else None,
        },
    }


def collect_pending_items(db: Session, version: ScriptVersion) -> list[dict]:
    """汇总一版正文的待处理项：未绑定人物、空场次、超时长。"""
    scenes = {row.id: row for row in creation_repo.list_script_scenes(db, version.id)}
    blocks = creation_repo.list_script_blocks(db, version.id)
    # 段落可能仍挂在上一版的场次行上（场次行不随段落保存克隆），这些场次按「有内容」处理，
    # 否则每保存一次正文，整集都会被判成空场次。
    referenced = {row.script_scene_id for row in blocks if row.script_scene_id is not None}
    for scene in creation_repo.list_script_scenes_by_ids(db, referenced - set(scenes)):
        scenes[scene.id] = scene
    dialogues = creation_repo.list_dialogues_for_scenes(db, list(scenes)) if scenes else []
    blocks_by_scene: dict[Any, list[Any]] = {}
    for row in blocks:
        blocks_by_scene.setdefault(row.script_scene_id, []).append(row)

    items: list[dict] = []

    for row in blocks:
        if row.block_type == "对白" and not str(row.speaker or "").strip():
            items.append(
                _block_item(
                    row,
                    scenes,
                    code="DIALOGUE_WITHOUT_SPEAKER",
                    title="对白未绑定人物",
                    detail=f"第 {row.block_number} 段对白没有写说话人，配音与口型无从对齐",
                )
            )

    for row in dialogues:
        if not str(row.character_name or "").strip():
            scene = scenes.get(row.script_scene_id)
            items.append(
                {
                    "code": "DIALOGUE_WITHOUT_SPEAKER",
                    "level": "阻断",
                    "title": "对白未绑定人物",
                    "detail": (
                        f"第 {scene.scene_number} 场第 {row.order_number} 条对白没有说话人"
                        if scene is not None
                        else f"第 {row.order_number} 条对白没有说话人"
                    ),
                    "target": {
                        "kind": "dialogue",
                        "dialogue_id": str(row.id),
                        "scene_number": scene.scene_number if scene is not None else None,
                        "scene_id": str(scene.id) if scene is not None else None,
                    },
                }
            )

    for scene in scenes.values():
        scene_blocks = blocks_by_scene.get(scene.id, [])
        has_text = any(str(row.content or "").strip() for row in scene_blocks)
        has_dialogue = any(
            str(row.content or "").strip()
            for row in dialogues
            if row.script_scene_id == scene.id
        )
        if has_text or has_dialogue or str(scene.summary or "").strip():
            continue
        items.append(
            {
                "code": "EMPTY_SCENE",
                "level": "阻断",
                "title": "空场次",
                "detail": f"第 {scene.scene_number} 场没有任何正文内容",
                "target": {
                    "kind": "scene",
                    "scene_number": scene.scene_number,
                    "scene_id": str(scene.id),
                },
            }
        )

    estimated = sum(estimate_seconds(row.content, block_type=row.block_type) for row in blocks)
    if not blocks:
        estimated = estimate_seconds(version.content, block_type="动作")
    if estimated > EPISODE_SECONDS_LIMIT:
        items.append(
            {
                "code": "OVER_DURATION",
                "level": "阻断",
                "title": "整集超时长",
                "detail": (
                    f"整集正文预估 {estimated} 秒，超出单集上限 {EPISODE_SECONDS_LIMIT} 秒，"
                    "请删减或拆集"
                ),
                "target": {"kind": "version", "estimated_seconds": estimated},
            }
        )

    return items


def pending_summary(items: list[dict]) -> dict:
    """给列表接口用的计数：按类型分组，页面不用自己数。"""
    counts: dict[str, int] = {}
    for item in items:
        code = str(item.get("code", ""))
        counts[code] = counts.get(code, 0) + 1
    return {"total": len(items), "counts": counts, "blocking": len(items) > 0}
