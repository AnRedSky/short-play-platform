"""S7·AST-11 验收：跨项目检索、收藏与复用引用。

复用只建引用不复制文件，是本组的核心口径：这里既核对接口返回，也直接查库确认
素材行数与存储路径都没变，避免「复用」被实现成一次隐式复制。
"""

import uuid

from sqlalchemy import func, select

from app.domains.assets.models import MediaAsset
from app.domains.organizations.models import Organization
from app.domains.projects.models import Project


def _project(client, headers, name: str) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"code": f"xp-{uuid.uuid4().hex[:6]}", "title": name},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _asset(db_session, project_id: str, title: str, *, kind: str = "image") -> MediaAsset:
    asset = MediaAsset(
        project_id=uuid.UUID(project_id),
        code=f"AS-{uuid.uuid4().hex[:8].upper()}",
        kind=kind,
        title=title,
        storage_key=f"uploads/{uuid.uuid4().hex}.png",
        mime_type="image/png",
        checksum=uuid.uuid4().hex * 2,
        size_bytes=1024,
    )
    db_session.add(asset)
    db_session.commit()
    return asset


def test_search_spans_projects_and_filters_by_favorite(client, admin, db_session) -> None:
    first = _project(client, admin["headers"], "跨项目甲")
    second = _project(client, admin["headers"], "跨项目乙")
    dock = _asset(db_session, first["record_id"], "旧码头远景")
    _asset(db_session, second["record_id"], "室内近景")

    all_rows = client.get("/api/v1/assets/search", headers=admin["headers"])
    assert all_rows.status_code == 200, all_rows.text
    assert all_rows.json()["data"]["total"] == 2
    assert all_rows.json()["data"]["scope_project_count"] == 2

    hit = client.get("/api/v1/assets/search", params={"q": "码头"}, headers=admin["headers"])
    assert hit.status_code == 200, hit.text
    items = hit.json()["data"]["items"]
    assert [item["title"] for item in items] == ["旧码头远景"]
    # 跨项目结果必须带归属项目，页面才能分清素材出处。
    assert items[0]["owner_project"]["name"] == "跨项目甲"
    assert items[0]["reuse_count"] == 0

    favorite = client.post(
        f"/api/v1/assets/{dock.id}/favorite", headers=admin["headers"]
    )
    assert favorite.status_code == 201, favorite.text
    assert favorite.json()["data"]["favorited"] is True

    only_favorite = client.get(
        "/api/v1/assets/search", params={"favorites": "true"}, headers=admin["headers"]
    )
    assert only_favorite.json()["data"]["total"] == 1
    assert only_favorite.json()["data"]["items"][0]["favorited"] is True

    removed = client.delete(
        f"/api/v1/assets/{dock.id}/favorite", headers=admin["headers"]
    )
    assert removed.status_code == 200, removed.text
    after = client.get(
        "/api/v1/assets/search", params={"favorites": "true"}, headers=admin["headers"]
    )
    assert after.json()["data"]["total"] == 0


def test_search_never_leaks_other_organizations(client, admin, db_session) -> None:
    # 引导接口只允许首个用户，第二个组织直接落库：测的是可见范围，不是建组织流程。
    other_org = Organization(name="别家公司", slug=f"other-{uuid.uuid4().hex[:6]}")
    db_session.add(other_org)
    db_session.flush()
    other_project = Project(
        organization_id=other_org.id,
        code=f"other-{uuid.uuid4().hex[:6]}",
        title="别家项目",
    )
    db_session.add(other_project)
    db_session.flush()
    foreign_asset = _asset(db_session, str(other_project.id), "别家素材")

    mine = client.get("/api/v1/assets/search", headers=admin["headers"])
    assert mine.status_code == 200, mine.text
    assert all(
        item["owner_project"]["name"] != "别家项目" for item in mine.json()["data"]["items"]
    )

    peek = client.get(
        "/api/v1/assets/search",
        params={"project_id": str(other_project.id)},
        headers=admin["headers"],
    )
    assert peek.status_code == 404, peek.text

    target = _project(client, admin["headers"], "我的项目")
    reuse = client.post(
        f"/api/v1/projects/{target['record_id']}/asset-reuse",
        headers=admin["headers"],
        json={"asset_id": str(foreign_asset.id)},
    )
    # 看不见的素材也不能被复用：报「不存在」而不是「无权限」，不暴露别家数据。
    assert reuse.status_code == 404, reuse.text


