"""SUP-12 用量计量与账单口径：按能力计费单位汇总，导出可对账账单。

计量单位以能力字典为唯一口径：台账里记录的单位若与字典不同（如按次记的调用
被当成「次」而字典要求「秒」），账单会把这类条目单独计数并点名，供对账时先改
口径而不是先怀疑金额。
"""

import csv
import io
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.costs.constants import (
    BILLING_STATUS_CONFIRMED,
    BILLING_STATUS_DISPUTED,
    CAPABILITY_LABELS,
    DEFAULT_CURRENCY,
)
from app.domains.generation.models import UsageRecord
from app.domains.models.constants import CAPABILITY_BY_CODE
from app.utils.datetime import utcnow

# 台账里的英文单位与能力字典的中文单位之间的等价关系，用于判断口径是否一致。
UNIT_ALIASES: dict[str, str] = {
    "call": "次",
    "calls": "次",
    "image": "张",
    "images": "张",
    "second": "秒",
    "seconds": "秒",
    "minute": "分钟",
    "minutes": "分钟",
    "tokens": "tokens",
    "token": "tokens",
    "kchars": "千字符",
    "thousand_chars": "千字符",
    "track": "首",
    "song": "首",
    "item": "条",
    "items": "条",
}

UNIT_TEXT: dict[str, str] = {
    "tokens": "千词元",
    "张": "张",
    "秒": "秒",
    "千字符": "千字符",
    "分钟": "分钟",
    "首": "首",
    "次": "次",
    "条": "条",
}


def capability_unit(capability: str) -> str:
    """能力字典里的计费单位：账单只认这里，台账里的单位只作比对。"""
    spec = CAPABILITY_BY_CODE.get(capability)
    return spec.unit if spec is not None else ""


def normalize_unit(unit: str) -> str:
    text = (unit or "").strip()
    if not text:
        return "次"
    return UNIT_ALIASES.get(text.lower(), text)


def unit_text(unit: str) -> str:
    return UNIT_TEXT.get(unit, unit or "未定义")


def capability_text(capability: str) -> str:
    if capability in CAPABILITY_LABELS:
        return CAPABILITY_LABELS[capability]
    spec = CAPABILITY_BY_CODE.get(capability)
    return spec.name if spec is not None else capability or "未知能力"


def _rows(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None,
    capability: str | None,
) -> list[UsageRecord]:
    query = select(UsageRecord).where(UsageRecord.project_id.in_(project_ids))
    if project_id is not None:
        query = query.where(UsageRecord.project_id == project_id)
    if capability:
        query = query.where(UsageRecord.capability == capability)
    return list(db.scalars(query.order_by(UsageRecord.created_at)).all())


