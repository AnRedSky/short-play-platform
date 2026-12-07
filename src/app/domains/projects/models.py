"""Project and project membership tables."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "projects"
    # 编号只在未删除项目里唯一：删除后的编号要能重新立项，恢复时若撞号由服务层报冲突。
    __table_args__ = (
        Index(
            "uq_projects_org_code_active",
            "organization_id",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="草稿")
    # Set when a project is paused so ``resume`` can return to the exact state.
    previous_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # 软删除：有值即视为在回收站，列表与详情默认都看不到，彻底删除才真正移除行。
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    deleted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    delete_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Brief fields persisted from the creation page. They are plain columns so
    # PATCH can store them without a second metadata table.
    owner_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    department_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    genre: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    audience: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    episodes: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    duration: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    ratio: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    style: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    constraints: Mapped[str] = mapped_column(Text, nullable=False, default="")
    budget: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    actual: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    estimated: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    done_episodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivered_episodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    script_version: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # 生成参数默认值：镜级未覆盖时按这里的值提交，避免每镜重复填。
    generation_defaults: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    timeline_version: Mapped[str] = mapped_column(String(120), nullable=False, default="")

    owner = relationship("User", lazy="joined", foreign_keys=[owner_user_id])
    department = relationship("Department", lazy="joined")
    deleted_by_user = relationship("User", lazy="joined", foreign_keys=[deleted_by])


class ProjectMember(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_members_project_user"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_role: Mapped[str] = mapped_column(String(20), nullable=False, default="writer")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    granted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProjectTransition(Base, UUIDPrimaryKeyMixin):
    """Append-only transition ledger, also the idempotency store.

    A transition and its audit record are written in the same transaction as the
    status update. ``result_payload`` keeps the first response so a retry with
    the same ``Idempotency-Key`` can return it without double-writing.
    """

    __tablename__ = "project_transitions"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "idempotency_key", name="uq_project_transitions_project_key"
        ),
        Index("ix_project_transitions_project_created", "project_id", "created_at"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    result_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class WorkspaceContent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """剧本工作台的内容快照：每个项目一份，存前端那份原始载荷。

    前端内容仓原先只落在浏览器本地存储里，换设备或清缓存就一起没了。这里按项目保存
    整份载荷（入口、方式、结构化内容），并维护自增版本号：版本号只用于判断云端是否比
    本地新，不做逐字段合并——两份内容有冲突时以版本较新的一份为准，由前端提示。
    """

    __tablename__ = "workspace_contents"
    __table_args__ = (
        UniqueConstraint("project_id", name="uq_workspace_contents_project"),
        Index("ix_workspace_contents_updated_at", "updated_at"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    payload: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    entry: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    choice: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
