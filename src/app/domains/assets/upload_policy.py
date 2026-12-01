"""Upload whitelist, size ceiling and project quota (AST-04).

规则只有一份，服务端强制校验，前端通过 ``GET /assets/upload-policy`` 取同一份
口径做提交前提示。白名单同时校验扩展名与声明的 MIME 类型：只对上其中一个不算
通过，避免把可执行内容改名成图片后缀混进素材库。

内部生成的素材（渲染成片、合成音频）不走这里：它们由服务端流水线直接落盘，
类型来自渲染器输出，不经过用户上传入口。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.config.settings import get_settings
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, validation_error

# 扩展名 -> 允许的 MIME 类型。同一扩展名允许多个 MIME 是浏览器的历史差异，
# 不是放宽：每个 MIME 都必须在白名单内。
ALLOWED_UPLOADS: dict[str, tuple[str, ...]] = {
    ".png": ("image/png",),
    ".jpg": ("image/jpeg",),
    ".jpeg": ("image/jpeg",),
    ".webp": ("image/webp",),
    ".gif": ("image/gif",),
    ".mp4": ("video/mp4",),
    ".mov": ("video/quicktime",),
    ".webm": ("video/webm",),
    ".mp3": ("audio/mpeg",),
    ".wav": ("audio/wav", "audio/x-wav", "audio/wave"),
    ".m4a": ("audio/mp4", "audio/x-m4a"),
    ".aac": ("audio/aac",),
    ".ogg": ("audio/ogg",),
    ".flac": ("audio/flac", "audio/x-flac"),
    ".srt": ("application/x-subrip", "text/plain"),
    ".vtt": ("text/vtt", "text/plain"),
    ".txt": ("text/plain",),
    ".md": ("text/markdown", "text/plain"),
    ".pdf": ("application/pdf",),
    ".json": ("application/json",),
    ".csv": ("text/csv", "text/plain"),
}

# 浏览器偶尔只报通用类型；此时以扩展名判定，并把落库类型归一为白名单里的首项。
_GENERIC_MIME_TYPES = frozenset({"", "application/octet-stream", "binary/octet-stream"})

_EXTENSION_KINDS: dict[str, str] = {
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".gif": "image",
    ".mp4": "video",
    ".mov": "video",
    ".webm": "video",
    ".mp3": "audio",
    ".wav": "audio",
    ".m4a": "audio",
    ".aac": "audio",
    ".ogg": "audio",
    ".flac": "audio",
    ".srt": "subtitle",
    ".vtt": "subtitle",
    ".txt": "document",
    ".md": "document",
    ".pdf": "document",
    ".json": "document",
    ".csv": "document",
}


@dataclass(frozen=True)
class UploadDecision:
    """校验结果：落库用的归一 MIME 与素材种类。"""

    extension: str
    mime_type: str
    kind: str


def allowed_extensions() -> tuple[str, ...]:
    return tuple(sorted(ALLOWED_UPLOADS))


def policy_payload() -> dict:
    """前端与文档共用的口径：允许的类型、单文件上限、项目配额、直传有效期。"""
    settings = get_settings()
    return {
        "allowedTypes": [
            {
                "extension": extension,
                "mimeTypes": list(mime_types),
                "kind": _EXTENSION_KINDS[extension],
            }
            for extension, mime_types in sorted(ALLOWED_UPLOADS.items())
        ],
        "allowedExtensions": list(allowed_extensions()),
        "maxBytes": settings.max_upload_size,
        "quotaBytes": settings.project_storage_quota_bytes,
        "directUploadTtlMinutes": settings.direct_upload_ttl_minutes,
        "signedUrlTtlSeconds": settings.storage_signed_url_ttl_seconds,
        "typeErrorHint": "允许的类型：" + "、".join(allowed_extensions()),
    }


def _allowed_mime_types() -> list[str]:
    return sorted({mime for types in ALLOWED_UPLOADS.values() for mime in types})


def _reject_type(filename: str, mime_type: str) -> None:
    raise AppError(
        "File type is not allowed for upload",
        code=ErrorCode.UPLOAD_TYPE_NOT_ALLOWED,
        status_code=415,
        details={
            "filename": filename,
            "mime_type": mime_type,
            "allowed_extensions": list(allowed_extensions()),
            "allowed_mime_types": _allowed_mime_types(),
        },
    )


def resolve_type(filename: str, mime_type: str | None) -> UploadDecision:
    """扩展名与 MIME 双校验；任一项不在白名单即拒绝。"""
    extension = Path(filename or "").suffix.lower()
    declared = (mime_type or "").split(";", 1)[0].strip().lower()
    allowed_mimes = ALLOWED_UPLOADS.get(extension)
    if allowed_mimes is None:
        _reject_type(filename, declared)
    if declared in _GENERIC_MIME_TYPES:
        return UploadDecision(
            extension=extension, mime_type=allowed_mimes[0], kind=_EXTENSION_KINDS[extension]
        )
    if declared not in allowed_mimes:
        _reject_type(filename, declared)
    return UploadDecision(extension=extension, mime_type=declared, kind=_EXTENSION_KINDS[extension])


def assert_within_limits(size_bytes: int, *, occupied_bytes: int = 0, filename: str = "") -> None:
    """单文件上限与项目配额；两个上限分别对应两种处置方式，不能合成一个报错。"""
    settings = get_settings()
    if not size_bytes:
        raise validation_error("Uploaded file is empty")
    if size_bytes > settings.max_upload_size:
        raise AppError(
            "Uploaded file exceeds the configured size limit",
            code=ErrorCode.PAYLOAD_TOO_LARGE,
            status_code=413,
            details={
                "limit_bytes": settings.max_upload_size,
                "size_bytes": size_bytes,
                "filename": filename,
            },
        )
    quota = settings.project_storage_quota_bytes
    if quota > 0 and occupied_bytes + size_bytes > quota:
        raise AppError(
            "Project storage quota would be exceeded",
            code=ErrorCode.STORAGE_QUOTA_EXCEEDED,
            status_code=413,
            details={
                "quota_bytes": quota,
                "occupied_bytes": occupied_bytes,
                "size_bytes": size_bytes,
                "remaining_bytes": max(quota - occupied_bytes, 0),
            },
        )


def validate_upload(
    filename: str, mime_type: str | None, size_bytes: int, *, occupied_bytes: int = 0
) -> UploadDecision:
    decision = resolve_type(filename, mime_type)
    assert_within_limits(size_bytes, occupied_bytes=occupied_bytes, filename=filename)
    return decision
