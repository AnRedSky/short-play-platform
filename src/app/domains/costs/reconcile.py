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

from app.domains.costs.billing import capability_text
from app.domains.costs.constants import DEFAULT_CURRENCY, DEFAULT_FAILURE_RATIO
from app.domains.generation.models import UsageRecord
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
    失败行按统一失败比例折算，与记账时的口径一致。
    """
    base = Decimal(str(unit_price or 0)) * Decimal(max(int(quantity or 0), 1))
    if unit in TOKEN_UNITS:
        base = base / Decimal("1000")
    if failure:
        base = base * DEFAULT_FAILURE_RATIO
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


def check_ledger(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    sample_limit: int = SAMPLE_LIMIT,
) -> dict:
    """整台账自检：条数、账面与复算合计、差额，以及可供逐行核对的样本。"""
    query = select(UsageRecord).where(UsageRecord.project_id.in_(project_ids))
    if project_id is not None:
        query = query.where(UsageRecord.project_id == project_id)
    rows = list(db.scalars(query.order_by(UsageRecord.created_at)).all())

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
