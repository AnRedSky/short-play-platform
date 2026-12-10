"""B-06 cost, budget and ledger HTTP contract."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_permission
from app.dependencies.db import get_db
from app.dependencies.pagination import PaginationParams, get_pagination
from app.domains.audit import service as audit_service
from app.domains.costs import billing as billing_service
from app.domains.costs import reconcile as reconcile_service
from app.domains.costs import repository as costs_repo
from app.domains.costs import service as costs_service
from app.domains.costs.constants import (
    BUDGET_STATE_EXCEEDED,
    BUDGET_STATE_NORMAL,
    BUDGET_STATE_UNSET,
    BUDGET_STATE_WARNING,
)
from app.domains.projects import repository as projects_repo
from app.domains.projects import service as projects_service
from app.public.exceptions import conflict, not_found
from app.public.schemas import envelope
from app.utils.datetime import utcnow

router = APIRouter(tags=["costs"])


class BudgetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: float = Field(ge=0, le=100_000_000)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("total")
    @classmethod
    def _round_money(cls, value: float) -> float:
        return round(value, 2)


class LedgerRepair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dryRun: bool = False


def _accessible_ids(db: Session, principal: Principal) -> list[UUID]:
    return projects_repo.list_accessible_project_ids(
        db,
        principal.organization_id,
        user_id=principal.user.id,
        manage="project.manage" in principal.permissions,
    )


def _project_id_filter(db: Session, principal: Principal, project: str | None) -> UUID | None:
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


@router.get("/costs")
def list_costs(
    project: str | None = None,
    status: str | None = None,
    cap: str | None = None,
    search: str | None = None,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    project_id = _project_id_filter(db, principal, project)
    rows, total = costs_repo.list_usage(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=project_id,
        status=status,
        cap=cap,
        search=search,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope(
        [costs_service.serialize_usage(row) for row in rows], pagination.meta(total)
    )


@router.get("/costs/summary")
def cost_summary(
    project: str | None = None,
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    project_id = _project_id_filter(db, principal, project)
    data = costs_repo.summary(
        db, project_ids=_accessible_ids(db, principal), project_id=project_id
    )
    return envelope(data)


@router.get("/costs/ledger-check")
def cost_ledger_check(
    project: str | None = None,
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    """台账自检：按单位折算复算每行金额，点出与账面不符的行，供对账人核对。

    只读，不改任何金额；历史行属于钱数，由人确认后再处置。
    """
    project_id = _project_id_filter(db, principal, project)
    data = reconcile_service.check_ledger(
        db, project_ids=_accessible_ids(db, principal), project_id=project_id
    )
    return envelope(data)


@router.post("/costs/ledger-repair")
def repair_cost_ledger(
    payload: LedgerRepair,
    request: Request,
    principal: Principal = Depends(require_permission("cost.manage")),
    db: Session = Depends(get_db),
) -> dict:
    """按复算值回填历史行：预演只算不写，执行后重算项目累计并把改动写进审计。

    只处理「复算不为零且与账面差额超过一分钱」的行；同一份台账重复执行不会二次改动。
    """
    data = reconcile_service.repair_ledger(
        db,
        project_ids=_accessible_ids(db, principal),
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        dry_run=payload.dryRun,
    )
    # 预演不写库，执行才写；两种情况都由本接口自己提交事务。
    db.commit()
    return envelope(data)


@router.get("/costs/statement")
def cost_statement(
    project: str | None = None,
    cap: str | None = None,
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    """账单口径：按能力汇总数量与金额，失败、对账状态与单位不一致分列，供财务核对。"""
    project_id = _project_id_filter(db, principal, project)
    data = billing_service.statement(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=project_id,
        capability=cap,
    )
    return envelope(data)


@router.get("/costs/statement/export")
def export_cost_statement(
    project: str | None = None,
    cap: str | None = None,
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> Response:
    """账单导出：按能力逐行，末行合计，直接交给对账方。"""
    project_id = _project_id_filter(db, principal, project)
    data = billing_service.statement(
        db,
        project_ids=_accessible_ids(db, principal),
        project_id=project_id,
        capability=cap,
    )
    payload = billing_service.to_csv(data)
    stamp = utcnow().strftime("%Y%m%d")
    return Response(
        content=payload.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="cost-statement-{stamp}.csv"',
        },
    )


@router.get("/budgets")
def list_budgets(
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    project_ids = _accessible_ids(db, principal)
    projects = costs_repo.list_budget_projects(
        db, organization_id=principal.organization_id, project_ids=project_ids
    )
    rows = [costs_service.serialize_budget(project) for project in projects]
    total = sum(row["total"] for row in rows)
    used = sum(row["used"] for row in rows)
    reserve = sum(row["reserve"] for row in rows)
    if total <= 0:
        state = BUDGET_STATE_UNSET
    elif used >= total:
        state = BUDGET_STATE_EXCEEDED
    elif used >= total * 0.85:
        state = BUDGET_STATE_WARNING
    else:
        state = BUDGET_STATE_NORMAL
    enterprise = {
        "id": "enterprise",
        "scope": "企业",
        "name": "企业可见范围 AI 预算",
        "project": "—",
        "total": total,
        "used": used,
        "reserve": reserve,
        "state": state,
        "owner": "—",
        "currency": "CNY",
    }
    return envelope([enterprise, *rows], {"total": len(rows) + 1})


@router.get("/projects/{project_id}/costs")
def project_costs(
    project_id: UUID,
    pagination: PaginationParams = Depends(get_pagination),
    principal: Principal = Depends(require_permission("cost.read")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
    )
    rows, total = costs_repo.list_usage(
        db,
        project_ids=[project.id],
        project_id=project.id,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return envelope(
        [costs_service.serialize_usage(row) for row in rows], pagination.meta(total)
    )


@router.patch("/projects/{project_id}/budget")
def update_budget(
    project_id: UUID,
    payload: BudgetUpdate,
    request: Request,
    principal: Principal = Depends(require_permission("cost.manage")),
    db: Session = Depends(get_db),
) -> dict:
    project = projects_service.get_accessible_project(
        db,
        project_id,
        user_id=principal.user.id,
        permissions=principal.permissions,
        permission_needed="cost.manage",
        for_update=True,
    )
    costs_service.refresh_project_totals(db, project.id)
    if payload.total < float(project.actual or 0):
        raise conflict(
            "Budget cannot be lower than the recorded actual cost",
            {"total": payload.total, "actual": float(project.actual or 0)},
        )
    previous = float(project.budget or 0)
    project.budget = payload.total
    db.flush()
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        action="project.budget.updated",
        resource_type="project",
        resource_id=str(project.id),
        request_id=getattr(request.state, "request_id", None),
        details={"from": previous, "to": payload.total, "reason": payload.reason},
    )
    db.commit()
    db.refresh(project)
    return envelope(costs_service.serialize_budget(project))
