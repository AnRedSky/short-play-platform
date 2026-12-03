import uuid


def _create_user(client, admin, role_id=None):
    email = f"artist-{uuid.uuid4().hex[:8]}@example.com"
    password = "MemberPassword1"
    response = client.post(
        "/api/v1/users",
        headers=admin["headers"],
        json={
            "email": email,
            "full_name": "Artist",
            "password": password,
            "role_ids": [role_id] if role_id else [],
        },
    )
    assert response.status_code == 201, response.text
    return email, password, response.json()["data"]


def _login(client, email, password):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
        "data"
    ]


def _create_project(client, admin, code):
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": f"Project {code}", "summary": "pilot"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_project_access_requires_membership(client, admin):
    role = client.post(
        "/api/v1/roles",
        headers=admin["headers"],
        json={"code": "artist", "name": "Artist", "permissions": ["project.read"]},
    ).json()["data"]
    email, password, user = _create_user(client, admin, role["id"])
    member = _login(client, email, password)
    headers = {"Authorization": f"Bearer {member['access_token']}"}

    visible = _create_project(client, admin, "alpha")
    hidden = _create_project(client, admin, "beta")

    # The user is a valid organization member with project.read, but not a project member.
    denied = client.get(f"/api/v1/projects/{hidden['record_id']}", headers=headers)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "PERMISSION_DENIED"

    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"] == []
    assert listed.json()["meta"]["total"] == 0

    added = client.post(
        f"/api/v1/projects/{visible['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": user["id"], "project_role": "artist"},
    )
    assert added.status_code == 201, added.text

    allowed = client.get(f"/api/v1/projects/{visible['record_id']}", headers=headers)
    assert allowed.status_code == 200
    assert allowed.json()["data"]["id"] == "alpha"

    listed_after = client.get("/api/v1/projects", headers=headers)
    assert [row["id"] for row in listed_after.json()["data"]] == ["alpha"]

    # 'artist' project role cannot modify the project even though it can read it.
    patch = client.patch(
        f"/api/v1/projects/{visible['record_id']}",
        headers=headers,
        json={"title": "Hijacked"},
    )
    assert patch.status_code == 403

    # Adding members is a project.manage action, which this user does not hold.
    add_denied = client.post(
        f"/api/v1/projects/{visible['record_id']}/members",
        headers=headers,
        json={"user_id": user["id"], "project_role": "owner"},
    )
    assert add_denied.status_code == 403


def test_unknown_project_is_not_disclosed(client, admin):
    missing = client.get(f"/api/v1/projects/{uuid.uuid4()}", headers=admin["headers"])
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_project_code_is_unique_per_organization(client, admin):
    _create_project(client, admin, "gamma")
    duplicate = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": "gamma", "title": "Duplicate"},
    )
    assert duplicate.status_code == 409


def test_project_member_must_belong_to_the_same_organization(client, admin, db_session):
    from app.domains.organizations.models import Organization, OrganizationMember
    from app.domains.users.models import User

    project = _create_project(client, admin, f"scoped-{uuid.uuid4().hex[:6]}")
    other_org = Organization(name="Other studio", slug=f"other-{uuid.uuid4().hex[:8]}")
    db_session.add(other_org)
    db_session.flush()
    other_user = User(
        email=f"other-{uuid.uuid4().hex[:8]}@example.com",
        full_name="Other organization user",
        password_hash="not-used-in-this-test",
    )
    db_session.add(other_user)
    db_session.flush()
    db_session.add(OrganizationMember(organization_id=other_org.id, user_id=other_user.id))
    db_session.flush()

    response = client.post(
        f"/api/v1/projects/{project['record_id']}/members",
        headers=admin["headers"],
        json={"user_id": str(other_user.id), "project_role": "writer"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_create_project_records_chosen_owner_and_department(client, admin):
    email, _password, member = _create_user(client, admin)
    department = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": f"Production {uuid.uuid4().hex[:6]}"},
    )
    assert department.status_code == 201, department.text
    department = department.json()["data"]

    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"owned-{uuid.uuid4().hex[:6]}",
            "title": "Chosen owner",
            "owner_user_id": member["id"],
            "department_id": department["id"],
        },
    )
    assert created.status_code == 201, created.text
    payload = created.json()["data"]
    assert payload["ownerId"] == member["id"]
    assert payload["deptId"] == department["id"]
    assert payload["dept"] == department["name"]

    members = client.get(
        f"/api/v1/projects/{payload['record_id']}/members", headers=admin["headers"]
    )
    assert members.status_code == 200, members.text
    rows = members.json()["data"]
    assert [(row["user_id"], row["project_role"]) for row in rows] == [(member["id"], "owner")]


