"""B-07 quality rule evaluation, manual acceptance and rework ledger."""

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.projects import service as projects_service
from app.domains.projects.state_machine import normalize_status
from app.domains.quality import repository as quality_repo
from app.domains.quality.constants import QUALITY_ENGINE, QUALITY_LEVELS
from app.domains.quality.models import (
    REWORK_ROUND_LIMIT,
    QualityIssue,
    QualityReport,
    QualityRework,
    QualityRule,
)
from app.public.constants import ErrorCode
from app.public.exceptions import AppError, not_found, validation_error
from app.utils.datetime import utcnow

OPEN_ISSUE_STATUSES = ("待处理", "处理中")


def _severity_label(rule: QualityRule, status: str) -> str:
    if status == "FAIL":
        return "高" if rule.severity == "blocker" else "中"
    return "中" if rule.severity == "blocker" else "低"


def run_quality(
    db: Session,
    *,
    project: Any,
    level: str,
    version: str,
    object_label: str | None,
    checks: list[dict],
    note: str,
    permissions: frozenset[str],
    actor_user_id: UUID,
) -> QualityReport:
    if level not in QUALITY_LEVELS:
        raise validation_error(f"Unknown quality level '{level}'")
    if normalize_status(project.status) != "质量检测中":
        raise AppError(
            "项目当前不在质量检测中，不能写入质检报告",
            code=ErrorCode.QUALITY_PROJECT_NOT_IN_CHECK,
            status_code=409,
            details={"status": project.status},
        )

    rules = quality_repo.list_rules(db, level)
    rule_by_code = {rule.code: rule for rule in rules}
    supplied: dict[str, dict] = {}
    for check in checks:
        code = str(check.get("rule_code") or "")
        if code not in rule_by_code:
            raise AppError(
                f"规则 {code} 不属于 {level}",
                code=ErrorCode.QUALITY_RULE_UNKNOWN,
                status_code=422,
                details={"rule_code": code, "level": level},
            )
        if code in supplied:
            raise validation_error(f"Rule {code} is checked more than once")
        supplied[code] = check

    failed: list[tuple[QualityRule, dict]] = []
    review: list[tuple[QualityRule, dict]] = []
    for rule in rules:
        check = supplied.get(rule.code, {"status": "PASS"})
        status = str(check.get("status") or "PASS")
        if status not in {"PASS", "REVIEW_REQUIRED", "FAIL"}:
            raise validation_error(f"Unknown check status '{status}'")
        if status == "FAIL":
            failed.append((rule, check))
        elif status == "REVIEW_REQUIRED":
            review.append((rule, check))

    result = "FAIL" if failed else ("REVIEW_REQUIRED" if review else "PASS")
    report_code = f"QR-{project.code}-{quality_repo.report_count(db, project.id) + 1:03}"
    report = quality_repo.add_report(
        db,
        project_id=project.id,
        code=report_code,
        level=level,
        object_label=object_label or f"{project.code} / {level}",
        version=version,
        result=result,
        items=len(rules),
        issue_count=len(failed) + len(review),
        review_count=len(review),
        fail_count=len(failed),
        engine=QUALITY_ENGINE,
        ruleset_version=max((rule.version for rule in rules), default=1),
        note=note,
        actor_user_id=actor_user_id,
    )

    for rule, check in [*failed, *review]:
        status = str(check.get("status") or "REVIEW_REQUIRED")
        quality_repo.add_issue(
            db,
            report_id=report.id,
            rule_code=rule.code,
            dimension=rule.dimension,
            location=str(check.get("location") or "整份成片"),
            severity=_severity_label(rule, status),
            blocking=status == "FAIL",
            action=str(check.get("action") or rule.action),
            auto_fix=rule.auto_fix,
            note=str(check.get("note") or rule.description),
        )

    if result == "FAIL":
        projects_service.transition_project(
            db,
            project,
            action="failQc",
            reason=f"{report_code} 存在阻断项，自动退回后期" + (f"：{note}" if note else ""),
            expected_state=project.status,
            permissions=permissions,
            actor_user_id=actor_user_id,
        )
    db.flush()
    return report


