"""合规域业务规则：授权到期由后端判定，台账回执直接给页面可用字段。"""

from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.compliance import repository as compliance_repo
from app.domains.compliance.models import RightRecord
from app.domains.projects.models import Project
from app.public.exceptions import ConflictError


def effective_status(row: RightRecord) -> str:
    """到期日已过即为已过期，不再依赖登记时的状态字面值。"""
    if row.expires_on is not None and row.expires_on < date.today():
        return "已过期"
    return row.status


def serialize_right(row: RightRecord, project: Project | None) -> dict:
    return {
        "id": str(row.id),
        "code": row.code,
        "project_id": str(row.project_id),
        "project_code": project.code if project is not None else "",
        "project_name": project.title if project is not None else "",
        "subject": row.subject,
        "kind": row.kind,
        "owner": row.owner,
        "proof": row.proof,
        "scope_note": row.scope_note,
        "region": row.region,
        "term": row.term,
        "commercial": row.commercial,
        "expires_on": row.expires_on.isoformat() if row.expires_on else None,
        "status": effective_status(row),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def create_right(
    db: Session,
    *,
    project: Project,
    payload: dict,
    created_by: UUID | None,
) -> RightRecord:
    exists = compliance_repo.find_right(db, project.id, payload["subject"], payload["kind"])
    if exists is not None:
        raise ConflictError(
            f"项目内已有「{payload['subject']}」的{payload['kind']}授权记录",
            code="right_record_exists",
        )
    row = RightRecord(
        project_id=project.id,
        code=compliance_repo.next_right_code(db),
        created_by=created_by,
        **payload,
    )
    db.add(row)
    db.flush()
    return row
