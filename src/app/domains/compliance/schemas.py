from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RightRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=60)
    subject: str = Field(min_length=1, max_length=160)
    kind: Literal["生成内容", "真人肖像", "音色克隆", "改编权", "素材授权"] = "生成内容"
    owner: str = Field(min_length=1, max_length=160)
    proof: str = Field(min_length=1, max_length=2000)
    scope_note: str = Field(default="", max_length=200)
    region: str = Field(default="中国大陆", max_length=80)
    term: Literal["随项目", "固定期限"] = "随项目"
    commercial: Literal["可商用", "仅内部"] = "可商用"
    expires_on: date | None = None
    status: Literal["有效", "待补"] = "有效"
