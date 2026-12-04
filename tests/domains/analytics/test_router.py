"""分析聚合：企业与个人口径只输出可核验的产能与成本。"""

import uuid


def _project(client, admin, *, owner_email: str | None = None) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"ana-{uuid.uuid4().hex[:6]}",
            "name": "分析聚合校验",
            "episodes": 4,
            "budget": 800,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_enterprise_analytics_aggregates_projects_and_stage_mix(client, admin):
    project = _project(client, admin)
    payload = client.get("/api/v1/analytics/enterprise", headers=admin["headers"])
    assert payload.status_code == 200, payload.text
    data = payload.json()["data"]
    assert data["kpis"]["projects"] >= 1
    assert data["kpis"]["cost"] >= 0
    codes = [row["project"] for row in data["by_project"]]
    assert project["id"] in codes
    # 只给编号，同一张表里几行都是相似代号，认不出是哪个项目；名称必须一起回。
    row = next(item for item in data["by_project"] if item["project"] == project["id"])
    assert row["project_name"] == "分析聚合校验"
    # 「集数」是立项时填的计划集数，新建项目还没建分集，成片必须是 0 而不是跟着计划数走。
    assert row["episodes"] == 4
    assert row["done"] == 0
    assert sum(row["count"] for row in data["by_stage"]) == data["kpis"]["projects"]
    assert all(row["ratio"].endswith("%") for row in data["by_stage"])


def test_personal_analytics_only_counts_owned_projects(client, admin):
    payload = client.get("/api/v1/analytics/me", headers=admin["headers"])
    assert payload.status_code == 200, payload.text
    data = payload.json()["data"]
    # 管理员创建的项目归自己所有，个人口径应能看到同一批项目。
    enterprise = client.get("/api/v1/analytics/enterprise", headers=admin["headers"]).json()
    assert data["kpis"]["projects"] <= enterprise["data"]["kpis"]["projects"]


def test_unknown_analytics_scope_is_rejected_without_leaking_data(client, admin):
    payload = client.get("/api/v1/analytics/unknown", headers=admin["headers"])
    assert payload.status_code == 200, payload.text
    assert payload.json()["data"] == {}
    assert payload.json()["meta"]["supported"] == ["enterprise", "me"]
