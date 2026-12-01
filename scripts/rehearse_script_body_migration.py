"""剧本正文段落迁移的副本库演练：搬迁前后逐段对账，并验证可重复执行。

用法::

    python scripts/rehearse_script_body_migration.py \
        --database-url postgresql+psycopg://user:pass@host:port/short_play_rehearsal

脚本只在库名以 ``rehearsal`` 结尾时执行，避免误碰业务库。流程为：迁到段落表之前的版本、
写入一版存量正文（场次概述 + 对白，含空概述与纯文本原文）、迁到最新版本、把库里的段落
与整理口径逐段比对、回退再迁一次确认结果稳定。
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app.domains.creation.script_body import legacy_block_rows  # noqa: E402

BASE_REVISION = "0038_audio_file_fields"

ORGANIZATION_ID = "11111111-1111-4111-8111-111111111111"
PROJECT_ID = "22222222-2222-4222-8222-222222222222"
EPISODE_ID = "33333333-3333-4333-8333-333333333333"
SCRIPT_ID = "44444444-4444-4444-8444-444444444444"
VERSION_ID = "55555555-5555-4555-8555-555555555555"
SCENE_ONE_ID = "66666666-6666-4666-8666-666666666666"
SCENE_TWO_ID = "77777777-7777-4777-8777-777777777777"

# 存量纯文本原文：迁移不猜测切分，原样留在版本行上作为历史快照。
FIRST_SCENE_TEXT = "第一场 旧书店 夜 内\n林夏：还有别的版本吗？"

SCENES = [
    {
        "id": SCENE_ONE_ID,
        "scene_number": 1,
        "location": "旧书店",
        "time_of_day": "雨夜",
        "summary": "雨夜，林夏冲进旧书店，店里只剩最后一本旧书。",
    },
    {"id": SCENE_TWO_ID, "scene_number": 2, "location": "街口", "time_of_day": "夜", "summary": ""},
]

DIALOGUES = [
    {
        "script_scene_id": SCENE_ONE_ID,
        "order_number": 1,
        "character_name": "林夏",
        "content": "还有别的版本吗？",
    },
    {
        "script_scene_id": SCENE_ONE_ID,
        "order_number": 2,
        "character_name": "店主",
        "content": "最后一本，再不买就没了。",
    },
    {
        "script_scene_id": SCENE_TWO_ID,
        "order_number": 1,
        "character_name": "林夏",
        "content": "我买了。",
    },
]

SEED_STATEMENTS = [
    (
        "INSERT INTO organizations (id, name, slug, is_active, created_at, updated_at) "
        "VALUES (:org, '演练组织', 'rehearsal-org', true, now(), now())",
        {"org": ORGANIZATION_ID},
    ),
    (
        "INSERT INTO projects (id, organization_id, code, title, summary, status, genre, "
        "audience, episodes, duration, ratio, language, style, constraints, budget, actual, "
        "estimated, done_episodes, delivered_episodes, quality, script_version, "
        "timeline_version, created_at, updated_at) "
        "VALUES (:project, :org, 'RB-001', '演练项目', '', '草稿', '', '', 1, '', '', '', '', "
        "'', 0, 0, 0, 0, 0, '', '', '', now(), now())",
        {"project": PROJECT_ID, "org": ORGANIZATION_ID},
    ),
    (
        "INSERT INTO episodes (id, project_id, episode_number, title, synopsis, status, "
        "created_at, updated_at) "
        "VALUES (:episode, :project, 1, '第一集', '', 'draft', now(), now())",
        {"episode": EPISODE_ID, "project": PROJECT_ID},
    ),
    (
        "INSERT INTO scripts (id, episode_id, title, status, created_at, updated_at) "
        "VALUES (:script, :episode, '第一集正片', 'draft', now(), now())",
        {"script": SCRIPT_ID, "episode": EPISODE_ID},
    ),
    (
        "INSERT INTO script_versions (id, script_id, version_number, content, status, "
        "created_at, updated_at) "
        "VALUES (:version, :script, 1, :content, 'draft', now(), now())",
        {"version": VERSION_ID, "script": SCRIPT_ID, "content": FIRST_SCENE_TEXT},
    ),
]

READ_BLOCKS_SQL = text(
    "SELECT block_number, block_type, speaker, content, script_scene_id::text AS scene_id "
    "FROM script_blocks WHERE script_version_id = :version ORDER BY block_number"
)


def _run_alembic(database_url: str, *args: str) -> None:
    environment = {**os.environ, "DATABASE_URL": database_url}
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", *args],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"alembic {' '.join(args)} 失败：\n{result.stdout}\n{result.stderr}")


def _seed(connection) -> None:
    for statement, params in SEED_STATEMENTS:
        connection.execute(text(statement), params)
    for scene in SCENES:
        connection.execute(
            text(
                "INSERT INTO script_scenes (id, script_version_id, scene_number, location, "
                "time_of_day, summary, created_at, updated_at) "
                "VALUES (:id, :version, :number, :location, :time_of_day, :summary, now(), now())"
            ),
            {
                "id": scene["id"],
                "version": VERSION_ID,
                "number": scene["scene_number"],
                "location": scene["location"],
                "time_of_day": scene["time_of_day"],
                "summary": scene["summary"],
            },
        )
    for dialogue in DIALOGUES:
        connection.execute(
            text(
                "INSERT INTO script_dialogues (id, script_scene_id, order_number, "
                "character_name, content, created_at, updated_at) "
                "VALUES (gen_random_uuid(), :scene, :order_number, :character_name, :content, "
                "now(), now())"
            ),
            {
                "scene": dialogue["script_scene_id"],
                "order_number": dialogue["order_number"],
                "character_name": dialogue["character_name"],
                "content": dialogue["content"],
            },
        )


def _actual_blocks(connection) -> list[dict]:
    rows = connection.execute(READ_BLOCKS_SQL, {"version": VERSION_ID}).mappings().all()
    return [dict(row) for row in rows]


def _expected_blocks() -> list[dict]:
    rows = legacy_block_rows(SCENES, DIALOGUES)
    return [
        {
            "block_number": row["block_number"],
            "block_type": row["block_type"],
            "speaker": row["speaker"],
            "content": row["content"],
            "scene_id": row["script_scene_id"],
        }
        for row in rows
    ]


def _compare(expected: list[dict], actual: list[dict]) -> bool:
    if expected == actual:
        return True
    print("逐段比对不一致：")
    for index in range(max(len(expected), len(actual))):
        left = expected[index] if index < len(expected) else "（无）"
        right = actual[index] if index < len(actual) else "（无）"
        mark = "一致" if left == right else "不一致"
        print(f"  [{index + 1}] {mark} 期望 {left} 实际 {right}")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="剧本正文段落迁移副本库演练")
    parser.add_argument("--database-url", required=True, help="副本库连接串，库名须含 rehearsal")
    args = parser.parse_args()

    database_name = make_url(args.database_url).database or ""
    if not database_name.endswith("rehearsal"):
        print(f"拒绝执行：{database_name!r} 不是副本库（库名须以 rehearsal 结尾）")
        return 2

    engine = create_engine(args.database_url, pool_pre_ping=True)
    _run_alembic(args.database_url, "upgrade", BASE_REVISION)
    # 上一次演练可能已把副本库迁到最新版本：先退回落库前的版本，保证本次搬迁真的执行。
    _run_alembic(args.database_url, "downgrade", BASE_REVISION)
    with engine.begin() as connection:
        # 允许在同一个副本库反复演练：先清掉上一次的演练数据（组织级联到正文）。
        connection.execute(
            text("DELETE FROM organizations WHERE id = :org"), {"org": ORGANIZATION_ID}
        )
        _seed(connection)
    print(f"已在副本库写入一版存量正文：{len(SCENES)} 场、{len(DIALOGUES)} 条对白")

    _run_alembic(args.database_url, "upgrade", "head")
    with engine.connect() as connection:
        first_pass = _actual_blocks(connection)
    expected = _expected_blocks()
    if not _compare(expected, first_pass):
        return 1
    print(f"首次搬迁逐段一致：共 {len(first_pass)} 段")

    _run_alembic(args.database_url, "downgrade", BASE_REVISION)
    with engine.connect() as connection:
        leftover = connection.execute(
            text("SELECT to_regclass('public.script_blocks') IS NOT NULL")
        ).scalar()
        legacy_counts = connection.execute(
            text(
                "SELECT (SELECT count(*) FROM script_scenes WHERE script_version_id = :version), "
                "(SELECT count(*) FROM script_dialogues d JOIN script_scenes sc "
                "ON sc.id = d.script_scene_id WHERE sc.script_version_id = :version), "
                "(SELECT count(*) FROM script_versions WHERE id = :version)"
            ),
            {"version": VERSION_ID},
        ).one()
    if leftover:
        print("回退后段落表仍然存在")
        return 1
    if tuple(int(value) for value in legacy_counts) != (len(SCENES), len(DIALOGUES), 1):
        print(f"回退后旧结构数据不完整：{tuple(legacy_counts)}")
        return 1
    print("回退后段落表已移除，旧结构（场次、对白、原文）完整保留")

    _run_alembic(args.database_url, "upgrade", "head")
    with engine.connect() as connection:
        second_pass = _actual_blocks(connection)
    if second_pass != first_pass:
        print("重复搬迁结果不稳定：两次搬迁段落不一致")
        return 1
    print("重复搬迁结果一致：搬迁可重复执行")

    for row in second_pass:
        print(
            f"  第 {row['block_number']} 段 {row['block_type']} "
            f"{row['speaker'] or '—'}：{row['content']}"
        )
    engine.dispose()
    print("副本库演练通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
