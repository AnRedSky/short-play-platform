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
    # 失败不计费：估算照算，应记金额为零
    assert amount(unit="token", quantity=2000, unit_price=price, failure=True) == Decimal(
        "0.0000"
    )
    # 按次计价不折算
    assert amount(unit="call", quantity=1, unit_price=price, failure=False) == Decimal("3.5000")
    assert amount(unit="call", quantity=1, unit_price=price, failure=True) == Decimal("0.0000")


def test_ledger_check_flags_legacy_rows_and_keeps_totals(client, admin, db_session):
    project = _project(client, admin)
    project_id = project["record_id"]
    # 口径正确：2533 词元 × 3.5 元/千词元 = 8.8655
    _usage(db_session, project_id, quantity=2533, unit_price="3.5", amount="8.8655")
    # 历史错记：同样是 1171 词元，却按每词元 3.5 元记成 4098.5
    _usage(db_session, project_id, quantity=1171, unit_price="3.5", amount="4098.5")
    # 旧口径的失败行：按次半价记了 1.75，现在失败不计费，应被点出来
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
    assert data["mismatched"] == 2
    assert [row["booked"] for row in data["samples"]] == [4098.5, 1.75]
    assert data["samples"][0]["expected"] == 4.0985
    assert data["samples"][0]["gap"] == 4094.4015
    assert data["samples"][1]["expected"] == 0
    assert round(data["booked"], 4) == round(8.8655 + 4098.5 + 1.75, 4)
    assert round(data["expected"], 4) == round(8.8655 + 4.0985, 4)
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


def test_repair_preview_writes_nothing(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-dry")
    project_id = project["record_id"]
    row = _usage(db_session, project_id, quantity=1171, unit_price="3.5", amount="4098.5")

    response = client.post(
        "/api/v1/costs/ledger-repair",
        headers=admin["headers"],
        json={"dryRun": True},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["dry_run"] is True
    assert data["repaired"] == 1
    assert data["expected"] == 4.0985
    assert data["changes"][0]["id"].startswith("CR-")

    db_session.refresh(row)
    assert row.amount == Decimal("4098.5000")


def test_repair_backfills_rows_and_is_idempotent(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-fix")
    project_id = project["record_id"]
    row = _usage(db_session, project_id, quantity=2000, unit_price="3.5", amount="7000")
    clean = _usage(db_session, project_id, quantity=1000, unit_price="3.5", amount="3.5")

    first = client.post(
        "/api/v1/costs/ledger-repair", headers=admin["headers"], json={"dryRun": False}
    )
    assert first.status_code == 200, first.text
    payload = first.json()["data"]
    assert payload["repaired"] == 1
    assert payload["skipped"] == 0
    # 项目累计从重算前的 0 变成回填后的 10.5
    assert payload["projects"][0]["from"] == 0.0
    assert payload["projects"][0]["to"] == 10.5

    db_session.refresh(row)
    db_session.refresh(clean)
    assert row.amount == Decimal("7.0000")
    assert row.estimated_amount == Decimal("7.0000")
    # 口径正确的行不动
    assert clean.amount == Decimal("3.5000")

    # 项目累计跟着重算：7.0 + 3.5
    projects = client.get("/api/v1/projects", headers=admin["headers"]).json()["data"]
    target = next(item for item in projects if item["record_id"] == project_id)
    assert float(target["actual"]) == 10.5

    second = client.post(
        "/api/v1/costs/ledger-repair", headers=admin["headers"], json={"dryRun": False}
    )
    assert second.json()["data"]["repaired"] == 0


def test_repair_resets_failed_rows_to_zero(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-failfree")
    project_id = project["record_id"]
    ok = _usage(db_session, project_id, quantity=1000, unit_price="3.5", amount="3.5")
    failed = _usage(
        db_session,
        project_id,
        unit="call",
        quantity=1,
        unit_price="3.5",
        amount="1.75",
        failure=True,
    )

    data = client.post(
        "/api/v1/costs/ledger-repair", headers=admin["headers"], json={"dryRun": False}
    ).json()["data"]
    assert data["repaired"] == 1
    assert data["skipped"] == 0
    assert data["changes"][0]["expected"] == 0
    assert data["projects"][0]["to"] == 3.5

    db_session.refresh(failed)
    db_session.refresh(ok)
    assert failed.amount == Decimal("0.0000")
    # 估算值留着，说明若成功会花多少；状态随之定案
    assert failed.estimated_amount == Decimal("1.7500")
    assert failed.billing_status == "已确认"
    assert failed.billing_basis == "failure_free"
    assert ok.amount == Decimal("3.5000")

    projects = client.get("/api/v1/projects", headers=admin["headers"]).json()["data"]
    target = next(item for item in projects if item["record_id"] == project_id)
    assert float(target["actual"]) == 3.5


def test_repair_skips_rows_whose_expected_amount_is_zero(client, admin, db_session):
    project = _project(client, admin, code_prefix="ledger-zero")
    project_id = project["record_id"]
    _usage(db_session, project_id, quantity=500, unit_price="0", amount="120")

    data = client.post(
        "/api/v1/costs/ledger-repair", headers=admin["headers"], json={"dryRun": False}
    ).json()["data"]
    assert data["repaired"] == 0
    assert data["skipped"] == 1
    assert "需人工确认单价" in data["skipped_rows"][0]["reason"]
