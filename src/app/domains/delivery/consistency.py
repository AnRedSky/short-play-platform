"""S5·DAT-08 跨对象一致性巡检：成片、时间线、终审与交付包定期核对。

单一项目的交付前校验已由 `delivery.service.delivery_consistency` 承担；这里做的是
可以定期批量跑的巡检：把交付域四类对象放在一起比对，产出带等级的差异清单，
既可在线查看，也可导出成表格交给质量负责人复核。
"""

import csv
import io
from typing import Any

from sqlalchemy.orm import Session

from app.domains.delivery import repository as delivery_repo
from app.domains.delivery import service as delivery_service
from app.domains.delivery.constants import FINAL_APPROVED, FINAL_LABELS, TIMELINE_FROZEN
from app.infrastructure import storage

# 巡检结论分两档：阻断表示这一版已经不能交付，告警表示需要人工确认但不一定返工。
LEVEL_BLOCKER = "阻断"
LEVEL_WARNING = "告警"

CSV_HEADER = ["项目编号", "项目名称", "集号", "检查项", "等级", "说明"]


def _finding(
    project: Any,
    *,
    code: str,
    level: str,
    text: str,
    episode: int | None = None,
) -> dict:
    return {
        "project": project.code,
        "project_name": project.title,
        "episode": episode,
        "code": code,
        "level": level,
        "text": text,
    }


def audit_project(db: Session, project: Any) -> list[dict]:
    """单项目巡检：逐集比对成片与时间线、终审覆盖范围、交付包与当前成片。"""
    findings: list[dict] = []
    outputs = delivery_service._latest_outputs(delivery_repo.list_outputs(db, project.id))
    consistency = delivery_service.delivery_consistency(db, project)
    for item in consistency["items"]:
        for diff in item["diffs"]:
            findings.append(
                _finding(
                    project,
                    code=f"CONSISTENCY_{diff['field'].upper()}",
                    level=LEVEL_BLOCKER,
                    text=diff["text"],
                    episode=item["episode"],
                )
            )

    # 成片文件是否还在存储里：包已冻结但文件丢失时，下载会失败，属于阻断项。
    for number, output in sorted(outputs.items()):
        asset = output.asset
        if asset is not None and not storage.exists(asset.storage_key):
            findings.append(
                _finding(
                    project,
                    code="OUTPUT_FILE_MISSING",
                    level=LEVEL_BLOCKER,
                    text="成片素材文件已不在存储里",
                    episode=number,
                )
            )

    package = delivery_repo.find_package_for_project(db, project.id)
    if package is not None:
        archived = {
            int(item.get("episode") or 0): item
            for item in ((package.manifest or {}).get("items") or [])
            if isinstance(item, dict)
        }
        for number, output in sorted(outputs.items()):
            item = archived.get(number)
            if item is None:
                findings.append(
                    _finding(
                        project,
                        code="PACKAGE_EPISODE_MISSING",
                        level=LEVEL_BLOCKER,
                        text="交付包冻结之后又出现了这一集的成片，包内版本已过期",
                        episode=number,
                    )
                )
                continue
            if str(item.get("output_id") or "") != str(output.id):
                findings.append(
                    _finding(
                        project,
                        code="PACKAGE_OUTPUT_STALE",
                        level=LEVEL_BLOCKER,
                        text="交付包内的成片不是当前这一条",
                        episode=number,
                    )
                )
            if str(item.get("checksum") or "") != output.checksum:
                findings.append(
                    _finding(
                        project,
                        code="PACKAGE_CHECKSUM_STALE",
                        level=LEVEL_BLOCKER,
                        text="交付包内的校验和与当前成片不一致",
                        episode=number,
                    )
                )
        for number in sorted(set(archived) - set(outputs)):
            findings.append(
                _finding(
                    project,
                    code="PACKAGE_EPISODE_ORPHAN",
                    level=LEVEL_WARNING,
                    text="交付包里有这一集，但当前成片台账已查不到",
                    episode=number,
                )
            )

    review = delivery_repo.latest_review(db, project.id)
    if review is not None and review.decision == FINAL_APPROVED:
        if not delivery_service.review_matches_outputs(review, outputs):
            findings.append(
                _finding(
                    project,
                    code="REVIEW_STALE",
                    level=LEVEL_BLOCKER,
                    text="终审绑定的成片已被换版，结论已过期",
                )
            )
    elif package is not None:
        decision = FINAL_LABELS.get(review.decision if review else "", "未终审")
        findings.append(
            _finding(
                project,
                code="PACKAGE_WITHOUT_APPROVAL",
                level=LEVEL_WARNING,
                text=f"已冻结交付包，但当前终审状态为「{decision}」",
            )
        )

    for number, output in sorted(outputs.items()):
        if output.timeline is not None and output.timeline.status != TIMELINE_FROZEN:
            findings.append(
                _finding(
                    project,
                    code="TIMELINE_NOT_FROZEN",
                    level=LEVEL_BLOCKER,
                    text="成片所依据的时间线已不是冻结状态",
                    episode=number,
                )
            )
    return findings


