import re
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


def test_audit_search_accepts_the_chinese_label(client, admin):
    # 界面显示中文动作与中文对象，搜索框必须也认中文，不能只认英文码。
    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"label-{uuid.uuid4().hex[:6]}", "title": "中文搜索"},
    )
    assert created.status_code == 201, created.text

    by_action = client.get(
        "/api/v1/audit-logs?q=项目创建", headers=admin["headers"]
    ).json()["data"]
    assert any(row["action"] == "project.created" for row in by_action)

    by_resource = client.get("/api/v1/audit-logs?q=项目", headers=admin["headers"]).json()["data"]
    assert any(row["resource_type"] == "project" for row in by_resource)
    assert all(
        row["resource_type"] == "project" or "项目" in str(row["action_label"])
        for row in by_resource
    )


def test_audit_object_column_shows_the_project_code_not_the_primary_key(client, admin, db_session):
    from app.domains.audit import repository as audit_repository
    from app.domains.projects.models import Project

    code = f"obj-{uuid.uuid4().hex[:6]}"
    created = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": "对象列口径"},
    )
    assert created.status_code == 201, created.text

    rows = client.get(
        "/api/v1/audit-logs?action=project.created", headers=admin["headers"]
    ).json()["data"]
    row = next(item for item in rows if item["details"].get("code") == code)
    assert row["object"] == f"项目 {code}"

    # 老留痕的明细里没有业务编号，对象列也得解析成项目编号而不是主键。
    project = db_session.query(Project).filter(Project.code == code).one()
    audit_repository.add_log(
        db_session,
        actor_user_id=None,
        action="project.updated",
        resource_type="project",
        resource_id=str(project.id),
        organization_id=project.organization_id,
        details={"department_id": str(uuid.uuid4())},
    )
    db_session.commit()

    rows = client.get(
        "/api/v1/audit-logs?action=project.updated&q=" + code, headers=admin["headers"]
    ).json()["data"]
    assert rows
    assert rows[0]["object"] == f"项目 {code}"
    assert str(project.id) not in rows[0]["object"]
    # 旧留痕没有改前改后，也要说清改了哪个字段，而不是留一片空白。
    assert rows[0]["change"] == "归属部门：已更新（旧记录未记改前值）"


def test_audit_object_and_source_stay_readable(client, admin):
    # 再登一次，产生一条员工类的登录留痕。
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": admin["email"], "password": admin["password"]},
    )
    assert relogin.status_code == 200, relogin.text

    rows = client.get("/api/v1/audit-logs?action=identity.login", headers=admin["headers"]).json()[
        "data"
    ]
    assert rows
    row = rows[0]
    uuid_re = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
    # 员工留痕的对象要给姓名，来源要说清从哪来，两列都不铺内部编号。
    assert row["object"].startswith("员工 ")
    assert not uuid_re.search(row["object"]), row["object"]
    assert row["src"] in {"接口调用", "系统"}
    assert row["request_id"], "请求编号仍应留在回执里供排查"


def test_failed_login_leaves_a_readable_reason_for_its_organization(client, admin):
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": admin["email"], "password": "wrong-password-1"},
    )
    assert bad.status_code == 401, bad.text

    rows = client.get(
        "/api/v1/audit-logs?action=identity.login&result=failure", headers=admin["headers"]
    ).json()["data"]
    assert rows, "失败登录应落在被尝试账号所属组织，组织管理员要看得到"
    row = rows[0]
    assert row["result"] == "失败"
    # 失败原因和对象都要能读，不能只剩一个「失败」。
    assert row["change"] == "原因：账号或口令不正确"
    assert row["object"] == "员工 未匹配账号"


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
    # 工作台也要能拿到时间，不能只给一个字段名对不上的值。
    assert entry["time"]
