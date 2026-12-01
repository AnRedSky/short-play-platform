#!/usr/bin/env python3
"""生产态校验与演示数据清理（DAT-07）。

生产库出现演示组织、演示账号、演示供应商或写死演示模型的工作流模板，会让
「系统看起来能跑、实际全靠内置适配器」。本脚本先查后改，默认只报告：

    python scripts/check_production_state.py                 # 只扫描，发现问题返回 1
    python scripts/check_production_state.py --apply         # 清理供应商/模型/模板
    python scripts/check_production_state.py --apply --purge-demo-orgs   # 连演示组织一起删

判定口径：

* 演示供应商：adapter 为 mock，或编号以 mock 开头；
* 演示模型档案：挂在演示供应商下，或 model_id 以 mock- 开头；
* 演示工作流版本：节点里点名 mock 供应商或 mock- 前缀模型；
* 演示组织与账号：``demo_seed`` 建的那一套（slug star-screen 与 @example.com 账号）。

默认不动组织与账号：删组织会连带删除其下全部业务数据，只有显式加
``--purge-demo-orgs`` 才执行，且删除前会打印将影响的条数。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from sqlalchemy import or_, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

DEMO_ORGANIZATION_SLUG = "star-screen"
DEMO_EMAIL_SUFFIX = "@example.com"


def _demo_provider_filter(model):
    return or_(model.adapter == "mock", model.code.like("mock%"))


def scan(db: Session) -> dict:
    """只读扫描：返回各类演示对象的清单与计数，供门禁与人工核对。"""
    from app.domains.models.models import ModelProfile, ModelProviderConfig
    from app.domains.organizations.models import Organization
    from app.domains.users.models import User
    from app.domains.workflow.models import WorkflowDefinition, WorkflowVersion

    providers = list(
        db.scalars(select(ModelProviderConfig).where(_demo_provider_filter(ModelProviderConfig)))
    )
    provider_ids = [provider.id for provider in providers]
    demo_model_filter = [ModelProfile.model_id.like("mock-%")] + (
        [ModelProfile.provider_id.in_(provider_ids)] if provider_ids else []
    )
    profiles = list(db.scalars(select(ModelProfile).where(or_(*demo_model_filter))))

    workflow_versions = []
    for version in db.scalars(select(WorkflowVersion)):
        definition = version.definition or {}
        for node in definition.get("nodes") or []:
            payload = node.get("payload") or {}
            provider = str(payload.get("provider_code") or "")
            model = str(payload.get("model_code") or "")
            if provider.startswith("mock") or model.startswith("mock-"):
                workflow_versions.append(version)
                break

    organizations = list(
        db.scalars(select(Organization).where(Organization.slug == DEMO_ORGANIZATION_SLUG))
    )
    users = list(db.scalars(select(User).where(User.email.like(f"%{DEMO_EMAIL_SUFFIX}"))))
    workflows = list(
        db.scalars(
            select(WorkflowDefinition).where(
                WorkflowDefinition.id.in_([version.workflow_id for version in workflow_versions])
            )
        )
    )
    return {
        "demo_providers": [provider.code for provider in providers],
        "demo_model_profiles": [profile.code for profile in profiles],
        "demo_workflow_versions": [
            {"workflow": version.workflow_id.hex[:8], "version": version.version_number}
            for version in workflow_versions
        ],
        "demo_workflows": [workflow.code for workflow in workflows],
        "demo_organizations": [organization.name for organization in organizations],
        "demo_users": [user.email for user in users],
        "counts": {
            "providers": len(providers),
            "model_profiles": len(profiles),
            "workflow_versions": len(workflow_versions),
            "organizations": len(organizations),
            "users": len(users),
        },
    }


def _strip_demo_models(db: Session, report: dict) -> int:
    """把工作流模板里点名的演示模型去掉：交给派发时按企业主模型路由解析。"""
    from app.domains.workflow.models import WorkflowVersion
    from app.domains.workflow.service import checksum

    changed = 0
    for version in db.scalars(select(WorkflowVersion)):
        definition = dict(version.definition or {})
        nodes = []
        touched = False
        for node in definition.get("nodes") or []:
            payload = dict(node.get("payload") or {})
            if str(payload.get("provider_code") or "").startswith("mock"):
                payload.pop("provider_code", None)
                touched = True
            if str(payload.get("model_code") or "").startswith("mock-"):
                payload.pop("model_code", None)
                touched = True
            node = {**node, "payload": payload}
            nodes.append(node)
        if not touched:
            continue
        definition["nodes"] = nodes
        version.definition = definition
        version.checksum = checksum(definition)
        changed += 1
    db.flush()
    return changed


def apply_fixes(db: Session, *, purge_demo_orgs: bool = False) -> dict:
    """执行清理：供应商 → 模型档案 → 工作流模板 →（可选）演示组织。"""
    from app.domains.models.models import ModelProfile, ModelProviderConfig
    from app.domains.organizations.models import Organization

    report = scan(db)
    removed_providers = 0
    removed_profiles = 0

    services = list(
        db.scalars(select(ModelProviderConfig).where(_demo_provider_filter(ModelProviderConfig)))
    )
    provider_ids = [provider.id for provider in services]
    profiles = list(
        db.scalars(
            select(ModelProfile).where(
                or_(
                    ModelProfile.model_id.like("mock-%"),
                    ModelProfile.provider_id.in_(provider_ids) if provider_ids else False,
                )
            )
        )
    )
    for profile in profiles:
        db.delete(profile)
        removed_profiles += 1
    db.flush()
    for provider in services:
        db.delete(provider)
        removed_providers += 1
    db.flush()

    rewritten_versions = _strip_demo_models(db, report)

    removed_organizations = 0
    if purge_demo_orgs:
        for organization in db.scalars(
            select(Organization).where(Organization.slug == DEMO_ORGANIZATION_SLUG)
        ):
            db.delete(organization)
            removed_organizations += 1
        db.flush()

    from app.domains.audit import service as audit_service

    audit_service.record(
        db,
        actor_user_id=None,
        action="system.demo_artifact.cleanup",
        resource_type="platform",
        details={
            "removed_providers": removed_providers,
            "removed_model_profiles": removed_profiles,
            "rewritten_workflow_versions": rewritten_versions,
            "removed_organizations": removed_organizations,
            "purged_organizations": purge_demo_orgs,
            "before": report["counts"],
        },
    )
    return {
        "removed_providers": removed_providers,
        "removed_model_profiles": removed_profiles,
        "rewritten_workflow_versions": rewritten_versions,
        "removed_organizations": removed_organizations,
        "remaining": scan(db)["counts"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="生产态校验与演示数据清理")
    parser.add_argument("--apply", action="store_true", help="执行清理（默认只扫描）")
    parser.add_argument(
        "--purge-demo-orgs", action="store_true", help="同时删除演示组织及其下属数据"
    )
    args = parser.parse_args()

    from app.config.settings import get_settings
    from app.infrastructure.db import session_scope

    settings = get_settings()
    print(f"[production-state] 当前环境：{settings.app_env.value}")
    with session_scope() as db:
        report = scan(db)
        print(f"[production-state] 扫描结果：{report['counts']}")
        for label in (
            "demo_providers",
            "demo_model_profiles",
            "demo_workflows",
            "demo_organizations",
            "demo_users",
        ):
            if report[label]:
                print(f"  - {label}: {report[label]}")
        if not args.apply:
            if any(report["counts"].values()):
                print("[production-state] 存在演示数据；加 --apply 执行清理")
                return 1
            print("[production-state] 通过：未发现演示数据")
            return 0
        result = apply_fixes(db, purge_demo_orgs=args.purge_demo_orgs)
        print(f"[production-state] 清理结果：{result}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
