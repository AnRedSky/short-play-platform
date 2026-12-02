from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GenerationTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capability: str = Field(min_length=3, max_length=40)
    prompt: str = Field(min_length=1, max_length=8000)
    parameters: dict = Field(default_factory=dict)
    # 留空即按该能力的主模型路由取；点名就必须是登记过且可用的模型。
    model_code: str = Field(default="", max_length=80)
    provider_code: str = Field(default="", max_length=60)
    shot_id: UUID | None = None
    max_attempts: int = Field(default=3, ge=1, le=10)


class GenerationBatchCreate(BaseModel):
    """按集批量提交：不给镜头即整集，给了就只提交指定镜头。"""

    model_config = ConfigDict(extra="forbid")

    capability: str = Field(default="video_generation", min_length=3, max_length=40)
    prompt: str = Field(default="", max_length=8000)
    parameters: dict = Field(default_factory=dict)
    model_code: str = Field(default="", max_length=80)
    provider_code: str = Field(default="", max_length=60)
    max_attempts: int = Field(default=3, ge=1, le=10)
    # 本集同时排队上限：超出部分标记「下一批再提交」，不一次性压满队列。
    max_concurrency: int = Field(default=4, ge=1, le=20)
    shot_ids: list[UUID] | None = None
    # 对已失败的镜按原任务重提；失败原因与尝试记录都留在原任务上。
    retry_failed: bool = False


class GenerationPilotCreate(BaseModel):
    """小样试跑：只挑少量镜头，时长与分辨率按小样档封顶。"""

    model_config = ConfigDict(extra="forbid")

    capability: str = Field(default="video_generation", min_length=3, max_length=40)
    prompt: str = Field(default="", max_length=8000)
    parameters: dict = Field(default_factory=dict)
    model_code: str = Field(default="", max_length=80)
    provider_code: str = Field(default="", max_length=60)
    max_attempts: int = Field(default=3, ge=1, le=10)
    # 不给镜头即取本集前几镜；给了就只试跑这几镜，且不得超过上限。
    shot_limit: int = Field(default=3, ge=1, le=10)
    shot_ids: list[UUID] | None = None


class TaskAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    attempt_number: int
    status: str
    provider_task_id: str | None
    error_code: str | None
    duration_ms: int | None
    started_at: datetime | None
    finished_at: datetime | None


class GenerationTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    capability: str
    provider_code: str
    model_code: str
    status: str
    idempotency_key: str
    request_payload: dict
    result_payload: dict
    error_code: str | None
    error_message: str | None
    max_attempts: int
    attempt_count: int
    next_run_at: datetime | None
    lease_expires_at: datetime | None
    paused_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class GenerationTaskDetailRead(GenerationTaskRead):
    attempts: list[TaskAttemptRead] = Field(default_factory=list)


class ProviderCallbackError(BaseModel):
    code: str = Field(default="PROVIDER_UNAVAILABLE", max_length=60)
    message: str = Field(default="Provider call failed", max_length=2000)
    retryable: bool = False


class ProviderCallback(BaseModel):
    """One provider event; ``callback_id`` is the idempotency key."""

    model_config = ConfigDict(extra="forbid")

    callback_id: str = Field(min_length=1, max_length=120)
    task_id: UUID
    event: Literal["accepted", "completed"] = "completed"
    provider_task_id: str | None = Field(default=None, max_length=120)
    attempt_number: int | None = Field(default=None, ge=1)
    status: Literal["succeeded", "failed"] | None = None
    output: dict = Field(default_factory=dict)
    error: ProviderCallbackError | None = None
    usage: dict = Field(default_factory=dict)
    occurred_at: datetime | None = None

    @model_validator(mode="after")
    def _completion_has_status(self):
        if self.event == "completed" and self.status is None:
            raise ValueError("completed callback requires status")
        return self


class QueueDispatchResult(BaseModel):
    claimed: int
    tasks: list[GenerationTaskRead] = Field(default_factory=list)


class QueueRecoveryResult(BaseModel):
    recovered: int
    tasks: list[GenerationTaskRead] = Field(default_factory=list)


class ProviderCallbackResult(BaseModel):
    task: GenerationTaskRead
    applied: bool
    duplicate: bool


class ProviderHealthRead(BaseModel):
    code: str
    healthy: bool
