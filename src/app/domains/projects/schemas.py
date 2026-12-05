from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.projects.constants import PROJECT_ROLES
from app.domains.projects.state_machine import PROJECT_STATUSES


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=60, pattern=r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str = Field(default="", max_length=2000)
    genre: str = Field(default="", max_length=120)
    audience: str = Field(default="", max_length=200)
    episodes: int = Field(default=1, ge=1, le=200)
    duration: str = Field(default="", max_length=80)
    ratio: str = Field(default="", max_length=80)
    language: str = Field(default="", max_length=80)
    style: str = Field(default="", max_length=300)
    constraints: str = Field(default="", max_length=2000)
    budget: float = Field(default=0, ge=0)
    owner_user_id: UUID | None = None
    department_id: UUID | None = None
    start_workflow: bool = False

    @model_validator(mode="after")
    def _one_title(self):
        if not self.title and not self.name:
            raise ValueError("title or name is required")
        if self.title and self.name and self.title != self.name:
            raise ValueError("title and name must agree when both are supplied")
        return self

    @property
    def resolved_title(self) -> str:
        return self.title or self.name or ""


class ProjectUpdate(BaseModel):
    """PATCH edits brief fields; status changes go through transitions."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=2000)
    genre: str | None = Field(default=None, max_length=120)
    audience: str | None = Field(default=None, max_length=200)
    episodes: int | None = Field(default=None, ge=1, le=200)
    duration: str | None = Field(default=None, max_length=80)
    ratio: str | None = Field(default=None, max_length=80)
    language: str | None = Field(default=None, max_length=80)
    style: str | None = Field(default=None, max_length=300)
    constraints: str | None = Field(default=None, max_length=2000)
    budget: float | None = Field(default=None, ge=0)
    # 部门可改可清空：清空要显式传 null，缺省表示不动这一项。
    department_id: UUID | None = None

    @model_validator(mode="before")
    @classmethod
    def _reject_status(cls, data):
        if isinstance(data, dict) and "status" in data:
            raise ValueError("status cannot be patched; use POST /projects/{id}/transitions")
        return data

    @model_validator(mode="after")
    def _one_title(self):
        if self.title and self.name and self.title != self.name:
            raise ValueError("title and name must agree when both are supplied")
        return self

    def changes(self) -> dict:
        data = self.model_dump(exclude_none=True)
        if "name" in data:
            data["title"] = data.pop("name")
        if "department_id" in self.model_fields_set:
            data["department_id"] = self.department_id
        return data


class ProjectRead(BaseModel):
    """Page-aligned project DTO: business id plus every brief field the UI reads."""

    record_id: UUID
    id: str
    name: str
    summary: str
    genre: str
    audience: str
    episodes: int
    duration: str
    ratio: str
    language: str
    style: str
    constraints: str
    budget: float
    actual: float
    estimated: float
    status: str
    phase: str
    stage: str
    stageKey: str
    stageIndex: int
    done: int
    delivered: int
    quality: str
    ownerId: str
    owner: str
    deptId: str = ""
    dept: str = ""
    budgetState: str
    created: str
    updated: str
    scriptVersion: str
    timelineVersion: str
    # 暂停与异常态要能说清「恢复会回到哪」：前态缺失时恢复目标是兜底值。
    previousStatus: str = ""
    resumeTarget: str = ""
    terminal: bool = False


class TransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1, max_length=80)
    reason: str = Field(default="", max_length=2000)
    expected_state: str | None = None

    @field_validator("expected_state")
    @classmethod
    def _known_state(cls, value: str | None) -> str | None:
        if value is not None and value not in PROJECT_STATUSES:
            raise ValueError(f"expected_state must be one of {PROJECT_STATUSES}")
        return value


class TransitionResult(BaseModel):
    project: ProjectRead
    allowed_actions: list[dict]
    message: str


class ProjectMemberAdd(BaseModel):
    user_id: UUID
    project_role: str = Field(default="writer")

    @field_validator("project_role")
    @classmethod
    def _known_role(cls, value: str) -> str:
        if value not in PROJECT_ROLES:
            raise ValueError(f"project_role must be one of {PROJECT_ROLES}")
        return value


class ProjectMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_role: str

    @field_validator("project_role")
    @classmethod
    def _known_role(cls, value: str) -> str:
        if value not in PROJECT_ROLES:
            raise ValueError(f"project_role must be one of {PROJECT_ROLES}")
        return value


class ProjectOwnerTransfer(BaseModel):
    """转移项目负责人：只认新负责人，旧负责人降为制片，避免项目失去归属。"""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID


class ProjectMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    user_id: UUID
    project_role: str
    is_active: bool
    granted_by: UUID | None = None
    granted_at: datetime | None = None
    revoked_by: UUID | None = None
    revoked_at: datetime | None = None


class WorkspaceContentWrite(BaseModel):
    """工作区内容整份提交：前端内容仓一次写一条，不做字段级补丁。

    ``baseRevision`` 是调用方读到的云端版本号：服务端拿它与当前版本比对，不一致说明别人
    先写过，返回 409 让前端自己决定是覆盖还是提示——不在这里悄悄合并。
    """

    model_config = ConfigDict(extra="forbid")

    entry: str = Field(default="", max_length=40)
    choice: str = Field(default="", max_length=40)
    payload: dict = Field(default_factory=dict)
    baseRevision: int | None = Field(default=None, ge=0)
