"""BAS-09 / BAS-10：权限矩阵快照、别名有效性与前后端权限一致。"""

import json
from pathlib import Path

from app.domains.roles import permission_matrix
from app.domains.roles.constants import PERMISSION_CATALOG

REPO_ROOT = Path(__file__).resolve().parents[2]
# 文档目录在 2026-12-08 重组后按类型分层，快照随接口与契约一起放在该目录下，
# 与 scripts/check_permission_matrix.py 保持同一处，避免两处路径漂移。
SNAPSHOT = REPO_ROOT / "docs" / "04-接口与契约" / "contracts" / "permission-matrix.json"


def _load_snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_snapshot_matches_current_router_code():
    expected = _load_snapshot()
    actual = permission_matrix.build_matrix()
    diff = permission_matrix.matrix_diff(expected, actual)
    assert diff == {"missing": [], "extra": [], "drifted": []}, (
        "路由权限变动未同步矩阵，请执行 python scripts/check_permission_matrix.py --update 并审核"
    )
    assert expected["unguarded"] == actual["unguarded"]


def test_every_catalog_permission_is_accounted_for():
    actual = permission_matrix.build_matrix()
    rows = {row["code"]: row for row in actual["permissions"]}
    assert set(rows) == set(PERMISSION_CATALOG)
    assert len(rows) == 36

    for code, row in rows.items():
        assert row["summary"], f"{code} 缺少业务口径"
        if row["enforcement"] == "route":
            assert row["actions"], f"{code} 标记为接口执行但没有接口"
        elif row["enforcement"] == "alias":
            target = row.get("alias_of")
            assert target in rows, f"{code} 的别名目标不存在：{target}"
            assert rows[target]["enforcement"] == "route", f"{code} 的别名目标自身未被接口执行"
        else:
            raise AssertionError(f"{code} 既无接口也无别名，属于未接线权限")


def test_no_route_is_left_without_a_permission_guard():
    actual = permission_matrix.build_matrix()
    assert actual["unguarded"] == []
    assert actual["route_count"] >= 200


def test_frontend_route_permissions_exist_in_backend_catalog():
    routes = json.loads((REPO_ROOT / "web" / "src" / "config" / "routes.json").read_text("utf-8"))
    codes: set[str] = set()
    for route in routes:
        permission = route["permission"]
        codes.update([permission] if isinstance(permission, str) else permission)
    unknown = sorted(codes - set(PERMISSION_CATALOG))
    assert unknown == [], f"前端路由引用了后端不存在的权限：{unknown}"
