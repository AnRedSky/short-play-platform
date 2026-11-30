"""前后端接口对齐守卫。

`web/src/services/**` 是页面访问数据的唯一出口，`web/src/views/specs.ts` 是规格页的动作层，
两处都直接写路径，因此这里一并盘点，与后端运行时 OpenAPI 逐条比对：

1. 方法 + 路径都命中后端路由的调用点不设白名单，新增即可通过；
2. 前端不得再保留演示专用接口（如 ``/mock/reset``）或演示登记表；
3. 规格页端点必须落在后端真实路由，或落在 ``spec-endpoints.json`` 的路径改写规则上。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from frontend_api_scan import backend_routes, classify, normalize_path, scan  # noqa: E402  # isort: skip

SERVICE_PREFIX = "web/src/services/"
SPEC_FILE = "web/src/views/specs.ts"
SPEC_ENDPOINTS = ROOT / "web/src/services/spec/spec-endpoints.json"
LEGACY_DEMO_REGISTRY = ROOT / "web/src/services/spec/demo-endpoints.json"
LEGACY_DEV_SERVICE = ROOT / "web/src/services/dev"

# 后端不承载、只能由演示传输层提供的接口。全部删除后保持为空。
MOCK_ONLY_ENDPOINTS: dict[str, str] = {}

# 规格页取数端点：`endpoint: '/xxx'` 里的路径必须能找到归属。
ENDPOINT_PATTERN = re.compile(r"endpoint:\s*'([^']+)'")


@pytest.fixture(scope="module")
def routes() -> set[tuple[str, str]]:
    from app.main import app

    return backend_routes(app)


@pytest.fixture(scope="module")
def sites() -> list:
    return scan(ROOT)


@pytest.fixture(scope="module")
def service_sites(sites) -> list:
    return [site for site in sites if site.file.startswith(SERVICE_PREFIX)]


@pytest.fixture(scope="module")
def spec_sites(sites) -> list:
    return [site for site in sites if site.file == SPEC_FILE]


@pytest.fixture(scope="module")
def spec_registry() -> dict:
    return json.loads(SPEC_ENDPOINTS.read_text(encoding="utf-8"))


def _unmatched_sites(sites, routes) -> list:
    _, unmatched = classify(sites, routes)
    return unmatched


def test_service_layer_has_no_unregistered_backend_gap(service_sites, routes) -> None:
    missing = sorted(
        {path for site in _unmatched_sites(service_sites, routes) for path in site.paths}
        - set(MOCK_ONLY_ENDPOINTS)
    )
    assert not missing, (
        "以下接口后端不存在且未登记为待建："
        f"{missing}；如属新需求请补齐后端路由。"
    )


def test_spec_pages_have_no_unregistered_backend_gap(spec_sites, routes) -> None:
    missing = sorted(
        f"{site.method} {path}"
        for site in _unmatched_sites(spec_sites, routes)
        for path in site.paths
    )
    assert not missing, f"规格页存在后端不存在的接口：{missing}；请改调真实路径。"


def test_demo_only_entrypoints_are_removed() -> None:
    assert not LEGACY_DEMO_REGISTRY.exists(), (
        "演示登记表应已删除：规格页取数全部指向真实路由，缺什么补后端，不再登记演示数据源。"
    )
    assert not LEGACY_DEV_SERVICE.exists(), (
        "演示数据重置服务应已删除：真实后端不提供 /mock/reset，页面不应再有该入口。"
    )
    assert not MOCK_ONLY_ENDPOINTS, "演示专用接口登记表应保持为空。"
    server = (ROOT / "web/src/mock/server.ts").read_text(encoding="utf-8")
    assert "/mock/reset" not in server, "演示层不应再提供数据重置接口。"
    assert "/mock/identity" not in server, "切身份应复用 /auth/login，演示层不应另开接口。"


def test_spec_page_endpoints_are_tracked(routes, spec_registry) -> None:
    """规格页取数端点必须落在后端已有接口或明确的重写规则上。"""
    text = (ROOT / SPEC_FILE).read_text(encoding="utf-8")
    endpoints = {normalize_path(item) for item in ENDPOINT_PATTERN.findall(text)}
    rewritten = {normalize_path(item) for item in spec_registry["scoped"].values()}
    rewritten |= {normalize_path(item) for item in spec_registry["renamed"].values()}
    rewritten |= {normalize_path(item) for item in spec_registry["scoped"]}
    rewritten |= {normalize_path(item) for item in spec_registry["renamed"]}
    known = {path for method, path in routes if method == "GET"}
    missing = sorted(endpoints - rewritten - known)
    assert not missing, f"规格页取数端点既没有后端接口也没有改写规则：{missing}"

    stale = sorted(
        normalize_path(key)
        for key in spec_registry["scoped"]
        if normalize_path(key) not in endpoints
    )
    assert not stale, f"改写规则里的端点已无页面使用：{stale}"


def test_rewritten_endpoints_hit_real_routes(routes, spec_registry) -> None:
    aligned = {normalize_path(item) for item in spec_registry["renamed"].values()}
    aligned |= {normalize_path(item) for item in spec_registry["scoped"].values()}
    known = {path for method, path in routes if method == "GET"}
    missing = sorted(aligned - known)
    assert not missing, f"重写目标不是后端真实路径：{missing}"


def test_aligned_calls_cover_core_flow(service_sites, routes) -> None:
    """核心闭环（项目、生成任务、交付、组织）必须已经对齐到真实路由。"""
    aligned, _ = classify(service_sites, routes)
    aligned_paths = {path for site in aligned for path in site.paths}
    required = {
        "/projects/{param}",
        "/projects/{param}/generation/tasks",
        "/projects/{param}/delivery-checklist",
        "/projects/{param}/quality/runs",
        "/organizations/departments",
    }
    missing = sorted(required - aligned_paths)
    assert not missing, f"核心流程缺少真实接口调用：{missing}"
