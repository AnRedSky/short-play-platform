"""RND-09 成本分摊：直接归集优先、项目级按权重分摊、尾差吸收与守恒校验。"""

from decimal import Decimal

from app.domains.costs.allocation import (
    BASIS_EVEN,
    EpisodeWeight,
    allocate,
    allocation_basis,
    basis_weights,
    labor_days,
)


def _weights() -> dict[int, EpisodeWeight]:
    return {
        1: EpisodeWeight(1, output_seconds=120.0, shot_seconds=120.0, shots=12),
        2: EpisodeWeight(2, output_seconds=60.0, shot_seconds=60.0, shots=6),
    }


def test_direct_records_go_to_their_episode_without_splitting():
    records = [
        {"capability": "video_generation", "amount": "38", "episode_number": 1},
        {"capability": "video_generation", "amount": "19", "shot_episode": 2},
        {"capability": "tts", "amount": "6", "episode_number": 2},
    ]
    data = allocate(records, _weights())
    episodes = {row["episode_number"]: row for row in data["episodes"]}
    assert episodes[1]["direct"] == Decimal("38.00")
    assert episodes[2]["direct"] == Decimal("25.00")
    assert episodes[1]["allocated"] == Decimal("0.00")
    assert data["totals"]["total"] == Decimal("63.00")
    assert data["reconciliation"]["ok"] is True


def test_project_level_amount_is_split_by_basis_and_totals_reconcile():
    records = [
        {"capability": "video_generation", "amount": "30"},
        {"capability": "image_generation", "amount": "9"},
    ]
    data = allocate(records, _weights())
    episodes = {row["episode_number"]: row for row in data["episodes"]}
    # 视频按镜头时长 120:60 摊成 20 比 10，出图按镜头数 12:6 摊成 6 比 3。
    assert episodes[1]["allocated"] == Decimal("26.00")
    assert episodes[2]["allocated"] == Decimal("13.00")
    assert data["totals"]["allocated"] == Decimal("39.00")
    assert data["totals"]["total"] == data["totals"]["bill"]
    assert data["reconciliation"]["ok"] is True
    bases = {row["capability"]: row["basis"] for row in data["capabilities"]}
    assert bases["video_generation"] == "镜头时长"
    assert bases["image_generation"] == "镜头数"


def test_episode_basis_falls_back_to_shot_seconds_when_output_missing():
    weights = {
        1: EpisodeWeight(1, output_seconds=0.0, shot_seconds=90.0, shots=9),
        2: EpisodeWeight(2, output_seconds=30.0, shot_seconds=30.0, shots=3),
    }
    values, note = basis_weights("集时长", weights)
    assert values == {1: 90.0, 2: 30.0}
    assert note == ""
    data = allocate([{"capability": "tts", "amount": "12"}], weights)
    episode_one = next(row for row in data["episodes"] if row["episode_number"] == 1)
    assert episode_one["allocated"] == Decimal("9.00")
    assert episode_one["cost_per_minute"] == Decimal("6.00")


def test_zero_weights_degrade_to_even_split_and_say_so():
    weights = {1: EpisodeWeight(1), 2: EpisodeWeight(2), 3: EpisodeWeight(3)}
    assert allocation_basis("unknown_capability") == BASIS_EVEN
    data = allocate([{"capability": "video_generation", "amount": "10"}], weights)
    rows = {row["episode_number"]: row for row in data["episodes"]}
    assert rows[1]["allocated"] == Decimal("3.33")
    assert rows[2]["allocated"] == Decimal("3.33")
    assert rows[3]["allocated"] == Decimal("3.34")
    assert data["totals"]["total"] == Decimal("10.00")
    assert any("按集均分" in note for note in data["reconciliation"]["basis_notes"])


def test_record_for_unknown_episode_is_treated_as_project_level():
    records = [{"capability": "video_generation", "amount": "20", "episode_number": 9}]
    data = allocate(records, _weights())
    assert data["totals"]["direct"] == Decimal("0.00")
    assert data["totals"]["allocated"] == Decimal("20.00")
    assert data["reconciliation"]["ok"] is True


def test_no_episodes_leaves_amount_unassigned_and_fails_reconciliation():
    data = allocate([{"capability": "tts", "amount": "5"}], {})
    assert data["totals"]["unassigned"] == Decimal("5.00")
    assert data["reconciliation"]["ok"] is False
    assert data["reconciliation"]["mismatched"][0]["capability"] == "tts"


def test_labor_days_follow_action_counts_and_sentence_quota():
    data = labor_days({"final_review": 2, "storyboard_lock": 3}, subtitle_sentences=600)
    days = {item["event"]: item["days"] for item in data["items"]}
    assert days["final_review"] == 1.0
    assert days["storyboard_lock"] == 0.9
    assert days["subtitle_proof"] == 2.0
    assert data["total_days"] == 3.9
    assert data["params"]["subtitle_sentences_per_day"] == 300.0
    assert "不替代工时填报" in data["note"]
    assert labor_days({})["total_days"] == 0.0
