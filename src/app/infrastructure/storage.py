"""Local private storage backend.

Only metadata and storage keys enter the database; file bodies stay on disk under
`settings.storage_root`, which is a mounted volume in the Compose deployment.
"""

import hashlib
import hmac
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

from app.config.settings import get_settings


def storage_root() -> Path:
    root = Path(get_settings().storage_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve(storage_key: str) -> Path:
    root = storage_root()
    candidate = (root / storage_key).resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError(f"Storage key escapes the storage root: {storage_key}")
    return candidate


def build_key(project_id, filename: str, prefix: str = "assets") -> str:
    suffix = Path(filename or "").suffix.lower()[:12]
    digest = hashlib.sha1((filename or "").encode()).hexdigest()[:8]
    now = datetime.now(UTC)
    return f"{prefix}/{project_id}/{now:%Y/%m}/{now:%Y%m%d%H%M%S}-{digest}{suffix}"


def checksum_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_bytes(storage_key: str, data: bytes) -> Path:
    path = resolve(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


def copy_into(storage_key: str, source: Path) -> Path:
    path = resolve(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    shutil.copyfile(source, tmp)
    tmp.replace(path)
    return path


def exists(storage_key: str) -> bool:
    try:
        return resolve(storage_key).is_file()
    except ValueError:
        return False


def path_of(storage_key: str) -> Path:
    return resolve(storage_key)


def purge_temp_files(max_age_seconds: int = 3600) -> int:
    """Remove stale ``*.tmp`` / ``*.part`` files left behind by interrupted writes."""
    root = storage_root()
    cutoff = time.time() - max_age_seconds
    removed = 0
    for pattern in ("*.tmp", "*.part"):
        for path in root.rglob(pattern):
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
    return removed


# ----------------------------------------------------------------- signed access


def _signing_key() -> bytes:
    """签名密钥取自应用密钥：换密钥即让全部旧链接同时失效。"""
    return get_settings().secret_key.encode("utf-8")


def sign_download(storage_key: str, *, expires_at: int) -> str:
    """对「存储键 + 过期时间」签名；签名不覆盖文件名，避免中文名参与校验。"""
    message = f"{storage_key}\n{expires_at}".encode()
    return hmac.new(_signing_key(), message, hashlib.sha256).hexdigest()


def signed_download_expiry(ttl_seconds: int | None = None) -> int:
    ttl = ttl_seconds if ttl_seconds is not None else get_settings().storage_signed_url_ttl_seconds
    return int(time.time()) + max(int(ttl), 1)


def verify_download(storage_key: str, *, expires_at: int, signature: str) -> bool:
    """过期或签名不符一律拒绝；过期判定先于比较，避免把过期链接当有效链接重放。"""
    if expires_at < int(time.time()):
        return False
    return hmac.compare_digest(sign_download(storage_key, expires_at=expires_at), signature)


def delete(storage_key: str) -> bool:
    """删除一个对象；文件不存在按「已不存在」处理，重复清理是幂等的。"""
    try:
        path = resolve(storage_key)
    except ValueError:
        return False
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        return False
    return True


def size_of(storage_key: str) -> int:
    try:
        path = resolve(storage_key)
        return path.stat().st_size if path.is_file() else 0
    except (ValueError, OSError):
        return 0
