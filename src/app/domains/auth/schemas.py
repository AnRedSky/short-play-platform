"""Auth request/response contracts."""

from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.users.schemas import UserRead

__all__ = [
    "BootstrapRequest",
    "LoginRequest",
    "LogoutRequest",
    "MeRead",
    "OwnProfileUpdate",
    "PasswordChangeRequest",
    "RefreshRequest",
    "TokenPairRead",
    "UserRead",
]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=256)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=256)


class BootstrapRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=256)
    full_name: str = Field(min_length=1, max_length=200)
    organization_name: str = Field(min_length=1, max_length=200)


class TokenPairRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str


class MeRead(BaseModel):
    user: UserRead
    organization_id: UUID | None
    permissions: list[str]
    roles: list[str] = []
    password_min_length: int = 10


class OwnProfileUpdate(BaseModel):
    """只允许改展示名与昵称；账号、角色、部门仍由组织管理员维护。"""

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    nickname: str | None = Field(default=None, max_length=60)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)
