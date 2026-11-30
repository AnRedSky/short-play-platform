"""B-35 合规域 HTTP 契约：权利与授权台账。"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audit import service as audit_service
from app.domains.compliance import repository as compliance_repo
from app.domains.compliance import service as compliance_service
from app.domains.compliance.schemas import RightRecordCreate
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.public.exceptions import not_found
from app.public.schemas import envelope

router = APIRouter(tags=["compliance"])
READ = "compliance.read"
WRITE = "compliance.write"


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


@router.get("/rights")
def list_rights(
    project: str | None = None,
    status: str | None = None,
    q: str | None = Query(default=None, max_length=60),
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission(READ)),
    db: Session = Depends(get_db),
) -> dict:
    rows, total = compliance_repo.list_rights(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=_project_filter(db, principal, project),
        status=status,
        q=q,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    projects = compliance_repo.project_codes(db, [row.project_id for row in rows])
    return envelope(
        [
            compliance_service.serialize_right(row, projects.get(row.project_id))
            for row in rows
        ],
        pagination.meta(total),
    )


@router.post("/rights", status_code=201)
def create_right(
    payload: RightRecordCreate,
    request: Request,
    principal: Principal = Depends(require_permission(WRITE)),
    db: Session = Depends(get_db),
) -> dict:
    row = projects_repo.get_project_by_code(db, principal.organization_id, payload.project)
    if row is None:
        raise not_found("Project not found")
    project = projects_service.get_accessible_project(
        db,
        row.id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed=WRITE,
    )
    record = compliance_service.create_right(
        db,
        project=project,
        payload=payload.model_dump(exclude={"project"}),
        created_by=principal.user.id,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="rights.record.created",
        resource_type="right_record",
        resource_id=str(record.id),
        request_id=getattr(request.state, "request_id", None),
        details={
            "code": record.code,
            "project": project.code,
            "subject": record.subject,
            "kind": record.kind,
        },
    )
    db.commit()
    db.refresh(record)
    return envelope(compliance_service.serialize_right(record, project))
