"""B-36 验收：治理明细读接口由既有事实派生，不另立台账。"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.domains.generation.models import UsageRecord
from app.domains.projects.models import Project


def _project(client, admin, budget: int = 1000) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"gv-{uuid.uuid4().hex[:6]}", "name": "Governance Pilot", "budget": budget},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_read_channels_are_empty_before_any_activity(client, admin) -> None:
    for path in (
        "/api/v1/invocations",
        "/api/v1/risks",
        "/api/v1/video-capabilities",
        "/api/v1/orgs/grants",
        "/api/v1/orgs/handovers",
    ):
        response = client.get(path, headers=admin["headers"])
        assert response.status_code == 200, (path, response.text)
        assert response.json()["data"] == [], path
        assert response.json()["meta"]["total"] == 0, path


def test_expired_right_and_budget_overrun_are_derived_as_risks(client, admin, db_session) -> None:
    project = _project(client, admin)
    past = (date.today() - timedelta(days=2)).isoformat()
    right = client.post(
        "/api/v1/rights",
        headers=admin["headers"],
        json={
            "project": project["id"],
            "subject": "真人肖像 · 陈默",
            "kind": "真人肖像",
            "owner": "艺人经纪",
            "proof": "肖像授权 P-2026-08",
            "expires_on": past,
        },
    )
    assert right.status_code == 201, right.text

    row = db_session.scalar(select(Project).where(Project.code == project["id"]))
    assert row is not None
    row.actual = Decimal("1000")
    db_session.commit()

    risks = client.get("/api/v1/risks", headers=admin["headers"]).json()
    kinds = {item["type"] for item in risks["data"]}
    assert kinds == {"授权", "预算"}
    rights_risk = next(item for item in risks["data"] if item["type"] == "授权")
    assert rights_risk["id"] == f"RK-{right.json()['data']['code']}"
    assert rights_risk["project"] == project["id"]
    assert rights_risk["level"] == "高"
    budget_risk = next(item for item in risks["data"] if item["type"] == "预算")
    assert budget_risk["id"] == f"RK-BUDGET-{project['id']}"
    assert "预算" in budget_risk["where"]

    filtered = client.get("/api/v1/risks?level=中", headers=admin["headers"]).json()
    assert filtered["data"] == []
    assert filtered["meta"]["total"] == 0


def test_invocation_rows_are_projected_from_usage_records(client, admin, db_session) -> None:
    project = _project(client, admin)
    project_row = db_session.scalar(select(Project).where(Project.code == project["id"]))
    assert project_row is not None
    db_session.add(
        UsageRecord(
            code="IV-TEST-0001",
            provider_code="seedream",
            model_code="seedream-5.0",
            capability="image_generation",
            unit="张",
            quantity=4,
            amount=Decimal("12.5"),
            project_id=project_row.id,
        )
    )
    db_session.commit()

    payload = client.get("/api/v1/invocations", headers=admin["headers"]).json()
    assert payload["meta"]["total"] == 1
    row = payload["data"][0]
    assert row["id"] == "IV-TEST-0001"
    assert row["provider"] == "seedream"
    assert row["cap"] == "图片生成"
    assert row["usage"] == "4 张"
    assert row["cost"] == "¥12.50"
    assert row["status"] == "成功"


def test_project_owner_appears_in_grants(client, admin) -> None:
    project = _project(client, admin)
    grants = client.get(
        f"/api/v1/orgs/grants?project={project['id']}", headers=admin["headers"]
    ).json()
    assert grants["meta"]["total"] == 1
    row = grants["data"][0]
    assert row["project"] == project["id"]
    assert row["role"] == "项目负责人"
    assert "@" in row["userId"]
    # 界面要直接拿这两个编号去改角色与回收授权，不能只给项目编码与邮箱。
    assert uuid.UUID(row["projectId"])
    assert row["projectId"] != row["project"]
    assert uuid.UUID(row["userUuid"])
    assert row["roleCode"] == "owner"
    assert row["grantedAt"] and row["grantedAt"] != "—"
    assert row["userActive"] is True
    assert row["memberActive"] is True


def test_grants_search_matches_project_and_member(client, admin) -> None:
    """授权页有搜索框，就得真的按项目编码、项目名与成员账号筛得出来。"""
    project = _project(client, admin)
    other = _project(client, admin)
    assert other["id"] != project["id"]

    by_code = client.get(
        f"/api/v1/orgs/grants?q={project['id']}", headers=admin["headers"]
    ).json()
    assert by_code["meta"]["total"] == 1
    assert by_code["data"][0]["project"] == project["id"]

    by_account = client.get(
        f"/api/v1/orgs/grants?q={admin['email']}", headers=admin["headers"]
    ).json()
    assert by_account["meta"]["total"] >= 1
    assert all("@" in row["userId"] for row in by_account["data"])

    nothing = client.get(
        "/api/v1/orgs/grants?q=no-such-project-or-member", headers=admin["headers"]
    ).json()
    assert nothing["data"] == []
    assert nothing["meta"]["total"] == 0


def test_unknown_project_scope_is_reported_as_missing(client, admin) -> None:
    response = client.get("/api/v1/risks?project=SP-404404", headers=admin["headers"])
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
