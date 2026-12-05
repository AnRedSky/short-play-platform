"""提示词与回执解析：模型输出的容错口径。"""

from app.domains.assist import prompts


def test_parse_blocks_accepts_fenced_json_and_normalizes_types():
    text = """
好的，下面是本场内容：
```json
{"blocks":[
  {"type":"action","speaker":"","text":"雨点砸在邮局的铁皮雨棚上。"},
  {"type":"dialogue","speaker":"顾沉","text":"这封信，没有字。"},
  {"type":"括号提示","speaker":"","text":"他抬头看向门口。"}
]}
```
"""
    data, warnings = prompts.TASK_SPECS["scene_blocks"].parse(text)
    assert data is not None
    blocks = data["blocks"]
    assert blocks[0]["type"] == "action"
    assert blocks[1]["speaker"] == "顾沉"
    # 不认识的类型按动作处理并提醒，不整段丢掉
    assert blocks[2]["type"] == "action"
    assert warnings and "括号提示" in warnings[0]


def test_parse_blocks_reports_plain_text_as_unstructured():
    data, warnings = prompts.TASK_SPECS["scene_blocks"].parse("这一段是纯文本，没有 JSON。")
    assert data is None
    assert warnings and "只能查看原文" in warnings[0]


def test_parse_blocks_skips_empty_text():
    data, _ = prompts.TASK_SPECS["scene_blocks"].parse(
        '{"blocks":[{"type":"action","text":"   "},{"type":"action","text":"门开了。"}]}'
    )
    assert data is not None
    assert len(data["blocks"]) == 1


def test_parse_scenes_caps_count_and_fills_defaults():
    rows = ",".join(
        f'{{"title":"第 {index} 场","summary":"发生了一件事"}}' for index in range(1, 16)
    )
    data, warnings = prompts.TASK_SPECS["scene_structure"].parse(f'{{"scenes":[{rows}]}}')
    assert data is not None
    scenes = data["scenes"]
    assert len(scenes) == prompts.MAX_SCENES
    assert scenes[0]["space"] == "内景"
    assert scenes[0]["location"] == "地点待定"
    assert any("已截断" in item for item in warnings)


def test_parse_outline_requires_summary_or_beats():
    empty, warnings = prompts.TASK_SPECS["episode_outline"].parse('{"summary":"","beats":[]}')
    assert empty is None
    assert warnings

    data, _ = prompts.TASK_SPECS["episode_outline"].parse(
        '{"summary":"顾沉收到一封无字信。","beats":["收到信","追出门","遇见寄信人"]}'
    )
    assert data is not None
    assert len(data["beats"]) == 3


def test_prompt_carries_scene_context_and_json_contract():
    text = prompts.TASK_SPECS["scene_blocks"].build_prompt(
        {
            "projectName": "零城来信",
            "episodeNo": 3,
            "sceneGoal": "揭开旧案",
            "existingText": "前一段",
        }
    )
    assert "零城来信" in text
    assert "揭开旧案" in text
    assert "前一段" in text
    assert '"blocks"' in text


def test_parse_blocks_salvages_complete_items_from_truncated_output():
    """输出在最后一个块里被截断：前面完整的块仍应可用，并明确告知输出不完整。"""
    text = (
        '{"blocks":[{"type":"action","text":"门开了。"},'
        '{"type":"dialogue","speaker":"顾沉","text":"谁在外面？"},'
        '{"type":"action","text":"他抬手推开'
    )
    data, warnings = prompts.TASK_SPECS["scene_blocks"].parse(text)
    assert data is not None
    assert [block["text"] for block in data["blocks"]] == ["门开了。", "谁在外面？"]
    assert any("不完整" in item for item in warnings)


def test_parse_blocks_merges_split_json_objects():
    """小模型常把一场戏拆成多段 JSON 依次吐出，合并后不应降级成纯文本。"""
    text = (
        '{"blocks":[{"type":"action","text":"门开了。"}]}\n'
        '{"blocks":[{"type":"dialogue","speaker":"顾沉","text":"谁在外面？"}]}'
    )
    data, warnings = prompts.TASK_SPECS["scene_blocks"].parse(text)
    assert warnings == []
    assert [block["text"] for block in data["blocks"]] == ["门开了。", "谁在外面？"]
    assert data["blocks"][1]["speaker"] == "顾沉"


def test_parse_blocks_ignores_broken_fragment_before_valid_object():
    text = (
        '{"blocks":[{"type":"action","text":"半截输出"}\n'
        '{"blocks":[{"type":"action","text":"完整一段。"}]}'
    )
    data, warnings = prompts.TASK_SPECS["scene_blocks"].parse(text)
    assert data is not None
    assert [block["text"] for block in data["blocks"]] == ["完整一段。"]


def test_story_tasks_are_declared_under_story_stage():
    story_tasks = {code for code, spec in prompts.TASK_SPECS.items() if spec.stage == "story"}
    assert story_tasks == {"story_outline", "cast_bios"}
    catalog = {row["task"]: row["stage"] for row in prompts.catalog()}
    assert catalog["story_outline"] == "story"
    assert catalog["cast_bios"] == "story"
    assert catalog["scene_blocks"] == "script"


def test_parse_story_keeps_three_fields():
    data, warnings = prompts.TASK_SPECS["story_outline"].parse(
        '{"logline":"一封无字信让邮差回到零城。","synopsis":"顾沉追查旧案。","theme":"旧账总要有人还。"}'
    )
    assert warnings == []
    assert data == {
        "logline": "一封无字信让邮差回到零城。",
        "synopsis": "顾沉追查旧案。",
        "theme": "旧账总要有人还。",
    }


def test_parse_story_rejects_payload_without_any_field():
    payload = '{"logline":"","synopsis":"","theme":""}'
    data, warnings = prompts.TASK_SPECS["story_outline"].parse(payload)
    assert data is None
    assert warnings and "只能查看原文" in warnings[0]


def test_parse_cast_drops_nameless_rows_and_caps_count():
    rows = ",".join(
        f'{{"name":"人物{index}","identity":"配角","personality":"急","goal":"查明真相"}}'
        for index in range(1, 20)
    )
    data, warnings = prompts.TASK_SPECS["cast_bios"].parse(f'{{"characters":[{rows}]}}')
    assert warnings == []
    assert len(data["characters"]) == prompts.MAX_CHARACTERS

    nameless = '{"characters":[{"identity":"没有名字"}]}'
    empty, warnings = prompts.TASK_SPECS["cast_bios"].parse(nameless)
    assert empty is None
    assert warnings


def test_cast_prompt_lists_existing_names():
    text = prompts.TASK_SPECS["cast_bios"].build_prompt({"characters": ["顾沉", "林默"]})
    assert "顾沉、林默" in text
    assert '"characters"' in text
