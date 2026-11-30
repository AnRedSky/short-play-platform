"""B-35 验收：权利与授权台账的真实读写口径。"""

import uuid
from datetime import date, timedelta


def _project(client, admin) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={"code": f"rt-{uuid.uuid4().hex[:6]}", "name": "Rights Pilot", "budget": 1000},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _right(client, admin, project, **overrides):
    body = {
        "project": project["id"],
        "subject": "AI 生成形象 · 顾沉",
        "kind": "生成内容",
        "owner": "平台生成",
        "proof": "模型商用条款 M-2026-11",
        "scope_note": "短剧正片 · 全渠道",
    }
    body.update(overrides)
    return client.post("/api/v1/rights", headers=admin["headers"], json=body)


def test_right_is_recorded_with_code_and_listed_by_project(client, admin) -> None:
    project = _project(client, admin)
    created = _right(client, admin, project)
    assert created.status_code == 201, created.text
    record = created.json()["data"]
    assert record["code"].startswith("RT-")
    assert record["project_code"] == project["id"]
    assert record["status"] == "有效"
    assert record["commercial"] == "可商用"

    listed = client.get(
        f"/api/v1/rights?project={project['id']}", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in listed["data"]] == [record["code"]]
    assert listed["meta"]["total"] == 1

    searched = client.get(
        f"/api/v1/rights?q={record['code']}", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in searched["data"]] == [record["code"]]


def test_duplicate_subject_in_project_is_rejected(client, admin) -> None:
    project = _project(client, admin)
    assert _right(client, admin, project).status_code == 201
    duplicate = _right(client, admin, project, owner="其他人")
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "right_record_exists"


def test_expired_since_date_is_reflected_and_filterable(client, admin) -> None:
    project = _project(client, admin)
    past = (date.today() - timedelta(days=3)).isoformat()
    expired = _right(client, admin, project, subject="真人肖像 · 陈默", expires_on=past)
    assert expired.status_code == 201, expired.text
    assert expired.json()["data"]["status"] == "已过期"

    valid = _right(
        client, admin, project, subject="改编权 · 原著", kind="改编权", owner="版权方"
    )
    assert valid.json()["data"]["status"] == "有效"

    expired_rows = client.get(
        f"/api/v1/rights?project={project['id']}&status=已过期", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in expired_rows["data"]] == [expired.json()["data"]["code"]]

    valid_rows = client.get(
        f"/api/v1/rights?project={project['id']}&status=有效", headers=admin["headers"]
    ).json()
    assert [row["code"] for row in valid_rows["data"]] == [valid.json()["data"]["code"]]


def test_unknown_project_and_invalid_kind_are_refused(client, admin) -> None:
    unknown = _right(client, admin, {"id": "SP-404404"})
    assert unknown.status_code == 404

    project = _project(client, admin)
    invalid = _right(client, admin, project, kind="拿不准的类型")
    assert invalid.status_code == 422
