"""Assets domain constants."""

# Longest prefix wins; anything unmatched is treated as a document.
MIME_KIND_MAP = (
    ("image/", "image"),
    ("video/", "video"),
    ("audio/", "audio"),
    ("text/vtt", "subtitle"),
    ("application/pdf", "document"),
)

DEFAULT_MIME_TYPE = "application/octet-stream"
# 音频也要探一次：时长与采样率是台账与混音要用的硬事实。
PROBED_KINDS = ("image", "video", "audio")

ASSET_REGISTERED = "registered"
ASSET_QC_PASSED = "qc_passed"
ASSET_REJECTED = "rejected"
ASSET_FORMAL = "formal"

QC_PENDING = "pending"
QC_PASSED = "passed"
QC_FAILED = "failed"

AUTHORIZATION_PENDING = "pending"
AUTHORIZATION_CLEARED = "cleared"
AUTHORIZATION_RESTRICTED = "restricted"

VERSION_DRAFT = "draft"
VERSION_FORMAL = "formal"
VERSION_SUPERSEDED = "superseded"

UPLOAD_PENDING = "pending"
UPLOAD_UPLOADED = "uploaded"
UPLOAD_COMPLETED = "completed"

# 分类字典：页面筛选与展示统一由此下发，避免前后端各写一份中文标签。
KIND_LABELS = (
    ("image", "图片资产"),
    ("video", "成片与交付资产"),
    ("audio", "音频资产"),
    ("subtitle", "字幕资产"),
    ("document", "文档资产"),
    ("archive", "归档包"),
)

SOURCE_LABELS = (
    ("upload", "人工上传"),
    ("direct_upload", "直传上传"),
    ("render", "渲染产出"),
)

STATUS_LABELS = (
    (ASSET_REGISTERED, "待检"),
    (ASSET_QC_PASSED, "已质检"),
    (ASSET_REJECTED, "阻断"),
    (ASSET_FORMAL, "正式"),
)

QC_STATUS_LABELS = (
    (QC_PENDING, "待检"),
    (QC_PASSED, "通过"),
    (QC_FAILED, "不通过"),
)

AUTHORIZATION_STATUS_LABELS = (
    (AUTHORIZATION_PENDING, "待授权"),
    (AUTHORIZATION_CLEARED, "已授权"),
    (AUTHORIZATION_RESTRICTED, "授权受限"),
)

# 引用对象类型：未知类型按原值展示，不猜测中文名。
REF_TYPE_LABELS = {
    "episode_output": "单集输出",
    "export_job": "导出任务",
    # 跨项目复用：这条素材被另一个项目引用，文件仍只有一份。
    "project_reuse": "跨项目复用",
}

EXPORT_STATUS_LABELS = {
    "running": "执行中",
    "succeeded": "已完成",
    "failed": "失败",
}

