"""按钮任务与提示词：每个任务只讲一件事，并要求模型只回一段可解析的 JSON。

放在这里而不散在路由里，是为了让「页面按钮 — 提示词 — 回执结构」三处能一眼对齐：
新增一个按钮，就是在这里加一条 ``TASK_SPECS``，其余层不需要分支。
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

BLOCK_TYPES = {"action", "dialogue", "behavior", "narration", "transition"}
MAX_BLOCKS = 40
MAX_SCENES = 12
MAX_CHARACTERS = 12
MAX_EVENTS = 10
MAX_RELATIONS = 10
MIN_EPISODES = 6
MAX_EPISODES = 120
MIN_SECONDS = 15
MAX_SECONDS = 600
MIN_PLAN_EPISODES = 3
MAX_PLAN_EPISODES = 8


@dataclass(frozen=True)
class TaskSpec:
    code: str
    label: str
    hint: str
    build_prompt: Callable[[dict], str]
    parse: Callable[[str], tuple[dict | None, list[str]]]
    max_tokens: int = 1200
    # 按钮归属哪个阶段：面板按当前阶段取按钮，不把剧本动作塞进故事页。
    stage: str = "script"


def _line(label: str, value: object, *, fallback: str = "未提供", limit: int = 0) -> str:
    text = str(value or "").strip()
    if limit and len(text) > limit:
        text = text[:limit] + "…"
    return f"{label}：{text or fallback}"


def _cast_digest(payload: dict) -> str:
    """人物不能只给名字：身份与目标才决定他们在这场戏里怎么选。

    页面能拿到完整设定就按「姓名｜身份｜性格｜目标」拼；拿不到就退回名单写法，
    保持旧提示词的行为不变。
    """
    rows = payload.get("castProfiles") or []
    parts: list[str] = []
    if isinstance(rows, list):
        for row in rows[:6]:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or "").strip()
            if not name:
                continue
            bits = [name]
            for key, tag in (("identity", "身份"), ("personality", "性格"), ("goal", "目标")):
                value = str(row.get(key) or "").strip()
                if value:
                    bits.append(f"{tag}{value[:36]}")
            parts.append("｜".join(bits))
    if parts:
        return "；".join(parts)
    return "、".join(
        str(item).strip() for item in payload.get("characters") or [] if str(item).strip()
    )


def _scene_digest(payload: dict) -> str:
    """本集其他场次只给标题与一句概述：够用来避免跳场与重复，又不会撑爆上下文。"""
    rows = payload.get("episodeScenes") or []
    parts: list[str] = []
    if isinstance(rows, list):
        for row in rows[:4]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or "").strip()
            if not title:
                continue
            summary = str(row.get("summary") or "").strip()[:40]
            parts.append(f"{title}（{summary}）" if summary else title)
    return "；".join(parts)


def _context_lines(payload: dict) -> list[str]:
    return [
        _line("项目", payload.get("projectName"), fallback="当前短剧项目"),
        _line("类型", payload.get("genre")),
        _line("风格", payload.get("style")),
        _line("一句话灵感", payload.get("premise"), limit=200),
        _line("一句话故事", payload.get("logline")),
        _line("故事梗概", payload.get("synopsis"), limit=300),
        _line("主题", payload.get("theme"), limit=80),
        _line("主要人物", _cast_digest(payload)),
        _line("本集已有场次", _scene_digest(payload)),
        # 旧稿里的人物与题材常与新方案不一致，只拿来避免重复，不能把旧设定带回新故事。
        (
            "注意：本集已有场次可能是旧稿，只用来避免重复写同一场；"
            "若其中的人物、题材与上面的故事方案不一致，一律以故事方案为准，不要沿用旧设定。"
        ),
        _line("第几集", payload.get("episodeNo")),
        _line("本集标题", payload.get("episodeTitle")),
        _line("本集目标", payload.get("episodeGoal")),
        _line("本集钩子", payload.get("episodeHook")),
    ]


def _scene_line(payload: dict) -> str:
    return (
        f"本场信息：{payload.get('sceneTitle') or '未命名'}｜"
        f"{payload.get('sceneSpace') or '内外景未定'}｜"
        f"{payload.get('sceneLocation') or '地点未定'}｜"
        f"{payload.get('sceneTime') or '时间未定'}；"
        f"场面目标：{payload.get('sceneGoal') or '未提供'}"
    )


_DECODER = json.JSONDecoder()


def _iter_json_objects(raw: str) -> list[dict]:
    """按出现顺序取出所有顶层 JSON 对象，解析不了的位置跳过继续找下一个。"""
    items: list[dict] = []
    index = raw.find("{")
    while index >= 0:
        try:
            value, end = _DECODER.raw_decode(raw, index)
        except ValueError:
            index = raw.find("{", index + 1)
            continue
        if isinstance(value, dict):
            items.append(value)
        index = raw.find("{", max(end, index + 1))
    return items


def _extract_json(text: str) -> dict | None:
    """从模型输出里取 JSON：容忍代码围栏、前后解释文字，以及被拆成多段的对象。

    小模型经常把一场戏写成好几段 ``{"blocks":[...]}`` 依次吐出来。只取第一段会让整次
    生成降级成「只能看原文」，所以这里把各段的数组字段按序拼起来。
    """
    raw = (text or "").strip()
    if not raw:
        return None
    if raw.startswith("```"):
        lines = [line for line in raw.splitlines() if not line.strip().startswith("```")]
        raw = "\n".join(lines).strip()
    payloads = _iter_json_objects(raw)
    if not payloads:
        return None
    if len(payloads) == 1:
        return payloads[0]
    merged: dict = {}
    for payload in payloads:
        for key, value in payload.items():
            if isinstance(value, list):
                bucket = merged.get(key)
                merged[key] = [*(bucket if isinstance(bucket, list) else []), *value]
            elif not merged.get(key):
                merged[key] = value
    return merged


def _clean_text(value: object, *, limit: int = 400) -> str:
    return str(value or "").strip()[:limit]


def _parse_blocks(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    warnings: list[str] = []
    rows = payload.get("blocks")
    if not isinstance(rows, list) or not rows:
        # 输出被输出上限截断时，最后一段 JSON 往往闭不上；前面完整的块仍然可用，
        # 直接从原文里把带 text 的对象捡回来，比整场降级成「只能看原文」有用得多。
        rows = [
            item
            for item in _iter_json_objects(text)
            if isinstance(item.get("text"), str) and item.get("text").strip()
        ]
        if not rows:
            return None, ["模型返回里没有 blocks 数组，本次只能查看原文"]
        warnings.append("模型输出不完整，已从完整片段里拼出可用内容")
    blocks: list[dict] = []
    for row in rows[:MAX_BLOCKS]:
        if not isinstance(row, dict):
            continue
        body = _clean_text(row.get("text"))
        if not body:
            continue
        kind = str(row.get("type") or "").strip().lower()
        if kind not in BLOCK_TYPES:
            if kind:
                warnings.append(f"忽略了无法识别的块类型「{kind}」")
            kind = "action"
        speaker = _clean_text(row.get("speaker"), limit=40) if kind == "dialogue" else ""
        blocks.append({"type": kind, "speaker": speaker, "text": body})
    if not blocks:
        return None, ["模型返回的内容块为空，本次只能查看原文"]
    if len(rows) > MAX_BLOCKS:
        warnings.append(f"块数超过 {MAX_BLOCKS} 条，已截断")
    return {"blocks": blocks}, warnings


def _parse_scenes(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    rows = payload.get("scenes")
    if not isinstance(rows, list) or not rows:
        return None, ["模型返回里没有 scenes 数组，本次只能查看原文"]
    scenes: list[dict] = []
    for index, row in enumerate(rows[:MAX_SCENES], start=1):
        if not isinstance(row, dict):
            continue
        summary = _clean_text(row.get("summary") or row.get("goal"), limit=600)
        title = _clean_text(row.get("title"), limit=60) or f"第 {index} 场"
        scenes.append(
            {
                "title": title,
                "summary": summary,
                "space": _clean_text(row.get("space"), limit=20) or "内景",
                "location": _clean_text(row.get("location"), limit=40) or "地点待定",
                "time": _clean_text(row.get("time"), limit=20) or "夜",
                "chars": [
                    _clean_text(item, limit=20)
                    for item in (row.get("chars") or [])
                    if _clean_text(item, limit=20)
                ][:10],
            }
        )
    if not scenes:
        return None, ["模型返回的场次为空，本次只能查看原文"]
    warnings: list[str] = []
    if len(rows) > MAX_SCENES:
        warnings.append(f"场次超过 {MAX_SCENES} 场，已截断")
    return {"scenes": scenes}, warnings


def _parse_outline(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    summary = _clean_text(payload.get("summary"), limit=1200)
    beats = [
        _clean_text(item, limit=200)
        for item in (payload.get("beats") or [])
        if _clean_text(item, limit=200)
    ][:12]
    if not summary and not beats:
        return None, ["模型返回里既没有 summary 也没有 beats，本次只能查看原文"]
    return {"summary": summary, "beats": beats}, []


_BLOCKS_FORMAT = (
    '只输出一个 JSON 对象，形如 {"blocks":[{"type":"action","speaker":"","text":"…"}]}。'
    "type 只能取 action（动作与环境描写，speaker 留空）、dialogue（人物对白，speaker 写人物名）、"
    "behavior（人物行为，speaker 写人物名）、narration（旁白）、transition（转场说明）。"
    "不要输出 JSON 以外的任何文字，不要写解释、不要用代码围栏。"
)


def _scene_blocks_prompt(payload: dict) -> str:
    existing = str(payload.get("existingText") or "").strip()
    lines = [
        "你是短剧编剧，请按给定信息写出这一场的正文。",
        *_context_lines(payload),
        _scene_line(payload),
        _line("用户的额外要求", payload.get("instruction")),
    ]
    if existing:
        lines.append("这一场已有内容（续写要与它自然衔接，不要重复已有句子）：\n" + existing[:2000])
    lines.append(_BLOCKS_FORMAT)
    lines.append("篇幅控制：4 到 12 个块，对白要短，动作只写镜头看得见的东西。")
    return "\n".join(lines)


def _continue_scene_prompt(payload: dict) -> str:
    existing = str(payload.get("existingText") or "").strip()
    lines = [
        "你是短剧编剧，请顺着这一场已有内容往下续写，只写新增部分。",
        *_context_lines(payload),
        _scene_line(payload),
        _line("用户的额外要求", payload.get("instruction")),
        "已有内容：\n" + (existing[:2000] or "（本场还没有内容，请从开场写起）"),
    ]
    lines.append(_BLOCKS_FORMAT)
    lines.append("篇幅控制：3 到 8 个块，承接已有结尾的情绪与悬念，不要重述前文。")
    return "\n".join(lines)


def _scene_structure_prompt(payload: dict) -> str:
    lines = [
        "你是短剧编剧，请把这一集拆成场次清单。",
        *_context_lines(payload),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"scenes":[{"title":"场次名","summary":"这一场发生什么",'
            '"space":"内景/外景","location":"地点","time":"日/夜/黄昏","chars":["人物名"],'
            '"goal":"场面目标"}]}。'
        ),
        "不要输出 JSON 以外的任何文字。篇幅控制：3 到 8 场，按时间顺序推进，每场只写一个冲突。",
    ]
    return "\n".join(lines)


def _episode_outline_prompt(payload: dict) -> str:
    lines = [
        "你是短剧编剧，请写出这一集的分集概述与节拍。",
        *_context_lines(payload),
        _line("用户的额外要求", payload.get("instruction")),
        '只输出一个 JSON 对象，形如 {"summary":"本集概述","beats":["节拍一","节拍二"]}。',
        "不要输出 JSON 以外的任何文字。概述 120 字以内，节拍 4 到 8 条，每条一句话。",
    ]
    return "\n".join(lines)


def _polish_prompt(payload: dict) -> str:
    lines = [
        "你是短剧编剧，请在保留情节与人物关系的前提下打磨这一场正文：对白更口语，动作更具体。",
        *_context_lines(payload),
        _scene_line(payload),
        _line("用户的额外要求", payload.get("instruction")),
        "待打磨的正文：\n" + str(payload.get("existingText") or "").strip()[:2400],
    ]
    lines.append(_BLOCKS_FORMAT)
    lines.append("篇幅与原文接近，不要增删情节，不要改人物名。")
    return "\n".join(lines)


def _parse_story(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    logline = _clean_text(payload.get("logline"), limit=200)
    synopsis = _clean_text(payload.get("synopsis"), limit=1200)
    theme = _clean_text(payload.get("theme"), limit=200)
    if not (logline or synopsis or theme):
        return None, ["模型返回里没有 logline、synopsis 或 theme，本次只能查看原文"]
    return {"logline": logline, "synopsis": synopsis, "theme": theme}, []


def _parse_cast(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    rows = payload.get("characters")
    if not isinstance(rows, list) or not rows:
        return None, ["模型返回里没有 characters 数组，本次只能查看原文"]
    people: list[dict] = []
    for row in rows[:MAX_CHARACTERS]:
        if not isinstance(row, dict):
            continue
        name = _clean_text(row.get("name"), limit=40)
        if not name:
            continue
        people.append(
            {
                "name": name,
                "identity": _clean_text(row.get("identity"), limit=80),
                "personality": _clean_text(row.get("personality"), limit=200),
                "goal": _clean_text(row.get("goal"), limit=200),
            }
        )
    if not people:
        return None, ["模型返回的人物都没有名字，本次只能查看原文"]
    return {"characters": people}, []



def _story_outline_prompt(payload: dict) -> str:
    has_story = bool(
        str(payload.get("synopsis") or "").strip() or str(payload.get("logline") or "").strip()
    )
    lines = [
        "你是短剧策划，请为这个项目写故事方案。",
        *_context_lines(payload),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"logline":"一句话故事","synopsis":"故事梗概",'
            '"theme":"主题一句话"}。'
        ),
        "不要输出 JSON 以外的任何文字。一句话故事 40 字以内；梗概 150 到 300 字，写清主角、"
        "困境、反转与结局方向；主题一句话说清这个故事在讲什么。",
    ]
    if has_story:
        # 已有方案还重新生成，最常见的坏结果是换了一个题材：人物和正文立刻对不上。
        lines.append(
            "这个项目已经有故事方案：沿用上面的主角、身份与主题，只在原有基础上收敛或加强，"
            "不要更换题材，也不要另起一套人物。"
        )
    else:
        lines.append(
            "这个项目还没有故事方案：请沿用上面已有的人物与类型；若类型未填，"
            "按人物设定推断，不要引入与项目无关的行业背景。"
        )
    return "\n".join(lines)


def _cast_bios_prompt(payload: dict) -> str:
    names = "、".join(
        str(item).strip() for item in payload.get("characters") or [] if str(item).strip()
    )
    lines = [
        "你是短剧策划，请为主要人物写小传。",
        *_context_lines(payload),
        _line("已有主要人物", names, fallback="（未提供，请按故事需要给 3 到 5 个主要人物起名）"),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"characters":[{"name":"人物名","identity":"身份",'
            '"personality":"性格与说话方式","goal":"本剧目标与动机"}]}。'
        ),
        "不要输出 JSON 以外的任何文字。人物名优先沿用已有名字，每个字段一句话，不要写成段落。",
        "已有身份与目标的人物，沿用原设定补齐性格，不要改成另一个职业或另一套动机。",
    ]
    return "\n".join(lines)

def _storyline_prompt(payload: dict) -> str:
    missing = []
    if not str(payload.get("synopsis") or "").strip():
        missing.append("故事梗概")
    if not str(payload.get("logline") or "").strip():
        missing.append("一句话故事")
    lines = [
        "你是短剧策划，请把已有故事方案拆成可以直接指导写戏的主线四项：背景、主线、核心冲突、结局方向。",
        *_context_lines(payload),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"background":"世界观与背景","mainline":"故事主线",'
            '"conflict":"核心冲突","ending":"结局方向"}。'
        ),
        "不要输出 JSON 以外的任何文字。每项一到三句话，写具体：背景交代地域、时代与处境；"
        "主线写主角一路要解决的问题；冲突写谁和谁为什么对立；结局写最后一场谁做了什么选择。",
        "只做拆解，不要另写一个新故事，不要更换主角与题材。",
    ]
    if missing:
        lines.append(
            f"注意：项目还缺{'、'.join(missing)}，请按已有的人物与一句话灵感补足，不要凭空另起故事。"
        )
    return "\n".join(lines)


def _parse_storyline(text: str) -> tuple[dict | None, list[str]]:
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的结构化内容，本次只能查看原文"]
    fields = {
        "background": _clean_text(payload.get("background"), limit=400),
        "mainline": _clean_text(payload.get("mainline"), limit=400),
        "conflict": _clean_text(payload.get("conflict"), limit=300),
        "ending": _clean_text(payload.get("ending"), limit=300),
    }
    if not any(fields.values()):
        return None, ["模型返回里没有背景、主线、冲突或结局，本次只能查看原文"]
    labels = {
        "background": "世界观与背景",
        "mainline": "故事主线",
        "conflict": "核心冲突",
        "ending": "结局方向",
    }
    warnings = [
        f"「{labels[name]}」这一项模型没有给出，可单独再生成或手动补"
        for name, value in fields.items()
        if not value
    ]
    return fields, warnings


def _story_events_prompt(payload: dict) -> str:
    existing = "；".join(
        str(item).strip() for item in payload.get("events") or [] if str(item).strip()
    )
    backbone = []
    if str(payload.get("mainline") or "").strip():
        backbone.append(f"主线：{str(payload.get('mainline')).strip()}")
    if str(payload.get("ending") or "").strip():
        backbone.append(f"结局方向：{str(payload.get('ending')).strip()}")
    missing = []
    if not backbone:
        missing.append("故事主线与结局方向")
    if not str(payload.get("synopsis") or "").strip() and not str(
        payload.get("logline") or ""
    ).strip():
        missing.append("故事方案")
    lines = [
        "你是短剧策划，请按因果与升级顺序列出本剧的关键事件。",
        *_context_lines(payload),
        _line("已有主线与结局", "；".join(backbone)),
        _line("已有事件", existing, fallback="（暂无，请从开场写起）"),
        _line("用户的额外要求", payload.get("instruction")),
        '只输出一个 JSON 对象，形如 {"events":["事件一","事件二"]}。',
        "不要输出 JSON 以外的任何文字。写 5 到 8 件，按时间顺序，每件一句话："
        "谁做了什么、因此什么变了。",
        "事件之间要逐级升级，至少有一次反转，最后一件要接得住结局；不要写成分集大纲，不要标第几集。",
    ]
    if missing:
        lines.append(
            f"注意：项目还缺{'、'.join(missing)}，请按已有故事方案与人物先立能往前推的事件，"
            "不要另起一套故事，也不要写没有当事人的抽象概括。"
        )
    return "\n".join(lines)


def _parse_events(text: str) -> tuple[dict | None, list[str]]:
    """关键事件按条返回：模型给了数组就直接用，给了纯文本就按行降级。"""
    payload = _extract_json(text)
    rows: object = None
    if payload:
        for key in ("events", "key_events", "beats"):
            if payload.get(key) is not None:
                rows = payload[key]
                break
    if rows is None:
        # 没有结构化字段就按纯文本降级，但要两行以上：模型回一句「这段没有事件」时
        # 不该被当成一件事件写进故事主线。
        rows = text
    plain = isinstance(rows, str)
    if isinstance(rows, str):
        rows = [row for row in re.split(r"[\n；;]", rows)]
    if not isinstance(rows, list):
        return None, ["模型没有返回可解析的事件清单，本次只能查看原文"]
    events: list[str] = []
    for row in rows:
        if isinstance(row, dict):
            row = row.get("event") or row.get("text") or row.get("summary") or ""
        item = _clean_text(row, limit=120)
        item = re.sub(r"^\s*(?:[-–—•*·]|\(?\d+[.、)）])\s*", "", item).strip()
        if item and item not in events:
            events.append(item)
    events = events[:MAX_EVENTS]
    if not events or (plain and len(events) < 2):
        return None, ["模型没有按条返回事件，本次只能查看原文"]
    warnings: list[str] = []
    if len(events) < 2:
        warnings.append("只拆出 1 件关键事件，因果链可能接不上，可再生成一次或手动补")
    if len(events) < 5:
        warnings.append(f"本次只给出 {len(events)} 件事件，通常写到 5 到 8 件才够撑起升级")
    return {"events": events}, warnings


def _story_relations_prompt(payload: dict) -> str:
    existing_rows = []
    for row in payload.get("relations") or []:
        if not isinstance(row, dict):
            continue
        left = str(row.get("from") or row.get("from_") or "").strip()
        right = str(row.get("to") or "").strip()
        if left and right:
            kind = str(row.get("type") or "").strip()
            existing_rows.append(f"{left}—{right}（{kind or '关系待补'}）")
    names = "、".join(
        str(item.get("name") or "").strip()
        for item in payload.get("castProfiles") or []
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    )
    missing = []
    if not names:
        missing.append("主要人物")
    if not str(payload.get("mainline") or "").strip():
        missing.append("故事主线")
    lines = [
        "你是短剧策划，请为主要人物排人物关系：谁和谁对立、谁和谁结盟、这段关系怎么变。",
        *_context_lines(payload),
        _line(
            "可用的角色名",
            names,
            fallback="（未提供，请先按已有故事方案给 3 到 5 个主要人物起名）",
        ),
        _line("已有关系", "；".join(existing_rows), fallback="（暂无）"),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"relations":[{"from":"甲","to":"乙","type":"旧友 / 对手",'
            '"startEp":"3","change":"第 8 集反目，第 15 集和解"}]}。'
        ),
        "不要输出 JSON 以外的任何文字。给 3 到 8 条，覆盖上面的主要人物，同一对人物只写一条。",
        "人物甲与人物乙必须用上面列出的角色名，不要新造人物；type 写两人此刻的关系，"
        "change 写关系在哪一集因为什么事变了，startEp 只填数字。",
        "关系要服务主线冲突：至少一组正面敌对、一组互相利用或暗中结盟。",
    ]
    if missing:
        lines.append(
            f"注意：项目还缺{'、'.join(missing)}，请按已有故事方案先给出能推动主线的关系，"
            "不要凭空新增与故事无关的人物。"
        )
    return "\n".join(lines)


def _parse_relations(text: str) -> tuple[dict | None, list[str]]:
    """人物关系按条返回：甲乙必须不同，名字缺失的行直接丢掉，避免页面出现空关系。"""
    payload = _extract_json(text)
    rows: object = None
    if payload:
        for key in ("relations", "relationships", "pairs"):
            if payload.get(key) is not None:
                rows = payload[key]
                break
    if not isinstance(rows, list):
        return None, ["模型没有返回可解析的关系清单，本次只能查看原文"]
    items: list[dict] = []
    has_from = False
    for row in rows:
        if not isinstance(row, dict):
            continue
        left = _clean_text(row.get("from") or row.get("from_") or row.get("甲"), limit=40)
        right = _clean_text(row.get("to") or row.get("乙"), limit=40)
        if not left or not right or left == right:
            continue
        has_from = True
        items.append(
            {
                "from": left,
                "to": right,
                "type": _clean_text(row.get("type") or row.get("relation"), limit=40),
                "startEp": re.sub(r"[^\d]", "", str(row.get("startEp") or ""))[:4],
                "change": _clean_text(row.get("change"), limit=200),
            }
        )
    items = items[:MAX_RELATIONS]
    if not items:
        if has_from:
            return None, ["模型给出的关系两头是同一个人，没有可用关系，本次只能查看原文"]
        return None, ["模型返回里没有可用的关系，本次只能查看原文"]
    warnings: list[str] = []
    if len(items) < 3:
        warnings.append(f"本次只给出 {len(items)} 条关系，通常 3 条以上才排得出对立与联盟")
    if any(not row["type"] and not row["change"] for row in items):
        warnings.append("有条目只有人名、没写关系类型与变化，采用后需要手动补")
    return {"relations": items}, warnings


def _story_plan_prompt(payload: dict) -> str:
    events = [str(item).strip() for item in payload.get("events") or [] if str(item).strip()]
    missing = []
    if not events:
        missing.append("关键事件")
    if not str(payload.get("mainline") or "").strip():
        missing.append("故事主线")
    episodes_text = str(payload.get("targetEpisodes") or "").strip()
    duration_text = str(payload.get("targetDuration") or "").strip()
    scale = "；".join(
        item
        for item in (
            f"{episodes_text} 集" if episodes_text else "",
            f"单集 {duration_text}" if duration_text else "",
        )
        if item
    )
    lines = [
        "你是短剧策划，请给出这部剧的创作规划：总集数、单集时长、整体节奏、人物发展节点与阶段节点。",
        *_context_lines(payload),
        _line("已有集数与时长", scale),
        _line("已有整体节奏", payload.get("pace")),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"targetEpisodes":24,"targetDuration":"90 秒",'
            '"pace":"前六集立钩子，中段每三集一次反转，最后四集收束",'
            '"castArc":"主角从被动接活到主动设局；对手从压制到失手",'
            '"nodes":"第 6 集第一次误判，第 12 集真相半开，第 20 集关系反转"}。'
        ),
        "不要输出 JSON 以外的任何文字。targetEpisodes 只填数字，按已有事件量决定，"
        "常见 12 到 40 集；targetDuration 只写一个值并带「秒」，"
        "竖屏短剧通常 60 到 120 秒，不要写「15-25 分钟」这类区间或长剧时长。",
        "pace、castArc、nodes 各一到两句话，写具体节点与集次，不要写成分集大纲。",
    ]
    if missing:
        lines.append(
            f"注意：项目还缺{'、'.join(missing)}，请按已有故事方案估一个能撑住主线的规模，"
            "不要为了凑集数把同一件事拆成多集。"
        )
    return "\n".join(lines)


def _parse_story_plan(text: str) -> tuple[dict | None, list[str]]:
    """创作规划：集数与时长为机器可校验的字段，越界直接丢弃并告警。"""
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的规划内容，本次只能查看原文"]
    warnings: list[str] = []
    warned: set[str] = set()
    episodes = ""
    raw_episodes = re.sub(r"[^\d]", "", str(payload.get("targetEpisodes") or ""))[:3]
    if raw_episodes:
        number = int(raw_episodes)
        if MIN_EPISODES <= number <= MAX_EPISODES:
            episodes = str(number)
        else:
            warned.add("targetEpisodes")
            warnings.append(
                f"模型给的集数 {number} 超出 {MIN_EPISODES} 到 {MAX_EPISODES} 集，"
                "这一项没有写入，可手动改"
            )
    duration = ""
    raw_duration = str(payload.get("targetDuration") or "").strip()
    minutes = re.search(r"(\d{1,3}(?:\.\d{1,2})?)\s*(?:分钟|分)", raw_duration)
    seconds = re.search(r"(\d{1,4})\s*(?:秒钟|秒)", raw_duration)
    bare = re.search(r"\d{1,4}", raw_duration)
    if minutes:
        value = round(float(minutes.group(1)) * 60)
    elif seconds:
        value = int(seconds.group(1))
    elif bare:
        value = int(bare.group(0))
    else:
        value = 0
    if MIN_SECONDS <= value <= MAX_SECONDS:
        duration = f"{value} 秒"
    elif raw_duration:
        warned.add("targetDuration")
        warnings.append("单集时长没读懂，这一项没有写入，可手动改")
    fields = {
        "targetEpisodes": episodes,
        "targetDuration": duration,
        "pace": _clean_text(payload.get("pace"), limit=300),
        "castArc": _clean_text(payload.get("castArc"), limit=300),
        "nodes": _clean_text(payload.get("nodes"), limit=300),
    }
    if not any(fields.values()):
        return None, [*warnings, "模型返回里没有可写入的规划字段，本次只能查看原文"]
    labels = {
        "targetEpisodes": "目标集数",
        "targetDuration": "单集时长",
        "pace": "整体节奏",
        "castArc": "人物发展节点",
        "nodes": "阶段节点",
    }
    warnings.extend(
        f"「{labels[name]}」这一项模型没有给出，可单独再生成或手动补"
        for name, value in fields.items()
        if not value and name not in warned
    )
    return fields, warnings


# 阶段名的七段口径与前端分集规划板一致：同一条大纲在两处看到的是同一套阶段。
_EPISODE_STAGES: tuple[tuple[float, str], ...] = (
    (0.14, "故事开端"),
    (0.29, "主要矛盾形成"),
    (0.43, "人物关系发展"),
    (0.58, "剧情冲突升级"),
    (0.71, "中段关键转折"),
    (0.86, "故事高潮"),
    (1.0, "最终结局"),
)


def _stage_of(no: int, total: int) -> str:
    """按集次在全剧中的位置给阶段名，末集一定落在「最终结局」。"""
    if total <= 1:
        return _EPISODE_STAGES[-1][1]
    at = (no - 1) / (total - 1)
    for edge, label in _EPISODE_STAGES:
        if at <= edge:
            return label
    return _EPISODE_STAGES[-1][1]


def _plan_digest(payload: dict) -> str:
    """已有集纲只给集次、集名与一句目标：够用来承接，又不会把上下文撑爆。"""
    rows = payload.get("existingPlans") or []
    parts: list[str] = []
    if isinstance(rows, list):
        for row in rows[:6]:
            if not isinstance(row, dict):
                continue
            no = re.sub(r"[^\d]", "", str(row.get("no") or ""))[:3]
            title = str(row.get("title") or "").strip()[:24]
            goal = str(row.get("goal") or "").strip()[:60]
            if not (no or title):
                continue
            parts.append(f"第 {no or '?'} 集《{title or '未命名'}》：{goal or '目标未写'}")
    return "；".join(parts)


def _name_list(value: object, limit: int = 120) -> str:
    """人物字段常被模型写成一整个数组字符串（"['苏晴', '陈总']"），这里统一成顿号分隔。"""
    text = str(value or "").strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    names = [re.sub(r"^[\s'\"“”]+|[\s'\"“”]+$", "", item) for item in re.split(r"[,，、]", text)]
    return "、".join(name for name in names if name)[:limit]


def _episode_plans_prompt(payload: dict) -> str:
    total = int(re.sub(r"[^\d]", "", str(payload.get("targetEpisodes") or ""))[:3] or 0)
    start = max(1, int(payload.get("planFrom") or 1))
    count = max(1, min(MAX_PLAN_EPISODES, int(payload.get("planCount") or 6)))
    if total:
        # 目标集数是硬边界：不让模型把大纲排到规划之外。
        count = max(1, min(count, max(0, total - start + 1) or 1))
    end = start + count - 1
    events = [str(item).strip() for item in payload.get("events") or [] if str(item).strip()]
    lines = [
        f"你是短剧策划，请排第 {start} 到 {end} 集的分集大纲，共 {count} 集。",
        *_context_lines(payload),
        _line("全剧规模", f"{total} 集" if total else ""),
        _line("关键事件链", "；".join(events[:MAX_EVENTS])),
        _line("整体节奏", payload.get("pace")),
        _line("人物发展节点", payload.get("castArc")),
        _line("阶段节点", payload.get("nodes")),
        _line("已有集纲", _plan_digest(payload)),
        _line("用户的额外要求", payload.get("instruction")),
        (
            '只输出一个 JSON 对象，形如 {"episodes":[{"no":'
            f'{start},"title":"集名","stage":"故事开端","goal":"这一集的剧情目标",'
            '"conflict":"核心冲突","events":["关键事件一","关键事件二"],'
            '"characters":"主要人物","development":"人物发展","result":"剧情推进结果",'
            '"hook":"结尾悬念"}]}。'
        ),
        "不要输出 JSON 以外的任何文字。",
        (
            f"必须正好 {count} 集，no 从 {start} 连续编到 {end}，不要跳号、不要重号。"
            "每集只推进一件事：goal 一句话讲清这一集要解决什么，conflict 写双方各要什么，"
            "events 给 2 到 3 条按顺序发生的事，hook 是这一集最后抛出的问题。"
            "stage 只能取：故事开端、主要矛盾形成、人物关系发展、剧情冲突升级、"
            "中段关键转折、故事高潮、最终结局。"
        ),
    ]
    if start > 1:
        lines.append(f"第 {start} 集要承接第 {start - 1} 集的结果，不要重讲已经解决的冲突。")
    if total and end < total:
        lines.append(f"后面还有第 {end + 1} 到 {total} 集，这一段只铺到转折前，不要提前写掉结局。")
    if not events and not str(payload.get("mainline") or "").strip():
        lines.append("注意：项目还没有关键事件与故事主线，请按一句话故事与梗概排，不要另造一条新主线。")
    return "\n".join(lines)


def _parse_episode_plans(text: str) -> tuple[dict | None, list[str]]:
    """分集大纲：集号由写入侧按区间起点换算，这里只保证条数与顺序。"""
    payload = _extract_json(text)
    if payload is None:
        return None, ["模型没有返回可解析的分集大纲，本次只能查看原文"]
    rows = payload.get("episodes")
    if not isinstance(rows, list) or not rows:
        return None, ["模型返回里没有 episodes 数组，本次只能查看原文"]
    episodes: list[dict] = []
    for row in rows[:MAX_PLAN_EPISODES]:
        if not isinstance(row, dict):
            continue
        title = _clean_text(row.get("title"), limit=60)
        goal = _clean_text(row.get("goal"), limit=300)
        if not (title or goal):
            continue
        raw_events = row.get("events")
        if isinstance(raw_events, list):
            events = "\n".join(str(item).strip() for item in raw_events if str(item).strip())[:400]
        else:
            events = _clean_text(raw_events, limit=400)
        episodes.append(
            {
                "no": len(episodes) + 1,
                "title": title or f"第 {len(episodes) + 1} 集",
                "stage": _clean_text(row.get("stage"), limit=20),
                "goal": goal,
                "conflict": _clean_text(row.get("conflict"), limit=200),
                "events": events,
                "characters": _name_list(row.get("characters")),
                "development": _clean_text(row.get("development"), limit=200),
                "result": _clean_text(row.get("result"), limit=200),
                "hook": _clean_text(row.get("hook"), limit=200),
            }
        )
    if not episodes:
        return None, ["模型返回的每一集都没写集名与目标，本次只能查看原文"]
    if not any(row["goal"] for row in episodes):
        return None, ["模型只给了集名、没写剧情目标，排不出可确认的大纲，本次只能查看原文"]
    warnings: list[str] = []
    if len(episodes) < 2:
        warnings.append("这次只排出 1 集，通常一次排 3 集以上才看得出前后承接")
    lacking = [f"第 {index + 1} 集" for index, row in enumerate(episodes) if not row["hook"]]
    if lacking:
        warnings.append(f"{'、'.join(lacking[:3])}没有写结尾悬念，采用后需要补")
    return {"episodes": episodes}, warnings


TASK_SPECS: dict[str, TaskSpec] = {
    "scene_blocks": TaskSpec(
        code="scene_blocks",
        label="生成本场正文",
        hint="按本集目标与场面目标写这一场的动作与对白",
        build_prompt=_scene_blocks_prompt,
        parse=_parse_blocks,
        max_tokens=1800,
    ),
    "continue_scene": TaskSpec(
        code="continue_scene",
        label="续写本场",
        hint="顺着本场已有内容往下写，不重述前文",
        build_prompt=_continue_scene_prompt,
        parse=_parse_blocks,
        max_tokens=1400,
    ),
    "script_polish": TaskSpec(
        code="script_polish",
        label="打磨本场",
        hint="保情节、改口吻：对白更口语，动作更具体",
        build_prompt=_polish_prompt,
        parse=_parse_blocks,
    ),
    "scene_structure": TaskSpec(
        code="scene_structure",
        label="生成场次清单",
        hint="把本集拆成 3 到 8 场，每场一个冲突",
        build_prompt=_scene_structure_prompt,
        parse=_parse_scenes,
    ),
    "episode_outline": TaskSpec(
        code="episode_outline",
        label="生成本集概述",
        hint="给出本集概述与 4 到 8 条节拍",
        build_prompt=_episode_outline_prompt,
        parse=_parse_outline,
    ),
    "episode_plans": TaskSpec(
        code="episode_plans",
        label="生成分集大纲",
        hint="从当前集起一次排 3 到 8 集的集名、目标、冲突与悬念",
        build_prompt=_episode_plans_prompt,
        parse=_parse_episode_plans,
        max_tokens=2200,
        stage="episode",
    ),
    "story_outline": TaskSpec(
        code="story_outline",
        label="生成故事方案",
        hint="一次给出的一句话故事、故事梗概与主题",
        build_prompt=_story_outline_prompt,
        parse=_parse_story,
        max_tokens=1400,
        stage="story",
    ),
    "cast_bios": TaskSpec(
        code="cast_bios",
        label="生成人物小传",
        hint="按已有主要人物补身份、性格与本剧目标",
        build_prompt=_cast_bios_prompt,
        parse=_parse_cast,
        max_tokens=1600,
        stage="story",
    ),
    "story_breakdown": TaskSpec(
        code="story_breakdown",
        label="拆分故事主线",
        hint="把故事方案拆成背景、主线、核心冲突与结局方向",
        build_prompt=_storyline_prompt,
        parse=_parse_storyline,
        max_tokens=1200,
        stage="story",
    ),
    "story_events": TaskSpec(
        code="story_events",
        label="生成关键事件",
        hint="按因果与升级顺序列出 5 到 8 件关键事件",
        build_prompt=_story_events_prompt,
        parse=_parse_events,
        max_tokens=1000,
        stage="story",
    ),
    "story_relations": TaskSpec(
        code="story_relations",
        label="生成人物关系",
        hint="按人物与主线排出对立与联盟，写明起始集次与变化",
        build_prompt=_story_relations_prompt,
        parse=_parse_relations,
        max_tokens=1200,
        stage="story",
    ),
    "story_plan": TaskSpec(
        code="story_plan",
        label="生成创作规划",
        hint="给出目标集数、单集时长、整体节奏与人物阶段",
        build_prompt=_story_plan_prompt,
        parse=_parse_story_plan,
        max_tokens=1000,
        stage="story",
    ),
}




def catalog() -> list[dict]:
    """按钮目录：前端只按这份清单渲染，不在页面里另写一份文案。"""
    return [
        {"task": spec.code, "label": spec.label, "hint": spec.hint, "stage": spec.stage}
        for spec in TASK_SPECS.values()
    ]

