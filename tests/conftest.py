import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# 测试进程必须在导入应用配置前锁定测试环境：否则本地 .env 会把开发环境参数
# （尤其是 BOOTSTRAP_ADMIN_ENABLED=true）带进测试，启动钩子会向被测库写入引导管理员，
# 后续 /auth/bootstrap 夹具必然 409。TEST_DATABASE_URL 优先于 DATABASE_URL。
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("BOOTSTRAP_ADMIN_ENABLED", "false")
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from app.config.settings import get_settings  # noqa: E402
from app.dependencies.db import get_db  # noqa: E402
from app.main import app  # noqa: E402


def _is_dedicated_test_database(url: str) -> bool:
    """只有独立测试库才允许清理残留数据；共享开发库不做任何破坏性操作。"""
    if os.environ.get("TEST_DATABASE_URL"):
        return True
    return url.rsplit("/", 1)[-1].split("?")[0].endswith("_test")


@pytest.fixture(scope="session")
def engine():
    database_url = get_settings().database_url
    created = create_engine(database_url, pool_pre_ping=True)
    try:
        with created.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        created.dispose()
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise
        pytest.skip(f"PostgreSQL is not reachable for integration tests: {exc}")
    yield created
    created.dispose()


@pytest.fixture(scope="session", autouse=True)
def clean_dedicated_test_database(engine):
    """专用测试库先重建 schema 再迁移到 head：残留业务数据与缺失的种子数据一起归位。"""
    if not _is_dedicated_test_database(str(engine.url)):
        yield
        return
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    repo_root = Path(__file__).resolve().parents[1]
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    alembic_config = Config(str(repo_root / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(repo_root / "migrations"))
    command.upgrade(alembic_config, "head")
    yield


@pytest.fixture()
def db_session(engine):
    connection = engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        expire_on_commit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def admin(client):
    unique = uuid.uuid4().hex[:8]
    payload = {
        "email": f"admin-{unique}@example.com",
        "password": "CorrectHorseBattery1",
        "full_name": "Admin",
        "organization_name": f"Studio {unique}",
    }
    response = client.post("/api/v1/auth/bootstrap", json=payload)
    assert response.status_code == 200, response.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()["data"]
    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200, me.text
    return {
        "email": payload["email"],
        "password": payload["password"],
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
        "organization_id": me.json()["data"]["organization_id"],
        "headers": {"Authorization": f"Bearer {tokens['access_token']}"},
    }
