"""Model configuration HTTP contract: providers, model profiles and routes."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies.auth import Principal, require_any_permission, require_permission
from app.dependencies.db import get_db
from app.domains.audit import service as audit_service
from app.domains.models import repository as models_repo
from app.domains.models import service as models_service
from app.domains.models.schemas import (
    CapabilityRouteUpdate,
    ModelDiscoverRequest,
    ModelProfileCreate,
    ModelProfileUpdate,
    ProviderCreate,
    ProviderModelSync,
    ProviderUpdate,
    QuickConnectRequest,
    UpstreamCheckRequest,
)
from app.public.exceptions import not_found, permission_denied
from app.public.schemas import envelope

router = APIRouter(tags=["models"])

MANAGE = "models.manage"


def _organization_id(principal: Principal) -> UUID:
    if principal.organization_id is None:
        raise permission_denied("模型配置需要企业范围身份")
    return principal.organization_id


def _get_provider(db: Session, organization_id: UUID, code: str):
    provider = models_repo.get_provider_by_code(db, organization_id=organization_id, code=code)
    if provider is None:
        raise not_found(f"供应商 {code} 不存在")
    return provider


# ------------------------------------------------------------------- providers


@router.get("/providers")
def list_providers(
    principal: Principal = Depends(require_any_permission(MANAGE, "models.own")),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    providers = models_service.visible_providers(
        models_repo.list_providers(db, organization_id=organization_id)
    )
    counts = models_repo.models_by_provider(db, organization_id=organization_id)
    return envelope(
        [
            models_service.serialize_provider(
                provider,
                model_count=len(counts.get(provider.id, [])),
                known_models=counts.get(provider.id, []),
            )
            for provider in providers
        ],
        {"total": len(providers)},
    )


@router.post("/providers", status_code=201)
def create_provider(
    payload: ProviderCreate,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    provider = models_service.create_provider(
        db,
        organization_id=organization_id,
        actor_user_id=principal.user.id,
        payload=payload,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.created",
        resource_type="model_provider",
        resource_id=provider.code,
        details={
            "adapter": provider.adapter,
            "capabilities": list(provider.capabilities or []),
            "endpoint": provider.base_url,
        },
    )
    db.commit()
    return envelope(models_service.serialize_provider(provider))


@router.patch("/providers/{provider_code}")
def update_provider(
    provider_code: str,
    payload: ProviderUpdate,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    provider = _get_provider(db, organization_id, provider_code)
    models_service.update_provider(db, provider, actor_user_id=principal.user.id, payload=payload)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.updated",
        resource_type="model_provider",
        resource_id=provider.code,
        details={
            "config_version": provider.config_version,
            "status": provider.status,
            "credential_rotated": "api_key" in payload.model_fields_set,
            "capabilities": list(provider.capabilities or []),
        },
    )
    db.commit()
    return envelope(models_service.serialize_provider(provider))


@router.post("/providers/{provider_code}/test")
def test_provider(
    provider_code: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    provider = _get_provider(db, organization_id, provider_code)
    result = models_service.probe_provider(db, provider)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.tested",
        resource_type="model_provider",
        resource_id=provider.code,
        result="success" if result["healthy"] else "failure",
        details={"healthy": result["healthy"], "detail": result["detail"][:200]},
    )
    db.commit()
    return envelope(
        {
            "provider": models_service.serialize_provider(provider),
            "healthy": result["healthy"],
            "detail": result["detail"],
        }
    )


@router.get("/model-profiles/{profile_code}/route-impact")
def profile_route_impact(
    profile_code: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """把档案设为主模型前的预览：当前主模型、同能力备选、受影响执行中任务。"""
    organization_id = _organization_id(principal)
    return envelope(
        models_service.route_impact_for_profile(
            db, organization_id=organization_id, profile_code=profile_code
        )
    )


@router.get("/capabilities/{capability}/route-receipt")
def capability_route_receipt(
    capability: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """换主模型后的首轮结果回执：切换前后的模型、基线耗时与首轮结果。

    只读接口：回执由任务表与切换留痕实时算出，不额外落表。
    """
    organization_id = _organization_id(principal)
    return envelope(
        models_service.route_switch_receipt(
            db, organization_id=organization_id, capability_value=capability
        )
    )


@router.get("/capabilities/{capability}/route-trend")
def capability_route_trend(
    capability: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """按路由版本串起的收益趋势：每版首轮耗时、平均耗时与成功率。"""
    organization_id = _organization_id(principal)
    return envelope(
        models_service.route_switch_trend(
            db, organization_id=organization_id, capability_value=capability
        )
    )


@router.post("/providers/quick-connect", status_code=201)
def quick_connect_provider(
    payload: QuickConnectRequest,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """一键接入：填地址、密钥与模型名即可，验证、建档与路由由后端补齐。"""
    organization_id = _organization_id(principal)
    result = models_service.quick_connect(
        db,
        organization_id=organization_id,
        actor_user_id=principal.user.id,
        payload=payload,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.quick_connected",
        resource_type="model_provider",
        resource_id=result["provider"]["code"],
        details={
            "endpoint": result["provider"]["endpoint"],
            "models": [item["model"] for item in result["profiles"]],
            "routes": result["routes"],
        },
    )
    db.commit()
    return envelope(result)


@router.get("/providers/upstream-plan")
def upstream_check_plan(
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """常驻巡检节奏：哪些供应商到期、上次与下次检测时间。"""
    organization_id = _organization_id(principal)
    return envelope(models_service.upstream_check_plan(db, organization_id=organization_id))


@router.post("/providers/upstream-check")
def check_upstream_models(
    payload: UpstreamCheckRequest | None = None,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """批量巡检上游清单：只记录待新增与待移除，不改动已登记档案。

    ``onlyDue`` 为真时只处理到期供应商，与常驻任务的判断一致。
    """
    organization_id = _organization_id(principal)
    only_due = bool(payload.only_due) if payload is not None else False
    result = models_service.upstream_check(
        db, organization_id=organization_id, only_due=only_due
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.upstream_checked",
        resource_type="model_provider",
        result="failure" if result["failed"] else "success",
        details={
            "checked": [item["provider"] for item in result["checked"]],
            "failed": [item["provider"] for item in result["failed"]],
            "pending": {
                item["provider"]: len(item["pendingAdd"]) for item in result["checked"]
            },
        },
    )
    db.commit()
    return envelope(result)


@router.get("/providers/{provider_code}/model-preview")
def preview_provider_models(
    provider_code: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """获取上游模型并与已登记档案比对：上游新增、已登记、上游已移除三态。"""
    organization_id = _organization_id(principal)
    return envelope(
        models_service.preview_provider_models(
            db, organization_id=organization_id, provider_code=provider_code
        )
    )


@router.post("/providers/{provider_code}/sync-models")
def sync_provider_models(
    provider_code: str,
    payload: ProviderModelSync,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """把选中的上游模型登记成档案，已登记的直接跳过，可按需补齐路由。"""
    organization_id = _organization_id(principal)
    result = models_service.sync_provider_models(
        db,
        organization_id=organization_id,
        actor_user_id=principal.user.id,
        provider_code=provider_code,
        payload=payload,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.models_synced",
        resource_type="model_provider",
        resource_id=provider_code,
        details={
            "created": [item["model"] for item in result["created"]],
            "skipped": result["skipped"],
            "routes": result["routes"],
        },
    )
    db.commit()
    return envelope(result)


@router.post("/providers/discover-models")
def discover_provider_models(
    payload: ModelDiscoverRequest,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """读取上游模型清单，供接入向导勾选；密钥只用于本次请求，不落库。"""
    organization_id = _organization_id(principal)
    models = models_service.discover_models(
        db,
        organization_id=organization_id,
        base_url=payload.base_url,
        api_key=payload.api_key,
        adapter=payload.adapter,
        auth_type=payload.auth_type,
        extra_config={"vendor": payload.vendor} if payload.vendor else None,
    )
    return envelope({"models": models, "total": len(models)})


@router.post("/providers/test-all")
def test_all_providers(
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    result = models_service.probe_all_providers(db, organization_id=organization_id)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.provider.tested_all",
        resource_type="model_provider",
        details={
            "tested": result["tested"],
            "skipped": result["skipped"],
            "failed": result["failedNames"],
        },
    )
    db.commit()
    return envelope(result)


# --------------------------------------------------------------- model profiles


@router.get("/model-profiles")
def list_model_profiles(
    capability: str | None = None,
    status: str | None = None,
    principal: Principal = Depends(require_any_permission(MANAGE, "models.own")),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    profiles = models_service.visible_profiles(
        models_repo.list_profiles(
            db, organization_id=organization_id, capability=capability, status=status
        )
    )
    return envelope(
        [models_service.serialize_profile(profile) for profile in profiles],
        {"total": len(profiles)},
    )


@router.post("/model-profiles", status_code=201)
def create_model_profile(
    payload: ModelProfileCreate,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    profile = models_service.create_profile(
        db,
        organization_id=organization_id,
        actor_user_id=principal.user.id,
        payload=payload,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.profile.created",
        resource_type="model_profile",
        resource_id=profile.code,
        details={
            "provider": payload.provider,
            "model": profile.model_id,
            "capability": profile.capability,
            "license": profile.license,
        },
    )
    db.commit()
    return envelope(models_service.serialize_profile(profile))


@router.patch("/model-profiles/{profile_code}")
def update_model_profile(
    profile_code: str,
    payload: ModelProfileUpdate,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    profile = models_repo.get_profile_by_code(
        db, organization_id=organization_id, code=profile_code
    )
    if profile is None:
        raise not_found(f"模型档案 {profile_code} 不存在")
    before_status = profile.status
    models_service.update_profile(db, profile, actor_user_id=principal.user.id, payload=payload)
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.profile.updated",
        resource_type="model_profile",
        resource_id=profile.code,
        details={
            "status_before": before_status,
            "status_after": profile.status,
            "config_version": profile.config_version,
        },
    )
    db.commit()
    return envelope(models_service.serialize_profile(profile))


# ------------------------------------------------------------ capabilities/routes


@router.get("/capabilities")
def list_capabilities(
    principal: Principal = Depends(require_any_permission(MANAGE, "models.own")),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    rows = models_service.serialize_capabilities(db, organization_id=organization_id)
    return envelope(rows, {"total": len(rows)})


@router.get("/capabilities/{capability}/impact")
def capability_impact(
    capability: str,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    return envelope(
        models_service.impact(db, organization_id=organization_id, capability_value=capability)
    )


@router.post("/capabilities/{capability}/route")
def update_capability_route(
    capability: str,
    payload: CapabilityRouteUpdate,
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    organization_id = _organization_id(principal)
    route = models_service.update_route(
        db,
        organization_id=organization_id,
        actor_user_id=principal.user.id,
        capability_value=capability,
        payload=payload,
    )
    row = next(
        (
            item
            for item in models_service.serialize_capabilities(
                db, organization_id=organization_id
            )
            if item["code"] == route.capability
        ),
        None,
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.route.updated",
        resource_type="capability_route",
        resource_id=route.capability,
        details={
            "primary": payload.primary_id,
            "backup": payload.backup_id,
            "fallback": payload.fallback,
            "reason": payload.reason,
            "version": route.version,
        },
    )
    db.commit()
    return envelope(row)


@router.post("/capabilities/auto-route")
def auto_fill_capability_routes(
    principal: Principal = Depends(require_permission(MANAGE)),
    db: Session = Depends(get_db),
) -> dict:
    """给「已有可用模型但未指定主模型」的能力一次性补齐路由。"""
    organization_id = _organization_id(principal)
    result = models_service.auto_fill_routes(
        db, organization_id=organization_id, actor_user_id=principal.user.id
    )
    audit_service.record(
        db,
        actor_user_id=principal.user.id,
        organization_id=organization_id,
        action="model.route.auto_filled",
        resource_type="capability_route",
        details={"filled": [item["capability"] for item in result["filled"]]},
    )
    db.commit()
    return envelope(result)
