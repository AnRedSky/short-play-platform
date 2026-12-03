"""分集清单要显示「这一集最近一次质检结论」，取数口径与整剧聚合保持一致。

只认单集级报告，且必须能从检测对象或版本里解析出集号；同一集跑过多次时取最新一份
（``list_project_reports`` 按时间正序返回，后面的覆盖前面的）。没有报告时该集不出现在
结果里，页面据此显示「未开始」，而不是把缺省值当成真实结论。
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.quality import repository as quality_repo
from app.domains.quality.episode_ref import episode_of
from app.utils.datetime import format_display


def latest_episode_results(db: Session, project_id: UUID) -> dict[int, dict]:
    results: dict[int, dict] = {}
    for report in quality_repo.list_project_reports(db, project_id):
        if report.level != "单集级":
            continue
        number = episode_of(report)
        if number is None:
            continue
        results[number] = {
            "qc": report.result,
            "report": report.code,
            "at": format_display(report.created_at) if report.created_at else "",
        }
    return results
