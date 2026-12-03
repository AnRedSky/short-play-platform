"""从质检报告的检测对象或版本里解析集号。

整剧聚合与分集清单都要回答「这份报告属于第几集」，解析口径必须一处定义，
否则两个页面对同一份报告可能给出不同的集号。
"""

import re

from app.domains.quality.models import QualityReport

EPISODE_PATTERNS = (
    re.compile(r"第\s*(\d+)\s*集"),
    re.compile(r"\bEP\s*0*(\d+)\b", re.IGNORECASE),
    re.compile(r"\bE\s*0*(\d+)\b", re.IGNORECASE),
)


def episode_of_text(*texts: str | None) -> int | None:
    for text in texts:
        for pattern in EPISODE_PATTERNS:
            match = pattern.search(text or "")
            if match:
                number = int(match.group(1))
                if number > 0:
                    return number
    return None


def episode_of(report: QualityReport) -> int | None:
    """从检测对象或版本里解析集号；两处都取不到时返回空，交给调用方归入未标集。"""
    return episode_of_text(report.object_label, report.version)
