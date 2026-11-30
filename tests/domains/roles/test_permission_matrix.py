"""B-03 acceptance: 36 permission codes and the six-identity × 业务路由 permission matrix."""

import json
from pathlib import Path

from app.domains.roles.constants import ALL_PERMISSIONS, PERMISSION_CATALOG, ROLE_TEMPLATES

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
IDENTITIES = {
    "i-ops": "ops",
    "i-admin": "admin",
    "i-dept": "dept",
    "i-owner": "owner",
    "i-staff": "staff",
    "i-auditor": "auditor",
}


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_catalog_is_exactly_the_thirty_six_contract_codes():
    assert len(PERMISSION_CATALOG) == 36
    assert len(ALL_PERMISSIONS) == 36
    assert all(":" not in code for code in ALL_PERMISSIONS)


def test_identity_templates_match_frontend_mock_roles():
    roles = {
        row["code"]: set(row["perms"])
        for row in _json(WEB / "src/mock/seed.json")["entities"]["roles"]
    }
    for code in IDENTITIES.values():
        assert set(ROLE_TEMPLATES[code]["permissions"]) == roles[code]
        assert roles[code] <= ALL_PERMISSIONS


def test_every_route_permission_is_in_the_catalog():
    routes = _json(WEB / "src/config/routes.json")
    referenced: set[str] = set()
    for route in routes:
        permission = route.get("permission")
        if isinstance(permission, list):
            referenced.update(permission)
        elif permission:
            referenced.add(permission)
    assert referenced <= ALL_PERMISSIONS


def test_six_identities_match_the_frontend_permission_snapshot():
    """路由数量以业务路由表为准：页面合并后数量会变，硬编码数字只会变成过期断言。"""
    routes = _json(WEB / "src/config/routes.json")
    snapshot = _json(
        WEB / "tests/e2e/__snapshots__/permission-matrix.spec.ts/permission-matrix.json"
    )
    paths = {f"/{route['path']}" for route in routes}

    decisions = 0
    mismatches: list[str] = []
    for identity_id, role_code in IDENTITIES.items():
        permissions = set(ROLE_TEMPLATES[role_code]["permissions"])
        expected_for_identity = snapshot[identity_id]
        assert set(expected_for_identity) == paths, (
            f"{identity_id} 的权限快照与业务路由表不一致："
            f"缺少 {sorted(paths - set(expected_for_identity))}，"
            f"多出 {sorted(set(expected_for_identity) - paths)}"
        )
        for route in routes:
            path = f"/{route['path']}"
            permission = route.get("permission")
            required = permission if isinstance(permission, list) else [permission]
            allowed = any(code in permissions for code in required if code)
            expected = expected_for_identity[path] == "allow"
            decisions += 1
            if allowed != expected:
                mismatches.append(f"{identity_id} {path}: computed={allowed} snapshot={expected}")

    assert decisions == len(IDENTITIES) * len(routes)
    assert not mismatches, "\n".join(mismatches)

