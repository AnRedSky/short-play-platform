import uuid


def _create_user(client, admin, role_id=None):
    email = f"owner-swap-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    response = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Owner Swap",
            "password": password,
            "role_ids": [role_id] if role_id else [],
        },
    )
    assert response.status_code == 201, response.text
    return email, password, response.json()["data"]


def _create_project(client, admin, code):
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": f"Project {code}", "summary": "owner transfer"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _members(client, admin, project_id):
    rows = client.get(
        f"/api/v1/projects/{project_id}/members", headers=admin["headers"]
    ).json()["data"]
    return {row["user_id"]: row for row in rows}


def _setup(client, admin):
    project = _create_project(client, admin, f"own-{uuid.uuid4().hex[:6]}")
    _, _, user = _create_user(client, admin)
    added = client.post(
        f"/api/v1/projects/{project['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "writer"},
    )
    assert added.status_code == 201, added.text
    return project, user


def test_owner_transfer_moves_owner_role_and_keeps_previous_owner(client, admin):
    project, user = _setup(client, admin)
    owner_id = project["ownerId"]
    assert owner_id

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/owner",
        headers=admin["headers"],
        json={"user_id": user["id"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["project_role"] == "owner"

    detail = client.get(
        f"/api/v1/projects/{project['record_id']}", headers=admin["headers"]
    ).json()["data"]
    assert detail["ownerId"] == user["id"]

    members = _members(client, admin, project["record_id"])
    # 原负责人降为制片而不是被踢出项目，避免项目失去归属也避免历史贡献者消失。
    assert members[owner_id]["project_role"] == "producer"
    assert members[owner_id]["is_active"] is True
    assert members[user["id"]]["project_role"] == "owner"


def test_owner_transfer_rejects_self_target(client, admin):
    project, _ = _setup(client, admin)
    owner_id = project["ownerId"]
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/owner",
        headers=admin["headers"],
        json={"user_id": owner_id},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_OWNER_IMMUTABLE"


def test_owner_transfer_requires_existing_member(client, admin):
    project = _create_project(client, admin, f"own-{uuid.uuid4().hex[:6]}")
    _, _, outsider = _create_user(client, admin)
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/owner",
        headers=admin["headers"],
        json={"user_id": outsider["id"]},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_owner_cannot_be_demoted_directly_after_transfer(client, admin):
    project, user = _setup(client, admin)
    client.post(
        f"/api/v1/projects/{project['record_id']}/owner",
        headers=admin["headers"],
        json={"user_id": user["id"]},
    )
    demote = client.patch(
        f"/api/v1/projects/{project['record_id']}/members/{user['id']}",
        headers=admin["headers"],
        json={"project_role": "writer"},
    )
    assert demote.status_code == 409
    assert demote.json()["error"]["code"] == "PROJECT_OWNER_IMMUTABLE"

    # 负责人不能被直接移除，只能再转给别人。
    removed = client.delete(
        f"/api/v1/projects/{project['record_id']}/members/{user['id']}",
        headers=admin["headers"],
    )
    assert removed.status_code == 409
