from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EpisodeCreate(BaseModel):
    episode_number: int = Field(ge=1, le=999)
    title: str = Field(min_length=1, max_length=200)
    synopsis: str = Field(default="", max_length=5000)


class EpisodeUpdate(BaseModel):
    """改分集信息：只提交要改的字段，片名不接受空白。"""

    title: str | None = Field(default=None, max_length=200)
    synopsis: str | None = Field(default=None, max_length=5000)

    def changes(self) -> dict:
        data = self.model_dump(exclude_unset=True)
        if data.get("title") is not None:
            data["title"] = data["title"].strip()
        return data


class EpisodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    episode_number: int
    title: str
    synopsis: str
    status: str
    # 场次与镜头按最新剧本、最新分镜统计；还没有剧本或分镜时留空，不写零。
    scenes: int | None = None
    shots: int | None = None


class StoryCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    logline: str = Field(default="", max_length=500)
    synopsis: str = Field(default="", max_length=5000)


class StoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    logline: str
    synopsis: str
    status: str


class StoryBibleCreate(BaseModel):
    content: dict = Field(default_factory=dict)


class StoryBibleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    version_number: int
    content: dict
    status: str


class ScriptCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ScriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    title: str
    status: str


class ScriptVersionCreate(BaseModel):
    content: str = Field(default="", max_length=200_000)


class ScriptVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    script_id: UUID
    version_number: int
    content: str
    status: str


class ScriptReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=2000)


class ScriptReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    script_id: UUID
    script_version_id: UUID
    decision: str
    reason: str
    actor_user_id: UUID | None


class ScriptSceneCreate(BaseModel):
    scene_number: int = Field(ge=1, le=999)
    location: str = Field(default="", max_length=200)
    time_of_day: str = Field(default="", max_length=60)
    summary: str = Field(default="", max_length=5000)


class ScriptSceneRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    script_version_id: UUID
    scene_number: int
    location: str
    time_of_day: str
    summary: str


class ScriptDialogueCreate(BaseModel):
    order_number: int = Field(ge=1, le=9999)
    character_name: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=5000)


class ScriptDialogueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    script_scene_id: UUID
    order_number: int
    character_name: str
    content: str


class ScriptBlockInput(BaseModel):
    """一段正文的入参：类型限定五类，场次只作归属，为空表示尚未归场。

    ``base_block_number`` 与 ``base_revision`` 记录「这段是从基准版第几段、哪个修订号
    改过来的」：服务端据此做三方合并，同段撞改才报冲突，不同段各改各的互不覆盖。
    """

    model_config = ConfigDict(extra="forbid")

    block_type: Literal["动作", "对白", "旁白", "转场", "说明"] = "动作"
    speaker: str = Field(default="", max_length=120)
    content: str = Field(min_length=1, max_length=5000)
    note: str = Field(default="", max_length=200)
    scene_id: UUID | None = None
    scene_number: int | None = Field(default=None, ge=1, le=999)
    base_block_number: int | None = Field(default=None, ge=1, le=9999)
    base_revision: int | None = Field(default=None, ge=1)


class ScriptSceneDraft(BaseModel):
    """按集保存时带上的场次骨架：场次号在集内唯一，段落用场次号归场。"""

    model_config = ConfigDict(extra="forbid")

    scene_number: int = Field(ge=1, le=999)
    location: str = Field(default="", max_length=200)
    time_of_day: str = Field(default="", max_length=60)
    summary: str = Field(default="", max_length=2000)


class EpisodeScriptSave(BaseModel):
    """按集整篇保存：场次骨架 + 段落，段落用场次号归场，未归场的段落允许存在。"""

    model_config = ConfigDict(extra="forbid")

    scenes: list[ScriptSceneDraft] = Field(default_factory=list, max_length=200)
    blocks: list[ScriptBlockInput] = Field(default_factory=list, max_length=500)
    note: str = Field(default="", max_length=200)


class ScriptBlocksSave(BaseModel):
    """整版保存：段落顺序即提交顺序，保存后生成新版本。"""

    model_config = ConfigDict(extra="forbid")

    blocks: list[ScriptBlockInput] = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=200)
    base_version_id: UUID | None = None


class ScriptBlockRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    script_version_id: UUID
    script_scene_id: UUID | None
    block_number: int
    block_type: str
    speaker: str
    content: str
    note: str
    revision: int


class AssetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    # 仅道具台账使用：分类决定进「道具」还是「服装」需求，归属人物用于交接定位。
    kind: str = Field(default="", max_length=20)
    owner: str = Field(default="", max_length=120)
    # 道具档案的状态变化：与外观版本状态无关，交接需求读这一项。
    state: str = Field(default="", max_length=2000)
    # 仅场景档案使用：建档时就把内外景、布局、光线、色调与陈设一次写全，
    # 定稿页的场景描述与状态变化取的就是这几项。
    scene_type: str = Field(default="", max_length=20)
    layout: str = Field(default="", max_length=5000)
    lighting: str = Field(default="", max_length=80)
    color_tone: str = Field(default="", max_length=40)
    props_note: str = Field(default="", max_length=5000)


class AssetUpdate(BaseModel):
    """编辑档案：字段与建档一致，整份提交，避免半份补丁把其余字段清空。"""

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    kind: str = Field(default="", max_length=20)
    owner: str = Field(default="", max_length=120)
    state: str = Field(default="", max_length=2000)
    scene_type: str = Field(default="", max_length=20)
    layout: str = Field(default="", max_length=5000)
    lighting: str = Field(default="", max_length=80)
    color_tone: str = Field(default="", max_length=40)
    props_note: str = Field(default="", max_length=5000)


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    name: str
    description: str


