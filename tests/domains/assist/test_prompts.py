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
    assert story_tasks == {"story_outline", "cast_bios", "story_breakdown", "story_events"}
    catalog = {row["task"]: row["stage"] for row in prompts.catalog()}
    assert catalog["story_outline"] == "story"
    assert catalog["cast_bios"] == "story"
    assert catalog["story_breakdown"] == "story"
    assert catalog["story_events"] == "story"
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


def test_story_prompt_keeps_existing_setting_instead_of_resetting():
    """已有故事方案时重新生成，最常见的坏结果是换题材：提示词必须先钉住原设定。"""
    text = prompts.TASK_SPECS["story_outline"].build_prompt(
        {
            "projectName": "旧邮局",
            "logline": "一个总替别人写信的女孩，收到了写给自己的旧信。",
            "synopsis": "顾沉在旧邮局替人代笔，直到一封写给自己的三十年前的信寄到。",
            "theme": "人在替别人说话时，才敢承认自己想要什么。",
            "castProfiles": [{"name": "顾沉", "identity": "代笔人", "goal": "找出写信人"}],
            "episodeNo": 1,
        }
    )
    assert "顾沉在旧邮局替人代笔" in text
    assert "代笔人" in text
    assert "不要更换题材" in text
    assert "另起一套人物" in text


def test_story_prompt_without_setting_asks_to_stay_on_given_cast():
    """没有题材与方案时也不能自由发挥：先按已有物推断，不要引入无关行业。"""
    text = prompts.TASK_SPECS["story_outline"].build_prompt(
        {"projectName": "空白项目", "characters": ["顾沉"], "episodeNo": 1}
    )
    assert "还没有故事方案" in text
    assert "不要引入与项目无关的行业背景" in text
    assert "不要更换题材" not in text


def test_cast_prompt_carries_identity_and_goal():
    """身份与目标必须进提示词，否则模型会给同名人物换一套职业。"""
    text = prompts.TASK_SPECS["cast_bios"].build_prompt(
        {
            "characters": ["顾沉"],
            "castProfiles": [
                {
                    "name": "顾沉",
                    "identity": "旧邮局代笔人",
                    "personality": "话少",
                    "goal": "找到写信人",
                }
            ],
        }
    )
    assert "身份旧邮局代笔人" in text
    assert "目标找到写信人" in text
    assert "不要改成另一个职业" in text


def test_scene_prompt_carries_other_scenes_of_episode():
    """同集其他场次要给标题与一句概述，避免模型跳场或把上一场重写一遍。"""
    text = prompts.TASK_SPECS["scene_blocks"].build_prompt(
        {
            "episodeNo": 2,
            "episodeScenes": [
                {"title": "第 1 场 邮局", "summary": "顾沉收到旧信"},
                {"title": "第 2 场 巷口", "summary": "林默追问写信人"},
            ],
        }
    )
    assert "第 1 场 邮局（顾沉收到旧信）" in text
    assert "第 2 场 巷口（林默追问写信人）" in text


def test_story_breakdown_splits_reference_plan_without_new_story():
    """拆分主线只做拆解：提示词必须钉住原方案，并覆盖四项字段。"""
    text = prompts.TASK_SPECS["story_breakdown"].build_prompt(
        {
            "projectName": "旧邮局",
            "logline": "一个总替别人写信的女孩，收到了写给自己的旧信。",
            "synopsis": "顾沉在旧邮局替人代笔，直到一封三十年前写给自己的信寄到。",
            "castProfiles": [{"name": "顾沉", "identity": "代笔人", "goal": "找出写信人"}],
            "episodeNo": 1,
        }
    )
    assert "background" in text and "mainline" in text and "conflict" in text and "ending" in text
    assert "不要另写一个新故事" in text
    assert "顾沉在旧邮局替人代笔" in text


def test_story_breakdown_flags_missing_plan():
    """还没有故事方案时，先说清缺什么，再让它按人物与灵感补，不另起故事。"""
    text = prompts.TASK_SPECS["story_breakdown"].build_prompt({"projectName": "空白"})
    assert "故事梗概" in text and "一句话故事" in text
    assert "不要凭空另起故事" in text