def test_create_project_rejects_owner_outside_the_organization(client, admin):
    stranger = str(uuid.uuid4())
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"ownerless-{uuid.uuid4().hex[:6]}",
            "title": "No such owner",
            "owner_user_id": stranger,
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_OWNER_UNAVAILABLE"


def test_create_project_rejects_department_from_another_organization(client, admin):
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"deptless-{uuid.uuid4().hex[:6]}",
            "title": "No such department",
            "department_id": str(uuid.uuid4()),
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_DEPARTMENT_UNAVAILABLE"


def test_project_department_can_be_changed_and_cleared(client, admin):
    project = _create_project(client, admin, f"dept-{uuid.uuid4().hex[:6]}")
    assert project["dept"] == ""
    first = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": f"Content {uuid.uuid4().hex[:6]}"},
    ).json()["data"]
    second = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": f"Production {uuid.uuid4().hex[:6]}"},
    ).json()["data"]

    moved = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": first["id"]},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["data"]["deptId"] == first["id"]
    assert moved.json()["data"]["dept"] == first["name"]

    replaced = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": second["id"]},
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["data"]["dept"] == second["name"]

    # 不传 department_id 表示不动；显式传 null 才是清空。
    untouched = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"summary": "只改简介"},
    )
    assert untouched.status_code == 200, untouched.text
    assert untouched.json()["data"]["dept"] == second["name"]

    cleared = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["data"]["deptId"] == ""
    assert cleared.json()["data"]["dept"] == ""


def test_project_update_audit_says_what_changed(client, admin):
    project = _create_project(client, admin, f"audit-{uuid.uuid4().hex[:6]}")
    department = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": f"Audit {uuid.uuid4().hex[:6]}"},
    ).json()["data"]

    renamed = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"title": f"改过的项目名 {uuid.uuid4().hex[:4]}"},
    )
    assert renamed.status_code == 200, renamed.text
    moved = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": department["id"]},
    )
    assert moved.status_code == 200, moved.text

    rows = client.get("/api/v1/audit-logs?action=project.updated", headers=admin["headers"]).json()[
        "data"
    ]
    mine = [row for row in rows if row["details"].get("code") == project["id"]]
    assert mine
    # 两次改动各留一条：改部门的留痕要写清改前改后，而不是只留编号。
    assert any(
        row["change"] == f"归属部门：未归属部门 → {department['name']}" for row in mine
    )
    assert all(row["object"] == f"项目 {project['id']}" for row in mine)
    assert any("项目名：" in row["change"] and "→" in row["change"] for row in mine)

    rejected = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": str(uuid.uuid4())},
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "PROJECT_DEPARTMENT_UNAVAILABLE"


def test_project_cannot_join_a_disabled_department(client, admin):
    project = _create_project(client, admin, f"retired-{uuid.uuid4().hex[:6]}")
    department = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": f"Retired {uuid.uuid4().hex[:6]}"},
    ).json()["data"]
    disabled = client.delete(
        f"/api/v1/organizations/departments/{department['id']}", headers=admin["headers"]
    )
    assert disabled.status_code in (200, 204), disabled.text

    patched = client.patch(
        f"/api/v1/projects/{project['record_id']}",
        headers=admin["headers"],
        json={"department_id": department["id"]},
    )
    assert patched.status_code == 409
    assert patched.json()["error"]["code"] == "PROJECT_DEPARTMENT_UNAVAILABLE"

    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"retired-new-{uuid.uuid4().hex[:6]}",
            "title": "Disabled department",
            "department_id": department["id"],
        },
    )
    assert created.status_code == 409
    assert created.json()["error"]["code"] == "PROJECT_DEPARTMENT_UNAVAILABLE"
