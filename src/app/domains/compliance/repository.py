"""合规域查询与编号：台账编号由库内序列生成，并发登记不重号。"""

from datetime import date
from uuid import UUID

from sqlalchemy import Select, func, or_, select, text
from sqlalchemy.orm import Session

from app.domains.compliance.models import RightRecord
from app.domains.projects.models import Project


def next_right_code(db: Session) -> str:
    value = db.execute(text("SELECT nextval('right_record_code_seq')")).scalar_one()
    return f"RT-{int(value):04d}"


def list_rights(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    status: str | None = None,
    q: str | None = None,
    offset: int = 0,
    limit: int = 200,
) -> tuple[list[RightRecord], int]:
    query: Select = select(RightRecord)
    if project_id is not None:
        query = query.where(RightRecord.project_id == project_id)
    else:
        query = query.where(RightRecord.project_id.in_(project_ids))
    if status:
        today = date.today()
        if status == "已过期":
            query = query.where(RightRecord.expires_on.is_not(None), RightRecord.expires_on < today)
        else:
            query = query.where(
                RightRecord.status == status,
                or_(RightRecord.expires_on.is_(None), RightRecord.expires_on >= today),
            )
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                RightRecord.code.ilike(pattern),
                RightRecord.subject.ilike(pattern),
                RightRecord.owner.ilike(pattern),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(
        query.order_by(RightRecord.created_at.desc(), RightRecord.code.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total


def get_right(db: Session, code: str) -> RightRecord | None:
    return db.scalar(select(RightRecord).where(RightRecord.code == code))


def find_right(db: Session, project_id: UUID, subject: str, kind: str) -> RightRecord | None:
    return db.scalar(
        select(RightRecord).where(
            RightRecord.project_id == project_id,
            RightRecord.subject == subject,
            RightRecord.kind == kind,
        )
    )


def project_codes(db: Session, project_ids: list[UUID]) -> dict[UUID, Project]:
    if not project_ids:
        return {}
    rows = db.scalars(select(Project).where(Project.id.in_(project_ids))).all()
    return {row.id: row for row in rows}
