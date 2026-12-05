"""Model configuration data access."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domains.generation.models import GenerationTask, TaskAttempt
from app.domains.models.models import (
    CapabilityRoute,
    CapabilityRouteSwitch,
    ModelProfile,
    ModelProviderConfig,
)
from app.domains.projects.models import Project


def list_providers(db: Session, *, organization_id: UUID) -> list[ModelProviderConfig]:
    return list(
        db.scalars(
            select(ModelProviderConfig)
            .where(ModelProviderConfig.organization_id == organization_id)
            .order_by(ModelProviderConfig.created_at)
        ).all()
    )


def get_provider(db: Session, provider_id: UUID) -> ModelProviderConfig | None:
    return db.get(ModelProviderConfig, provider_id)


def get_provider_by_code(
    db: Session, *, organization_id: UUID, code: str
) -> ModelProviderConfig | None:
    return db.scalar(
        select(ModelProviderConfig).where(
            ModelProviderConfig.organization_id == organization_id,
            ModelProviderConfig.code == code,
        )
    )


def create_provider(
    db: Session,
    *,
    organization_id: UUID,
    code: str,
    name: str,
    adapter: str,
    base_url: str,
    auth_type: str,
    auth_header: str,
    auth_scheme: str,
    credential_ciphertext: str | None,
    credential_hint: str,
    capabilities: list[str],
    region: str,
    quota_note: str,
    owner_mode: str,
    owner_user_id: UUID | None,
    status: str,
    default_for: list[str],
    request_timeout_seconds: int,
    extra_config: dict,
    created_by: UUID | None,
) -> ModelProviderConfig:
    provider = ModelProviderConfig(
        organization_id=organization_id,
        code=code,
        name=name,
        adapter=adapter,
        base_url=base_url,
        auth_type=auth_type,
        auth_header=auth_header,
        auth_scheme=auth_scheme,
        credential_ciphertext=credential_ciphertext,
        credential_hint=credential_hint,
        capabilities=capabilities,
        region=region,
        quota_note=quota_note,
        owner_mode=owner_mode,
        owner_user_id=owner_user_id,
        status=status,
        verify_status="未验证",
        default_for=default_for,
        request_timeout_seconds=request_timeout_seconds,
        extra_config=extra_config,
        config_version=1,
        created_by=created_by,
        updated_by=created_by,
    )
    db.add(provider)
    db.flush()
    return provider


def next_provider_code(db: Session, *, organization_id: UUID, prefix: str) -> str:
    count = int(
        db.scalar(
            select(func.count(ModelProviderConfig.id)).where(
                ModelProviderConfig.organization_id == organization_id
            )
        )
        or 0
    )
    while True:
        count += 1
        candidate = f"{prefix}-{count:02d}"
        existing = db.scalar(
            select(ModelProviderConfig.id).where(
                ModelProviderConfig.organization_id == organization_id,
                ModelProviderConfig.code == candidate,
            )
        )
        if existing is None:
            return candidate


def list_profiles(
    db: Session,
    *,
    organization_id: UUID,
    capability: str | None = None,
    status: str | None = None,
) -> list[ModelProfile]:
    query = select(ModelProfile).where(ModelProfile.organization_id == organization_id)
    if capability:
        query = query.where(ModelProfile.capability == capability)
    if status:
        query = query.where(ModelProfile.status == status)
    return list(db.scalars(query.order_by(ModelProfile.created_at)).all())


def get_profile(db: Session, profile_id: UUID) -> ModelProfile | None:
    return db.get(ModelProfile, profile_id)


def get_profile_by_code(db: Session, *, organization_id: UUID, code: str) -> ModelProfile | None:
    return db.scalar(
        select(ModelProfile).where(
            ModelProfile.organization_id == organization_id, ModelProfile.code == code
        )
    )


def find_profile_by_model(
    db: Session, *, organization_id: UUID, provider_id: UUID, model_id: str
) -> ModelProfile | None:
    """模型在供应商下的唯一登记：能力只由系统识别，不再作为重复键。"""
    return db.scalar(
        select(ModelProfile).where(
            ModelProfile.organization_id == organization_id,
            ModelProfile.provider_id == provider_id,
            ModelProfile.model_id == model_id,
        )
    )


def find_profile_for_model(
    db: Session, *, organization_id: UUID, provider_id: UUID, model_id: str, capability: str
) -> ModelProfile | None:
    return db.scalar(
        select(ModelProfile).where(
            ModelProfile.organization_id == organization_id,
            ModelProfile.provider_id == provider_id,
            ModelProfile.model_id == model_id,
            ModelProfile.capability == capability,
        )
    )


def first_usable_profile(
    db: Session, *, organization_id: UUID, capabilities: frozenset[str]
) -> ModelProfile | None:
    """按能力挑第一个可用模型：档案启用、供应商启用且已通过验证。

    没有显式能力路由时的兜底选择，顺序按档案创建时间，结果可复现。
    """
    if not capabilities:
        return None
    return db.scalar(
        select(ModelProfile)
        .join(ModelProviderConfig, ModelProviderConfig.id == ModelProfile.provider_id)
        .where(
            ModelProfile.organization_id == organization_id,
            ModelProfile.capability.in_(sorted(capabilities)),
            ModelProfile.status == "启用",
            ModelProviderConfig.status == "启用",
            ModelProviderConfig.verify_status == "已验证",
        )
        .order_by(ModelProfile.created_at)
        .limit(1)
    )


def next_profile_code(db: Session, *, organization_id: UUID, prefix: str) -> str:
    rows = list(
        db.scalars(
            select(ModelProfile.code).where(ModelProfile.organization_id == organization_id)
        ).all()
    )
    numbers = []
    for code in rows:
        suffix = code.rsplit("-", 1)[-1]
        if suffix.isdigit():
            numbers.append(int(suffix))
    candidate = max(numbers, default=0) + 1
    return f"{prefix}-{candidate:02d}"


def create_profile(
    db: Session,
    *,
    organization_id: UUID,
    code: str,
    provider_id: UUID,
    model_id: str,
    capability: str,
    io_spec: str,
    limits: str,
    price_note: str,
    currency: str,
    license_text: str,
    status: str,
    source: str,
    params: dict,
    note: str,
    created_by: UUID | None,
) -> ModelProfile:
    profile = ModelProfile(
        organization_id=organization_id,
        code=code,
        provider_id=provider_id,
        model_id=model_id,
        capability=capability,
        io_spec=io_spec,
        limits=limits,
        price_note=price_note,
        currency=currency,
        license=license_text,
        status=status,
        source=source,
        params=params,
        note=note,
        config_version=1,
        created_by=created_by,
    )
    db.add(profile)
    db.flush()
    return profile


def get_route(db: Session, *, organization_id: UUID, capability: str) -> CapabilityRoute | None:
    return db.scalar(
        select(CapabilityRoute).where(
            CapabilityRoute.organization_id == organization_id,
            CapabilityRoute.capability == capability,
        )
    )


def list_routes(db: Session, *, organization_id: UUID) -> list[CapabilityRoute]:
    return list(
        db.scalars(
            select(CapabilityRoute)
            .where(CapabilityRoute.organization_id == organization_id)
            .order_by(CapabilityRoute.created_at)
        ).all()
    )


def add_route_switch(
    db: Session,
    *,
    organization_id: UUID,
    capability: str,
    from_profile: ModelProfile | None,
    to_profile: ModelProfile,
    reason: str,
    changed_by: UUID | None,
    route_version: int,
    switched_at,
) -> CapabilityRouteSwitch:
    """记一条换主模型留痕；切换前后的模型都做快照，档案停用后仍可回溯。"""
    row = CapabilityRouteSwitch(
        organization_id=organization_id,
        capability=capability,
        from_profile_id=from_profile.id if from_profile is not None else None,
        to_profile_id=to_profile.id,
        from_model=from_profile.model_id if from_profile is not None else "",
        to_model=to_profile.model_id,
        from_provider=(
            from_profile.provider.code
            if from_profile is not None and from_profile.provider is not None
            else ""
        ),
        to_provider=to_profile.provider.code if to_profile.provider is not None else "",
        reason=reason,
        changed_by=changed_by,
        route_version=route_version,
        switched_at=switched_at,
    )
    db.add(row)
    db.flush()
    return row


def latest_route_switch(
    db: Session, *, organization_id: UUID, capability: str
) -> CapabilityRouteSwitch | None:
    return db.scalar(
        select(CapabilityRouteSwitch)
        .where(
            CapabilityRouteSwitch.organization_id == organization_id,
            CapabilityRouteSwitch.capability == capability,
        )
        .order_by(CapabilityRouteSwitch.switched_at.desc())
        .limit(1)
    )


def first_terminal_task_after(
    db: Session,
    *,
    organization_id: UUID,
    capability: str,
    model_id: str,
    after,
    statuses: tuple[str, ...],
) -> GenerationTask | None:
    """切换之后第一条跑完的任务：首轮回执看它。"""
    return db.scalar(
        select(GenerationTask)
        .join(Project, Project.id == GenerationTask.project_id)
        .where(
            Project.organization_id == organization_id,
            GenerationTask.capability == capability,
            GenerationTask.model_code == model_id,
            GenerationTask.created_at >= after,
            GenerationTask.status.in_(statuses),
        )
        .order_by(GenerationTask.created_at)
        .limit(1)
    )


def recent_succeeded_tasks_before(
    db: Session,
    *,
    organization_id: UUID,
    capability: str,
    before,
    limit: int = 5,
) -> list[GenerationTask]:
    """切换之前该能力跑成功的样本：作为首轮回执的对照基线。"""
    return list(
        db.scalars(
            select(GenerationTask)
            .join(Project, Project.id == GenerationTask.project_id)
            .where(
                Project.organization_id == organization_id,
                GenerationTask.capability == capability,
                GenerationTask.status == "succeeded",
                GenerationTask.finished_at.is_not(None),
                GenerationTask.finished_at < before,
            )
            .order_by(GenerationTask.finished_at.desc())
            .limit(limit)
        ).all()
    )


def attempt_duration_of(db: Session, task_id: UUID) -> int | None:
    return db.scalar(
        select(func.max(TaskAttempt.duration_ms)).where(TaskAttempt.task_id == task_id)
    )


def task_stats_between(
    db: Session,
    *,
    organization_id: UUID,
    capability: str,
    model_id: str | None = None,
    start,
    end,
    basis: str = "created",
    limit: int = 200,
) -> dict:
    """某个版本模型在 [start, end) 区间的任务统计：总次数、成功与失败、平均耗时。

    版本趋势要看清「这一版到底跑得怎么样」，所以只算终态任务；耗时取每次尝试
    的毫秒数，失败任务不参与平均耗时。``model_id`` 为空表示不限模型，用于按
    完成时间复盘「这一版上线后实际跑完的任务」。``basis`` 决定按创建时间还是
    按完成时间归版：按完成时间统计时额外给出 ``carriedOver``，即创建于更早
    版本、跑到这一版才结束的长尾任务数量。
    """
    if basis not in ("created", "finished"):
        raise ValueError(f"unknown basis: {basis}")
    stamp = GenerationTask.finished_at if basis == "finished" else GenerationTask.created_at
    conditions = [
        Project.organization_id == organization_id,
        GenerationTask.capability == capability,
        stamp >= start,
        stamp < end,
    ]
    if model_id:
        conditions.append(GenerationTask.model_code == model_id)
    statement = (
        select(GenerationTask.status, func.count(GenerationTask.id))
        .join(Project, Project.id == GenerationTask.project_id)
        .where(*conditions)
        .group_by(GenerationTask.status)
    )
    counts = {str(status): int(count) for status, count in db.execute(statement).all()}
    total = sum(counts.values())
    succeeded = counts.get("succeeded", 0)
    failed = counts.get("failed", 0)

    durations_statement = (
        select(TaskAttempt.duration_ms)
        .join(GenerationTask, GenerationTask.id == TaskAttempt.task_id)
        .join(Project, Project.id == GenerationTask.project_id)
        .where(
            *conditions,
            GenerationTask.status == "succeeded",
            TaskAttempt.duration_ms.is_not(None),
        )
        .order_by(stamp)
        .limit(limit)
    )
    durations = [int(value) for value in db.scalars(durations_statement).all() if value]
    carried_over = 0
    if basis == "finished":
        carried_over = int(
            db.scalar(
                select(func.count(GenerationTask.id))
                .join(Project, Project.id == GenerationTask.project_id)
                .where(*conditions, GenerationTask.created_at < start)
            )
            or 0
        )
    return {
        "total": total,
        "succeeded": succeeded,
        "failed": failed,
        "avgDurationMs": int(sum(durations) / len(durations)) if durations else 0,
        "firstDurationMs": durations[0] if durations else None,
        "carriedOver": carried_over,
    }


def list_route_switches(
    db: Session, *, organization_id: UUID, capability: str, limit: int = 10
) -> list[CapabilityRouteSwitch]:
    return list(
        db.scalars(
            select(CapabilityRouteSwitch)
            .where(
                CapabilityRouteSwitch.organization_id == organization_id,
                CapabilityRouteSwitch.capability == capability,
            )
            .order_by(CapabilityRouteSwitch.switched_at.desc())
            .limit(limit)
        ).all()
    )


def find_profiles_by_model(
    db: Session,
    *,
    organization_id: UUID,
    provider_code: str,
    model_id: str,
    capabilities: frozenset[str],
) -> list[ModelProfile]:
    """Resolve explicit ``provider + model`` choices across the mapped families."""
    return list(
        db.scalars(
            select(ModelProfile)
            .join(ModelProviderConfig, ModelProfile.provider_id == ModelProviderConfig.id)
            .where(
                ModelProfile.organization_id == organization_id,
                ModelProviderConfig.code == provider_code,
                ModelProfile.model_id == model_id,
                ModelProfile.capability.in_(sorted(capabilities)),
            )
        ).all()
    )


def ensure_route(db: Session, *, organization_id: UUID, capability: str) -> CapabilityRoute:
    route = get_route(db, organization_id=organization_id, capability=capability)
    if route is None:
        route = CapabilityRoute(organization_id=organization_id, capability=capability)
        db.add(route)
        db.flush()
    return route


def count_models_by_capability(db: Session, *, organization_id: UUID) -> dict[str, int]:
    rows = db.execute(
        select(ModelProfile.capability, func.count(ModelProfile.id))
        .where(ModelProfile.organization_id == organization_id)
        .group_by(ModelProfile.capability)
    ).all()
    return {str(capability): int(count) for capability, count in rows}


def count_profiles_for_provider(db: Session, *, provider_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count(ModelProfile.id)).where(ModelProfile.provider_id == provider_id)
        )
        or 0
    )


def count_profiles_by_provider(db: Session, *, organization_id: UUID) -> dict[UUID, int]:
    """一家供应商登记了多少模型：列表页一栏直接看，不必逐个点开。"""
    rows = db.execute(
        select(ModelProfile.provider_id, func.count(ModelProfile.id))
        .where(ModelProfile.organization_id == organization_id)
        .group_by(ModelProfile.provider_id)
    ).all()
    return {provider_id: int(count) for provider_id, count in rows}


def models_by_provider(db: Session, *, organization_id: UUID) -> dict[UUID, list[str]]:
    """每家供应商已登记的模型名，用于和上游清单做差集。"""
    rows = db.execute(
        select(ModelProfile.provider_id, ModelProfile.model_id)
        .where(ModelProfile.organization_id == organization_id)
        .order_by(ModelProfile.created_at)
    ).all()
    grouped: dict[UUID, list[str]] = {}
    for provider_id, model_id in rows:
        grouped.setdefault(provider_id, []).append(model_id)
    return grouped


def list_profiles_for_provider(
    db: Session, *, organization_id: UUID, provider_id: UUID
) -> list[ModelProfile]:
    return list(
        db.scalars(
            select(ModelProfile)
            .where(
                ModelProfile.organization_id == organization_id,
                ModelProfile.provider_id == provider_id,
            )
            .order_by(ModelProfile.created_at)
        ).all()
    )
