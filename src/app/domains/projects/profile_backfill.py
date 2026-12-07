"""项目画像字段的历史回填（S7·DAT-06）。

画像字段（题材、受众、风格、时长）自建列起就跟着创建页写入，但早期项目的这些值
往往只写进了摘要自由文本里。这里给出两条口径：

- ``parse_brief`` 从标题、摘要与限制条件里解析画像，命中词表里最具体的那个；
- ``backfill`` 只填空白字段、从不覆盖已有值，可重复执行；解析不出的项目连同
  缺失维度一起进人工清单，不在代码里猜。
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.projects.models import Project

PROFILE_FIELDS: tuple[tuple[str, str], ...] = (
    ("genre", "题材"),
    ("audience", "受众"),
    ("style", "风格"),
    ("duration", "时长"),
)
UNLABELED = "未标注"

# 词表按「越具体越靠前」排，命中多个时取更长的那个，长度相同取靠前的。
GENRE_WORDS: tuple[str, ...] = (
    "悬疑",
    "推理",
    "犯罪",
    "谍战",
    "商战",
    "言情",
    "爱情",
    "古装",
    "宫廷",
    "科幻",
    "奇幻",
    "玄幻",
    "武侠",
    "仙侠",
    "都市",
    "职场",
    "家庭",
    "轻喜",
    "喜剧",
    "惊悚",
    "恐怖",
    "动作",
    "冒险",
    "青春",
    "校园",
    "历史",
    "传记",
    "纪实",
    "动画",
    "儿童",
    "战争",
    "医疗",
    "体育",
    "音乐",
    "美食",
)
AUDIENCE_WORDS: tuple[str, ...] = (
    "男频",
    "女频",
    "全年龄",
    "全龄",
    "亲子",
    "儿童",
    "少年",
    "青年",
    "中年",
    "老年",
    "女性向",
    "男性向",
    "下沉市场",
    "一二线",
)
STYLE_WORDS: tuple[str, ...] = (
    "赛博朋克",
    "蒸汽朋克",
    "电影感",
    "写实",
    "国风",
    "复古",
    "暗黑",
    "治愈",
    "清新",
    "极简",
    "漫画感",
    "手绘",
    "三维",
    "二维",
    "快节奏",
    "轻喜剧",
    "高饱和",
    "低饱和",
)

_EPISODE_MINUTES = re.compile(r"每集\s*(\d{1,3})\s*分钟")
_MINUTES_PER_EPISODE = re.compile(r"(\d{1,3})\s*分钟\s*[/／]?\s*集")
_EPISODE_SECONDS = re.compile(r"每集\s*(\d{1,3})\s*秒")


def _pick(text: str, words: tuple[str, ...]) -> str:
    """取最具体的那个词：先比长度，长度相同按词表顺序（词表就是业务优先级）。"""
    best = ""
    for word in words:
        if word in text and len(word) > len(best):
            best = word
    return best


def parse_duration(text: str) -> str:
    """时长统一成「每集 N 分钟／秒」，取不到就不猜。"""
    for pattern, unit in (
        (_EPISODE_MINUTES, "分钟"),
        (_MINUTES_PER_EPISODE, "分钟"),
        (_EPISODE_SECONDS, "秒"),
    ):
        matched = pattern.search(text)
        if matched:
            return f"每集 {int(matched.group(1))} {unit}"
    return ""


def parse_brief(*texts: str | None) -> dict[str, str]:
    """从简报文本解析四个画像字段，解析不出的字段不出现在结果里。"""
    text = " ".join(str(item or "") for item in texts)
    parsed: dict[str, str] = {}
    genre = _pick(text, GENRE_WORDS)
    if genre:
        parsed["genre"] = genre
    audience = _pick(text, AUDIENCE_WORDS)
    if audience:
        parsed["audience"] = audience
    style = _pick(text, STYLE_WORDS)
    if style:
        parsed["style"] = style
    duration = parse_duration(text)
    if duration:
        parsed["duration"] = duration
    return parsed


def _profile_text(project: Project) -> str:
    return " ".join(
        str(item or "")
        for item in (project.title, project.summary, project.constraints, project.style)
    )


def missing_fields(project: Project) -> list[str]:
    return [
        field
        for field, _ in PROFILE_FIELDS
        if not str(getattr(project, field) or "").strip()
    ]


def backfill(
    db: Session,
    *,
    project_ids: list | None = None,
    dry_run: bool = False,
) -> dict:
    """存量回填：只补空白字段，解析不出的项目进人工清单。"""
    query = select(Project).where(Project.deleted_at.is_(None)).order_by(Project.created_at)
    # 空列表表示「没有任何可读项目」而不是「全部项目」，否则越权读到别人的画像。
    if project_ids is not None:
        query = query.where(Project.id.in_(project_ids))
    filled: dict[str, int] = {field: 0 for field, _ in PROFILE_FIELDS}
    touched: list[dict] = []
    manual: list[dict] = []
    scanned = 0
    for project in db.scalars(query).all():
        scanned += 1
        missing = missing_fields(project)
        if not missing:
            continue
        parsed = parse_brief(_profile_text(project))
        applied: dict[str, str] = {}
        for field in missing:
            value = parsed.get(field, "")
            if not value:
                continue
            if not dry_run:
                setattr(project, field, value)
            applied[field] = value
            filled[field] += 1
        if applied:
            touched.append({"id": project.code, "name": project.title, "filled": applied})
        still_missing = [field for field in missing if field not in applied]
        if still_missing:
            manual.append({"id": project.code, "name": project.title, "missing": still_missing})
    if not dry_run:
        db.flush()
    return {
        "scanned": scanned,
        "filled": filled,
        "filledTotal": sum(filled.values()),
        "projects": touched,
        "manual": manual,
        "dryRun": dry_run,
    }


def coverage(db: Session, *, project_ids: list | None = None) -> dict:
    """回填覆盖率：逐维度给已标注、未标注与覆盖率，并附仍缺画像的项目清单。"""
    query = select(Project).where(Project.deleted_at.is_(None)).order_by(Project.created_at)
    if project_ids is not None:
        query = query.where(Project.id.in_(project_ids))
    rows = list(db.scalars(query).all())
    total = len(rows)
    dimensions: list[dict] = []
    for field, label in PROFILE_FIELDS:
        labeled = sum(1 for row in rows if str(getattr(row, field) or "").strip())
        dimensions.append(
            {
                "key": field,
                "label": label,
                "labeled": labeled,
                "unlabeled": total - labeled,
                "total": total,
                "coverage": round(labeled / total * 100, 1) if total else 0.0,
            }
        )
    manual = [
        {
            "id": row.code,
            "name": row.title,
            "missing": missing_fields(row),
        }
        for row in rows
        if missing_fields(row)
    ]
    return {"total": total, "dimensions": dimensions, "manual": manual}
