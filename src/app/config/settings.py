"""Layered configuration: a single environment-variable entry point.

Every process reads configuration in this order, lowest precedence first:

1. ``.env.example`` — the in-repo template, used as the built-in default so a
   checkout runs without any local file;
2. ``.env`` — the operator's shared overrides;
3. ``.env.{APP_ENV}`` — environment specific overrides (development / test / production);
4. real process environment variables — always win.

Each file only overrides the keys it actually defines. Files are resolved against
the repository root, never the current working directory.
"""

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config.environments import Environment

ENV_FILE_PREFIX = ".env"
ENV_EXAMPLE_FILE = ".env.example"
ENV_FILE_DIR = Path(__file__).resolve().parents[3]


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a dotenv style file into KEY -> value (no expansion, no side effects)."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, _, value = stripped.partition("=")
        values[name.strip()] = value.strip().strip("\\\"'")
    return values


def _read_key_from_env_file(path: Path, key: str) -> str | None:
    return parse_env_file(path).get(key)


def _read_app_env_from_dotenv() -> str | None:
    explicit = os.environ.get("APP_ENV")
    if explicit:
        return explicit
    for candidate in (ENV_FILE_PREFIX, ENV_EXAMPLE_FILE):
        value = _read_key_from_env_file(ENV_FILE_DIR / candidate, "APP_ENV")
        if value:
            return value
    return None


def _active_environment() -> Environment:
    return Environment.normalize(_read_app_env_from_dotenv())


def env_files() -> tuple[str, str, str]:
    """Absolute env files, lowest precedence first: example, .env, env-specific."""
    environment = _active_environment()
    return (
        str(ENV_FILE_DIR / ENV_EXAMPLE_FILE),
        str(ENV_FILE_DIR / ENV_FILE_PREFIX),
        str(ENV_FILE_DIR / f"{ENV_FILE_PREFIX}.{environment.value}"),
    )


