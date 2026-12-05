"""工作区内容快照：整份存云端、带版本号读写，换设备可恢复。

覆盖三件事：空项目读到空内容、写入后版本自增、带着旧版本号写入被 409 挡下。
"""

import uuid

from app.domains.projects.models import WorkspaceContent


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"ws-{uuid.uuid4().hex[:6]}",
            "name": "工作区内容试点",
            "episodes": 4,
            "ratio": "9:16",
            "duration": "90 秒",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _path(project_id: str) -> str:
    return f"/api/v1/projects/{project_id}/workspace-content"


def _write(client, admin, project_id: str, payload: dict, base: int | None = None):
    body = {
        "entry": "spark",
        "choice": "short",
        "payload": payload,
        "baseRevision": base,
    }
    return client.put(_path(project_id), headers=admin["headers"], json=body)


def test_empty_project_returns_blank_content(client, admin) -> None:
    project = _project(client, admin)

    response = client.get(_path(project["record_id"]), headers=admin["headers"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["content"] is None
    assert data["revision"] == 0
    assert data["updatedAt"] is None


def test_write_bumps_revision_and_echoes_content(client, admin) -> None:
    project = _project(client, admin)

    first = _write(client, admin, project["record_id"], {"story": {"oneLine": "皇后重生"}})
    assert first.status_code == 200, first.text
    assert first.json()["data"]["revision"] == 1

    second = _write(client, admin, project["record_id"], {"story": {"theme": "复仇"}}, base=1)
    assert second.status_code == 200, second.text
    data = second.json()["data"]
    assert data["revision"] == 2
    # 整份替换而不是逐字段合并：云端存的就是最后提交的那份
    assert data["content"] == {"story": {"theme": "复仇"}}
    assert data["entry"] == "spark"
    assert data["updatedBy"]


def test_stale_base_revision_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    pid = project["record_id"]
    assert _write(client, admin, pid, {"story": {"oneLine": "甲"}}).status_code == 200
    assert _write(client, admin, pid, {"story": {"oneLine": "乙"}}, base=1).status_code == 200

    stale = _write(client, admin, pid, {"story": {"oneLine": "丙"}}, base=1)
    assert stale.status_code == 409, stale.text
    error = stale.json()["error"]
    assert error["code"] == "WORKSPACE_CONFLICT"
    assert error["details"]["revision"] == 2

    # 冲突不覆盖：云端仍是「乙」
    current = client.get(_path(pid), headers=admin["headers"]).json()["data"]
    assert current["content"] == {"story": {"oneLine": "乙"}}
    assert current["revision"] == 2


def test_write_without_base_overwrites(client, admin, db_session) -> None:
    """首次上传：本地有内容、云端还没有记录，不带基准也应写进去。"""
    project = _project(client, admin)

    response = _write(client, admin, project["record_id"], {"episode": {"board": {"items": "[]"}}})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["revision"] == 1
    assert response.json()["data"]["content"] == {"episode": {"board": {"items": "[]"}}}

    reset = _write(client, admin, project["record_id"], {"story": {}})
    assert reset.status_code == 200
    assert reset.json()["data"]["revision"] == 2
    rows = (
        db_session.query(WorkspaceContent)
        .filter_by(project_id=uuid.UUID(project["record_id"]))
        .all()
    )
    assert len(rows) == 1


def test_payload_must_be_an_object(client, admin) -> None:
    project = _project(client, admin)

    response = client.put(
        _path(project["record_id"]),
        headers=admin["headers"],
        json={"entry": "spark", "choice": "short", "payload": [1, 2], "baseRevision": None},
    )
    assert response.status_code == 422, response.text
