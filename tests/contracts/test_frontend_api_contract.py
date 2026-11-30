"""前后端接口对齐守卫。

`web/src/services/**` 是页面访问数据的唯一出口，`web/src/views/specs.ts` 是规格页的动作层，
两处都直接写路径，因此这里一并盘点，与后端运行时 OpenAPI 逐条比对：

1. 方法 + 路径都命中后端路由的调用点不设白名单，新增即可通过；
2. 后端尚未提供的接口必须登记，否则测试失败，避免“前端调了一个不存在的路径却无人报警”；
3. 后端补齐接口后，对应登记项必须删除，否则同样失败，防止清单腐化。

登记分两张表：``MOCK_ONLY_ENDPOINTS`` 是只由演示传输层提供的能力，
``demo`` 表是规格页先行、后端待建的数据源，权威来源为
``web/src/services/spec/demo-endpoints.json``（前端取数口读同一份文件）。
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
DEMO_REGISTRY = ROOT / "web/src/services/spec/demo-endpoints.json"

# 后端不承载、只能由演示传输层提供的接口。路径为归一化后的形式。
MOCK_ONLY_ENDPOINTS: dict[str, str] = {
    "/mock/reset": "演示数据重置（仅演示传输层，真实模式由 service 直接拒绝）",
}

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
def demo_registry() -> dict:
    return json.loads(DEMO_REGISTRY.read_text(encoding="utf-8"))


def _registered(method: str, path: str, entries: list[dict]) -> bool:
    """登记项按“方法 + 路径前缀”匹配，允许路径参数归一化后的差异。"""
    for entry in entries:
        if entry["method"] != method:
            continue
        base = entry["path"].split("/{param}")[0]
        if path == base or path.startswith(base.rstrip("/") + "/"):
            return True
    return False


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
        f"{missing}；如属新需求请补齐后端路由，否则登记到 MOCK_ONLY_ENDPOINTS。"
    )


def test_spec_pages_have_no_unregistered_backend_gap(spec_sites, routes, demo_registry) -> None:
    entries = demo_registry["demo"]
    missing = sorted(
        f"{site.method} {path}"
        for site in _unmatched_sites(spec_sites, routes)
        for path in site.paths
        if not _registered(site.method, path, entries)
    )
    assert not missing, (
        "规格页存在未登记的演示接口："
        f"{missing}；后端已有请改调真实路径，尚未建则登记到 demo-endpoints.json。"
    )


def test_registered_gaps_are_still_missing(spec_sites, routes, demo_registry) -> None:
    unmatched = [
        (site.method, path) for site in _unmatched_sites(spec_sites, routes) for path in site.paths
    ]
    text = (ROOT / SPEC_FILE).read_text(encoding="utf-8")
    pages = {normalize_path(item) for item in ENDPOINT_PATTERN.findall(text)}
    stale: list[str] = []
    for entry in demo_registry["demo"]:
        base = entry["path"].split("/{param}")[0]
        used = any(
            method == entry["method"] and (path == base or path.startswith(base.rstrip("/") + "/"))
            for method, path in unmatched
        )
        if not used and not (entry["method"] == "GET" and entry["path"] in pages):
            stale.append(f"{entry['method']} {entry['path']}")
    assert not stale, (
        "以下接口已不在未对齐清单内：后端可能已经补齐，或前端已改调真实路由，"
        f"请从 demo-endpoints.json 删除：{sorted(stale)}"
    )


def test_registered_gaps_do_not_shadow_real_routes(routes, demo_registry) -> None:
    shadowed = sorted(
        f"{entry['method']} {entry['path']}"
        for entry in demo_registry["demo"]
        if (entry["method"], normalize_path(entry["path"])) in routes
    )
    shadowed += sorted(f"ANY {path}" for path in set(MOCK_ONLY_ENDPOINTS) & {p for _, p in routes})
    assert not shadowed, f"登记为待建的接口其实已存在，请改调真实路由：{shadowed}"


def test_spec_page_endpoints_are_tracked(routes, demo_registry) -> None:
    """规格页取数端点必须落在后端已有接口、演示登记，或明确的重写规则上。"""
    text = (ROOT / SPEC_FILE).read_text(encoding="utf-8")
    endpoints = {normalize_path(item) for item in ENDPOINT_PATTERN.findall(text)}
    demo = {
        normalize_path(item["path"]) for item in demo_registry["demo"] if item["method"] == "GET"
    }
    rewritten = {normalize_path(item) for item in demo_registry["scoped"]}
    rewritten |= {normalize_path(item) for item in demo_registry["renamed"]}
    known = {path for method, path in routes if method == "GET"}
    missing = sorted(endpoints - demo - rewritten - known)
    assert not missing, f"规格页取数端点既没有后端接口也没有登记：{missing}"

    stale = sorted((demo | rewritten) - endpoints)
    assert not stale, f"登记表里的端点已无页面使用，请清理：{stale}"


def test_rewritten_endpoints_hit_real_routes(routes, demo_registry) -> None:
    aligned = {normalize_path(item) for item in demo_registry["renamed"].values()}
    aligned |= {normalize_path(item) for item in demo_registry["scoped"].values()}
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
