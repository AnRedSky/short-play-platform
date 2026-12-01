"""Model configuration tables: providers, model profiles and capability routes.

These rows are the admin-facing configuration plane. Business tables never read
them directly; the generation service resolves a task against them once and
persists an immutable model snapshot on the task.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ModelProviderConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One external provider endpoint with an encrypted credential reference."""

    __tablename__ = "model_providers"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_model_providers_org_code"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    adapter: Mapped[str] = mapped_column(String(40), nullable=False, default="openai_compatible")
    base_url: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    auth_type: Mapped[str] = mapped_column(String(20), nullable=False, default="bearer")
    auth_header: Mapped[str] = mapped_column(String(80), nullable=False, default="Authorization")
    auth_scheme: Mapped[str] = mapped_column(String(40), nullable=False, default="Bearer")
    # Only the ciphertext and a masked hint are persisted; the plaintext key is
    # never returned by the API, logged, or written to the audit trail.
    credential_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    credential_hint: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    capabilities: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    region: Mapped[str] = mapped_column(String(40), nullable=False, default="境内")
    quota_note: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    owner_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="企业托管")
    owner_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="启用", index=True)
    verify_status: Mapped[str] = mapped_column(String(20), nullable=False, default="未验证")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verify_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # 最近一次「获取模型」拉到的上游清单；与已登记档案的差集就是待新增/待移除。
    upstream_models: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    upstream_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 最近一次巡检/探测失败的时间：常驻巡检据此冷却，不反复撞坏上游。
    upstream_error_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    default_for: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    request_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    extra_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    owner_user = relationship("User", lazy="joined", foreign_keys=[owner_user_id])


class ModelProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A model id registered under one provider for exactly one capability family."""

    __tablename__ = "model_profiles"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "provider_id",
            "model_id",
            "capability",
            name="uq_model_profiles_org_provider_model_cap",
        ),
        UniqueConstraint("organization_id", "code", name="uq_model_profiles_org_code"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    capability: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    io_spec: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    limits: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    price_note: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    license: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待验证", index=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="管理员登记")
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    provider = relationship("ModelProviderConfig", lazy="joined")


class CapabilityRoute(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """The primary/backup model choice for one capability family in one organization."""

    __tablename__ = "capability_routes"
    __table_args__ = (
        UniqueConstraint("organization_id", "capability", name="uq_capability_routes_org_cap"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capability: Mapped[str] = mapped_column(String(40), nullable=False)
    primary_profile_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_profiles.id", ondelete="SET NULL"), nullable=True
    )
    backup_profile_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_profiles.id", ondelete="SET NULL"), nullable=True
    )
    fallback_strategy: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    changed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    changed_by_user = relationship("User", lazy="joined", foreign_keys=[changed_by])


class CapabilityRouteSwitch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """每次换主模型的留痕：切换前后的模型、原因与时间。

    路由表只留当前状态，历史放在这里，用来给切换后的首轮任务算回执。
    """

    __tablename__ = "capability_route_switches"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capability: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    from_profile_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_profiles.id", ondelete="SET NULL"), nullable=True
    )
    to_profile_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_profiles.id", ondelete="SET NULL"), nullable=True
    )
    from_model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    to_model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    from_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    to_provider: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    changed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    route_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    switched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    changed_by_user = relationship("User", lazy="joined", foreign_keys=[changed_by])
    from_profile = relationship("ModelProfile", lazy="joined", foreign_keys=[from_profile_id])
    to_profile = relationship("ModelProfile", lazy="joined", foreign_keys=[to_profile_id])
