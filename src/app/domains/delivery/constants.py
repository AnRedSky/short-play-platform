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
