"""项目回收站：软删除、恢复、彻底删除与可见性。"""

import uuid

from app.domains.audit.models import AuditLog
from app.domains.creation.models import Episode
from app.domains.generation.models import GenerationTask
from app.domains.projects.models import Project


def _create_project(client, admin, code, **extra):
    body = {"code": code, "title": f"Project {code}", "summary": "pilot", **extra}
    response = client.post("/api/v1/projects", headers=admin["headers"], json=body)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _delete(client, admin, project, *, confirm=None, reason="联调项目清理"):
    return client.delete(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        params={"confirm": confirm if confirm is not None else project["id"], "reason": reason},
    )


def _create_member_with_permissions(client, admin, permissions):
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={
            "code": f"role-{uuid.uuid4().hex[:8]}",
            "name": "Reader",
            "permissions": permissions,
        },
    ).json()["data"]
    email = f"reader-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    created = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Reader",
            "password": password,
            "role_ids": [role["id"]],
        },
    )
    assert created.status_code == 201, created.text
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).json()["data"]
    return created.json()["data"], {"Authorization": f"Bearer {login['access_token']}"}


def test_draft_project_can_be_deleted_listed_in_trash_and_restored(client, admin):
    project = _create_project(client, admin, "trash-draft")

    response = _delete(client, admin, project)
    assert response.status_code == 204, response.text

    listed = client.get("/api/v1/projects", headers=admin["headers"])
    assert project["id"] not in [row["id"] for row in listed.json()["data"]]

    missing = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    )
    assert missing.status_code == 404

    trash = client.get("/api/v1/projects/trash", headers=admin["headers"])
    assert trash.status_code == 200, trash.text
    rows = trash.json()["data"]
    assert [row["id"] for row in rows] == [project["id"]]
    assert rows[0]["deletedBy"] == "Admin"
    assert rows[0]["deleteReason"] == "联调项目清理"
    assert 0 <= rows[0]["remainingDays"] <= 30

    restored = client.post(
        f"/api/v1/projects/{project['record_id']}/restore", headers=admin["headers"]
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["data"]["id"] == project["id"]

    visible = client.get("/api/v1/projects", headers=admin["headers"])
    assert project["id"] in [row["id"] for row in visible.json()["data"]]
    trash_after = client.get("/api/v1/projects/trash", headers=admin["headers"])
    assert trash_after.json()["data"] == []


def test_delete_requires_matching_code_and_manage_permission(client, admin):
    project = _create_project(client, admin, "trash-confirm")

    wrong = _delete(client, admin, project, confirm="NOT-THE-CODE")
    assert wrong.status_code == 409
    assert wrong.json()["error"]["code"] == "CONFLICT"

    user, headers = _create_member_with_permissions(client, admin, ["project.read"])
    client.post(
        f"/api/v1/projects/{project['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "writer"},
    )
    denied = client.delete(
        f"/api/v1/projects/{project['record_id']}",
        headers=headers,
        params={"confirm": project["id"]},
    )
    assert denied.status_code == 403
    trash_denied = client.get("/api/v1/projects/trash", headers=headers)
    assert trash_denied.status_code == 403


def test_only_draft_or_terminated_projects_can_be_deleted(client, admin):
    project = _create_project(client, admin, "trash-active", start_workflow=True)
    assert project["status"] == "剧本创作中"

    blocked = _delete(client, admin, project)
    assert blocked.status_code == 409
    assert "草稿或已终止" in blocked.json()["error"]["message"]

    terminated = client.post(
        f"/api/v1/projects/{project['record_id']}/transitions",
        headers=admin["headers"],
        json={"action": "terminate", "reason": "不再制作"},
    )
    assert terminated.status_code == 200, terminated.text
    assert client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]["status"] == "已终止"

    deleted = _delete(client, admin, project)
    assert deleted.status_code == 204


def test_running_tasks_block_deletion(client, admin, db_session):
    project = _create_project(client, admin, "trash-task")
    db_session.add(
        GenerationTask(
            project_id=uuid.UUID(project["record_id"]),
            capability="video",
            status="queued",
            idempotency_key=f"task-{uuid.uuid4().hex}",
            request_payload={},
        )
    )
    db_session.flush()

    blocked = _delete(client, admin, project)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["details"]["runningTasks"] == 1


def test_preview_lists_related_rows(client, admin, db_session):
    project = _create_project(client, admin, "trash-preview")
    db_session.add(
        Episode(
            project_id=uuid.UUID(project["record_id"]),
            episode_number=1,
            title="第一集",
        )
    )
    db_session.flush()

    preview = client.get(
        f"/api/v1/projects/{project['record_id']}/deletion-preview",
        headers=admin["headers"],
    )
    assert preview.status_code == 200, preview.text
    data = preview.json()["data"]
    assert data["deletable"] is True
    counts = {row["key"]: row["value"] for row in data["counts"]}
    assert counts["episodes"] == 1


def test_code_can_be_reused_after_delete_and_restore_then_conflicts(client, admin):
    project = _create_project(client, admin, "trash-code")
    assert _delete(client, admin, project).status_code == 204

    again = _create_project(client, admin, "trash-code")
    assert again["id"] == "trash-code"

    conflict = client.post(
        f"/api/v1/projects/{project['record_id']}/restore", headers=admin["headers"]
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["details"]["code"] == "trash-code"


def test_purge_removes_project_and_related_rows_but_keeps_audit(client, admin, db_session):
    project = _create_project(client, admin, "trash-purge")
    db_session.add(
        Episode(
            project_id=uuid.UUID(project["record_id"]),
            episode_number=1,
            title="第一集",
        )
    )
    db_session.flush()
    assert _delete(client, admin, project).status_code == 204

    purged = client.delete(
        f"/api/v1/projects/{project['record_id']}/purge",
        headers=admin["headers"],
        params={"confirm": project["id"]},
    )
    assert purged.status_code == 204, purged.text

    trash = client.get("/api/v1/projects/trash", headers=admin["headers"])
    assert trash.json()["data"] == []
    missing = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    )
    assert missing.status_code == 404

    remaining_project = db_session.get(Project, uuid.UUID(project["record_id"]))
    assert remaining_project is None
    episodes = (
        db_session.query(Episode)
        .filter(Episode.project_id == uuid.UUID(project["record_id"]))
        .all()
    )
    assert episodes == []

    actions = {
        row.action
        for row in db_session.query(AuditLog)
        .filter(AuditLog.resource_id == project["record_id"])
        .all()
    }
    assert {"project.deleted", "project.purged"} <= actions


def test_purge_requires_trash_state(client, admin):
    project = _create_project(client, admin, "trash-purge-live")
    response = client.delete(
        f"/api/v1/projects/{project['record_id']}/purge",
        headers=admin["headers"],
        params={"confirm": project["id"]},
    )
    assert response.status_code == 409
