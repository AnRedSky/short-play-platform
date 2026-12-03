import uuid


def test_audit_log_list_is_scoped_to_the_active_organization(client, admin, db_session):
    from app.domains.audit import repository as audit_repository
    from app.domains.organizations.models import Organization, OrganizationMember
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
    audit_repository.add_log(
        db_session,
        actor_user_id=other_user.id,
        action="other_org.secret_action",
        resource_type="private_resource",
        resource_id="private-id",
    )
    db_session.flush()

    response = client.get("/api/v1/audit-logs", headers=admin["headers"])
    assert response.status_code == 200
    actions = [item["action"] for item in response.json()["data"]]
    assert "other_org.secret_action" not in actions


def test_audit_rows_carry_a_chinese_action_label(client, admin):
    # 一次真实动作先写进审计，再从读接口核对回执里的中文口径。
    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"audit-{uuid.uuid4().hex[:6]}", "title": "审计中文口径"},
    )
    assert created.status_code == 201, created.text

    rows = client.get(
        "/api/v1/audit-logs?action=project.created", headers=admin["headers"]
    ).json()["data"]
    assert rows
    row = rows[0]
    assert row["action"] == "project.created"
    assert row["action_label"] == "项目创建"

    # 未收录的动作不猜，明确标成未收录，原码仍保留供排查。
    from app.domains.audit.labels import action_label

    assert action_label("project.transition.start") == "项目状态变更"
    assert action_label("brand.new_action") == "未收录的操作"
    assert action_label("") == "未收录的操作"


def test_workspace_home_audits_use_the_same_chinese_label(client, admin):
    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"home-{uuid.uuid4().hex[:6]}", "title": "工作台动作口径"},
    )
    assert created.status_code == 201, created.text

    home = client.get("/api/v1/workspace/home", headers=admin["headers"])
    assert home.status_code == 200, home.text
    audits = home.json()["data"]["audits"]
    assert audits
    entry = next(item for item in audits if item["action"] == "project.created")
    assert entry["action_label"] == "项目创建"
