"""前后端接口对齐守卫。

`web/src/services/**` 是页面访问数据的唯一出口，因此这里直接盘点 service 层的
`http.*` 调用，与后端运行时 OpenAPI 逐条比对：

1. 命中后端路由的调用点不设白名单，新增即可通过；
2. 后端尚未提供的接口必须登记在 ``MOCK_ONLY_ENDPOINTS``，否则测试失败，
   避免再次出现“前端调了一个不存在的路径却无人报警”的静默漂移；
3. 后端补齐接口后，对应登记项必须删除，否则同样失败，防止清单腐化。

登记表就是待建接口的权威清单，``docs/04-api/FRONTEND-BACKEND-ALIGNMENT.md``
按同一份路径说明归属与优先级。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from frontend_api_scan import backend_routes, classify, scan  # noqa: E402  # isort: skip

# 后端尚未提供、前端仍保留 mock 实现的接口。路径为归一化后的形式。
MOCK_ONLY_ENDPOINTS: dict[str, str] = {
    # 身份与分析：真实后端只有 /auth/me 与项目/成本维度，没有身份字典和企业分析聚合。
    "/identities": "身份字典（真实后端由 /auth/me 返回单一身份与权限）",
    "/analytics/{param}": "企业/个人分析聚合报表",
    # 素材：真实后端只有项目级素材上传与版本，没有全局素材库与分类字典。
    "/assets": "全局素材库列表与创建（真实为 /projects/{id}/assets）",
    "/asset-categories": "素材分类字典",
    # 创作：故事、创意方案与剧本编辑闭环后端尚未建。
    "/briefs": "创意简报",
    "/briefs/{param}": "创意简报更新",
    "/brief-modes": "创意入口模式字典",
    "/creative-plans": "创意方案候选",
    "/creative-plans/generate": "创意方案生成",
    "/creative-plans/{param}/select": "创意方案选定",
    "/scripts": "剧本列表与创建（真实为 /episodes/{id}/scripts）",
    "/script-diffs": "剧本版本差异",
    "/scripts/blank": "空白剧本创建",
    "/scripts/adapt": "小说改编剧本",
    "/scripts/generate": "剧本生成",
    "/scripts/{param}": "剧本更新",
    "/scripts/{param}/review": "剧本审核（真实为 /script-versions/{id}/reviews）",
    "/reviews": "审核记录创建（真实为 /projects/{id}/reviews）",
    "/review-checklist": "审核检查项字典",
    "/characters": "角色创建（真实为 /projects/{id}/characters）",
    # 导演与视频：镜头清单与任务尝试列表后端未建。
    "/shots": "项目镜头清单（真实为 /storyboards/{id}/shots）",
    "/generation/tasks/{param}/attempts": "任务尝试列表（真实随任务详情返回）",
    # 后期：时间线、分集与质检执行仍是 mock 契约。
    "/timelines": "时间线列表（真实为 /projects/{id}/timelines）",
    "/tracks": "时间线轨道字典",
    "/episodes": "分集列表（真实为 /projects/{id}/episodes）",
    "/episodes/{param}/output": "单集输出（真实为 /projects/{id}/episodes/{n}/outputs）",
    "/timelines/{param}/rebuild": "时间线片段重建",
    "/quality/run": "质检执行（真实为 /projects/{id}/quality/runs）",
    "/quality-reports/{param}/accept": "质检报告人工确认",
    "/rework": "返工单创建（真实分支同样无对应接口）",
    "/projects/{param}/quality/reworks": "返工单创建（后端未提供）",
    # 项目聚合：摘要、工作流与阶段字典没有对应接口。
    "/projects/{param}/workflow": "项目工作流编排",
    "/projects/{param}/timeline": "项目时间线聚合",
    "/project-states": "项目状态字典",
    "/stage-pipeline": "阶段流水线字典",
    # 视频：mock 分支路径与全局任务接口，真实后端只有项目级任务。
    "/generation/tasks": "生成任务创建的 mock 分支（真实为 /projects/{id}/generation/tasks）",
    "/generation-tasks": "全局生成任务列表与改单",
    "/generation-tasks/{param}": "生成任务手工改单（真实为调度一次）",
    # 平台：企业主体、业务配置与工作台首页聚合未建。
    "/orgs/enterprise": "企业主体详情（真实为 /organizations）",
    "/ops/config": "平台业务配置",
    "/workspace/home": "工作台首页聚合",
    # 开发态：演示数据重置只在 mock 服务里存在，真实模式由 service 直接拒绝。
    "/mock/reset": "演示数据重置（仅 mock 传输层）",
}


@pytest.fixture(scope="module")
def routes() -> set[tuple[str, str]]:
    from app.main import app

    return backend_routes(app)


@pytest.fixture(scope="module")
def sites() -> list:
    return scan(ROOT)


def test_service_layer_has_no_unregistered_backend_gap(sites, routes) -> None:
    _, unmatched = classify(sites, routes)
    actual = {site.paths[0] for site in unmatched}
    missing = sorted(actual - set(MOCK_ONLY_ENDPOINTS))
    assert not missing, (
        "以下接口后端不存在且未登记为待建："
        f"{missing}；如属新需求请补齐后端路由，否则登记到 MOCK_ONLY_ENDPOINTS。"
    )


def test_registered_gaps_are_still_missing(sites, routes) -> None:
    _, unmatched = classify(sites, routes)
    actual = {site.paths[0] for site in unmatched}
    stale = sorted(set(MOCK_ONLY_ENDPOINTS) - actual)
    assert not stale, (
        "以下接口已不在未对齐清单内：后端可能已经补齐，或前端已改调真实路由，"
        f"请从 MOCK_ONLY_ENDPOINTS 删除：{stale}"
    )


def test_registered_gaps_do_not_shadow_real_routes(routes) -> None:
    path_only = {path for _, path in routes}
    shadowed = sorted(set(MOCK_ONLY_ENDPOINTS) & path_only)
    assert not shadowed, f"登记为待建的接口其实已存在，请改调真实路由：{shadowed}"


def test_aligned_calls_cover_core_flow(sites, routes) -> None:
    """核心闭环（项目、生成任务、交付、组织）必须已经对齐到真实路由。"""
    aligned, _ = classify(sites, routes)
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
