"""Assist HTTP contract: task catalogue, model choices and generate payload."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# 工作区右栏的按钮任务：键值必须与前端按钮一一对应，新增按钮先加在这里。
AssistTaskCode = Literal[
    "scene_structure",
    "scene_blocks",
    "continue_scene",
    "episode_outline",
    "episode_plans",
    "script_polish",
    "story_outline",
    "cast_bios",
    "story_breakdown",
    "story_events",
    "story_relations",
    "story_plan",
]


class AssistRelationRow(BaseModel):
    """已有关系：再生成时要接着已有关系排，不能把上一版整体抹掉。"""

    model_config = ConfigDict(extra="forbid")

    from_: str = Field(default="", alias="from", max_length=40)
    to: str = Field(default="", max_length=40)
    type: str = Field(default="", max_length=40)
    startEp: str = Field(default="", max_length=20)
    change: str = Field(default="", max_length=200)


class AssistCastProfile(BaseModel):
    """人物设定：只给名字，模型就会给人物另编一套职业与动机。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=40)
    identity: str = Field(default="", max_length=120)
    personality: str = Field(default="", max_length=200)
    goal: str = Field(default="", max_length=200)


class AssistSceneDigest(BaseModel):
    """本集其他场次的摘要，用来避免跳场与重复。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="", max_length=80)
    summary: str = Field(default="", max_length=200)


class AssistPlanDigest(BaseModel):
    """已有集纲的摘要：接着往后排，不能把上一段已经发生的冲突再写一遍。"""

    model_config = ConfigDict(extra="forbid")

    no: str = Field(default="", max_length=8)
    title: str = Field(default="", max_length=80)
    goal: str = Field(default="", max_length=300)


class AssistGenerateInput(BaseModel):
    """一次生成需要的上下文；缺什么由提示词层写成「情况不详」，不在这里强校验。"""

    model_config = ConfigDict(extra="forbid")

    projectName: str = Field(default="", max_length=120)
    genre: str = Field(default="", max_length=40)
    logline: str = Field(default="", max_length=600)
    synopsis: str = Field(default="", max_length=1200)
    theme: str = Field(default="", max_length=200)
    premise: str = Field(default="", max_length=600)
    background: str = Field(default="", max_length=1200)
    mainline: str = Field(default="", max_length=1200)
    conflict: str = Field(default="", max_length=900)
    ending: str = Field(default="", max_length=900)
    events: list[str] = Field(default_factory=list, max_length=20)
    relations: list[AssistRelationRow] = Field(default_factory=list, max_length=20)
    targetEpisodes: str = Field(default="", max_length=8)
    targetDuration: str = Field(default="", max_length=20)
    pace: str = Field(default="", max_length=600)
    castArc: str = Field(default="", max_length=600)
    nodes: str = Field(default="", max_length=600)
    # 分集大纲按区间排：一次 3 到 8 集，目标集数是硬边界。
    planFrom: int = Field(default=1, ge=1, le=999)
    planCount: int = Field(default=6, ge=1, le=8)
    existingPlans: list[AssistPlanDigest] = Field(default_factory=list, max_length=8)
    style: str = Field(default="", max_length=120)
    characters: list[str] = Field(default_factory=list, max_length=20)
    castProfiles: list[AssistCastProfile] = Field(default_factory=list, max_length=12)
    episodeScenes: list[AssistSceneDigest] = Field(default_factory=list, max_length=12)
    episodeNo: int = Field(default=1, ge=1, le=999)
    episodeTitle: str = Field(default="", max_length=120)
    episodeGoal: str = Field(default="", max_length=600)
    episodeHook: str = Field(default="", max_length=600)
    sceneTitle: str = Field(default="", max_length=120)
    sceneLocation: str = Field(default="", max_length=120)
    sceneTime: str = Field(default="", max_length=40)
    sceneSpace: str = Field(default="", max_length=40)
    sceneGoal: str = Field(default="", max_length=600)
    existingText: str = Field(default="", max_length=6000)
    instruction: str = Field(default="", max_length=600)


class AssistGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task: AssistTaskCode
    # 空字符串表示走该能力的主路由：前端下拉里的「主模型」就是这一档。
    profile: str = Field(default="", max_length=20)
    input: AssistGenerateInput = Field(default_factory=AssistGenerateInput)
    temperature: float | None = Field(default=None, ge=0, le=2)
