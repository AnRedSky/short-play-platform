from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VoiceProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=60)
    character_name: str = Field(min_length=1, max_length=120)
    language: str = Field(default="普通话", max_length=40)
    timbre: str = Field(min_length=1, max_length=160)
    rate: str = Field(default="", max_length=20)
    emotion_range: str = Field(default="", max_length=120)
    coverage: str = Field(default="", max_length=160)
    rights_note: str = Field(min_length=1, max_length=2000)
    rights_expires_on: date


class VoiceProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rights_note: str | None = Field(default=None, min_length=1, max_length=2000)
    rights_expires_on: date | None = None
    status: Literal["启用", "停用"] | None = None


class AudioGenerationCreate(BaseModel):
    """配乐与音效生成：两类分开提交，参数按类别各自收口。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["配乐", "音效"] = "配乐"
    prompt: str = Field(min_length=1, max_length=800)
    # 配乐默认 30 秒、上限 180；音效默认 5 秒、上限 30，具体边界在业务层判。
    parameters: dict = Field(default_factory=dict)
    provider_code: str = Field(default="", max_length=60)
    model_code: str = Field(default="", max_length=80)
    max_attempts: int = Field(default=3, ge=1, le=10)


class AudioAssetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=60)
    kind: Literal["配乐", "音效", "底噪"] = "配乐"
    name: str = Field(min_length=1, max_length=160)
    source: str = Field(min_length=1, max_length=160)
    rights_note: str = Field(min_length=1, max_length=2000)
    rights_expires_on: date
    used_in: str = Field(default="", max_length=160)
    mix_note: str = Field(default="", max_length=160)


class AudioAssetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rights_note: str | None = Field(default=None, min_length=1, max_length=2000)
    rights_expires_on: date | None = None
    used_in: str | None = Field(default=None, max_length=160)
    mix_note: str | None = Field(default=None, max_length=160)
    status: Literal["待审核", "已通过", "已停用"] | None = None


class AudioFileAttach(BaseModel):
    """把已上传或已合成的音频素材挂到音频条目。"""

    model_config = ConfigDict(extra="forbid")

    media: str = Field(min_length=1, max_length=40)


class SubtitleTrackCreate(BaseModel):
    """按台词生成字幕：不指定版本时取本集最新剧本版本。"""

    model_config = ConfigDict(extra="forbid")

    script_version_id: str | None = Field(default=None, max_length=40)


class SubtitleLineUpdate(BaseModel):
    """逐句校对：改字与时间轴都可选，改字不许改成空文本。"""

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=500)
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)


class LipSyncSubmit(BaseModel):
    """按集提交口型校验：字幕版本由服务端锁定，提交人只填补充说明。"""

    model_config = ConfigDict(extra="forbid")

    note: str = Field(default="", max_length=2000)


class LipSyncConclusion(BaseModel):
    """登记口型校验结论：未通过必须点名失败镜头，否则无从定位要重做的镜头。"""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    offset_ms: int = Field(default=0, ge=0)
    failed_shots: list[str] = Field(default_factory=list, max_length=200)
    detail: str = Field(default="", max_length=2000)
    source: Literal["人工回执", "外部回执"] = "人工回执"
