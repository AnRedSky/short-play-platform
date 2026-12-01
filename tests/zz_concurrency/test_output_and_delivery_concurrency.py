"""并发同键：出片与交付包被多个连接同时提交时只应落一条记录。

这两处没有幂等键，靠「先查再插」与自然键唯一约束去重。测试里的共享事务会
掩盖并发争用，所以这里让每个请求走自己的会话并真实提交，直接看约束冲突时
接口回的是业务冲突还是内部错误。
"""

import subprocess
import threading
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.dependencies.db import get_db
from app.domains.delivery.models import DeliveryPackage, EpisodeOutput
from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries
from app.main import app

RACE_EMAIL = "race-post@example.com"
RACE_PASSWORD = "CorrectHorseBattery1"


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
    with factory() as session:
        try:
            session.execute(text("TRUNCATE TABLE users, organizations, projects, audit_logs CASCADE"))
            session.commit()
        except Exception:  # noqa: BLE001 - 清理失败不掩盖用例结论
            session.rollback()
    app.dependency_overrides.clear()


def _login(client: TestClient) -> dict:
    bootstrap = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": RACE_EMAIL,
            "password": RACE_PASSWORD,
            "full_name": "Race Post",
            "organization_name": "Race Post Studio",
        },
    )
    assert bootstrap.status_code in (200, 409), bootstrap.text
    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": RACE_EMAIL, "password": RACE_PASSWORD},
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _clip(tmp_path: Path) -> bytes:
    binaries = MediaBinaries()
    target = tmp_path / f"clip-{uuid.uuid4().hex[:6]}.mp4"
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            binaries.require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=160x90",
            "-t",
            "1",
            "-r",
            "25",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _project_in_post(client: TestClient, factory, headers: dict, tmp_path: Path) -> dict:
    """建项目并直接落到后期阶段：并发争用点不在阶段推进上，前置越短越稳。"""
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"code": f"race-{uuid.uuid4().hex[:6]}", "name": "并发出片"},
    ).json()["data"]
    with factory() as session:
        row = session.get(Project, uuid.UUID(project["record_id"]))
        row.status = "后期制作中"
        session.commit()

    timeline = client.post(
        f"/api/v1/projects/{project['record_id']}/timelines",
        headers=headers,
        json={
            "episode_number": 1,
            "timebase": 25,
            "duration_ms": 12_000,
            "tracks": [{"kind": "video", "name": "V1", "items": [{"id": "C1", "start": 0, "end": 1200}]}],
        },
    ).json()["data"]
    frozen = client.post(f"/api/v1/timelines/{timeline['id']}/freeze", headers=headers)
    assert frozen.status_code == 200, frozen.text

    upload = client.post(
        f"/api/v1/projects/{project['record_id']}/assets",
        headers=headers,
        files={"file": ("EP1.mp4", _clip(tmp_path), "video/mp4")},
        data={"title": "第 1 集成片"},
    )
    assert upload.status_code == 201, upload.text
    asset = upload.json()["data"]
    return {
        "project": project,
        "timeline": timeline,
        "assetId": asset.get("record_id") or asset["id"],
    }


def _fire_together(times: int, action) -> list:
    barrier = threading.Barrier(times)
    results: list = []
    lock = threading.Lock()

    def run():
        barrier.wait()
        outcome = action()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=run) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


def test_concurrent_output_writes_one_row_and_reports_business_conflict(
    live_client, tmp_path
):
    client, factory = live_client
    headers = _login(client)
    prepared = _project_in_post(client, factory, headers, tmp_path)
    project_id = prepared["project"]["record_id"]

    def submit():
        response = client.post(
            f"/api/v1/projects/{project_id}/episodes/1/outputs",
            headers=headers,
            json={
                "timeline_version_id": prepared["timeline"]["record_id"],
                "asset_id": prepared["assetId"],
                "note": "并发同键出片",
            },
        )
        return response.status_code, response.json()

    results = _fire_together(6, submit)
    assert len(results) == 6

    statuses = sorted(status for status, _ in results)
    assert statuses.count(201) == 1, results
    assert set(statuses) == {201, 409}, results
    rest = [body for status, body in results if status == 409]
    assert {body["error"]["code"] for body in rest} == {"OUTPUT_ALREADY_EXISTS"}, rest

    with factory() as session:
        rows = session.scalar(
            select(func.count())
            .select_from(EpisodeOutput)
            .where(EpisodeOutput.project_id == uuid.UUID(project_id))
        )
        assert rows == 1


def test_concurrent_delivery_writes_one_package(live_client, tmp_path):
    client, factory = live_client
    headers = _login(client)
    prepared = _project_in_post(client, factory, headers, tmp_path)
    project_id = prepared["project"]["record_id"]

    output = client.post(
        f"/api/v1/projects/{project_id}/episodes/1/outputs",
        headers=headers,
        json={
            "timeline_version_id": prepared["timeline"]["record_id"],
            "asset_id": prepared["assetId"],
        },
    )
    assert output.status_code == 201, output.text

    for action in ("submitQc",):
        moved = client.post(
            f"/api/v1/projects/{project_id}/transitions",
            headers=headers,
            json={"action": action, "reason": "并发交付前置"},
        )
        assert moved.status_code == 200, moved.text
    report = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=headers,
        json={"level": "单集级", "version": "v1", "object": "第 1 集", "checks": []},
    )
    assert report.status_code in (200, 201), report.text
    passed = client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=headers,
        json={"action": "passQc", "reason": "质检通过"},
    )
    assert passed.status_code == 200, passed.text
    review = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=headers,
        json={"result": "通过", "note": "并发交付前置"},
    )
    assert review.status_code == 201, review.text

    def submit():
        response = client.post(
            f"/api/v1/projects/{project_id}/deliveries",
            headers=headers,
            json={"receiver": "企业内容库", "note": "并发同键交付"},
        )
        return response.status_code, response.json()

    results = _fire_together(6, submit)
    assert len(results) == 6

    created = [body for status, body in results if status == 201]
    conflicts = [body for status, body in results if status == 409]
    assert len(created) == 1, results
    assert len(conflicts) == 5, results
    assert {body["error"]["code"] for body in conflicts} == {"DELIVERY_ALREADY_FROZEN"}

    with factory() as session:
        rows = session.scalar(
            select(func.count())
            .select_from(DeliveryPackage)
            .where(DeliveryPackage.project_id == uuid.UUID(project_id))
        )
        assert rows == 1
        package = session.scalar(
            select(DeliveryPackage).where(DeliveryPackage.project_id == uuid.UUID(project_id))
        )
        assert package.code == created[0]["data"]["id"]