class Settings(BaseSettings):
    """Runtime configuration shared by the API, worker and beat processes."""

    model_config = SettingsConfigDict(
        env_file=env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "short-play-platform"
    # 界面上的时间按这个时区展示；库里一律存协调世界时，只在出接口时换算。
    display_timezone: str = Field(default="Asia/Shanghai", validation_alias="DISPLAY_TIMEZONE")
    app_env: Environment = Field(default_factory=_active_environment)
    debug: bool = Field(default=False, validation_alias="APP_DEBUG")
    api_host: str = Field(default="0.0.0.0", validation_alias="API_HOST")
    # 8000 常被 Windows 的保留端口段占走（WinError 10013），默认改到 8100。
    api_port: int = Field(default=8100, validation_alias="API_PORT")
    api_v1_prefix: str = Field(default="/api/v1", validation_alias="API_V1_PREFIX")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")
    public_base_url: str = Field(
        default="http://localhost:8100", validation_alias="PUBLIC_BASE_URL"
    )

    # Infrastructure
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:6432/short_play",
        validation_alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:9770/0", validation_alias="REDIS_URL")

    # Celery
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    celery_timezone: str = "UTC"
    celery_task_always_eager: bool = False

    # Security
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    secret_key: str = "replace-me-for-local-development"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    password_min_length: int = 10

    # First-run administrator provisioning. Disabled in code by default; the
    # checked-in development template opts in with explicitly documented local
    # credentials. Production must opt in and supply its own credentials.
    bootstrap_admin_enabled: bool = Field(
        default=False, validation_alias="BOOTSTRAP_ADMIN_ENABLED"
    )
    bootstrap_admin_email: str = Field(
        default="admin@localhost", validation_alias="BOOTSTRAP_ADMIN_EMAIL"
    )
    bootstrap_admin_password: str = Field(default="", validation_alias="BOOTSTRAP_ADMIN_PASSWORD")
    bootstrap_admin_full_name: str = Field(
        default="Platform Administrator", validation_alias="BOOTSTRAP_ADMIN_FULL_NAME"
    )
    bootstrap_organization_name: str = Field(
        default="Short Play Studio", validation_alias="BOOTSTRAP_ORGANIZATION_NAME"
    )

    # Storage / media
    storage_root: str = "storage"
    max_upload_size: int = 500 * 1024 * 1024
    direct_upload_ttl_minutes: int = 15
    # 项目级存储配额：项目内全部素材版本落盘体积之和的上限，0 表示不限制。
    project_storage_quota_bytes: int = Field(
        default=20 * 1024 * 1024 * 1024, validation_alias="PROJECT_STORAGE_QUOTA_BYTES"
    )
    # 签名下载链接有效期：链接内嵌过期时间与签名，过期即失效。
    storage_signed_url_ttl_seconds: int = Field(
        default=600, validation_alias="STORAGE_SIGNED_URL_TTL_SECONDS"
    )
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    # 封面文字字体：留空时按内置候选路径探测，找不到中文字体就只出画面不带标题。
    cover_font_path: str = Field(default="", validation_alias="COVER_FONT_PATH")

    # Operations backups. With no command configured the API writes a verifiable
    # logical metadata snapshot; supply e.g. "pg_dump -Fc -f {output} <conn>" in
    # deployments that require a restore-ready database dump.
    backup_command: str = Field(default="", validation_alias="OPS_BACKUP_COMMAND")

    # AI provider configuration. Credentials are sealed with
    # PROVIDER_CREDENTIAL_KEY when supplied, or a key derived from SECRET_KEY.
    provider_credential_key: str = Field(default="", validation_alias="PROVIDER_CREDENTIAL_KEY")
    provider_allowed_hosts: str = Field(default="", validation_alias="PROVIDER_ALLOWED_HOSTS")
    provider_allow_private_networks: bool = Field(
        default=False, validation_alias="PROVIDER_ALLOW_PRIVATE_NETWORKS"
    )
    provider_timeout_seconds: float = Field(
        default=30.0, validation_alias="PROVIDER_TIMEOUT_SECONDS"
    )
    provider_max_response_bytes: int = Field(
        default=32 * 1024 * 1024, validation_alias="PROVIDER_MAX_RESPONSE_BYTES"
    )
    # Mock adapters are a CI/demo path only; production never registers them.
    provider_mock_enabled: bool = Field(default=False, validation_alias="PROVIDER_MOCK_ENABLED")
    # 上游模型清单的常驻巡检间隔（分钟）；0 表示只保留手动巡检。
    model_upstream_check_interval_minutes: int = Field(
        default=360, validation_alias="MODEL_UPSTREAM_CHECK_INTERVAL_MINUTES"
    )
    # 接口进程内也跑巡检：单机没有 Celery Beat 时同样能常态比对（带 Redis 租约）。
    model_upstream_inprocess_enabled: bool = Field(
        default=True, validation_alias="MODEL_UPSTREAM_INPROCESS_ENABLED"
    )
    # 巡检发现上游新增模型时自动登记为「待验证」档案；默认关闭，避免巡检改动线上配置。
    model_upstream_auto_register_enabled: bool = Field(
        default=False, validation_alias="MODEL_UPSTREAM_AUTO_REGISTER_ENABLED"
    )

    # 统一模型接入（LiteLLM）：模型配置文件路径，指向 YAML 或 JSON。
    # 留空表示不自动装载，由调用方按需登记模型。
    llm_models_config: str = Field(default="", validation_alias="LLM_MODELS_CONFIG")

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_environment(cls, value: object) -> object:
        if isinstance(value, Environment):
            return value
        if value is None:
            return _active_environment()
        return Environment.normalize(str(value))

    @property
    def environment(self) -> Environment:
        return self.app_env

    @property
    def is_production(self) -> bool:
        return self.app_env.is_production

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def result_backend_url(self) -> str:
        return self.celery_result_backend or self.redis_url

    @property
    def allowed_provider_hosts(self) -> list[str]:
        """Optional outbound host allowlist; empty means public hosts only."""
        return [
            item.strip().lower()
            for item in self.provider_allowed_hosts.split(",")
            if item.strip()
        ]

    @property
    def mock_providers_enabled(self) -> bool:
        """内置适配器只在测试与显式开启的开发环境可用，生产恒关。

        测试环境默认开启，是为了让排班、重试、回调这类与真实网关无关的
        编排逻辑可以离线跑；它绝不会成为生产里的默认成功路径。
        """
        if self.is_production:
            return False
        return self.provider_mock_enabled or self.app_env.is_test

    @property
    def private_provider_networks_allowed(self) -> bool:
        """Loopback/private endpoints are for local development only."""
        return self.provider_allow_private_networks and not self.is_production


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance: one read of the environment per process."""
    return Settings()