def test_parse_storyline_keeps_partial_fields_and_reports_gaps():
    text = '{"background":"九十年代旧邮局","mainline":"顾沉找写信人","conflict":"","ending":""}'
    data, warnings = prompts.TASK_SPECS["story_breakdown"].parse(text)
    assert data["background"] == "九十年代旧邮局"
    assert data["conflict"] == ""
    assert len(warnings) == 2
    assert any("核心冲突" in item for item in warnings)


def test_parse_storyline_reports_empty_output():
    data, warnings = prompts.TASK_SPECS["story_breakdown"].parse("只有一段话，没有 JSON。")
    assert data is None
    assert warnings and "只能查看原文" in warnings[0]


def test_catalog_exposes_story_breakdown_in_story_stage():
    rows = {row["task"]: row for row in prompts.catalog()}
    assert rows["story_breakdown"]["stage"] == "story"
    assert rows["story_breakdown"]["label"] == "拆分故事主线"


def test_story_events_prompt_keeps_backbone_and_existing_events():
    """生成事件要顺着已有主线和结局，并把已有事件列出来，避免重复生成同一批。"""
    text = prompts.TASK_SPECS["story_events"].build_prompt(
        {
            "projectName": "旧邮局",
            "mainline": "顾沉要找回三十年前寄信的人",
            "ending": "顾沉把最后一封信交给长大的自己",
            "events": ["顾沉收到旧信"],
            "castProfiles": [{"name": "顾沉", "identity": "代笔人", "goal": "找出写信人"}],
        }
    )
    assert "顾沉要找回三十年前寄信的人" in text
    assert "顾沉把最后一封信交给长大的自己" in text
    assert "顾沉收到旧信" in text
    assert '"events"' in text
    assert "不要写成分集大纲" in text


def test_story_events_prompt_flags_missing_backbone():
    text = prompts.TASK_SPECS["story_events"].build_prompt({"projectName": "空白"})
    assert "故事主线与结局方向" in text
    assert "故事方案" in text
    assert "不要另起一套故事" in text


def test_parse_events_strips_numbering_and_dedupes():
    data, warnings = prompts.TASK_SPECS["story_events"].parse(
        '{"events":["1. 顾沉收到旧信","2、顾沉认出字迹","顾沉认出字迹","(3) 顾沉决定回信"]}'
    )
    assert data["events"] == ["顾沉收到旧信", "顾沉认出字迹", "顾沉决定回信"]
    assert any("只给出 3 件" in item for item in warnings)


def test_parse_events_falls_back_to_plain_lines():
    data, warnings = prompts.TASK_SPECS["story_events"].parse(
        "顾沉收到旧信\n顾沉认出字迹\n顾沉决定回信\n写信人现身\n顾沉交出真相"
    )
    assert len(data["events"]) == 5
    assert warnings == []


def test_parse_events_caps_and_reports_single_item():
    rows = [f"第 {index} 件事件" for index in range(15)]
    quoted = ",".join(f'"{row}"' for row in rows)
    data, warnings = prompts.TASK_SPECS["story_events"].parse(f'{{"events":[{quoted}]}}')
    assert len(data["events"]) == prompts.MAX_EVENTS
    single, single_warnings = prompts.TASK_SPECS["story_events"].parse(
        '{"events":["顾沉收到旧信"]}'
    )
    assert single["events"] == ["顾沉收到旧信"]
    assert any("因果链" in item for item in single_warnings)


def test_parse_events_reports_unusable_output():
    data, warnings = prompts.TASK_SPECS["story_events"].parse("这一段没有事件。")
    assert data is None
    assert "只能查看原文" in warnings[0]


def test_context_warns_old_scenes_must_not_override_story_plan():
    """旧场次只用来避免重复：人物与题材以故事方案为准，不把旧稿设定带回新故事。"""
    text = prompts.TASK_SPECS["scene_blocks"].build_prompt(
        {
            "projectName": "旧邮局",
            "logline": "顾沉要找三十年前寄信的人",
            "episodeScenes": [{"title": "第 1 场 阁楼", "summary": "金光上人出场"}],
        }
    )
    assert "阁楼" in text
    assert "若其中的人物、题材与上面的故事方案不一致" in text
