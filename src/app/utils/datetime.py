"""Time helpers so every domain uses one timezone convention."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_DISPLAY_TIMEZONE = "Asia/Shanghai"


def utcnow() -> datetime:
    """Timezone-aware current time in UTC."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """SQLAlchemy may hand back naive datetimes; normalise them to UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def display_zone() -> ZoneInfo:
    """展示时区：默认东八区，可用环境变量换成部署地时区；配错就退回默认，不让接口挂掉。"""
    from app.config.settings import get_settings

    name = (get_settings().display_timezone or DEFAULT_DISPLAY_TIMEZONE).strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_DISPLAY_TIMEZONE)


def to_display(value: datetime | None) -> datetime | None:
    """把库里的协调世界时时刻换算到展示时区；空值与不带时区的旧值都按协调世界时处理。"""
    if value is None:
        return None
    return ensure_utc(value).astimezone(display_zone())


def format_display(value: datetime | None, spec: str = "%Y-%m-%d %H:%M") -> str:
    """给界面用的时间文本；没有值时给破折号，避免一处空白一处横线。"""
    moment = to_display(value)
    if moment is None:
        return "—"
    return moment.strftime(spec)
