from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

CONTENT_STATUSES = ("draft", "in_review", "approved", "rejected", "archived")

# 剧本正文段落类型：动作、对白、旁白、转场、说明。类型固定，页面只按类型渲染。
SCRIPT_BLOCK_TYPES = ("动作", "对白", "旁白", "转场", "说明")


class Episode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "episodes"
    __table_args__ = (
        UniqueConstraint("project_id", "episode_number", name="uq_episodes_project_number"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class Story(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "stories"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    logline: Mapped[str] = mapped_column(Text, nullable=False, default="")
    synopsis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class StoryBible(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "story_bibles"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_story_bibles_project_version"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Script(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scripts"

    episode_id: Mapped[UUID] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class ScriptVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "script_versions"
    __table_args__ = (
        UniqueConstraint("script_id", "version_number", name="uq_script_versions_script_version"),
    )

    script_id: Mapped[UUID] = mapped_column(
        ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ScriptScene(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "script_scenes"
    __table_args__ = (
        UniqueConstraint(
            "script_version_id", "scene_number", name="uq_script_scenes_version_number"
        ),
    )

    script_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("script_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_number: Mapped[int] = mapped_column(Integer, nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    time_of_day: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")


class ScriptDialogue(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "script_dialogues"
    __table_args__ = (
        UniqueConstraint("script_scene_id", "order_number", name="uq_script_dialogues_scene_order"),
    )

    script_scene_id: Mapped[UUID] = mapped_column(
        ForeignKey("script_scenes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_number: Mapped[int] = mapped_column(Integer, nullable=False)
    character_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)


class ScriptBlock(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """剧本正文段落：一集正文的最小可编辑单元，跨设备与多人编辑以此为准。

    段落挂在版本上而不是直接挂在场次上：场次删改不该丢正文顺序，段落顺序由版本内
    连续编号表达，场次只作为归属标记。``revision`` 是段落级并发基线，提交时带旧值
    比对即可发现同段被他人改过。
    """

    __tablename__ = "script_blocks"
    __table_args__ = (
        UniqueConstraint(
            "script_version_id", "block_number", name="uq_script_blocks_version_number"
        ),
    )

    script_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("script_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_scene_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("script_scenes.id", ondelete="CASCADE"), nullable=True, index=True
    )
    block_number: Mapped[int] = mapped_column(Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(String(20), nullable=False, default="动作")
    speaker: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class Character(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "characters"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_characters_project_name"),)

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 角色档案：创建表单的结构化字段，避免挤进 description 后无法筛选与回显
    role: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    age: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    costume: Mapped[str] = mapped_column(Text, nullable=False, default="")
    goal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="草稿", index=True)


class CharacterVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "character_versions"
    __table_args__ = (
        UniqueConstraint(
            "character_id", "version_number", name="uq_character_versions_character_version"
        ),
    )

    character_id: Mapped[UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    appearance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reference_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class ProductionScene(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Physical scene location of the production (distinct from script scenes)."""

    __tablename__ = "scenes"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_scenes_project_name"),
        UniqueConstraint("code", name="uq_scenes_code"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scene_type: Mapped[str] = mapped_column(String(20), nullable=False, default="内景")
    layout: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lighting: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    color_tone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    props_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rights_note: Mapped[str] = mapped_column(
        String(160), nullable=False, default="AI 生成 · 无需授权"
    )
    reference_urls: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待抽检")


class SceneVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scene_versions"
    __table_args__ = (
        UniqueConstraint("scene_id", "version_number", name="uq_scene_versions_scene_version"),
    )

    scene_id: Mapped[UUID] = mapped_column(
        ForeignKey("scenes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    appearance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reference_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class Prop(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "props"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_props_project_name"),)

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 道具与服装同表：分类决定它进「道具」还是「服装」需求，归属人物用于交接时定位使用人。
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="道具")
    owner: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # 状态变化是档案字段，不是外观版本的审核状态；两者分开记，交接时才不会把「草稿」当变化。
    state: Mapped[str] = mapped_column(Text, nullable=False, default="")


class PropVersion(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "prop_versions"
    __table_args__ = (
        UniqueConstraint("prop_id", "version_number", name="uq_prop_versions_prop_version"),
    )

    prop_id: Mapped[UUID] = mapped_column(
        ForeignKey("props.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    appearance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reference_storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class Storyboard(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "storyboards"
    __table_args__ = (
        UniqueConstraint("episode_id", "version_number", name="uq_storyboards_episode_version"),
    )

    episode_id: Mapped[UUID] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # 固化时点上的资产基线：指纹＋缺失摘要，交付与返工时据此核对资产口径。
    asset_baseline: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class StoryboardUnfreezeRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "storyboard_unfreeze_requests"

    storyboard_id: Mapped[UUID] = mapped_column(
        ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待审批")
    requested_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str] = mapped_column(String(200), nullable=False, default="")


class Shot(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "shots"
    __table_args__ = (
        UniqueConstraint("storyboard_id", "shot_number", name="uq_shots_storyboard_number"),
    )

    storyboard_id: Mapped[UUID] = mapped_column(
        ForeignKey("storyboards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("scenes.id", ondelete="SET NULL"), nullable=True
    )
    shot_number: Mapped[int] = mapped_column(Integer, nullable=False)
    shot_size: Mapped[str] = mapped_column(String(40), nullable=False, default="medium")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    camera_angle: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    camera_move: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 视觉要求与环境声是交接用的需求来源，不能拿质检状态顶替。
    vfx_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ambience_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 镜级生成参数覆盖：只存这一镜需要改的键，其余仍按项目默认值继承。
    generation_overrides: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    # 当前采用的生成产物：指向成功任务，选中后下游剪辑只认这一条。
    selected_task_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("generation_tasks.id", ondelete="SET NULL"), nullable=True
    )
    selected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    selected_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ScriptReview(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One immutable review decision per script version.

    The unique version key is what makes "move the project only once" enforceable
    at the database level, not just in service code.
    """

    __tablename__ = "script_reviews"
    __table_args__ = (
        UniqueConstraint("script_version_id", name="uq_script_reviews_version"),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_id: Mapped[UUID] = mapped_column(
        ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    script_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("script_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ShotContract(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "shot_contracts"
    __table_args__ = (
        UniqueConstraint("shot_id", "version_number", name="uq_shot_contracts_shot_version"),
    )

    shot_id: Mapped[UUID] = mapped_column(
        ForeignKey("shots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CreativeBrief(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """创意简报：一次创作入口的约束快照，方案生成以它为基准。"""

    __tablename__ = "creative_briefs"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    genre: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    audience: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    style: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    constraints: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    ratio: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    mode: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="已确认")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CreativePlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """创意方案：按简报生成的可比方向，同一项目同时只保留一个已选定。"""

    __tablename__ = "creative_plans"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brief_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("creative_briefs.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    selling: Mapped[str] = mapped_column(Text, nullable=False, default="")
    theme: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    hook: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk: Mapped[str] = mapped_column(Text, nullable=False, default="")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    engine: Mapped[str] = mapped_column(String(40), nullable=False, default="规则拼装")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="候选")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CharacterVisualBaseline(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """角色视觉基线：把一个角色的外观口径钉在某个素材或角色版本上，跨集共用同一条。

    基线自身版本化：新建即生成新版本并把旧版本置为已取代，历史版本保留，
    便于回答“这一集拍的时候，角色的脸按哪一版算”。
    """

    __tablename__ = "character_visual_baselines"
    __table_args__ = (
        UniqueConstraint(
            "character_id", "baseline_version", name="uq_visual_baselines_character_version"
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    character_id: Mapped[UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    baseline_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    character_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("character_versions.id", ondelete="SET NULL"), nullable=True
    )
    asset_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    # 基线指纹：引用素材时取素材校验和，只引角色版本时取版本摘要，用于逐集比对。
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    appearance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reference_key: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="生效", index=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CharacterBaselineLink(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """基线到集的引用：同一角色在全剧各集指向同一条基线，逐集留一份校验结论。"""

    __tablename__ = "character_baseline_links"
    __table_args__ = (
        UniqueConstraint(
            "baseline_id", "episode_number", name="uq_baseline_links_baseline_episode"
        ),
    )

    baseline_id: Mapped[UUID] = mapped_column(
        ForeignKey("character_visual_baselines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    character_id: Mapped[UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    shot_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("shots.id", ondelete="SET NULL"), nullable=True
    )
    # 本集实际使用的角色素材：为空表示该集尚未产出角色画面，校验时按基线素材现状判定。
    asset_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待核", index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
