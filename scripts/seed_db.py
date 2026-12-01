"""把空库补成一份可用的真实环境。

两种粒度，都幂等，可反复执行：

    uv run python scripts/seed_db.py          # 只同步权限目录、角色模板与缺失的角色权限
    uv run python scripts/seed_db.py --demo   # 再补齐组织、部门、账号、供应商与示例项目

``--demo`` 写入的是真实业务表里的正常数据（组织/部门/用户/角色/项目/供应商），
不是演示专用的旁路数据；生产环境如果已有同名组织与账号，脚本只会补齐缺失项。

升级场景同样靠它收口：权限目录扩容后，存量角色按模板补齐缺失的权限
（``granted_permissions`` 会报出本次补了多少），不必重建角色或重新分配。
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.bootstrap.demo_seed import seed_demo_workspace  # noqa: E402
from app.domains.organizations import repository as organizations_repo  # noqa: E402
from app.domains.roles import service as roles_service  # noqa: E402
from app.infrastructure.db import session_scope  # noqa: E402


def seed(demo: bool = False) -> dict[str, int | str | None]:
    with session_scope() as db:
        permissions = roles_service.sync_permission_catalog(db)
        organizations = organizations_repo.list_organizations(db)
        granted = 0
        for organization in organizations:
            for template_code in roles_service.ROLE_TEMPLATES:
                _, missing = roles_service.sync_role_template(db, organization.id, template_code)
                granted += len(missing)
        result: dict[str, int | str | None] = {
            "permissions": len(permissions),
            "organizations": len(organizations),
            "role_templates": len(roles_service.ROLE_TEMPLATES),
            "granted_permissions": granted,
        }
        if demo:
            result["demo"] = seed_demo_workspace(db).as_dict()  # type: ignore[assignment]
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="同步权限目录与角色模板，可选补齐示例环境")
    parser.add_argument("--demo", action="store_true", help="同时创建组织、部门、账号与示例项目")
    arguments = parser.parse_args()
    if arguments.demo:
        # 生产库不写入示例组织与账号：它会和真实租户混在一起，事后难以分辨（DAT-07）。
        from app.config.settings import get_settings

        if get_settings().is_production:
            raise SystemExit(
                "生产环境禁止执行 --demo：示例组织与账号只允许在开发、测试环境创建；"
                "生产首次初始化请使用 POST /api/v1/auth/bootstrap"
            )
    print(seed(demo=arguments.demo))
