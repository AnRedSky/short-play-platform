"""S6·PRJ-10：终态不可恢复与暂停/异常恢复到挂起前状态。"""

import uuid

import pytest
from sqlalchemy import select

from app.domains.projects import service as projects_service
from app.domains.projects.models import Project, ProjectTransition
from app.domains.projects.state_machine import (
    GATE_ACTIONS,
    PROJECT_STATUSES,
    is_terminal,
    resume_target,
)
from app.public.exceptions import AppError


def _create_project(client, admin, prefix="term"):
    code = f"{prefix}-{uuid.uuid4().hex[:6]}"
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": code, "title": f"Project {code}", "summary": "pilot"},
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    project["code"] = code
    return project


def _set_status(db_session, project, status):
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    row.status = status
    db_session.commit()
    return row


def _transition(client, headers, project_id, **body):
    return client.post(f"/api/v1/projects/{project_id}/transitions", headers=headers, json=body)


def test_terminated_project_is_terminal_and_cannot_be_resumed(client, admin):
    project = _create_project(client, admin)
    stopped = _transition(
        client, admin["headers"], project["record_id"], action="terminate", reason="需求取消"
    )
    assert stopped.status_code == 200, stopped.text
    body = stopped.json()["data"]
    assert body["project"]["status"] == "已终止"
    assert body["project"]["terminal"] is True
    assert body["allowed_actions"] == []

    for action in ("resume", "start", "confirmBrief"):
        denied = _transition(client, admin["headers"], project["record_id"], action=action)
        assert denied.status_code == 409, denied.text
        assert denied.json()["error"]["code"] == "PROJECT_TERMINAL"
        assert denied.json()["error"]["details"]["status"] == "已终止"


def test_archived_project_is_terminal_without_any_recovery_action(client, admin, db_session):
    project = _create_project(client, admin, "arch")
    _set_status(db_session, project, "已交付")

    archived = _transition(client, admin["headers"], project["record_id"], action="archive")
    assert archived.status_code == 200, archived.text
    assert archived.json()["data"]["project"]["status"] == "已归档"
    assert archived.json()["data"]["allowed_actions"] == []

    refreshed = client.get(f"/api/v1/projects/{project['record_id']}", headers=admin["headers"])
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["data"]["terminal"] is True

    denied = _transition(client, admin["headers"], project["record_id"], action="resume")
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "PROJECT_TERMINAL"


def test_pause_and_resume_return_to_the_suspended_status(client, admin, db_session):
    project = _create_project(client, admin, "pause")
    _set_status(db_session, project, "后期制作中")

    paused = _transition(
        client, admin["headers"], project["record_id"], action="pause", reason="等配音返修"
    )
    assert paused.status_code == 200, paused.text
    paused_project = paused.json()["data"]["project"]
    assert paused_project["status"] == "已暂停"
    assert paused_project["previousStatus"] == "后期制作中"
    assert paused_project["resumeTarget"] == "后期制作中"
    assert [item["key"] for item in paused.json()["data"]["allowed_actions"]] == ["resume"]

    resumed = _transition(client, admin["headers"], project["record_id"], action="resume")
    assert resumed.status_code == 200, resumed.text
    resumed_project = resumed.json()["data"]["project"]
    assert resumed_project["status"] == "后期制作中"
    assert resumed_project["previousStatus"] == ""

    # 再暂停一次仍回到暂停前状态，而不是被上一次的残留前态带走。
    _set_status(db_session, project, "生产中")
    paused_again = _transition(
        client, admin["headers"], project["record_id"], action="pause", reason="停机检修"
    )
    assert paused_again.json()["data"]["project"]["resumeTarget"] == "生产中"
    back = _transition(client, admin["headers"], project["record_id"], action="resume")
    assert back.json()["data"]["project"]["status"] == "生产中"


def test_abnormal_project_resumes_to_the_status_before_the_incident(client, admin, db_session):
    project = _create_project(client, admin, "abn")
    row = _set_status(db_session, project, "后期制作中")
    actor_id = uuid.UUID(
        client.get("/api/v1/auth/me", headers=admin["headers"]).json()["data"]["user"]["id"]
    )

    marked = projects_service.mark_abnormal(
        db_session,
        row,
        reason="渲染节点连续失败",
        permissions=frozenset({"project.manage"}),
        actor_user_id=actor_id,
    )
    db_session.commit()
    assert marked["project"]["status"] == "异常中"
    assert marked["project"]["previousStatus"] == "后期制作中"
    assert marked["project"]["resumeTarget"] == "后期制作中"

    trace = db_session.scalar(
        select(ProjectTransition).where(
            ProjectTransition.project_id == uuid.UUID(project["record_id"]),
            ProjectTransition.action == "markAbnormal",
        )
    )
    assert trace is not None
    assert trace.from_status == "后期制作中"
    assert trace.to_status == "异常中"

    resumed = _transition(client, admin["headers"], project["record_id"], action="resume")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["data"]["project"]["status"] == "后期制作中"

    # 已在异常中的项目重复标记按状态冲突拒绝，不会把前态覆盖成「异常中」再恢复回异常。
    _set_status(db_session, project, "异常中")
    row = db_session.get(Project, uuid.UUID(project["record_id"]))
    with pytest.raises(AppError) as excinfo:
        projects_service.mark_abnormal(
            db_session,
            row,
            reason="重复上报",
            permissions=frozenset({"project.manage"}),
            actor_user_id=actor_id,
        )
    assert excinfo.value.code == "STATE_CONFLICT"


def test_state_machine_exposes_no_way_back_from_terminal_states():
    assert GATE_ACTIONS["已归档"] == ()
    assert GATE_ACTIONS["已终止"] == ()
    for status in PROJECT_STATUSES:
        assert is_terminal(status) is (status in {"已归档", "已终止"})
    assert resume_target(None) == "生产中"
    assert resume_target("后期制作中") == "后期制作中"
    assert resume_target("已归档") == "已归档"
