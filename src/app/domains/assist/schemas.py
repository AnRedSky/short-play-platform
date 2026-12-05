"""Assist HTTP contract: task catalogue, model choices and generate payload."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# 工作区右栏的按钮任务：键值必须与前端按钮一一对应，新增按钮先加在这里。
AssistTaskCode = Literal[
    "scene_structure",
    "scene_blocks",
    "continue_scene",
    "episode_outline",
    "script_polish",
    "story_outline",
    "cast_bios",
]


class AssistGenerateInput(BaseModel):
    """一次生成需要的上下文；缺什么由提示词层写成「情况不详」，不在这里强校验。"""

    model_config = ConfigDict(extra="forbid")

    projectName: str = Field(default="", max_length=120)
    genre: str = Field(default="", max_length=40)
    logline: str = Field(default="", max_length=600)
    style: str = Field(default="", max_length=120)
    characters: list[str] = Field(default_factory=list, max_length=20)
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
