"""台账自检：按单位折算复算，点出口径不一致的行，不自动改数。"""

import uuid
from decimal import Decimal

from app.domains.costs.reconcile import check_ledger, expected_amount
from app.domains.generation.models import UsageRecord


def _project(client, admin, *, code_prefix="ledger") -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"{code_prefix}-{uuid.uuid4().hex[:6]}", "name": "台账自检验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _usage(
    db_session,
    project_id: str,
    *,
    capability: str = "text_generation",
    unit: str = "token",
    quantity: int,
    unit_price: str,
    amount: str,
    failure: bool = False,
) -> UsageRecord:
    row = UsageRecord(
        project_id=uuid.UUID(project_id),
        provider_code="PRV-01",
        model_code="gemma-e4b",
        capability=capability,
        unit=unit,
        quantity=quantity,
        unit_price=Decimal(unit_price),
        estimated_amount=Decimal(amount),
        amount=Decimal(amount),
        failure=failure,
        billing_status="待对账" if failure else "已确认",
        currency="CNY",
    )
    db_session.add(row)
    db_session.commit()
    return row


def test_expected_amount_divides_tokens_by_thousand():
    def amount(**kwargs):
        return expected_amount(**kwargs)

    price = Decimal("3.5")
    assert amount(unit="token", quantity=1171, unit_price=price, failure=False) == Decimal(
        "4.0985"
    )
    assert amount(unit="token", quantity=2000, unit_price=price, failure=True) == Decimal(
        "3.5000"
    )
    # 按次计价不折算，失败半价。
    assert amount(unit="call", quantity=1, unit_price=price, failure=False) == Decimal("3.5000")
    assert amount(unit="call", quantity=1, unit_price=price, failure=True) == Decimal("1.7500")


def test_ledger_check_flags_legacy_rows_and_keeps_totals(client, admin, db_session):
    project = _project(client, admin)
    project_id = project["record_id"]
    # 口径正确：2533 词元 × 3.5 元/千词元 = 8.8655
    _usage(db_session, project_id, quantity=2533, unit_price="3.5", amount="8.8655")
    # 历史错记：同样是 1171 词元，却按每词元 3.5 元记成 4098.5
    _usage(db_session, project_id, quantity=1171, unit_price="3.5", amount="4098.5")
    # 失败行：按次半价，本身正确，不该被点出来
    _usage(
        db_session,
        project_id,
        unit="call",
        quantity=1,
        unit_price="3.5",
        amount="1.75",
        failure=True,
    )

    data = check_ledger(db_session, project_ids=[uuid.UUID(project_id)])
    assert data["checked"] == 3
    assert data["mismatched"] == 1
    assert [row["booked"] for row in data["samples"]] == [4098.5]
    assert data["samples"][0]["expected"] == 4.0985
    assert data["samples"][0]["gap"] == 4094.4015
    assert round(data["booked"], 4) == round(8.8655 + 4098.5 + 1.75, 4)
    assert round(data["expected"], 4) == round(8.8655 + 4.0985 + 1.75, 4)
    assert "系统不自动改数" in data["hints"][0]


def test_ledger_check_reports_clean_ledger_without_hints(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-ok")
    project_id = project["record_id"]
    _usage(db_session, project_id, quantity=1000, unit_price="3.5", amount="3.5")

    data = check_ledger(db_session, project_ids=[uuid.UUID(project_id)])
    assert data["checked"] == 1
    assert data["mismatched"] == 0
    assert data["gap"] == 0
    assert data["hints"] == []
    assert data["samples"] == []


def test_ledger_check_route_respects_project_scope(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-scope")
    project_id = project["record_id"]
    _usage(db_session, project_id, quantity=1171, unit_price="3.5", amount="4098.5")

    response = client.get(
        "/api/v1/costs/ledger-check", headers=admin["headers"], params={"project": project_id}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["mismatched"] == 1
    assert data["samples"][0]["project"] != "—"
