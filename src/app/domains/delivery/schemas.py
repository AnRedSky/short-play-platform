"""B-08 request schemas."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TimelineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(ge=1, le=200)
    tracks: list[dict] = Field(min_length=1, max_length=60)
    timebase: int = Field(default=25, ge=1, le=120)
    duration_ms: int = Field(ge=1)
    note: str = Field(default="", max_length=2000)

    @field_validator("tracks")
    @classmethod
    def _non_empty_tracks(cls, value: list[dict]) -> list[dict]:
        if not value:
            raise ValueError("at least one track is required")
        return value


class TimelineFinecutColor(BaseModel):
    """调色四个参数按百分制给，零表示不调；边界与中文原因统一由业务层判。"""

    model_config = ConfigDict(extra="forbid")

    brightness: int = 0
    contrast: int = 0
    saturation: int = 0
    temperature: int = 0


class TimelineFinecutTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["none", "fade", "dissolve", "wipeleft", "slideup"] = "none"
    durationMs: int = 0


class TimelineFinecutItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: str = Field(min_length=1, max_length=80)
    speed: float = 1.0
    transition: TimelineFinecutTransition | None = None
    color: TimelineFinecutColor | None = None


class TimelineFinecutUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TimelineFinecutItem] = Field(min_length=1, max_length=200)


class EpisodeOutputCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeline_version_id: UUID
    asset_id: UUID
    note: str = Field(default="", max_length=2000)


class RenderRequest(BaseModel):
    """按冻结时间线渲染成片：画幅与帧率可选，默认竖屏 1080×1920、25 帧。"""

    model_config = ConfigDict(extra="forbid")

    timeline_version_id: UUID | None = None
    width: int = Field(default=1080, ge=240, le=3840)
    height: int = Field(default=1920, ge=240, le=3840)
    fps: int = Field(default=25, ge=12, le=60)
    note: str = Field(default="", max_length=2000)
    # 只出指定档位时可显式传代号；不传则按项目画幅出满矩阵档位。
    profile_codes: list[str] | None = Field(default=None, max_length=6)


class EpisodeOutputBatchItem(BaseModel):
    """批量输出的一集：不指定时间线与素材时，由后端按集自动配对。"""

    model_config = ConfigDict(extra="forbid")

    episode_number: int = Field(ge=1, le=200)
    timeline_version_id: UUID | None = None
    asset_id: UUID | None = None
    note: str = Field(default="", max_length=2000)


class EpisodeOutputBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EpisodeOutputBatchItem] = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=2000)


class ManualQualityRequest(BaseModel):
    """人工成片独立质检：检查项与说明，结论由后端按检查项汇总。"""

    model_config = ConfigDict(extra="forbid")

    checks: list[dict] = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=2000)


class FinalReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["通过", "退回"]
    note: str = Field(min_length=1, max_length=2000)


class DeliveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receiver: str = Field(default="企业内容库", min_length=1, max_length=120)
    note: str = Field(default="", max_length=2000)


class CoverGenerateRequest(BaseModel):
    """封面生成：按集或整剧出图，档位不传即出竖版、横版与方图三种。"""

    model_config = ConfigDict(extra="forbid")

    scope: str = Field(default="episode", pattern="^(episode|project)$")
    episode_number: int | None = Field(default=None, ge=1, le=10000)
    layouts: list[str] | None = Field(default=None, max_length=3)