class AssetVersionCreate(BaseModel):
    appearance: str = Field(default="", max_length=5000)
    prompt: str = Field(default="", max_length=5000)
    reference_storage_key: str | None = Field(default=None, max_length=255)


class AssetVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_number: int
    appearance: str
    prompt: str
    reference_storage_key: str | None
    status: str


class AssetDetailRead(AssetRead):
    versions: list[AssetVersionRead] = Field(default_factory=list)


class CharacterBaselineCreate(BaseModel):
    """基线建立：可钉在素材上，也可只钉在角色版本上，两者都不给则取当前最新版本。"""

    model_config = ConfigDict(extra="forbid")

    character_version_id: UUID | None = None
    asset_id: UUID | None = None
    note: str = Field(default="", max_length=2000)


class CharacterBaselineApply(BaseModel):
    """基线挂载：不给集号即覆盖全剧，给了就只挂这些集。"""

    model_config = ConfigDict(extra="forbid")

    episodes: list[int] = Field(default_factory=list)


class CharacterCreate(BaseModel):
    """角色创建：字段与人物档案表单一一对应，不再复用素材创建字段。"""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="配角", max_length=60)
    age: str = Field(default="", max_length=20)
    appearance: str = Field(default="", max_length=5000)
    costume: str = Field(default="", max_length=2000)
    goal: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=5000)
    status: Literal["草稿", "已确认", "已停用"] = "草稿"


class CharacterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    name: str
    role: str
    age: str
    appearance: str
    costume: str
    goal: str
    description: str
    status: str
    version_count: int = 0


class StoryboardCreate(BaseModel):
    version_number: int = Field(default=1, ge=1, le=999)


class StoryboardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    version_number: int
    status: str


class ShotCreate(BaseModel):
    shot_number: int = Field(ge=1, le=999)
    scene_id: UUID | None = None
    shot_size: str = Field(default="medium", max_length=40)
    description: str = Field(default="", max_length=5000)
    duration_seconds: int = Field(default=0, ge=0, le=3600)
    camera_angle: str = Field(default="", max_length=40)
    camera_move: str = Field(default="", max_length=40)
    prompt: str = Field(default="", max_length=5000)
    # 交接需求的来源：视觉要求与环境声各存一份，不拿质检状态当视觉描述。
    vfx_note: str = Field(default="", max_length=500)
    ambience_note: str = Field(default="", max_length=500)


class ShotGrammarPatch(BaseModel):
    """一条镜头的语法增量：只写需要改的字段，未给出即保持原值。"""

    shot_id: UUID
    shot_size: str | None = Field(default=None, max_length=40)
    duration_seconds: int | None = Field(default=None, ge=0, le=3600)
    camera_angle: str | None = Field(default=None, max_length=40)
    camera_move: str | None = Field(default=None, max_length=40)


class ShotGrammarBatch(BaseModel):
    shots: list[ShotGrammarPatch] = Field(min_length=1, max_length=200)


class UnfreezeRequestCreate(BaseModel):
    reason: str = Field(min_length=4, max_length=2000)


class UnfreezeDecision(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=200)


class ShotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    storyboard_id: UUID
    scene_id: UUID | None
    shot_number: int
    shot_size: str
    description: str
    duration_seconds: int
    camera_angle: str
    camera_move: str
    prompt: str
    vfx_note: str
    ambience_note: str
    status: str


class ShotContractCreate(BaseModel):
    payload: dict = Field(default_factory=dict)


class ShotContractRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shot_id: UUID
    version_number: int
    payload: dict
    status: str


class CreativeBriefCreate(BaseModel):
    """创意简报入参：项目可用业务编号或 UUID，其余字段与创作工作台一致。"""

    project: str = Field(min_length=1, max_length=60)
    genre: str = Field(default="", max_length=60)
    audience: str = Field(default="", max_length=60)
    style: str = Field(default="", max_length=60)
    constraints: str = Field(default="", max_length=2000)
    duration: str = Field(default="", max_length=40)
    ratio: str = Field(default="", max_length=40)
    language: str = Field(default="", max_length=40)
    mode: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=2000)
    status: Literal["草稿", "已确认", "已导入"] = "已确认"


class CreativePlanGenerate(BaseModel):
    """创意方案生成入参：不给简报时取项目最近一份。"""

    project: str = Field(min_length=1, max_length=60)
    idea: str = Field(default="", max_length=2000)
    brief: str | None = Field(default=None, max_length=40)
    count: int = Field(default=3, ge=1, le=5)


class CreativePlanSelect(BaseModel):
    project: str = Field(min_length=1, max_length=60)


class BlankScriptCreate(BaseModel):
    """空白剧本入参：未指定集号时落在项目第一集，缺失则自动建集。"""

    project: str = Field(min_length=1, max_length=60)
    episode: int | None = Field(default=None, ge=1, le=999)
    title: str | None = Field(default=None, max_length=200)
    note: str = Field(default="", max_length=5000)


class ScriptReviewQuick(BaseModel):
    """工作台审核入参：通过/退回映射到既有审核决策值。"""

    result: Literal["通过", "退回"]
    note: str = Field(default="", max_length=2000)
