"""并发同键：一条项目状态转换被多个连接同时重放时只能落一次台账。

每个请求走自己的数据库会话并真实提交（不走测试夹具的共享事务），
这样并发争用与行锁、唯一约束都会真的发生，而不是被同一会话掩盖。
"""

import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.dependencies.db import get_db
from app.domains.projects.models import ProjectTransition
from app.main import app


@pytest.fixture()
def live_client(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client, factory
    # 本文件真实提交，跑完必须擦干净：否则后续用例的 bootstrap 会撞「已有首个用户」。
    with factory() as session:
        for statement in (
            "TRUNCATE TABLE users, organizations, projects, audit_logs CASCADE",
        ):
            try:
                session.execute(text(statement), {"email": RACE_EMAIL})
                session.commit()
            except Exception:  # noqa: BLE001 - 清理失败不掩盖用例结论
                session.rollback()
    app.dependency_overrides.clear()


RACE_EMAIL = "race-admin@example.com"
RACE_PASSWORD = "CorrectHorseBattery1"


def _login(client: TestClient) -> dict:
    bootstrap = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": RACE_EMAIL,
            "password": RACE_PASSWORD,
            "full_name": "Race Admin",
            "organization_name": "Race Studio",
        },
    )
    assert bootstrap.status_code in (200, 409), bootstrap.text
    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": RACE_EMAIL, "password": RACE_PASSWORD},
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_same_idempotency_key_across_connections_writes_one_transition(live_client):
    client, factory = live_client
    headers = _login(client)
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"code": f"race-{uuid.uuid4().hex[:6]}", "name": "并发同键"},
    ).json()["data"]
    project_id = project["record_id"]
    key = uuid.uuid4().hex

    barrier = threading.Barrier(6)
    results: list[tuple[int, dict]] = []
    lock = threading.Lock()

    def fire():
        barrier.wait()
        response = client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers={**headers, "Idempotency-Key": key},
            json={"action": "start", "reason": "并发同键重放"},
        )
        with lock:
            results.append((response.status_code, response.json()))

    threads = [threading.Thread(target=fire) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert len(results) == 6
    assert {status for status, _ in results} == {200}, results
    messages = {body["data"]["message"] for _, body in results}
    assert len(messages) == 1, messages

    with factory() as session:
        rows = session.scalar(
            select(func.count())
            .select_from(ProjectTransition)
            .where(ProjectTransition.project_id == uuid.UUID(project_id))
        )
        assert rows == 1
        stored = session.scalar(
            select(ProjectTransition.result_payload).where(
                ProjectTransition.project_id == uuid.UUID(project_id)
            )
        )
        assert stored["message"] in messages


def test_audit_rows_carry_the_idempotency_key(live_client):
    """审计台账要能按幂等键回查：转换行与审计明细都必须带同一个键。"""
    client, factory = live_client
    headers = _login(client)
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"code": f"aud-{uuid.uuid4().hex[:6]}", "name": "审计键"},
    ).json()["data"]
    key = uuid.uuid4().hex
    response = client.post(
        f"/api/v1/projects/{project['record_id']}/transitions",
        headers={**headers, "Idempotency-Key": key},
        json={"action": "start", "reason": "核对幂等键入账"},
    )
    assert response.status_code == 200, response.text

    from app.domains.audit.models import AuditLog

    with factory() as session:
        row = session.scalar(
            select(ProjectTransition).where(
                ProjectTransition.project_id == uuid.UUID(project["record_id"])
            )
        )
        assert row is not None and row.idempotency_key == key
        logs = list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.resource_type == "project",
                    AuditLog.resource_id == project["record_id"],
                )
            )
        )
        assert logs
        # 审计行同时带请求号与幂等键，事后能按键把回执和动作对上。
        assert all(log.request_id for log in logs)
        assert any((log.details or {}).get("idempotency_key") == key for log in logs)
