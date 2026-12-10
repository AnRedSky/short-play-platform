"""台账自检：按当前单价与单位折算复算，把与账面对不上的行点名，不自动改数。

单位口径修复前写入的行，把「每千词元单价」当成「每词元单价」记了账：
一次几百词元的调用会被记成上千元，项目累计成本随之失真。历史行属于钱数，
不由系统自动回滚，这里只把「哪几行、差多少」列清楚，由对账人核对后处置。
"""

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.audit import service as audit_service
from app.domains.costs import service as costs_service
from app.domains.costs.billing import capability_text
from app.domains.costs.constants import BILLING_STATUS_CONFIRMED, DEFAULT_CURRENCY
from app.domains.generation.models import UsageRecord
from app.domains.projects.models import Project
from app.utils.datetime import format_display, utcnow

MONEY = Decimal("0.0001")
TOKEN_UNITS = {"token", "tokens"}
TOLERANCE = Decimal("0.01")
SAMPLE_LIMIT = 20


def expected_amount(
    *, unit: str, quantity: int, unit_price: Decimal, failure: bool
) -> Decimal:
    """按「费率单位折算」复算一行应记金额。

    词元行按每千词元计价，必须先除以一千；其余单位按次／张／秒直接相乘。
    失败行不计费，复算为零；账面若有钱就要被点出来，等着归零。
    """
    if failure:
        return Decimal("0.0000")
    base = Decimal(str(unit_price or 0)) * Decimal(max(int(quantity or 0), 1))
    if unit in TOKEN_UNITS:
        base = base / Decimal("1000")
    return base.quantize(MONEY)


def _target_of(row: UsageRecord) -> Decimal:
    return expected_amount(
        unit=str(row.unit or ""),
        quantity=int(row.quantity or 0),
        unit_price=Decimal(str(row.unit_price or 0)),
        failure=bool(row.failure),
    )


def _is_mismatch(row: UsageRecord) -> bool:
    booked = Decimal(str(row.amount or 0)).quantize(MONEY)
    return abs(booked - _target_of(row)) > TOLERANCE


def _rows_of(
    db: Session, *, project_ids: list[UUID], project_id: UUID | None
) -> list[UsageRecord]:
    query = select(UsageRecord).where(UsageRecord.project_id.in_(project_ids))
    if project_id is not None:
        query = query.where(UsageRecord.project_id == project_id)
    return list(db.scalars(query.order_by(UsageRecord.created_at)).all())


def check_ledger(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    sample_limit: int = SAMPLE_LIMIT,
) -> dict:
    """整台账自检：条数、账面与复算合计、差额，以及可供逐行核对的样本。"""
    rows = _rows_of(db, project_ids=project_ids, project_id=project_id)

    booked_total = Decimal("0")
    expected_total = Decimal("0")
    mismatched = 0
    samples: list[dict[str, Any]] = []
    for row in rows:
        booked = Decimal(str(row.amount or 0)).quantize(MONEY)
        target = _target_of(row)
        booked_total += booked
        expected_total += target
        if abs(booked - target) <= TOLERANCE:
            continue
        mismatched += 1
        if len(samples) < sample_limit:
            project = row.project
            samples.append(
                {
                    "id": row.code or f"CR-{row.id.hex[:6].upper()}",
                    "project": project.code if project is not None else "—",
                    "capability": row.capability,
                    "capability_text": capability_text(row.capability),
                    "quantity": int(row.quantity or 0),
                    "unit": row.unit,
                    "unit_price": float(row.unit_price or 0),
                    "booked": float(booked),
                    "expected": float(target),
                    "gap": float(booked - target),
                    "at": format_display(row.created_at),
                }
            )

    gap = (booked_total - expected_total).quantize(MONEY)
    hints: list[str] = []
    if mismatched:
        hints.append(
            f"{mismatched} 行金额与按单位折算复算的结果不一致，"
            f"账面合计 {booked_total} 元、复算 {expected_total} 元，差 {gap} 元；"
            "多为单位口径修复前写入，请核对后按行处置，系统不自动改数"
        )
    return {
        "currency": DEFAULT_CURRENCY,
        "generated_at": utcnow().isoformat(),
        "checked": len(rows),
        "mismatched": mismatched,
        "booked": float(booked_total),
        "expected": float(expected_total),
        "gap": float(gap),
        "samples": samples,
        "hints": hints,
    }


def repair_ledger(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    request_id: str | None = None,
    dry_run: bool = False,
) -> dict:
    """按复算值回填历史行：可预演、可重复执行，原始金额进审计。

    三条保护：复算为零的行不动（单价缺失不等于免费）；预演只算不写；
    回填后按项目重算累计，避免项目成本仍停在旧值。
    """
    rows = _rows_of(db, project_ids=project_ids, project_id=project_id)
    changes: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    touched: dict[UUID, float] = {}

    for row in rows:
        booked = Decimal(str(row.amount or 0)).quantize(MONEY)
        target = _target_of(row)
        if abs(booked - target) <= TOLERANCE:
            continue
        label = row.code or f"CR-{row.id.hex[:6].upper()}"
        if target <= 0 and not row.failure:
            skipped.append(
                {"id": label, "booked": float(booked), "reason": "复算为零，需人工确认单价"}
            )
            continue
        changes.append(
            {
                "id": label,
                "project": row.project.code if row.project is not None else "—",
                "booked": float(booked),
                "expected": float(target),
                "gap": float(booked - target),
            }
        )
        if row.project_id is not None and row.project_id not in touched:
            project = db.get(Project, row.project_id)
            touched[row.project_id] = float(project.actual or 0) if project is not None else 0.0
        if dry_run:
            continue
        row.amount = target
        if row.failure:
            # 失败不计费：状态直接定案，估算值留着说明「若成功会花多少」。
            row.billing_status = BILLING_STATUS_CONFIRMED
            row.billing_basis = "failure_free"
        else:
            row.estimated_amount = target
        row.updated_at = utcnow()

    projects: list[dict[str, Any]] = []
    if not dry_run and changes:
        db.flush()
        for touched_id, before in touched.items():
            project = costs_service.refresh_project_totals(db, touched_id)
            projects.append(
                {
                    "project": project.code,
                    "from": before,
                    "to": float(project.actual or 0),
                }
            )
        audit_service.record(
            db,
            actor_user_id=actor_user_id,
            action="costs.ledger.repaired",
            resource_type="usage_record",
            resource_id="ledger",
            request_id=request_id,
            details={
                "rows": len(changes),
                "skipped": len(skipped),
                "changes": changes,
            },
        )
    # 事务由写接口自己提交：这里只把改动落盘并刷出，提交动作在路由层。
    db.flush()

    booked_total = sum((Decimal(str(item["booked"])) for item in changes), Decimal("0"))
    expected_total = sum((Decimal(str(item["expected"])) for item in changes), Decimal("0"))
    return {
        "currency": DEFAULT_CURRENCY,
        "dry_run": dry_run,
        "repaired": len(changes),
        "skipped": len(skipped),
        "booked": float(booked_total.quantize(MONEY)),
        "expected": float(expected_total.quantize(MONEY)),
        "gap": float((booked_total - expected_total).quantize(MONEY)),
        "changes": changes,
        "skipped_rows": skipped,
        "projects": projects,
    }
