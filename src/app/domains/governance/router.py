"""B-36 治理明细 HTTP 契约：调用流水、风险清单、能力接入、成员授权与离职移交。"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.compliance import repository as compliance_repo
from app.domains.governance import repository as governance_repo
from app.domains.governance import service as governance_service
from app.domains.projects import repository as projects_repo
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["governance"])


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


@router.get("/invocations")
def list_invocations(
    project: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = governance_repo.list_invocations(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope(
        [
            governance_service.serialize_invocation(row, attempt, task)
            for row, attempt, task in rows
        ],
        pagination.meta(total),
    )


@router.get("/risks")
def list_risks(
    project: str | None = None,
    level: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("compliance.read")),
    db: Session = Depends(get_db),
) -> dict:
    """风险清单由三类事实推导：过期授权、未关闭阻断项、预算超限，不另立台账。"""
    project_ids = _accessible_ids(db, principal)
    project_id = _project_filter(db, principal, project)
    if project_id is not None:
        project_ids = [project_id]
    projects = compliance_repo.project_codes(db, project_ids)

    rows: list[dict] = [
        governance_service.serialize_risk_of_rights(row, projects.get(row.project_id))
        for row in governance_repo.list_expired_rights(
            db, today=date.today(), project_ids=project_ids
        )
    ]
    rows.extend(
        governance_service.serialize_risk_of_issue(issue, report, projects.get(report.project_id))
        for issue, report in governance_repo.list_blocking_issues(db, project_ids=project_ids)
    )
    rows.extend(
        governance_service.serialize_risk_of_budget(row)
        for row in governance_repo.list_overrun_projects(db, project_ids=project_ids)
    )
    if level:
        rows = [row for row in rows if row["level"] == level]
    total = len(rows)
    page_rows = rows[pagination.offset : pagination.offset + pagination.limit]
    return envelope(page_rows, pagination.meta(total))


@router.get("/video-capabilities")
def list_video_capabilities(
    principal: Principal = Depends(require_permission("platform.read")),
    db: Session = Depends(get_db),
) -> dict:
    routes = governance_repo.list_capability_routes(
        db, organization_id=principal.organization_id
    )
    profile_ids = [
        profile_id
        for route in routes
        for profile_id in (route.primary_profile_id, route.backup_profile_id)
        if profile_id
    ]
    profiles = governance_repo.profiles_by_id(db, profile_ids)
    rows = [
        governance_service.serialize_capability(
            route,
            profiles.get(route.primary_profile_id) if route.primary_profile_id else None,
            profiles.get(route.backup_profile_id) if route.backup_profile_id else None,
        )
        for route in routes
    ]
    return envelope(rows, {"total": len(rows)})


@router.get("/orgs/grants")
def list_grants(
    project: str | None = None,
    q: str | None = None,
    principal: Principal = Depends(require_permission("enterprise.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows = governance_repo.list_project_members(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        query=q,
    )
    data = [
        governance_service.serialize_grant(member, project_row, user)
        for member, project_row, user in rows
    ]
    return envelope(data, {"total": len(data)})


@router.get("/orgs/handovers")
def list_handovers(
    q: str | None = Query(default=None, description="按离职人或接手人的姓名、账号匹配"),
    days: int | None = Query(default=None, ge=1, le=3650, description="只看最近若干天的记录"),
    month: str | None = Query(
        default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="只看某个月，按中国时区切分"
    ),
    principal: Principal = Depends(require_permission("enterprise.read")),
    db: Session = Depends(get_db),
) -> dict:
    rows = governance_repo.list_offboarding(
        db, organization_id=principal.organization_id, query=q, days=days, month=month
    )
    # 台账要能回溯到具体项目与角色：编号在这里一次性还原，避免每行回查一遍。
    revoked_ids: list[str] = []
    role_codes: list[str] = []
    for record, _user, _handover in rows:
        details = record.details or {}
        revoked_ids.extend(
            str(item)
            for item in (
                details.get("revoked_project_codes") or details.get("revoked_projects") or []
            )
        )
        role_codes.extend(str(item) for item in (details.get("revoked_role_codes") or []))
    project_codes = governance_repo.project_codes(db, revoked_ids)
    role_names = governance_repo.role_names(
        db, organization_id=principal.organization_id, codes=role_codes
    )
    data = [
        governance_service.serialize_handover(
            record, user, handover_user, project_codes=project_codes, role_names=role_names
        )
        for record, user, handover_user in rows
    ]
    return envelope(data, {"total": len(data)})
