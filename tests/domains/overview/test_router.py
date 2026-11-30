"""首页聚合接口的验收：指标、在制项目、运行任务与待办通知。"""

import uuid
from datetime import timedelta

from sqlalchemy import select

from app.domains.generation.models import GenerationTask
from app.domains.notifications import service as notifications_service
from app.domains.users.models import User
from app.utils.datetime import utcnow


def _admin_id(db, admin) -> uuid.UUID:
    return db.scalar(select(User.id).where(User.email == admin["email"]))


def _create_project(client, admin) -> dict:
    code = f"home-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": f"Project {code}", "episodes": 4, "budget": 8000},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _home(client, admin) -> dict:
    response = client.get("/api/v1/workspace/home", headers=admin["headers"])
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_home_reports_identity_metrics_and_empty_collections(client, admin):
    data = _home(client, admin)

    assert data["identity"]["email"] == admin["email"]
    assert data["identity"]["organization_id"] == admin["organization_id"]
    assert "project.read" in data["permissions"]
    assert [metric["label"] for metric in data["metrics"]] == [
        "在制项目",
        "运行任务",
        "待处理",
        "预算占用",
    ]
    assert data["metrics"][0]["value"] == 0
    assert data["projects"] == []
    assert data["pipeline"] == []
    assert data["tasks"] == []
    assert data["notifications"] == []


def test_home_aggregates_active_project_running_task_and_unread_notice(
    client, admin, db_session
):
    project = _create_project(client, admin)
    started = client.post(
        f"/api/v1/projects/{project['record_id']}/transitions",
        headers=admin["headers"],
        json={"action": "start"},
    )
    assert started.status_code == 200, started.text

    organization_id = uuid.UUID(admin["organization_id"])
    project_id = uuid.UUID(project["record_id"])
    notifications_service.merge_notification(
        db_session,
        organization_id=organization_id,
        recipient_user_id=_admin_id(db_session, admin),
        notification_type="待剧本审核",
        title="第一集剧本待审核",
        link=f"workspace/create?project={project['id']}",
        object_type="script_review",
        object_key=f"project:{project_id}:script_review",
        project_id=project_id,
        at=utcnow() - timedelta(minutes=5),
    )
    db_session.add(
        GenerationTask(
            project_id=project_id,
            capability="text_to_video",
            provider_code="mock",
            model_code="mock-default",
            status="queued",
            idempotency_key=f"home-{uuid.uuid4().hex[:8]}",
            request_payload={"episode_number": 1},
        )
    )
    db_session.flush()

    data = _home(client, admin)

    assert data["metrics"][0]["value"] == 1
    assert data["metrics"][1]["value"] == 1
    assert data["metrics"][2]["value"] == 1

    assert [row["id"] for row in data["projects"]] == [project["id"]]
    assert data["projects"][0]["status"] == "创意策划中"
    assert data["projects"][0]["episodes"] == 4

    assert [stage["key"] for stage in data["pipeline"]][0] == "script"
    assert data["pipeline"][0]["state"] == "now"

    assert data["tasks"][0]["kind"] == "text_to_video"
    assert data["tasks"][0]["episode_number"] == 1
    assert data["tasks"][0]["status"] == "queued"

    assert data["notifications"][0]["title"] == "第一集剧本待审核"
    assert data["notifications"][0]["unread"] is True


def test_home_requires_project_read_permission(client, admin):
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"no-read-{uuid.uuid4().hex[:6]}",
            "name": "无项目读取",
            "permissions": ["org.read"],
        },
    ).json()["data"]
    email = f"noread-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "无读取权限",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]["access_token"]
    denied = client.get(
        "/api/v1/workspace/home", headers={"Authorization": f"Bearer {token}"}
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"
