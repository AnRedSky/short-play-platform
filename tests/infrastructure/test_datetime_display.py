"""界面时间口径：库里存协调世界时，出接口前统一换算到展示时区。"""

from datetime import UTC, datetime

from app.utils.datetime import format_display, to_display


def test_display_time_uses_the_deployment_timezone():
    moment = datetime(2026, 12, 3, 14, 13, tzinfo=UTC)
    assert format_display(moment) == "2026-12-03 22:13"
    assert to_display(moment) is not None


def test_naive_values_are_read_as_utc_not_local():
    naive = datetime(2026, 12, 3, 14, 13)
    assert format_display(naive) == "2026-12-03 22:13"


def test_missing_value_is_a_dash_not_a_blank():
    assert format_display(None) == "—"
    assert to_display(None) is None


def test_date_only_spec_is_supported():
    moment = datetime(2026, 12, 3, 20, 0, tzinfo=UTC)
    # 东八区已经是第二天凌晨，日期要跟着一起换算，不能只截时分。
    assert format_display(moment, "%Y-%m-%d") == "2026-12-04"
