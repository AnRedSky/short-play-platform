from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.assets.constants import DEFAULT_MIME_TYPE


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    # 业务编号：页面与台账对齐用的可读编号
    code: str = ""
    project_id: UUID
    kind: str
    title: str
    # 素材归属分集：成片按集匹配，未归属为空
    episode_number: int | None = None
    storage_key: str
    mime_type: str
    size_bytes: int
    checksum: str
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None
    status: str
    source: str
    qc_status: str = "pending"
    qc_note: str = ""
    qc_at: datetime | None = None
    authorization_status: str = "pending"
    authorization_scope: str = ""
    authorization_note: str = ""
    authorized_at: datetime | None = None
    # 授权到期日：为空表示长期有效，过期由页面阻断
    authorization_expires_at: datetime | None = None
    formal_version_id: UUID | None = None
    reference_count: int = 0
    # 版本数由查询时统计，表内不冗余
    version_count: int = 0


class AssetVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    version_number: int
    status: str = "draft"
    checksum: str
    size_bytes: int
    mime_type: str
    note: str | None = None


class AssetReferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    ref_type: str
    ref_id: UUID
    note: str | None = None


class AssetReferenceDetailRead(AssetReferenceRead):
    """引用关系投影：补项目归属、对象中文标签与引用状态，页面不再自行拼名字。"""

    ref_type_label: str = ""
    object_label: str = ""
    reference_status: str = ""
    project_id: UUID | None = None
    project_code: str = ""
    project_name: str = ""
    created_at: datetime | None = None


class AssetQCCheckRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_id: UUID
    asset_version_id: UUID
    result: str
    note: str
    checksum: str
    actor_user_id: UUID | None = None
    created_at: datetime


class AssetDetailRead(AssetRead):
    versions: list[AssetVersionRead] = Field(default_factory=list)
    references: list[AssetReferenceDetailRead] = Field(default_factory=list)
    quality_checks: list[AssetQCCheckRead] = Field(default_factory=list)


class DictItem(BaseModel):
    value: str
    label: str


class AssetCatalogRead(BaseModel):
    """素材分类字典：种类、来源、状态、质检与授权口径一次下发。"""

    kinds: list[DictItem] = Field(default_factory=list)
    sources: list[DictItem] = Field(default_factory=list)
    statuses: list[DictItem] = Field(default_factory=list)
    qc_statuses: list[DictItem] = Field(default_factory=list)
    authorization_statuses: list[DictItem] = Field(default_factory=list)


class DirectUploadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=200)
    mime_type: str = Field(default=DEFAULT_MIME_TYPE, max_length=120)
    title: str = Field(default="", max_length=200)
    # 归属分集：签发时声明，完成登记后写入素材
    episode_number: int | None = Field(default=None, ge=1)
    max_bytes: int = Field(default=0, ge=0)


class DirectUploadRead(BaseModel):
    upload_id: UUID
    upload_url: str
    storage_key: str
    filename: str
    mime_type: str
    expires_at: datetime
    max_bytes: int
    status: str
    # 回显签发时声明的归属分集，便于前端确认
    episode_number: int | None = None


class DirectUploadComplete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checksum: str | None = Field(default=None, min_length=64, max_length=64)
    title: str | None = Field(default=None, max_length=200)


class AssetQCRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: Literal["通过", "拒绝"]
    note: str = Field(default="", max_length=2000)


class AuthorizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pending", "cleared", "restricted"]
    scope: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=2000)
    # 留空表示长期有效；显式传 null 与不传等价
    expires_at: datetime | None = None


class AssetReferenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref_type: str = Field(min_length=1, max_length=40)
    ref_id: UUID
    note: str = Field(default="", max_length=2000)


class AssetReuseCreate(BaseModel):
    """跨项目复用：只给源素材标识，文件不复制。"""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID
    note: str = Field(default="", max_length=2000)


class ExportRequest(BaseModel):
    asset_ids: list[UUID]
    width: int = Field(default=1080, ge=64, le=4096)
    height: int = Field(default=1920, ge=64, le=4096)
    fps: int = Field(default=25, ge=1, le=60)
    seconds_per_image: float = Field(default=2.0, gt=0, le=30)
    title: str = Field(default="Episode export", max_length=200)


class ExportJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    status: str
    asset_id: UUID | None = None
    output_key: str | None = None
    error_code: str | None = None
    error_message: str | None = None
