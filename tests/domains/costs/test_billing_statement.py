"""SUP-12 用量计量与账单口径：按能力单位汇总、对账分列、可导出 CSV。"""

import uuid
from decimal import Decimal

from app.domains.generation.models import UsageRecord


def _project(client, admin, *, code_prefix="bill") -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"{code_prefix}-{uuid.uuid4().hex[:6]}", "name": "账单口径验收"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _usage(
    db_session,
    project_id: str,
    *,
    capability: str,
    unit: str,
    quantity: int,
    amount: str,
    failure: bool = False,
    billing_status: str = "已确认",
    provider: str = "mock",
) -> UsageRecord:
    row = UsageRecord(
        project_id=uuid.UUID(project_id),
        provider_code=provider,
        model_code=f"mock-{capability}",
        capability=capability,
        unit=unit,
        quantity=quantity,
        unit_price=Decimal(amount) / Decimal(quantity),
        estimated_amount=Decimal(amount),
        amount=Decimal(amount),
        failure=failure,
        billing_status=billing_status,
        currency="CNY",
    )
    db_session.add(row)
    db_session.commit()
    return row


def _statement(client, admin, project_id: str):
    response = client.get(
        "/api/v1/costs/statement", headers=admin["headers"], params={"project": project_id}
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_statement_groups_by_capability_with_dictionary_unit(client, admin, db_session):
    project = _project(client, admin)
    project_id = project["record_id"]
    _usage(
        db_session, project_id, capability="tts", unit="thousand_chars", quantity=40, amount="12"
    )
    _usage(
        db_session, project_id, capability="tts", unit="thousand_chars", quantity=10, amount="3"
    )
    # 视频能力字典按「秒」计，台账若按次记则属于口径不一致，账单要单独点名。
    _usage(
        db_session, project_id, capability="video_generation", unit="call", quantity=1, amount="38"
    )

    data = _statement(client, admin, project_id)
    groups = {item["capability"]: item for item in data["groups"]}
    assert groups["tts"]["unit"] == "千字符"
    assert groups["tts"]["unit_text"] == "千字符"
    assert groups["tts"]["entries"] == 2
    assert groups["tts"]["quantity"] == 50
    assert groups["tts"]["amount"] == 15.0
    assert groups["tts"]["unit_mismatch"] is False
    assert groups["video_generation"]["unit"] == "秒"
    assert groups["video_generation"]["unit_mismatch"] is True
    assert groups["video_generation"]["unit_mismatch_entries"] == 1

    assert data["totals"]["entries"] == 3
    assert data["totals"]["amount"] == 53.0
    assert data["totals"]["unit_mismatch_entries"] == 1
    assert "单位与能力字典不一致" in data["hints"][0]
    assert "口径一致" not in data["text"]


def test_statement_splits_failed_and_reconciliation(client, admin, db_session):
    project = _project(client, admin)
    project_id = project["record_id"]
    _usage(
        db_session, project_id, capability="image_generation", unit="image", quantity=4, amount="24"
    )
    _usage(
        db_session,
        project_id,
        capability="image_generation",
        unit="image",
        quantity=2,
        amount="12",
        failure=True,
        billing_status="待对账",
    )
    _usage(
        db_session,
        project_id,
        capability="text_generation",
        unit="tokens",
        quantity=1000,
        amount="7",
        billing_status="争议",
    )

    data = _statement(client, admin, project_id)
    assert data["totals"]["failed_entries"] == 1
    assert data["totals"]["failed_amount"] == 12.0
    assert data["reconciliation"]["pending"] == 12.0
    assert data["reconciliation"]["disputed"] == 7.0
    assert data["reconciliation"]["confirmed"] == 24.0
    assert any("待对账" in hint for hint in data["hints"])
    assert any("争议" in hint for hint in data["hints"])


def test_statement_only_counts_visible_project(client, admin, db_session):
    first = _project(client, admin)
    second = _project(client, admin)
    _usage(db_session, first["record_id"], capability="tts", unit="千字符", quantity=5, amount="3")
    _usage(db_session, second["record_id"], capability="tts", unit="千字符", quantity=9, amount="6")

    scoped = _statement(client, admin, first["record_id"])
    assert scoped["totals"]["entries"] == 1
    assert scoped["totals"]["quantity"] == 5

    everything = client.get("/api/v1/costs/statement", headers=admin["headers"])
    assert everything.status_code == 200, everything.text
    body = everything.json()["data"]
    assert body["totals"]["entries"] >= 2


def test_statement_export_is_csv_with_total_row(client, admin, db_session):
    project = _project(client, admin)
    _usage(
        db_session, project["record_id"], capability="tts", unit="千字符", quantity=6, amount="4"
    )

    response = client.get(
        "/api/v1/costs/statement/export",
        headers=admin["headers"],
        params={"project": project["record_id"]},
    )
    assert response.status_code == 200, response.text
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = [line for line in text.strip().splitlines() if line.strip()]
    assert "计费单位" in lines[0]
    assert any("语音合成" in line for line in lines[1:])
    assert lines[-1].startswith("合计")
    # 币种列是给对账人看的：库里存代码，导出说中文，两行（明细与合计）都要一致。
    assert "币种" in lines[0]
    assert "人民币" in lines[1]
    assert lines[-1].rstrip().endswith("人民币")
    assert "CNY" not in text
