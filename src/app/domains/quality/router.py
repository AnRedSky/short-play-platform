"""B-07 quality report and rule HTTP contract."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audit import service as audit_service
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.domains.quality import repository as quality_repo
from app.domains.quality import series as series_service
from app.domains.quality import service as quality_service
from app.domains.quality.constants import QUALITY_ENGINE, QUALITY_LEVELS
from app.domains.quality.schemas import (
    QualityAcceptRequest,
    QualityReworkCreate,
    QualityRuleUpdate,
    QualityRunRequest,
)
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["quality"])

LEVEL_OBJECTS = {
    "资产级": "角色、场景、道具与成片资产",
    "镜头级": "单镜头首帧、口型与安全区",
    "单集级": "单集成片完整性、音画与字幕",
    "整剧级": "跨集连续性、总规格与合规终审",
}


def _accessible_ids(db: Session, principal: Principal) -> list[UUID]:
    return projects_repo.list_accessible_project_ids(
        db,
        principal.organization_id,
        user_id=principal.user.id,
        manage="project.manage" in principal.permissions,
    )


def _project_filter(db: Session, principal: Principal, project: str | None) -> UUID | None:
    if not project:
        return None
    try:
        project_id = UUID(project)
    except ValueError:
        row = projects_repo.get_project_by_code(db, principal.organization_id, project)
        if row is None:
            raise not_found("Project not found") from None
        project_id = row.id
    if project_id not in _accessible_ids(db, principal):
        raise not_found("Project not found")
    return project_id


@router.get("/quality-levels")
def quality_levels(
    principal: Principal = Depends(require_permission("quality.read")),
) -> dict:
    return envelope(
        [
            {"level": level, "object": LEVEL_OBJECTS[level], "engine": QUALITY_ENGINE}
            for level in QUALITY_LEVELS
        ]
    )


@router.get("/quality/rules")
def quality_rules(
    level: str | None = None,
    all: bool = False,
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    """规则库：默认只给启用规则；`all=true` 连停用规则一起给，页面才解释得清。"""
    rows = quality_repo.list_all_rules(db) if all else quality_repo.list_rules(db, level)
    return envelope([quality_service.serialize_rule(row) for row in rows], {"total": len(rows)})


@router.patch("/quality/rules/{code}")
def update_quality_rule(
    code: str,
    payload: QualityRuleUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("quality.operate")),
    db: Session = Depends(get_db),
) -> dict:
    """调整规则即生成新版本：留档后再改值，已有报告按各自快照复现。"""
    rule = quality_repo.get_rule(db, code)
    if rule is None:
        raise not_found(f"质检规则 {code} 不存在")
    payload_data = payload.model_dump(exclude_none=True)
    note = str(payload_data.pop("note", "") or "")
    quality_service.update_rule(
        db,
        rule=rule,
        payload=payload_data,
        note=note,
        actor_user_id=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="quality.rule.updated",
        resource_type="quality_rule",
        resource_id=rule.code,
        request_id=request.headers.get("x-request-id"),
        details={"version": rule.version, "changed": sorted(payload_data.keys())},
    )
    db.commit()
    db.refresh(rule)
    return envelope(quality_service.serialize_rule(rule))


@router.get("/quality/rules/{code}/versions")
def quality_rule_versions(
    code: str,
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    """规则版本历史：每次调整一条，可见改了哪些字段与当时的参数。"""
    rule = quality_repo.get_rule(db, code)
    if rule is None:
        raise not_found(f"质检规则 {code} 不存在")
    rows = quality_repo.list_rule_versions(db, code)
    return envelope(
        [quality_service.serialize_rule_version(row) for row in rows], {"total": len(rows)}
    )


@router.get("/quality-reports")
def list_reports(
    project: str | None = None,
    level: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = quality_repo.list_reports(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        level=level,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope([quality_service.serialize_report(row) for row in rows], pagination.meta(total))


@router.get("/quality-issues")
def list_issues(
    report: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = quality_repo.list_issues(
        db,
        project_ids=_accessible_ids(db, principal),
        report_code=report,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope([quality_service.serialize_issue(row) for row in rows], pagination.meta(total))


@router.post("/projects/{project_id}/quality/runs", status_code=201)
def run_quality(
    project_id: UUID,
    payload: QualityRunRequest,
    principal: Principal = Depends(require_permission("quality.operate")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="quality.operate",
        for_update=True,
    )
    report = quality_service.run_quality(
        db,
        project=project,
        level=payload.level,
        version=payload.version,
        object_label=payload.object,
        checks=[check.model_dump() for check in payload.checks],
        note=payload.note,
        permissions=principal.permissions,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(report)
    return envelope(quality_service.serialize_report(report))


@router.get("/projects/{project_id}/quality/series-report")
def series_quality_report(
    project_id: UUID,
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    """整剧级质检报告：逐集最新结论、规则命中按集聚合、同角色跨集问题归并。"""
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="quality.read",
    )
    return envelope(series_service.build_series_report(db, project=project))


@router.post("/quality-reports/{code}/accept")
def accept_report(
    code: str,
    payload: QualityAcceptRequest,
    principal: Principal = Depends(require_permission("quality.operate")),
    db: Session = Depends(get_db),
) -> dict:
    report = quality_service.get_report_or_404(db, code)
    if report.project_id not in _accessible_ids(db, principal):
        raise not_found("Quality report not found")
    report = quality_service.accept_report(
        db, report=report, note=payload.note, actor_user_id=principal.user.id
    )
    db.commit()
    db.refresh(report)
    return envelope(quality_service.serialize_report(report))


@router.get("/quality-reworks")
def list_reworks(
    project: str | None = None,
    status: str | None = None,
    limit: int | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("quality.read")),
    db: Session = Depends(get_db),
) -> dict:
    """返工台账列表；``limit`` 兼容规格页的取数参数。"""
    size = limit or pagination.limit
    rows, total = quality_service.list_reworks(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        status=status,
        offset=pagination.offset,
        limit=size,
    )
    meta = pagination.meta(total)
    if limit:
        meta["limit"] = size
    return envelope([quality_service.serialize_rework(row) for row in rows], meta)


@router.post("/projects/{project_id}/quality/reworks", status_code=201)
def create_rework(
    project_id: UUID,
    payload: QualityReworkCreate,
    principal: Principal = Depends(require_permission("quality.operate")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="quality.operate",
        for_update=True,
    )
    rework = quality_service.create_rework(
        db,
        project=project,
        target=payload.target,
        type=payload.type,
        report_code=payload.report,
        note=payload.note,
        actor_user_id=principal.user.id,
    )
    db.commit()
    db.refresh(rework)
    return envelope(quality_service.serialize_rework(rework))
