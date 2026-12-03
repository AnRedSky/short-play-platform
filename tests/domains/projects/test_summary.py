"""项目摘要与工作流聚合接口的验收。"""

import uuid


def _create_project(client, admin, code: str) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": f"Project {code}", "episodes": 2, "budget": 12000},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _create_episode(client, admin, project_id: str, number: int) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": number, "title": f"第 {number} 集", "synopsis": "摘要"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _read_only_member(client, admin, project_id: str) -> dict:
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"reader-{uuid.uuid4().hex[:6]}",
            "name": "只读",
            "permissions": ["project.read"],
        },
    ).json()["data"]
    email = f"reader-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    user = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "只读成员",
            "password": password,
            "role_ids": [role["id"]],
        },
    ).json()["data"]
    added = client.post(
        f"/api/v1/projects/{project_id}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "artist"},
    )
    assert added.status_code == 201, added.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_summary_aggregates_counts_progress_and_stage_chain(client, admin):
    project = _create_project(client, admin, f"sum-{uuid.uuid4().hex[:6]}")
    _create_episode(client, admin, project["record_id"], 1)
    _create_episode(client, admin, project["record_id"], 2)

    response = client.get(
        f"/api/v1/projects/{project['record_id']}/summary", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]

    assert data["project"]["id"] == project["id"]
    assert data["counts"]["episodes"] == 2
    assert data["counts"]["outputs"] == 0
    assert data["counts"]["delivered_episodes"] == 0
    assert data["progress"] == {"done": 0, "total": 2, "percent": 0}

    stages = data["stages"]
    assert [stage["key"] for stage in stages] == [
        "script",
        "plan",
        "video",
        "audio",
        "post",
        "qc",
        "delivery",
    ]
    assert stages[0]["state"] == "now"
    assert all(stage["state"] == "todo" for stage in stages[1:])

    labels = [item["label"] for item in data["kpis"]]
    assert labels == ["集数", "预算占用", "预算总额", "成片素材", "质量"]
    assert data["recent"] == {"outputs": [], "deliveries": []}
    # 工作台七阶段的集合一次往返拿齐，缺键就会让剧本、配音、剪辑页空转。
    for key in (
        "scripts",
        "dialogues",
        "audioAssets",
        "voiceProfiles",
        "subtitles",
        "timelines",
        "shots",
        "episodes",
    ):
        assert isinstance(data[key], list), key
    assert len(data["episodes"]) == 2


def test_workflow_returns_stage_chain_and_allowed_actions(client, admin):
    project = _create_project(client, admin, f"flow-{uuid.uuid4().hex[:6]}")

    response = client.get(
        f"/api/v1/projects/{project['record_id']}/workflow", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]

    assert data["project"]["status"] == "草稿"
    assert data["phase"] == "剧本创作"
    assert data["stage"] == {"key": "script", "name": "剧本创作", "index": 0}
    assert [stage["key"] for stage in data["stages"]] == [
        "script",
        "plan",
        "video",
        "audio",
        "post",
        "qc",
        "delivery",
    ]
    assert data["stages"][0]["state"] == "now"
    keys = [action["key"] for action in data["allowed_actions"]]
    # 负责人可执行治理动作，但制作类动作不由项目状态机暴露
    assert "start" in keys
    assert "terminate" in keys
    assert all(keys.count(key) == 1 for key in keys)

    reader = _read_only_member(client, admin, project["record_id"])
    masked = client.get(
        f"/api/v1/projects/{project['record_id']}/workflow", headers=reader
    ).json()["data"]
    assert masked["allowed_actions"] == []


def test_summary_and_workflow_hide_projects_from_non_members(client, admin):
    project = _create_project(client, admin, f"hide-{uuid.uuid4().hex[:6]}")
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"outer-{uuid.uuid4().hex[:6]}",
            "name": "外部",
            "permissions": ["project.read"],
        },
    ).json()["data"]
    email = f"outer-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "外部成员",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    for path in ("summary", "workflow"):
        denied = client.get(
            f"/api/v1/projects/{project['record_id']}/{path}", headers=headers
        )
        assert denied.status_code == 403, denied.text
        assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

def _kpi_quality(payload: dict) -> str:
    return next(item["value"] for item in payload["kpis"] if item["label"] == "质量")


def _run_quality(client, admin, db_session, project_id: str, checks: list | None = None) -> dict:
    from app.domains.projects.models import Project

    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = "质量检测中"
    db_session.commit()
    response = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={
            "level": "单集级",
            "object": "第 1 集成片",
            "version": "EP1 v1",
            "checks": checks or [],
            "note": "概览质量指标用例",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_summary_quality_kpi_reads_latest_report(client, admin, db_session):
    project = _create_project(client, admin, f"kpi-{uuid.uuid4().hex[:6]}")
    project_id = project["record_id"]
    _create_episode(client, admin, project_id, 1)

    def read() -> dict:
        response = client.get(f"/api/v1/projects/{project_id}/summary", headers=admin["headers"])
        assert response.status_code == 200, response.text
        return response.json()["data"]

    # 没跑过质检说未开始；跑过之后跟着报告的结论走，而不是读一个从没被写过的字段。
    assert _kpi_quality(read()) == "未开始"
    _run_quality(client, admin, db_session, project_id)
    assert _kpi_quality(read()) == "通过"
    _run_quality(
        client,
        admin,
        db_session,
        project_id,
        checks=[{"rule_code": "Q-E01", "status": "FAIL", "location": "第 1 集 00:08"}],
    )
    assert _kpi_quality(read()) == "未通过"

    workflow = client.get(f"/api/v1/projects/{project_id}/workflow", headers=admin["headers"])
    assert workflow.status_code == 200, workflow.text
    assert _kpi_quality(workflow.json()["data"]) == "未通过"