def test_reuse_creates_reference_without_copying_the_file(client, admin, db_session) -> None:
    source = _project(client, admin["headers"], "复用源")
    target = _project(client, admin["headers"], "复用目标")
    asset = _asset(db_session, source["record_id"], "公用底图")
    before = int(db_session.scalar(select(func.count(MediaAsset.id))) or 0)

    first = client.post(
        f"/api/v1/projects/{target['record_id']}/asset-reuse",
        headers=admin["headers"],
        json={"asset_id": str(asset.id), "note": "第二季沿用"},
    )
    assert first.status_code == 201, first.text
    data = first.json()["data"]
    assert data["created"] is True
    assert data["reuse_count"] == 1

    # 素材行数不变、存储路径不变：复用不是复制。
    after = int(db_session.scalar(select(func.count(MediaAsset.id))) or 0)
    assert after == before
    db_session.refresh(asset)
    assert asset.storage_key.startswith("uploads/")

    # 目标项目默认列表不混入别家素材，只在复用清单里出现。
    listed = client.get(
        f"/api/v1/projects/{target['record_id']}/assets", headers=admin["headers"]
    )
    assert [row["title"] for row in listed.json()["data"]] == []
    reused = client.get(
        f"/api/v1/projects/{target['record_id']}/asset-reuse", headers=admin["headers"]
    )
    assert reused.status_code == 200, reused.text
    assert reused.json()["data"]["total"] == 1
    assert reused.json()["data"]["items"][0]["owner_project"]["name"] == "复用源"

    # 源素材的引用列表能看到被哪个项目复用。
    references = client.get(
        f"/api/v1/assets/{asset.id}/references", headers=admin["headers"]
    )
    labels = [row["object_label"] for row in references.json()["data"]["items"]]
    assert "被项目「复用目标」复用" in labels

    again = client.post(
        f"/api/v1/projects/{target['record_id']}/asset-reuse",
        headers=admin["headers"],
        json={"asset_id": str(asset.id)},
    )
    assert again.status_code == 201, again.text
    assert again.json()["data"]["created"] is False
    assert again.json()["data"]["reuse_count"] == 1


def test_reuse_rejects_own_asset_and_can_be_removed(client, admin, db_session) -> None:
    source = _project(client, admin["headers"], "同项目甲")
    target = _project(client, admin["headers"], "同项目乙")
    asset = _asset(db_session, source["record_id"], "自有素材")

    own = client.post(
        f"/api/v1/projects/{source['record_id']}/asset-reuse",
        headers=admin["headers"],
        json={"asset_id": str(asset.id)},
    )
    assert own.status_code == 400, own.text
    assert own.json()["error"]["code"] == "ASSET_REUSE_SELF"

    created = client.post(
        f"/api/v1/projects/{target['record_id']}/asset-reuse",
        headers=admin["headers"],
        json={"asset_id": str(asset.id)},
    )
    reference_id = created.json()["data"]["reference"]["id"]
    removed = client.delete(
        f"/api/v1/projects/{target['record_id']}/asset-reuse/{reference_id}",
        headers=admin["headers"],
    )
    assert removed.status_code == 200, removed.text

    left = client.get(
        f"/api/v1/projects/{target['record_id']}/asset-reuse", headers=admin["headers"]
    )
    assert left.json()["data"]["total"] == 0
    # 解除复用只删引用，源素材仍在。
    assert db_session.get(MediaAsset, asset.id) is not None
