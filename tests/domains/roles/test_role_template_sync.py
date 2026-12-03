"""角色模板同步：权限目录扩容后，存量角色必须能补上新权限。

真实升级路径就是这么踩的：库是旧版本初始化的（管理员只有当时那十条权限），
代码已经按 ``models.manage`` 判权限，于是企业管理员看不到「供应商与模型」，
接口也一律 403。角色若只在创建时发一次权限，升级后永远补不回来。
"""

from uuid import uuid4

from app.domains.organizations.models import Organization
from app.domains.roles import repository as roles_repo
from app.domains.roles import service as roles_service
from app.domains.roles.constants import ROLE_TEMPLATES
from app.domains.roles.models import Permission, RolePermission


def _organization(db_session) -> Organization:
    organization = Organization(name="权限回填测试", slug=f"org-{uuid4().hex[:8]}")
    db_session.add(organization)
    db_session.flush()
    return organization


def test_sync_creates_then_tops_up_missing_permissions(db_session) -> None:
    organization = _organization(db_session)
    expected = set(ROLE_TEMPLATES["administrator"]["permissions"])

    role, created = roles_service.sync_role_template(db_session, organization.id, "administrator")
    assert set(created) == expected
    assert set(roles_repo.permission_codes_of_role(db_session, role.id)) == expected

    # 模拟旧库：管理员没有模型管理权限。
    db_session.query(RolePermission).filter(RolePermission.role_id == role.id).delete()
    catalog = roles_service.sync_permission_catalog(db_session)
    roles_repo.add_role_permissions(
        db_session,
        role_id=role.id,
        permissions=[catalog[code] for code in sorted(expected - {"models.manage"})],
    )
    db_session.flush()
    assert "models.manage" not in set(roles_repo.permission_codes_of_role(db_session, role.id))

    _, missing = roles_service.sync_role_template(db_session, organization.id, "administrator")
    assert missing == ["models.manage"]
    assert "models.manage" in set(roles_repo.permission_codes_of_role(db_session, role.id))

    # 幂等：再同步一次没有缺口，也不会重复发放。
    _, again = roles_service.sync_role_template(db_session, organization.id, "administrator")
    assert again == []


def test_role_grants_hold_only_dotted_codes_after_catalog_sync(db_session) -> None:
    """早期冒号式权限码已从字典里清掉，角色授权不能再挂着永不被校验的码。"""
    organization = _organization(db_session)
    roles_service.sync_permission_catalog(db_session)
    role, _ = roles_service.sync_role_template(db_session, organization.id, "administrator")
    db_session.flush()

    legacy_rows = db_session.query(Permission).filter(Permission.code.like("%:%")).count()
    assert legacy_rows == 0

    codes = set(roles_repo.permission_codes_of_role(db_session, role.id))
    assert len(codes) == 36
    assert all(":" not in code for code in codes)