def serialize_report(report: QualityReport) -> dict:
    project = report.project
    return {
        "id": report.code,
        "project": project.code if project is not None else "—",
        "projectName": project.title if project is not None else "—",
        "object": report.object_label,
        "level": report.level,
        "version": report.version,
        "result": report.result,
        "items": report.items,
        "issues": report.issue_count,
        "review": report.review_count,
        "fail": report.fail_count,
        "engine": report.engine,
        "note": report.note,
        "at": report.created_at.strftime("%Y-%m-%d %H:%M") if report.created_at else "—",
        "accepted": report.accepted_at is not None,
        "acceptNote": report.accept_note,
        "decidedAt": (
            report.accepted_at.strftime("%Y-%m-%d %H:%M") if report.accepted_at else ""
        ),
    }


def get_report_or_404(db: Session, code: str) -> QualityReport:
    report = quality_repo.get_report_by_code(db, code)
    if report is None:
        raise not_found("Quality report not found", details={"report": code})
    return report


def accept_report(
    db: Session,
    *,
    report: QualityReport,
    note: str,
    actor_user_id: UUID,
) -> QualityReport:
    """人工确认报告结论：确认一次即锁定，阻断项未关闭时不允许确认。"""
    if report.accepted_at is not None:
        raise AppError(
            "该质检报告已确认，不能重复确认",
            code=ErrorCode.QUALITY_REPORT_ALREADY_ACCEPTED,
            status_code=409,
            details={"report": report.code},
        )
    open_blocking = [
        issue.rule_code
        for issue in report.issues
        if issue.blocking and issue.status in OPEN_ISSUE_STATUSES
    ]
    if report.result == "FAIL" and open_blocking:
        raise AppError(
            "存在未关闭的阻断项，须先完成返工再确认结论",
            code=ErrorCode.QUALITY_ISSUES_OPEN,
            status_code=409,
            details={"report": report.code, "rules": open_blocking},
        )
    report.accepted_at = utcnow()
    report.accepted_by_user_id = actor_user_id
    report.accept_note = note
    db.flush()
    return report


def create_rework(
    db: Session,
    *,
    project: Any,
    target: str,
    type: str,
    report_code: str | None,
    note: str,
    actor_user_id: UUID,
) -> QualityRework:
    target = target.strip()
    if not target:
        raise validation_error("Rework target is required")
    report = None
    if report_code:
        report = quality_repo.get_report_by_code(db, report_code)
        if report is None or report.project_id != project.id:
            raise not_found("Quality report not found", details={"report": report_code})
    if quality_repo.find_open_rework(db, project.id, target) is not None:
        raise AppError(
            "同一对象只允许一个进行中的返工单",
            code=ErrorCode.QUALITY_REWORK_IN_PROGRESS,
            status_code=409,
            details={"target": target},
        )
    round_no = quality_repo.count_reworks_for_target(db, project.id, target) + 1
    status = "转人工" if round_no >= REWORK_ROUND_LIMIT else "进行中"
    return quality_repo.add_rework(
        db,
        project_id=project.id,
        code=f"RW-{project.code}-{quality_repo.rework_count(db, project.id) + 1:03}",
        target=target,
        type=type,
        report_id=report.id if report is not None else None,
        round=round_no,
        status=status,
        note=note,
        actor_user_id=actor_user_id,
    )


def list_reworks(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None,
    status: str | None,
    offset: int,
    limit: int,
) -> tuple[list[QualityRework], int]:
    return quality_repo.list_reworks(
        db,
        project_ids=project_ids,
        project_id=project_id,
        status=status,
        offset=offset,
        limit=limit,
    )


def serialize_rework(rework: QualityRework) -> dict:
    project = rework.project
    report = rework.report
    return {
        "id": rework.code,
        "project": project.code if project is not None else "—",
        "projectName": project.title if project is not None else "—",
        "target": rework.target,
        "type": rework.type,
        "report": report.code if report is not None else "",
        "round": rework.round,
        "cost": float(rework.cost),
        "status": rework.status,
        "note": rework.note,
        "at": rework.created_at.strftime("%Y-%m-%d %H:%M") if rework.created_at else "—",
    }


def serialize_issue(issue: QualityIssue) -> dict:
    return {
        "id": str(issue.id),
        "report": issue.report.code,
        "dim": issue.dimension,
        "where": issue.location,
        "level": issue.severity,
        "action": issue.action,
        "auto": "是" if issue.auto_fix else "否",
        "blocking": issue.blocking,
        "status": issue.status,
        "note": issue.note,
    }


def serialize_rule(rule: QualityRule) -> dict:
    return {
        "code": rule.code,
        "level": rule.level,
        "dimension": rule.dimension,
        "severity": rule.severity,
        "description": rule.description,
        "action": rule.action,
        "auto": rule.auto_fix,
        "version": rule.version,
    }
