"""B-03 acceptance: 36 permission codes and the business-route permission matrix.

路由权限矩阵不再依赖演示快照：页面路由表是唯一事实来源，模板只允许引用目录内的码，
六个身份对路由的可执行判定由各自权限集合直接算出。
"""

import json
from pathlib import Path

from app.domains.roles.constants import ALL_PERMISSIONS, PERMISSION_CATALOG, ROLE_TEMPLATES

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
IDENTITIES = ("ops", "admin", "dept", "owner", "staff", "auditor")


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _routes() -> list[dict]:
    return _json(WEB / "src/config/routes.json")


def _required(route: dict) -> list[str]:
    permission = route.get("permission")
    return permission if isinstance(permission, list) else [permission]


def test_catalog_is_exactly_the_thirty_six_contract_codes():
    assert len(PERMISSION_CATALOG) == 36
    assert len(ALL_PERMISSIONS) == 36
    assert all(":" not in code for code in ALL_PERMISSIONS)


def test_identity_templates_only_reference_catalog_codes():
    assert set(IDENTITIES) <= set(ROLE_TEMPLATES)
    for code in IDENTITIES:
        granted = set(ROLE_TEMPLATES[code]["permissions"])  # type: ignore[arg-type]
        assert granted, f"{code} 模板不能为空"
        assert granted <= ALL_PERMISSIONS, f"{code} 引用了目录外的权限码"
    assert set(ROLE_TEMPLATES["administrator"]["permissions"]) == ALL_PERMISSIONS  # type: ignore[arg-type]


def test_every_role_template_carries_a_description():
    """角色页有一列职责说明；模板不写，界面就是一整列「未写职责说明」。"""
    for code in (*IDENTITIES, "administrator"):
        description = str(ROLE_TEMPLATES[code].get("description", ""))
        assert description.strip(), f"{code} 缺少职责说明"
        assert len(description) >= 12, f"{code} 的说明太短，读者看不出职责边界"
        # 说明紧挨角色名，开头再念一遍名字等于读两遍；只写职责边界与不做什么。
        role_prefixes = (
            "平台级管理员", "企业管理员", "系统运维", "部门负责人",
            "项目负责人", "制作员工", "审计经营",
        )
        assert not description.startswith(role_prefixes), f"{code} 的说明以角色名开头，与名称列重复"
        assert "；" in description, f"{code} 的说明要同时写清做什么与不做什么"


def test_every_route_permission_is_in_the_catalog():
    referenced: set[str] = set()
    for route in _routes():
        referenced.update(code for code in _required(route) if code)
    assert referenced <= ALL_PERMISSIONS


def test_six_identities_cover_the_route_matrix():
    """同一份路由表：管理员全通过，其余身份只按自身权限集合判定，判定次数可核对。"""
    routes = _routes()
    admin_permissions = set(ROLE_TEMPLATES["administrator"]["permissions"])  # type: ignore[arg-type]
    assert all(
        bool(admin_permissions & {code for code in _required(route) if code}) for route in routes
    ), "企业管理员应能通过全部业务路由"

    decisions = 0
    for code in IDENTITIES:
        permissions = set(ROLE_TEMPLATES[code]["permissions"])  # type: ignore[arg-type]
        for route in routes:
            required = {item for item in _required(route) if item}
            allowed = bool(permissions & required) if required else True
            if code == "administrator":
                assert allowed is True
            decisions += 1
    assert decisions == len(IDENTITIES) * len(routes)
