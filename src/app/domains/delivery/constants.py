"""Post-production and delivery domain constants."""

TIMELINE_DRAFT = "draft"
TIMELINE_FROZEN = "frozen"
TIMELINE_SUPERSEDED = "superseded"

TIMELINE_LABELS = {
    TIMELINE_DRAFT: "编辑中",
    TIMELINE_FROZEN: "已冻结",
    TIMELINE_SUPERSEDED: "已替代",
}

OUTPUT_STATUS = "已输出"

# 成片来源：系统渲染与人工上传在交付口径上不同，后者必须单独质检。
SOURCE_RENDERED = "系统渲染"
SOURCE_MANUAL = "人工上传"
SOURCE_LABELS = {SOURCE_RENDERED: "系统渲染", SOURCE_MANUAL: "人工上传"}

# 人工成片质检结论：待检即不可参与交付，只有通过才放行。
QC_PENDING = "待检"
QC_PASSED = "通过"
QC_FAILED = "不通过"
MANUAL_QC_PASSED_RESULTS = frozenset({QC_PASSED})

FINAL_APPROVED = "approved"
FINAL_REJECTED = "rejected"
FINAL_LABELS = {FINAL_APPROVED: "通过", FINAL_REJECTED: "退回"}

PACKAGE_FROZEN = "已冻结"

POST_STATUSES = frozenset({"后期制作中"})

# 时间线轨道字典：轨道类型由平台约定，前端只按类型渲染与配色。
TRACK_KINDS = (
    ("video", "视频轨", "accent", "镜头片段，按镜号排布"),
    ("dialogue", "对白轨", "ok", "角色对白与配音片段"),
    ("music", "音乐轨", "info", "背景音乐，需覆盖整集时长"),
    ("sfx", "音效轨", "warn", "音效与拟音片段"),
    ("subtitle", "字幕轨", "muted", "字幕与说明文字"),
    ("effect", "特效轨", "muted", "叠加特效与转场"),
)

# 转码档位矩阵：分辨率、码率与用途成组给出，页面与导出只认这里的档位代号。
TRANSCODE_PROFILES = (
    {
        "code": "master_vertical",
        "label": "竖版主片 1080P",
        "width": 1080,
        "height": 1920,
        "bitrate_kbps": 8000,
        "role": "master",
        "orientation": "vertical",
    },
    {
        "code": "master_horizontal",
        "label": "横版主片 1080P",
        "width": 1920,
        "height": 1080,
        "bitrate_kbps": 8000,
        "role": "master",
        "orientation": "horizontal",
    },
    {
        "code": "vertical_720",
        "label": "竖版 720P",
        "width": 720,
        "height": 1280,
        "bitrate_kbps": 4000,
        "role": "variant",
        "orientation": "vertical",
    },
    {
        "code": "horizontal_1080",
        "label": "横版 1080P",
        "width": 1920,
        "height": 1080,
        "bitrate_kbps": 8000,
        "role": "variant",
        "orientation": "horizontal",
    },
    {
        "code": "preview_vertical",
        "label": "竖版预览 540P",
        "width": 540,
        "height": 960,
        "bitrate_kbps": 1800,
        "role": "preview",
        "orientation": "vertical",
    },
    {
        "code": "preview_horizontal",
        "label": "横版预览 540P",
        "width": 960,
        "height": 540,
        "bitrate_kbps": 1800,
        "role": "preview",
        "orientation": "horizontal",
    },
)

PROFILE_LABELS = {item["code"]: item["label"] for item in TRANSCODE_PROFILES}

# 档位展示顺序：主片在最前，其次适配档，预览档最后，页面按这个序排列下载项。
VARIANT_ROLE_ORDER = {"master": 0, "variant": 1, "preview": 2}

# 封面与宣传图档位：竖版封面用于竖屏渠道，横版与方图用于投放与详情页。
COVER_LAYOUTS = (
    {
        "code": "cover_vertical",
        "label": "竖版封面",
        "width": 1080,
        "height": 1920,
        "role": "cover",
    },
    {
        "code": "cover_horizontal",
        "label": "横版宣传图",
        "width": 1920,
        "height": 1080,
        "role": "banner",
    },
    {
        "code": "cover_square",
        "label": "方图宣传图",
        "width": 1080,
        "height": 1080,
        "role": "banner",
    },
)

COVER_PREFIX = "covers"
COVER_SCOPE_EPISODE = "episode"
COVER_SCOPE_PROJECT = "project"
COVER_SCOPES = frozenset({COVER_SCOPE_EPISODE, COVER_SCOPE_PROJECT})


def orientation_of(ratio: str | None) -> str:
    """项目画幅决定主档方向：宽大于高按横版，其余按竖版，不猜未知比例。"""
    text = (ratio or "").replace("：", ":").strip()
    parts = [part for part in text.split(":") if part.strip().isdigit()]
    if len(parts) == 2 and int(parts[0]) > int(parts[1]):
        return "horizontal"
    return "vertical"


def profiles_for_project(ratio: str | None) -> list[dict]:
    """一个项目该出哪些档：主档跟随项目画幅，横竖各留一档，再留一档预览。"""
    orientation = orientation_of(ratio)
    other = "horizontal" if orientation == "vertical" else "vertical"
    selected: list[dict] = []
    for item in TRANSCODE_PROFILES:
        if item["role"] == "master" and item["orientation"] != orientation:
            continue
        if item["role"] == "preview" and item["orientation"] != orientation:
            continue
        if item["role"] == "variant" and item["orientation"] != other:
            continue
        selected.append(dict(item))
    return selected
