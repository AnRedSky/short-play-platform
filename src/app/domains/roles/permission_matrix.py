"""权限矩阵：权限点、业务动作与执行该动作的接口三者的一一对照（BAS-09）。

矩阵由代码生成，不由人手抄：扫描各域 ``router.py`` 里每条路由依赖的
``require_permission("<code>")``，把「接口 → 权限点」这一层关系固化下来，再补上
每个权限点的业务含义。新增受控接口却没在矩阵里出现时，``scripts/check_permission_matrix.py``
会失败，流水线拦在合并之前。

这样做的原因：手写矩阵一定会和代码分叉，而分叉之后「谁能做什么」就没人敢信。
"""

from __future__ import annotations

import ast
from pathlib import Path

# 权限点的业务口径：一句话说明「这个权限允许做什么」，用于评审与回归清单。
PERMISSION_SUMMARY: dict[str, str] = {
    "analytics.own": "查看本人参与项目的数据",
    "analytics.read": "查看企业整体数据",
    "asset.manage": "登记、质检、授权与正式化素材",
    "asset.read": "查看素材库与素材详情",
    "audit.export": "导出审计记录",
    "audit.read": "查看审计记录",
    "compliance.read": "查看合规规则与风险结论",
    "compliance.write": "维护合规规则与处置结论",
    "cost.export": "导出成本与预算报表",
    "cost.manage": "设置预算与成本策略",
    "cost.read": "查看项目成本",
    "creation.write": "编写剧本、人物、分镜等项目内容",
    "delivery.execute": "生成并交付交付包",
    "delivery.read": "查看交付包",
    "director.write": "编排镜头生产计划与镜头契约",
    "enterprise.edit": "修改企业主体信息与设置",
    "enterprise.read": "查看企业主体信息",
    "final.review": "执行最终成片审核",
    "grant.manage": "管理角色、授权与权限",
    "models.manage": "管理企业级供应商与模型配置",
    "models.own": "管理自有的模型资源",
    "notify.handle": "处理通知与升级事项",
    "org.manage": "管理组织架构与成员",
    "org.read": "查看组织架构与成员",
    "platform.config": "修改平台级配置",
    "platform.read": "查看平台状态与参数",
    "post.write": "开展后期制作工作",
    "production.write": "开展生产制作工作",
    "project.create": "创建项目",
    "project.manage": "管理项目成员与生命周期",
    "project.read": "查看项目及项目内资源",
    "quality.operate": "执行质量检查与返工处置",
    "quality.read": "查看质量结果",
    "script.review": "审核剧本",
    "task.operate": "操作生产任务（重试、取消、暂停）",
    "task.read": "查看生产任务与调用记录",
}

# 这些权限点在目录与身份模板里存在，但接口层由另一个权限统一裁决：
# 拆成两套判定只会让「这个人到底能不能改」没人说得清，因此按别名登记并校验目标有效。
PERMISSION_ALIASES: dict[str, str] = {
    "asset.read": "project.read",
    "audit.export": "audit.read",
    "cost.export": "cost.read",
    "director.write": "creation.write",
    "enterprise.edit": "org.manage",
}

# 这些接口按设计不带权限依赖：公共入口、令牌入口与健康探针。
# 路径是路由内声明的相对路径（前缀 /api/v1 由装配层加），所以这里不写全局前缀。
PUBLIC_ROUTE_PREFIXES: tuple[str, ...] = (
    "/health",
    "/bootstrap",
    "/login",
    "/logout",
    "/refresh",
    "/media",
    "/asset-uploads/",
    "/public/",
)

# 本人可维护的账号动作：需要登录，但不要求组织级权限点。
PUBLIC_ROUTES: frozenset[str] = frozenset(
    {"/me", "/me/revoke-all", "/me/profile", "/me/password"}
)


def _is_public(path: str) -> bool:
    return path in PUBLIC_ROUTES or path.startswith(PUBLIC_ROUTE_PREFIXES)

ROUTER_DIR = Path(__file__).resolve().parents[2] / "domains"