def audit(db: Session, projects: list[Any]) -> dict:
    """批量巡检：按项目逐个核对，汇总差异条数与受影响项目。"""
    findings: list[dict] = []
    blocked: dict[str, Any] = {}
    for project in projects:
        rows = audit_project(db, project)
        findings.extend(rows)
        if any(row["level"] == LEVEL_BLOCKER for row in rows):
            blocked[project.code] = project
    affected = sorted({item["project"] for item in findings})
    blockers = [item for item in findings if item["level"] == LEVEL_BLOCKER]
    return {
        "items": findings,
        "summary": {
            "projects": len(projects),
            "findings": len(findings),
            "blockers": len(blockers),
            "warnings": len(findings) - len(blockers),
            "affected_projects": affected,
        },
        "blocked_projects": list(blocked.values()),
    }


def to_csv(report: dict) -> bytes:
    """差异清单导出：列固定、一行一条，用表格工具就能按项目与集号筛。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for item in report["items"]:
        writer.writerow(
            [
                item["project"],
                item["project_name"],
                item["episode"] if item["episode"] is not None else "",
                item["code"],
                item["level"],
                item["text"],
            ]
        )
    return buffer.getvalue().encode("utf-8-sig")


def notify_findings(
    db: Session,
    *,
    report: dict,
    actor_user_id,
) -> int:
    """有阻断项时给项目负责人发一条可处理的通知，同一项目同一轮只发一条。"""
    from app.domains.notifications import service as notifications_service

    counts: dict[str, int] = {}
    for item in report["items"]:
        if item["level"] == LEVEL_BLOCKER:
            counts[item["project"]] = counts.get(item["project"], 0) + 1
    sent = 0
    for project in report["blocked_projects"]:
        if project.owner_user_id is None:
            continue
        total = counts.get(project.code, 0)
        first = next(
            (
                item["text"]
                for item in report["items"]
                if item["project"] == project.code and item["level"] == LEVEL_BLOCKER
            ),
            "",
        )
        notifications_service.merge_notification(
            db,
            organization_id=project.organization_id,
            recipient_user_id=project.owner_user_id,
            notification_type="一致性告警",
            title=f"《{project.title}》巡检发现 {total} 处不一致",
            link=f"post/delivery?project={project.code}",
            object_type="consistency_audit",
            object_key=f"project:{project.id}:consistency_audit",
            project_id=project.id,
            reason=first,
            impact="存在阻断项的版本不能继续交付或对外发布",
            action_hint="按差异清单逐条回对应阶段处理后重新巡检",
            created_by=actor_user_id,
            metadata={"project_code": project.code, "findings": total},
        )
        sent += 1
    return sent
