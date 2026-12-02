from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CHECK_STATUS = Literal["PASS", "REVIEW_REQUIRED", "FAIL"]


class QualityCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_code: str = Field(min_length=2, max_length=60)
    status: CHECK_STATUS = "PASS"
    location: str = Field(default="", max_length=200)
    action: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)


class QualityRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["资产级", "镜头级", "单集级", "整剧级"]
    version: str = Field(default="v1", max_length=40)
    object: str | None = Field(default=None, max_length=200)
    checks: list[QualityCheck] = Field(default_factory=list)
    note: str = Field(default="", max_length=1000)


class QualityAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(default="", max_length=1000)


class QualityReworkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: str = Field(min_length=1, max_length=200)
    type: Literal["人物不一致", "合规风险", "口型同步", "音频质量", "剪辑质量"]
    report: str | None = Field(default=None, max_length=60)
    note: str = Field(default="", max_length=1000)


class QualityRuleUpdate(BaseModel):
    """调整规则：只收可参数化的字段，改了就生成新版本，历史报告按原版本复现。"""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["blocker", "warning"] | None = None
    description: str | None = Field(default=None, max_length=2000)
    action: str | None = Field(default=None, max_length=2000)
    auto_fix: bool | None = None
    enabled: bool | None = None
    params: dict[str, float | int | str | bool] | None = None
    scope: list[Literal["资产级", "镜头级", "单集级", "整剧级"]] | None = Field(
        default=None, max_length=4
    )
    note: str = Field(default="", max_length=1000)
