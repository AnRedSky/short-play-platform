"""嵌入式能力：设置中心必须能把它列为可配置的默认模型分类。"""

from app.domains.generation.service import resolve_capability
from app.infrastructure.providers.base import Capability


def test_embedding_is_its_own_capability() -> None:
    assert resolve_capability("embedding") is Capability.EMBEDDING
    assert Capability.EMBEDDING != Capability.TEXT_GENERATION


def test_capability_dictionary_exposes_embedding_as_integrated(client, admin) -> None:
    response = client.get("/api/v1/capabilities", headers=admin["headers"])
    assert response.status_code == 200, response.text
    rows = {row["code"]: row for row in response.json()["data"]}
    assert rows["embedding"]["cap"] == "嵌入式"
    assert rows["embedding"]["implemented"] is True
    assert rows["embedding"]["io"] == "文本 → 向量"
