"""S5·DLV-13 验收：交付包追溯索引可逐集展开到剧本、计划、时间线与报告。"""

import subprocess
import uuid

from sqlalchemy import delete

from app.domains.delivery.models import EpisodeOutput
from app.domains.projects.models import Project
from app.infrastructure.media import MediaBinaries


def _project(client, admin, db_session, episodes: int = 1) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=admin["headers"],
        json={
            "code": f"trc-{uuid.uuid4().hex[:6]}",
            "name": "追溯索引试点",
            "episodes": episodes,
            "ratio": "9:16",
            "duration": "90 秒",
        },
    )
    assert response.status_code == 201, response.text
    project = response.json()["data"]
    _set_status(db_session, project["record_id"], "后期制作中")
    return project


def _set_status(db_session, project_id: str, status: str) -> None:
    row = db_session.get(Project, uuid.UUID(project_id))
    row.status = status
    db_session.commit()


def _video(tmp_path, name: str) -> bytes:
    target = tmp_path / name
    subprocess.run(  # noqa: S603 - fixed binary, no shell
        [
            MediaBinaries().require_ffmpeg(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=purple:s=160x90",
            "-t",
            "1",
            "-r",
            "25",
            "-pix_fmt",
            "yuv420p",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target.read_bytes()


def _episode(client, admin, project_id: str) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/episodes",
        headers=admin["headers"],
        json={"episode_number": 1, "title": "第 1 集"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _script(client, admin, episode_id: str) -> str:
    script = client.post(
        f"/api/v1/episodes/{episode_id}/scripts",
        headers=admin["headers"],
        json={"title": "第 1 集正文"},
    )
    assert script.status_code == 201, script.text
    script_id = script.json()["data"]["id"]
    version = client.post(
        f"/api/v1/scripts/{script_id}/versions",
        headers=admin["headers"],
        json={"content": "雨夜，邮局柜台前递出一封没有寄件人的信。"},
    )
    assert version.status_code == 201, version.text
    return script_id


def _storyboard(client, admin, episode_id: str) -> str:
    board = client.post(
        f"/api/v1/episodes/{episode_id}/storyboards",
        headers=admin["headers"],
        json={"version_number": 1},
    )
    assert board.status_code == 201, board.text
    storyboard_id = board.json()["data"]["id"]
    shot = client.post(
        f"/api/v1/storyboards/{storyboard_id}/shots",
        headers=admin["headers"],
        json={
            "shot_number": 1,
            "shot_size": "wide",
            "description": "雨夜邮局外景",
            "duration_seconds": 6,
        },
    )
    assert shot.status_code == 201, shot.text
    contract = client.post(
        f"/api/v1/shots/{shot.json()['data']['id']}/contracts",
        headers=admin["headers"],
        json={"payload": {"duration_seconds": 6, "camera": "static"}},
    )
    assert contract.status_code == 201, contract.text
    frozen = client.post(
        f"/api/v1/storyboards/{storyboard_id}/freeze", headers=admin["headers"]
    )
    assert frozen.status_code == 200, frozen.text
    return storyboard_id


def _timeline(client, admin, project_id: str, episode: int = 1) -> str:
    response = client.post(
        f"/api/v1/projects/{project_id}/timelines",
        headers=admin["headers"],
        json={
            "episode_number": episode,
            "timebase": 25,
            "duration_ms": 90000,
            "tracks": [{"name": "V1", "items": [{"label": f"E{episode}-S01", "w": 30}]}],
        },
    )
    assert response.status_code == 201, response.text
    timeline_id = response.json()["data"]["record_id"]
    frozen = client.post(f"/api/v1/timelines/{timeline_id}/freeze", headers=admin["headers"])
    assert frozen.status_code == 200, frozen.text
    return timeline_id


def _output(client, admin, project_id: str, tmp_path, episode: int = 1) -> dict:
    name = f"EP{episode}.mp4"
    upload = client.post(
        f"/api/v1/projects/{project_id}/assets",
        headers=admin["headers"],
        files={"file": (name, _video(tmp_path, name), "video/mp4")},
        data={"title": name, "episode_number": str(episode)},
    )
    assert upload.status_code == 201, upload.text
    timelines = client.get(f"/api/v1/projects/{project_id}/timelines", headers=admin["headers"])
    frozen = next(
        row
        for row in timelines.json()["data"]
        if row["ep"] == episode and row["status"] == "已冻结"
    )
    created = client.post(
        f"/api/v1/projects/{project_id}/episodes/{episode}/outputs",
        headers=admin["headers"],
        json={"timeline_version_id": frozen["record_id"], "asset_id": upload.json()["data"]["id"]},
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]


def _through_review(client, admin, db_session, project_id: str) -> None:
    _set_status(db_session, project_id, "质量检测中")
    report = client.post(
        f"/api/v1/projects/{project_id}/quality/runs",
        headers=admin["headers"],
        json={"level": "整剧级", "version": "SERIES v1", "object": "整剧"},
    )
    assert report.status_code == 201, report.text
    transition = client.post(
        f"/api/v1/projects/{project_id}/transitions",
        headers=admin["headers"],
        json={"action": "passQc"},
    )
    assert transition.status_code == 200, transition.text
    review = client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=admin["headers"],
        json={"result": "通过", "note": "交付前终审"},
    )
    assert review.status_code == 201, review.text


def _built(client, admin, db_session, tmp_path) -> dict:
    project = _project(client, admin, db_session)
    project_id = project["record_id"]
    episode_id = _episode(client, admin, project_id)
    script_id = _script(client, admin, episode_id)
    storyboard_id = _storyboard(client, admin, episode_id)
    timeline_id = _timeline(client, admin, project_id)
    _output(client, admin, project_id, tmp_path)
    _through_review(client, admin, db_session, project_id)
    return {
        "project": project_id,
        "code": project["id"],
        "episode": episode_id,
        "script": script_id,
        "storyboard": storyboard_id,
        "timeline": timeline_id,
    }


def test_trace_walks_from_output_back_to_script(client, admin, db_session, tmp_path) -> None:
    data = _built(client, admin, db_session, tmp_path)
    response = client.get(
        f"/api/v1/projects/{data['project']}/delivery-trace", headers=admin["headers"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["meta"]["episodes"] == 1
    assert body["meta"]["complete"] == 1
    assert body["meta"]["incomplete"] == []
    row = body["data"][0]
    assert [step["step"] for step in row["steps"]] == [
        "成片",
        "时间线",
        "计划版本",
        "剧本版本",
        "质检报告",
        "终审",
    ]
    assert row["complete"] is True
    assert row["missing"] == []
    by_step = {step["step"]: step for step in row["steps"]}
    assert by_step["成片"]["label"] == f"EO-{data['code']}-E01"
    assert by_step["时间线"]["label"].startswith("TL-")
    assert by_step["计划版本"]["label"] == "V1"
    assert "1 个镜头、1 条契约" in by_step["计划版本"]["detail"]
    assert by_step["剧本版本"]["label"] == "V1"
    assert by_step["质检报告"]["ok"] is True
    assert "整剧质检" in by_step["质检报告"]["detail"]
    assert "结论 通过" in by_step["终审"]["detail"]


def test_package_trace_is_frozen_with_the_archive(client, admin, db_session, tmp_path) -> None:
    data = _built(client, admin, db_session, tmp_path)
    delivered = client.post(
        f"/api/v1/projects/{data['project']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert delivered.status_code == 201, delivered.text
    package = delivered.json()["data"]
    # 追溯索引随包冻结：包内清单直接能读到每集六环。
    assert package["manifest"]["trace"][0]["complete"] is True
    assert [step["step"] for step in package["manifest"]["trace"][0]["steps"]][0] == "成片"

    trace = client.get(f"/api/v1/deliveries/{package['id']}/trace", headers=admin["headers"])
    assert trace.status_code == 200, trace.text
    body = trace.json()
    assert body["meta"] == {"episodes": 1, "complete": 1, "incomplete": [], "drifted": []}
    row = body["data"][0]
    assert row["archived"]["file"] == "EP01.mp4"
    assert row["archived"]["checksum"] == package["manifest"]["items"][0]["checksum"]
    assert row["archived"]["source"] == "系统渲染"

    # 包冻结后剧本又换了一版：链上直接标出「已到 V2」，而不是只留旧指纹。
    version = client.post(
        f"/api/v1/scripts/{data['script']}/versions",
        headers=admin["headers"],
        json={"content": "改版：把信改成一张旧照片。"},
    )
    assert version.status_code == 201, version.text
    replayed = client.get(
        f"/api/v1/deliveries/{package['id']}/trace", headers=admin["headers"]
    ).json()
    script_step = replayed["data"][0]["steps"][3]
    assert script_step["step"] == "剧本版本"
    assert script_step["label"] == "V1"
    assert script_step["drifted"] is True
    assert "建版后当前已到 V2" in script_step["detail"]
    assert replayed["meta"]["drifted"] == [1]


def test_package_trace_names_the_episode_whose_output_is_gone(
    client, admin, db_session, tmp_path
) -> None:
    data = _built(client, admin, db_session, tmp_path)
    delivered = client.post(
        f"/api/v1/projects/{data['project']}/deliveries",
        headers=admin["headers"],
        json={"receiver": "企业内容库"},
    )
    assert delivered.status_code == 201, delivered.text
    package = delivered.json()["data"]

    # 成片台账被清掉（例如误删数据）：包内这一集仍要能展开，并点名断在哪一环。
    db_session.execute(delete(EpisodeOutput))
    db_session.commit()

    trace = client.get(f"/api/v1/deliveries/{package['id']}/trace", headers=admin["headers"])
    assert trace.status_code == 200, trace.text
    body = trace.json()
    assert body["meta"]["complete"] == 0
    assert body["meta"]["incomplete"] == [1]
    row = body["data"][0]
    assert row["complete"] is False
    assert row["missing"][0] == "包内成片"
    assert row["steps"][0]["detail"] == "这一集还没有成片，追溯链从这里断开"
    assert row["archived"]["file"] == "EP01.mp4"
