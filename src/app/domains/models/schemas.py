"""Request contracts for the model configuration endpoints."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProviderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    adapter: Literal["openai_compatible", "litellm", "frame_sequence", "mock"] = "openai_compatible"
    base_url: str = Field(default="", max_length=300)
    auth_type: Literal["bearer", "header", "none"] = "bearer"
    auth_header: str = Field(default="Authorization", max_length=80)
    auth_scheme: str = Field(default="Bearer", max_length=40)
    # Accepted on creation, sealed immediately and never echoed back.
    api_key: str = Field(default="", max_length=4096)
    capabilities: list[str] = Field(default_factory=list, max_length=16)
    region: str = Field(default="境内", max_length=40)
    quota: str = Field(default="", max_length=120)
    owner_mode: Literal["企业托管", "个人自持"] = "企业托管"
    status: Literal["启用", "停用"] = "启用"
    default_for: list[str] = Field(default_factory=list, max_length=16)
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    extra_config: dict = Field(default_factory=dict)


class ProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=4096)
    capabilities: list[str] | None = Field(default=None, max_length=16)
    region: str | None = Field(default=None, max_length=40)
    quota: str | None = Field(default=None, max_length=120)
    status: Literal["启用", "停用"] | None = None
    owner_mode: Literal["企业托管", "个人自持"] | None = None
    auth_type: Literal["bearer", "header", "none"] | None = None
    auth_header: str | None = Field(default=None, max_length=80)
    default_for: list[str] | None = Field(default=None, max_length=16)
    timeout_seconds: int | None = Field(default=None, ge=1, le=300)
    extra_config: dict | None = None


class ModelProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=2, max_length=120)
    # 可选兼容字段：不传时由后端按供应商能力范围与模型名自动识别。
    cap: str = Field(default="", max_length=40)
    io_spec: str = Field(default="", max_length=200)
    limits: str = Field(default="", max_length=200)
    price_note: str = Field(default="", max_length=120)
    currency: str = Field(default="CNY", max_length=8)
    license: str = Field(default="", max_length=300)
    status: Literal["启用", "待验证", "停用"] = "启用"
    source: Literal["管理员登记", "自定义接入"] = "管理员登记"
    params: dict = Field(default_factory=dict)
    note: str = Field(default="", max_length=2000)


class ModelProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["启用", "待验证", "停用"] | None = None
    io_spec: str | None = Field(default=None, max_length=200)
    limits: str | None = Field(default=None, max_length=200)
    price_note: str | None = Field(default=None, max_length=120)
    currency: str | None = Field(default=None, max_length=8)
    license: str | None = Field(default=None, max_length=300)
    params: dict | None = None
    note: str | None = Field(default=None, max_length=2000)
    provider: str | None = None
    model: str | None = None
    cap: str | None = None


class CapabilityRouteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_id: str = Field(min_length=1, max_length=20)
    backup_id: str = Field(default="", max_length=20)
    fallback: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=2000)


class QuickConnectModel(BaseModel):
    """一键接入里的一个模型：只要模型标识，能力可按模型单独声明。"""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=120)
    cap: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=200)


class QuickConnectRequest(BaseModel):
    """一键接入：连接信息 + 模型清单，其余由后端补齐。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    base_url: str = Field(min_length=1, max_length=300)
    api_key: str = Field(default="", max_length=4096)
    code: str | None = Field(default=None, max_length=40)
    adapter: Literal["openai_compatible", "litellm", "frame_sequence"] = "openai_compatible"
    auth_type: Literal["bearer", "header", "none"] = "bearer"
    cap: str = Field(default="text_generation", max_length=40)
    timeout_seconds: int = Field(default=60, ge=1, le=300)
    models: list[QuickConnectModel] = Field(min_length=1, max_length=32)
    # LiteLLM 适配器专用：厂商适配规则标识（openai / anthropic / azure / dashscope / wenxin）。
    vendor: str = Field(default="", max_length=40)
    api_version: str = Field(default="", max_length=40)
    deployment: str = Field(default="", max_length=120)


class ModelDiscoverRequest(BaseModel):
    """读取上游模型清单：只用于接入向导，不落库。"""

    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(min_length=1, max_length=300)
    api_key: str = Field(default="", max_length=4096)
    adapter: Literal["openai_compatible", "litellm", "frame_sequence"] = "openai_compatible"
    auth_type: Literal["bearer", "header", "none"] = "bearer"
    # LiteLLM 适配器专用：厂商适配规则标识。
    vendor: str = Field(default="", max_length=40)


class ProviderModelSync(BaseModel):
    """把选中的上游模型写回已登记的供应商：只要模型名列表。"""

    model_config = ConfigDict(extra="forbid")

    models: list[str] = Field(min_length=1, max_length=64)
    cap: str = Field(default="", max_length=40)
    auto_route: bool = True
    note: str = Field(default="", max_length=200)


class UpstreamCheckRequest(BaseModel):
    """批量巡检的开关：只处理到期供应商，还是全量比对一次。"""

    model_config = ConfigDict(extra="forbid")

    only_due: bool = False
