"""剧本正文段落的整理口径：场次概述与对白按场内顺序铺成段落序列。

迁移脚本与后续读写接口共用同一套整理规则，避免「迁移时一个顺序、编辑时另一个顺序」。
段落类型取自 ``creation.models.SCRIPT_BLOCK_TYPES``，本模块只用到其中两种。
"""

BLOCK_ACTION = "动作"
BLOCK_DIALOGUE = "对白"


def legacy_block_rows(scenes: list[dict], dialogues: list[dict]) -> list[dict]:
    """把存量场次与对白整理成段落序列。

    ``scenes`` 每项含 ``id``、``scene_number``、``summary``；``dialogues`` 每项含
    ``script_scene_id``、``order_number``、``character_name``、``content``。
    场次概述作为该场第一条「动作」段落，其余「对白」按场内序号排列；概述为空不留空段。
    段落编号在整版正文内连续，跨场不重置。
    """
    by_scene: dict[str, list[dict]] = {}
    for row in dialogues:
        by_scene.setdefault(str(row["script_scene_id"]), []).append(row)

    rows: list[dict] = []
    number = 0
    for scene in sorted(scenes, key=lambda item: int(item["scene_number"])):
        scene_id = str(scene["id"])
        summary = str(scene.get("summary") or "").strip()
        if summary:
            number += 1
            rows.append(
                {
                    "script_scene_id": scene_id,
                    "block_number": number,
                    "block_type": BLOCK_ACTION,
                    "speaker": "",
                    "content": summary,
                    "note": "",
                }
            )
        for dialogue in sorted(
            by_scene.get(scene_id, []), key=lambda item: int(item["order_number"])
        ):
            number += 1
            rows.append(
                {
                    "script_scene_id": scene_id,
                    "block_number": number,
                    "block_type": BLOCK_DIALOGUE,
                    "speaker": str(dialogue["character_name"]),
                    "content": str(dialogue["content"]),
                    "note": "",
                }
            )
    return rows


def render_blocks_text(blocks: list, scenes: dict) -> str:
    """段落渲染成整篇纯文本：版本行上的正文快照，导出与旧读取方据此仍可取全文。

    ``blocks`` 可以是段落行对象，也可以是迁移时的字典行，两者都按同样格式落到文本：
    换场先写场头，对白写作「人物：台词」，旁白加前缀，转场加方括号。
    """

    def _field(row, name: str):
        return row.get(name) if isinstance(row, dict) else getattr(row, name, None)

    lines: list[str] = []
    current = None
    for block in blocks:
        scene_id = _field(block, "script_scene_id")
        scene = scenes.get(scene_id) if scene_id else None
        if scene is not None and scene_id != current:
            current = scene_id
            number = scene.get("scene_number") if isinstance(scene, dict) else scene.scene_number
            location = scene.get("location") if isinstance(scene, dict) else scene.location
            time_of_day = (
                scene.get("time_of_day") if isinstance(scene, dict) else scene.time_of_day
            )
            lines.append(f"第 {number} 场 {location} {time_of_day}".strip())
        block_type = _field(block, "block_type")
        content = _field(block, "content") or ""
        speaker = _field(block, "speaker") or ""
        if block_type == BLOCK_DIALOGUE:
            lines.append(f"{speaker}：{content}" if speaker else content)
        elif block_type == "旁白":
            lines.append(f"旁白：{content}")
        elif block_type == "转场":
            lines.append(f"【{content}】")
        else:
            lines.append(content)
    return "\n".join(lines)