def _iter_router_files() -> list[Path]:
    return sorted(ROUTER_DIR.glob("*/router.py"))


def _route_decorator(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, str] | None:
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        func = decorator.func
        if not isinstance(func, ast.Attribute):
            continue
        if not isinstance(func.value, ast.Name) or func.value.id != "router":
            continue
        if not decorator.args or not isinstance(decorator.args[0], ast.Constant):
            continue
        path = str(decorator.args[0].value)
        return func.attr.upper(), path
    return None


def _module_constants(tree: ast.Module) -> dict[str, str]:
    """路由文件顶部的权限常量（如 ``READ = "asset.read"``）：扫描前先解析成字面量。"""
    constants: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            if isinstance(node.value.value, str):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        constants[target.id] = node.value.value
    return constants


def _permission_codes(node: ast.AST, constants: dict[str, str]) -> list[str]:
    codes: list[str] = []
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        name = getattr(func, "id", None) or getattr(func, "attr", None)
        if name not in ("require_permission", "require_any_permission"):
            continue
        for arg in child.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                codes.append(arg.value)
            elif isinstance(arg, ast.Name) and arg.id in constants:
                codes.append(constants[arg.id])
    return codes


def build_matrix() -> dict:
    """扫描路由源码，得到「权限点 → 接口动作」的完整对照。"""
    records: list[dict] = []
    for path in _iter_router_files():
        domain = path.parent.name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        constants = _module_constants(tree)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            route = _route_decorator(node)
            if route is None:
                continue
            method, route_path = route
            codes = _permission_codes(node, constants)
            records.append(
                {
                    "domain": domain,
                    "handler": node.name,
                    "method": method,
                    "path": route_path,
                    "permissions": sorted(set(codes)),
                }
            )

    permissions: dict[str, dict] = {}
    for record in records:
        for code in record["permissions"]:
            entry = permissions.setdefault(
                code,
                {"code": code, "summary": PERMISSION_SUMMARY.get(code, ""), "actions": []},
            )
            entry["actions"].append(
                {
                    "domain": record["domain"],
                    "handler": record["handler"],
                    "method": record["method"],
                    "path": record["path"],
                }
            )

    # 把目录里全部权限点补齐：有接口的实际执行、没接口的按别名登记，两者都必须可追溯。
    from app.domains.roles.constants import PERMISSION_CATALOG

    rows: list[dict] = []
    for code, description in sorted(PERMISSION_CATALOG.items()):
        entry = permissions.get(code)
        if entry is not None:
            entry["enforcement"] = "route"
            entry["summary"] = entry["summary"] or description
            rows.append(entry)
            continue
        alias = PERMISSION_ALIASES.get(code)
        rows.append(
            {
                "code": code,
                "summary": PERMISSION_SUMMARY.get(code, description),
                "enforcement": "alias" if alias else "unused",
                "alias_of": alias,
                "actions": [],
            }
        )

    unguarded = [
        record for record in records if not record["permissions"] and not _is_public(record["path"])
    ]
    return {
        "permissions": rows,
        "unguarded": sorted(unguarded, key=lambda item: (item["domain"], item["path"])),
        "route_count": len(records),
    }


def matrix_diff(expected: dict, actual: dict) -> dict:
    """对比冻结快照与当前代码：缺失、多余、动作漂移三类分开报。"""
    expected_map = {entry["code"]: entry for entry in expected.get("permissions", [])}
    actual_map = {entry["code"]: entry for entry in actual.get("permissions", [])}
    missing = sorted(set(expected_map) - set(actual_map))
    extra = sorted(set(actual_map) - set(expected_map))
    drifted: list[str] = []
    for code in sorted(set(expected_map) & set(actual_map)):
        def _keys(entry: dict) -> set[tuple[str, str, str]]:
            return {
                (action["domain"], action["method"], action["path"])
                for action in entry.get("actions", [])
            }

        if _keys(expected_map[code]) != _keys(actual_map[code]):
            drifted.append(code)
    return {"missing": missing, "extra": extra, "drifted": drifted}
