"""权利与授权台账：交付前必须能逐条追溯到授权依据。"""

from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

RIGHT_KINDS = ("生成内容", "真人肖像", "音色克隆", "改编权", "素材授权")
RIGHT_STATUSES = ("有效", "待补", "已过期")
RIGHT_COMMERCIAL = ("可商用", "仅内部")
RIGHT_TERMS = ("随项目", "固定期限")


class RightRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """一条授权事实：谁授权、授权给什么对象、用到什么范围、凭证在哪。"""

    __tablename__ = "rights_records"
    __table_args__ = (
        UniqueConstraint("code", name="uq_rights_records_code"),
        UniqueConstraint(
            "project_id", "subject", "kind", name="uq_rights_records_subject"
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False, default="生成内容")
    owner: Mapped[str] = mapped_column(String(160), nullable=False)
    proof: Mapped[str] = mapped_column(Text, nullable=False)
    scope_note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    region: Mapped[str] = mapped_column(String(80), nullable=False, default="中国大陆")
    term: Mapped[str] = mapped_column(String(40), nullable=False, default="随项目")
    commercial: Mapped[str] = mapped_column(String(40), nullable=False, default="可商用")
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="有效", index=True)
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
