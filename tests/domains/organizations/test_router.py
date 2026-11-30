import uuid


def test_organization_detail_and_department_parent_are_organization_scoped(
    client, admin, db_session
):
    from app.domains.organizations.models import Department, Organization, OrganizationMember
    from app.domains.users.models import User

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
    parent = Department(organization_id=other_org.id, name="Private department")
    db_session.add(parent)
    db_session.flush()

    detail = client.get(
        f"/api/v1/organizations/{other_org.id}", headers=admin["headers"]
    )
    assert detail.status_code == 404

    child = client.post(
        "/api/v1/organizations/departments",
        headers=admin["headers"],
        json={"name": "Cross-org child", "parent_id": str(parent.id)},
    )
    assert child.status_code == 404
    assert child.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_identity_dictionary_lists_members_with_roles_and_permissions(client, admin):
    listed = client.get("/api/v1/identities", headers=admin["headers"])
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    assert rows, "组织内至少应有一名有效成员"
    mine = next(row for row in rows if "project.read" in row["permissions"])
    assert mine["name"]
    assert mine["role"]
    assert mine["userId"].count("@") == 1


def test_enterprise_profile_aggregates_projects_and_budget(client, admin):
    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"ent-{uuid.uuid4().hex[:6]}", "name": "企业主体校验", "budget": 500},
    )
    assert created.status_code == 201, created.text

    profile = client.get("/api/v1/orgs/enterprise", headers=admin["headers"])
    assert profile.status_code == 200, profile.text
    data = profile.json()["data"]
    assert data["name"]
    assert data["projects"] >= 1
    assert data["budget"] >= 500
    assert data["members"] >= 1
    assert {policy["name"] for policy in data["policies"]} >= {"项目预算合计", "审核节点"}
