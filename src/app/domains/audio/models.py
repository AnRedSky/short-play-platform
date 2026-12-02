"""音色档案、音频资产与字幕轨：音频制作的授权与版本事实来源。"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

VOICE_STATUSES = ("启用", "停用")
AUDIO_ASSET_KINDS = ("对白", "配乐", "音效", "底噪")
AUDIO_ASSET_STATUSES = ("待审核", "已通过", "已停用")
SUBTITLE_STATUSES = ("待校对", "处理中", "已通过", "需重做")
LIP_SYNC_STATUSES = ("待校验", "校验中", "通过", "未通过")


class VoiceProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """角色音色档案：授权依据与到期日决定该音色能否进入生成。"""

    __tablename__ = "voice_profiles"
    __table_args__ = (
        UniqueConstraint("code", name="uq_voice_profiles_code"),
        UniqueConstraint(
            "project_id", "character_name", "language", name="uq_voice_profiles_character"
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    character_name: Mapped[str] = mapped_column(String(120), nullable=False)
    language: Mapped[str] = mapped_column(String(40), nullable=False, default="普通话")
    timbre: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    rate: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    emotion_range: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    coverage: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    rights_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rights_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="启用")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AudioAsset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """配乐、音效与底噪：授权不完整不能进入混音与交付。"""

    __tablename__ = "audio_assets"
    __table_args__ = (UniqueConstraint("code", name="uq_audio_assets_code"),)

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="配乐")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    rights_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rights_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    used_in: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    mix_note: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待审核")
    storage_key: Mapped[str] = mapped_column(
        String(300), nullable=False, default="", server_default=""
    )
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sample_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    origin: Mapped[str] = mapped_column(
        String(20), nullable=False, default="存量待补", server_default="存量待补"
    )
    media_asset_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class SubtitleTrack(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """字幕轨：一集一个可迭代版本，口型校验以此为准。"""

    __tablename__ = "subtitle_tracks"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "episode_number", "version", name="uq_subtitle_tracks_version"
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="v1")
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    timeline_note: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, default="处理中")
    style_note: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待校对")
    # 本版字幕由哪一版剧本台词生成：台词再出新生效版本时，这一轨即视为过期。
    source_script_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("script_versions.id", ondelete="SET NULL"), nullable=True
    )


class SubtitleLine(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """字幕字条：逐句文本、时间轴与出处，字幕不允许出现无出处的文本。

    ``source_script_version_id`` 与 ``source_block_number`` 指向台词来源的段落，
    校对可以改字，但改不掉出处；出处段落随剧本版本删除时，字条一并失效。
    """

    __tablename__ = "subtitle_lines"
    __table_args__ = (
        UniqueConstraint("track_id", "line_number", name="uq_subtitle_lines_track_number"),
    )

    track_id: Mapped[UUID] = mapped_column(
        ForeignKey("subtitle_tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    speaker: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    source_script_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("script_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_block_number: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class LipSyncCheck(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """口型校验单：按集提交、按次留档，未通过的结论阻断该集成片。

    口型同步是独立能力（视频加音频到视频），不并入视频生成：校验单只记录
    「拿哪一版字幕提交、结论是什么、失败在哪些镜头、结论由谁给出」，不做假执行。
    """

    __tablename__ = "lip_sync_checks"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "episode_number",
            "submission_no",
            name="uq_lip_sync_checks_submission",
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    submission_no: Mapped[int] = mapped_column(Integer, nullable=False)
    subtitle_track_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("subtitle_tracks.id", ondelete="SET NULL"), nullable=True
    )
    subtitle_version: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待校验", index=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 结论：最大偏移毫秒、失败镜头清单与结论说明，全部按回执原样记录。
    offset_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_shots: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    conclusion_source: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    submitted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    concluded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