def statement(
    db: Session,
    *,
    project_ids: list[UUID],
    project_id: UUID | None = None,
    capability: str | None = None,
) -> dict:
    """按能力出一份账单：数量、金额、失败与对账状态分开计，单位不一致单独点名。"""
    rows = _rows(db, project_ids=project_ids, project_id=project_id, capability=capability)
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row.capability or "unknown"
        group = groups.setdefault(
            key,
            {
                "capability": key,
                "name": capability_text(key),
                "unit": capability_unit(key),
                "entries": 0,
                "quantity": 0,
                "estimated_amount": 0.0,
                "amount": 0.0,
                "failed_entries": 0,
                "failed_amount": 0.0,
                "confirmed_amount": 0.0,
                "pending_amount": 0.0,
                "disputed_amount": 0.0,
                "unit_mismatch_entries": 0,
                "units": set(),
            },
        )
        group["entries"] += 1
        group["quantity"] += int(row.quantity or 0)
        group["estimated_amount"] += float(row.estimated_amount or 0)
        group["amount"] += float(row.amount or 0)
        group["units"].add(normalize_unit(row.unit))
        if row.failure:
            group["failed_entries"] += 1
            group["failed_amount"] += float(row.amount or 0)
        if row.billing_status == BILLING_STATUS_CONFIRMED:
            group["confirmed_amount"] += float(row.amount or 0)
        elif row.billing_status == BILLING_STATUS_DISPUTED:
            group["disputed_amount"] += float(row.amount or 0)
        else:
            group["pending_amount"] += float(row.amount or 0)
        expected = capability_unit(key)
        if expected and normalize_unit(row.unit) != expected:
            group["unit_mismatch_entries"] += 1

    items: list[dict] = []
    for group in groups.values():
        units = sorted(unit for unit in group.pop("units") if unit)
        quantity = group["quantity"]
        items.append(
            {
                **group,
                "unit_text": unit_text(group["unit"]),
                "recorded_units": units,
                "unit_mismatch": bool(
                    group["unit"] and units and any(unit != group["unit"] for unit in units)
                ),
                "avg_unit_price": round(group["amount"] / quantity, 4) if quantity else 0.0,
            }
        )
    items.sort(key=lambda item: item["amount"], reverse=True)

    totals = {
        "entries": sum(item["entries"] for item in items),
        "quantity": sum(item["quantity"] for item in items),
        "amount": round(sum(item["amount"] for item in items), 4),
        "failed_entries": sum(item["failed_entries"] for item in items),
        "failed_amount": round(sum(item["failed_amount"] for item in items), 4),
        "unit_mismatch_entries": sum(item["unit_mismatch_entries"] for item in items),
    }
    reconciliation = {
        "confirmed": round(sum(item["confirmed_amount"] for item in items), 4),
        "pending": round(sum(item["pending_amount"] for item in items), 4),
        "disputed": round(sum(item["disputed_amount"] for item in items), 4),
        "mismatched": totals["unit_mismatch_entries"],
    }
    hints: list[str] = []
    if totals["unit_mismatch_entries"]:
        hints.append(
            f"{totals['unit_mismatch_entries']} 条用量记录的单位与能力字典不一致，"
            "先统一口径再对账"
        )
    if reconciliation["pending"]:
        hints.append(f"待对账金额 {reconciliation['pending']} 元")
    if reconciliation["disputed"]:
        hints.append(f"争议金额 {reconciliation['disputed']} 元")
    return {
        "currency": DEFAULT_CURRENCY,
        "generated_at": utcnow().isoformat(),
        "groups": items,
        "totals": totals,
        "reconciliation": reconciliation,
        "hints": hints,
        "text": (
            f"共 {totals['entries']} 条用量、{totals['quantity']} 个计费单位、"
            f"金额 {totals['amount']} 元"
            + (f"；{'；'.join(hints)}" if hints else "；口径一致，可直接对账")
        ),
    }


CSV_HEADER = (
    "能力",
    "能力中文名",
    "计费单位",
    "笔数",
    "数量",
    "金额",
    "失败笔数",
    "失败金额",
    "单位均价",
    "已确认金额",
    "待对账金额",
    "争议金额",
    "单位不一致笔数",
    "币种",
)

# 币种在库里是国际代码，导出的表格是给对账人看的：代码翻中文，认不出的原样保留。
CURRENCY_TEXT = {"CNY": "人民币", "USD": "美元", "HKD": "港币", "EUR": "欧元"}


def currency_text(code: object) -> str:
    value = str(code or DEFAULT_CURRENCY).strip()
    return CURRENCY_TEXT.get(value.upper(), value)


def to_csv(data: dict) -> str:
    """导出台账口径的账单：表头中文，逐能力一行，末行合计，Excel 直接可读。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for item in data.get("groups", []):
        writer.writerow(
            (
                item["capability"],
                item["name"],
                item["unit_text"],
                item["entries"],
                item["quantity"],
                item["amount"],
                item["failed_entries"],
                item["failed_amount"],
                item["avg_unit_price"],
                item["confirmed_amount"],
                item["pending_amount"],
                item["disputed_amount"],
                item["unit_mismatch_entries"],
                currency_text(data.get("currency")),
            )
        )
    totals = data.get("totals", {})
    reconciliation = data.get("reconciliation", {})
    writer.writerow(
        (
            "合计",
            "全部能力",
            "—",
            totals.get("entries", 0),
            totals.get("quantity", 0),
            totals.get("amount", 0),
            totals.get("failed_entries", 0),
            totals.get("failed_amount", 0),
            "—",
            reconciliation.get("confirmed", 0),
            reconciliation.get("pending", 0),
            reconciliation.get("disputed", 0),
            totals.get("unit_mismatch_entries", 0),
            currency_text(data.get("currency")),
        )
    )
    return "\ufeff" + buffer.getvalue()
