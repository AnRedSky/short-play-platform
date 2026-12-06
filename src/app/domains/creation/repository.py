"""Creation data access: episodes, stories, scripts, assets, storyboards, shots."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import String, func, select, text
from sqlalchemy.orm import Session

from app.domains.creation.models import (
    Character,
    CharacterVersion,
    CreativeBrief,
    CreativePlan,
    Episode,
    ProductionScene,
    Prop,
    PropVersion,
    SceneVersion,
    Script,
    ScriptBlock,
    ScriptDialogue,
    ScriptReview,
    ScriptScene,
    ScriptVersion,
    Shot,
    ShotContract,
    Story,
    StoryBible,
    Storyboard,
    StoryboardUnfreezeRequest,
)
from app.domains.generation.models import GenerationTask, UsageRecord


def add_row(db: Session, row: object) -> object:
    """Persist one row (the caller owns the transaction)."""
    db.add(row)
    db.flush()
    return row


def get_episode(db: Session, episode_id: UUID) -> Episode | None:
    return db.get(Episode, episode_id)


def get_story(db: Session, story_id: UUID) -> Story | None:
    return db.get(Story, story_id)


def get_story_bible(db: Session, bible_id: UUID) -> StoryBible | None:
    return db.get(StoryBible, bible_id)


def get_script(db: Session, script_id: UUID) -> Script | None:
    return db.get(Script, script_id)


def get_script_version(db: Session, version_id: UUID) -> ScriptVersion | None:
    return db.get(ScriptVersion, version_id)


def get_script_scene(db: Session, scene_id: UUID) -> ScriptScene | None:
    return db.get(ScriptScene, scene_id)


def get_dialogue(db: Session, dialogue_id: UUID) -> ScriptDialogue | None:
    return db.get(ScriptDialogue, dialogue_id)


def get_character(db: Session, character_id: UUID) -> Character | None:
    return db.get(Character, character_id)


def get_production_scene(db: Session, scene_id: UUID) -> ProductionScene | None:
    return db.get(ProductionScene, scene_id)


def get_prop(db: Session, prop_id: UUID) -> Prop | None:
    return db.get(Prop, prop_id)


def get_storyboard(db: Session, storyboard_id: UUID) -> Storyboard | None:
    return db.get(Storyboard, storyboard_id)


def get_shot(db: Session, shot_id: UUID) -> Shot | None:
    return db.get(Shot, shot_id)


def get_shot_contract(db: Session, contract_id: UUID) -> ShotContract | None:
    return db.get(ShotContract, contract_id)


def list_episodes(
    db: Session, project_id: UUID, *, offset: int = 0, limit: int | None = None
) -> list[Episode]:
    query = (
        select(Episode)
        .where(Episode.project_id == project_id)
        .order_by(Episode.episode_number)
        .offset(offset)
    )
    if limit is not None:
        query = query.limit(limit)
    return list(db.scalars(query).all())


def scene_counts_by_episode(db: Session, project_id: UUID) -> list[tuple[UUID, int, int]]:
    """每集按剧本版本统计场次条数，返回（集标识、剧本版本号、场次数）。

    剧本可能改过多版，版本号交给服务层挑最新，避免把历史版本的场次一起算进去。
    """
    rows = db.execute(
        select(Script.episode_id, ScriptVersion.version_number, func.count(ScriptScene.id))
        .join(Episode, Episode.id == Script.episode_id)
        .join(ScriptVersion, ScriptVersion.script_id == Script.id)
        .outerjoin(ScriptScene, ScriptScene.script_version_id == ScriptVersion.id)
        .where(Episode.project_id == project_id)
        .group_by(Script.episode_id, ScriptVersion.version_number)
    ).all()
    return [(row[0], int(row[1]), int(row[2])) for row in rows]


def block_counts_by_episode(db: Session, project_id: UUID) -> list[tuple[UUID, int, int]]:
    """每集按剧本版本统计内容块条数，返回（集标识、剧本版本号、内容块数）。

    场次数与内容块数分开取：有场次却没有内容块的空壳集，定稿前要能单独指出来。
    """
    rows = db.execute(
        select(Script.episode_id, ScriptVersion.version_number, func.count(ScriptBlock.id))
        .join(Episode, Episode.id == Script.episode_id)
        .join(ScriptVersion, ScriptVersion.script_id == Script.id)
        .outerjoin(ScriptBlock, ScriptBlock.script_version_id == ScriptVersion.id)
        .where(Episode.project_id == project_id)
        .group_by(Script.episode_id, ScriptVersion.version_number)
    ).all()
    return [(row[0], int(row[1]), int(row[2])) for row in rows]


def shot_counts_by_episode(db: Session, project_id: UUID) -> list[tuple[UUID, int, int]]:
    """每集按分镜版本统计镜头条数，返回（集标识、分镜版本号、镜头数）。"""
    rows = db.execute(
        select(Storyboard.episode_id, Storyboard.version_number, func.count(Shot.id))
        .join(Episode, Episode.id == Storyboard.episode_id)
        .outerjoin(Shot, Shot.storyboard_id == Storyboard.id)
        .where(Episode.project_id == project_id)
        .group_by(Storyboard.episode_id, Storyboard.version_number)
    ).all()
    return [(row[0], int(row[1]), int(row[2])) for row in rows]


def list_stories(db: Session, project_id: UUID) -> list[Story]:
    statement = select(Story).where(Story.project_id == project_id).order_by(Story.created_at)
    return list(db.scalars(statement).all())


def list_story_bibles(db: Session, project_id: UUID) -> list[StoryBible]:
    return list(
        db.scalars(
            select(StoryBible)
            .where(StoryBible.project_id == project_id)
            .order_by(StoryBible.version_number.desc())
        ).all()
    )


def list_script_versions(db: Session, script_id: UUID) -> list[ScriptVersion]:
    return list(
        db.scalars(
            select(ScriptVersion)
            .where(ScriptVersion.script_id == script_id)
            .order_by(ScriptVersion.version_number)
        ).all()
    )


def list_script_scenes(db: Session, version_id: UUID) -> list[ScriptScene]:
    return list(
        db.scalars(
            select(ScriptScene)
            .where(ScriptScene.script_version_id == version_id)
            .order_by(ScriptScene.scene_number)
        ).all()
    )


def list_script_scenes_by_ids(db: Session, scene_ids: set[UUID]) -> list[ScriptScene]:
    """按编号集合取场次（可能跨多个版本），供正文段落归属与审核清单核对。"""
    if not scene_ids:
        return []
    return list(db.scalars(select(ScriptScene).where(ScriptScene.id.in_(scene_ids))).all())


def list_dialogues_for_scenes(db: Session, scene_ids: list[UUID]) -> list[ScriptDialogue]:
    """批量取多条场次下的对白，供审核前清单一次算完，避免逐场查询。"""
    if not scene_ids:
        return []
    return list(
        db.scalars(
            select(ScriptDialogue)
            .where(ScriptDialogue.script_scene_id.in_(scene_ids))
            .order_by(ScriptDialogue.script_scene_id, ScriptDialogue.order_number)
        ).all()
    )


def list_project_assets(db: Session, model: type, project_id: UUID) -> list:
    return list(
        db.scalars(select(model).where(model.project_id == project_id).order_by(model.name)).all()
    )


def list_character_versions(db: Session, character_id: UUID) -> list[CharacterVersion]:
    return list(
        db.scalars(
            select(CharacterVersion)
            .where(CharacterVersion.character_id == character_id)
            .order_by(CharacterVersion.version_number)
        ).all()
    )


def next_scene_code(db: Session) -> str:
    value = db.execute(text("SELECT nextval('scene_code_seq')")).scalar_one()
    return f"SC-{int(value):04d}"


def list_project_storyboards(
    db: Session, project_id: UUID
) -> list[tuple[Storyboard, Episode]]:
    rows = db.execute(
        select(Storyboard, Episode)
        .join(Episode, Episode.id == Storyboard.episode_id)
        .where(Episode.project_id == project_id)
        .order_by(Episode.episode_number.asc(), Storyboard.version_number.desc())
    ).all()
    return [(storyboard, episode) for storyboard, episode in rows]


def get_unfreeze_request(
    db: Session, request_id: UUID
) -> StoryboardUnfreezeRequest | None:
    return db.get(StoryboardUnfreezeRequest, request_id)


def latest_unfreeze_requests(
    db: Session, storyboard_ids: list[UUID]
) -> dict[UUID, StoryboardUnfreezeRequest]:
    """每个计划版本取最近一条解冻申请，供计划行展示审批状态。"""
    if not storyboard_ids:
        return {}
    rows = db.scalars(
        select(StoryboardUnfreezeRequest)
        .where(StoryboardUnfreezeRequest.storyboard_id.in_(storyboard_ids))
        .order_by(StoryboardUnfreezeRequest.created_at)
    ).all()
    latest: dict[UUID, StoryboardUnfreezeRequest] = {}
    for request in rows:
        latest[request.storyboard_id] = request
    return latest


def pending_unfreeze_request(
    db: Session, storyboard_id: UUID
) -> StoryboardUnfreezeRequest | None:
    return db.scalars(
        select(StoryboardUnfreezeRequest).where(
            StoryboardUnfreezeRequest.storyboard_id == storyboard_id,
            StoryboardUnfreezeRequest.status == "待审批",
        )
    ).first()


def latest_storyboard(db: Session, episode_id: UUID) -> Storyboard | None:
    """取该集最新一版分镜：聚合读取只认最新版，旧版只留在历史里。"""
    return db.scalars(
        select(Storyboard)
        .where(Storyboard.episode_id == episode_id)
        .order_by(Storyboard.version_number.desc())
        .limit(1)
    ).first()


def get_episode_by_number(
    db: Session, project_id: UUID, episode_number: int
) -> Episode | None:
    return db.scalars(
        select(Episode).where(
            Episode.project_id == project_id,
            Episode.episode_number == episode_number,
        )
    ).first()


def previous_storyboard(db: Session, episode_id: UUID, version_number: int) -> Storyboard | None:
    """同集里版本号小于当前值的最近一版，用于补齐契约时借用上一版载荷。"""
    return db.scalars(
        select(Storyboard)
        .where(
            Storyboard.episode_id == episode_id,
            Storyboard.version_number < version_number,
        )
        .order_by(Storyboard.version_number.desc())
        .limit(1)
    ).first()


def storyboard_shot_stats(
    db: Session, storyboard_ids: list[UUID]
) -> dict[UUID, tuple[int, int]]:
    """每个分镜的镜头数与已建契约镜头数。"""
    if not storyboard_ids:
        return {}
    rows = db.execute(
        select(
            Shot.storyboard_id,
            func.count(Shot.id),
            func.count(func.distinct(ShotContract.shot_id)),
        )
        .outerjoin(ShotContract, ShotContract.shot_id == Shot.id)
        .where(Shot.storyboard_id.in_(storyboard_ids))
        .group_by(Shot.storyboard_id)
    ).all()
    stats: dict[UUID, tuple[int, int]] = {}
    for storyboard_id, shots, contracted in rows:
        stats[storyboard_id] = (int(shots or 0), int(contracted or 0))
    return stats


def latest_contracts_by_shot(db: Session, shot_ids: list[UUID]) -> dict[UUID, ShotContract]:
    """每个镜头取版本号最大的一份契约，供派生新计划版本时复制。"""
    if not shot_ids:
        return {}
    rows = db.scalars(
        select(ShotContract)
        .where(ShotContract.shot_id.in_(shot_ids))
        .order_by(ShotContract.shot_id, ShotContract.version_number)
    ).all()
    latest: dict[UUID, ShotContract] = {}
    for contract in rows:
        latest[contract.shot_id] = contract
    return latest


def missing_contract_shot_numbers(
    db: Session, storyboard_ids: list[UUID]
) -> dict[UUID, list[int]]:
    """按分镜列出还没有契约的镜头号，供计划页给出具体缺口。"""
    if not storyboard_ids:
        return {}
    rows = db.execute(
        select(Shot.storyboard_id, Shot.shot_number)
        .outerjoin(ShotContract, ShotContract.shot_id == Shot.id)
        .where(Shot.storyboard_id.in_(storyboard_ids), ShotContract.id.is_(None))
        .order_by(Shot.storyboard_id, Shot.shot_number)
    ).all()
    gaps: dict[UUID, list[int]] = {}
    for storyboard_id, shot_number in rows:
        gaps.setdefault(storyboard_id, []).append(int(shot_number))
    return gaps


def storyboard_costs(
    db: Session, project_id: UUID, storyboard_ids: list[UUID]
) -> dict[UUID, Decimal]:
    """按计划版本汇总已产生费用：任务载荷里的分镜标识联用量台账求和。"""
    if not storyboard_ids:
        return {}
    target = GenerationTask.request_payload["storyboard_id"].astext
    rows = db.execute(
        select(target, func.sum(UsageRecord.estimated_amount))
        .join(UsageRecord, UsageRecord.task_id == GenerationTask.id)
        .where(
            GenerationTask.project_id == project_id,
            target.in_([str(item) for item in storyboard_ids]),
        )
        .group_by(target)
    ).all()
    costs: dict[UUID, Decimal] = {}
    for storyboard_id, amount in rows:
        costs[UUID(storyboard_id)] = Decimal(amount or 0)
    return costs


def storyboard_task_counts(
    db: Session, storyboard_ids: list[UUID]
) -> dict[UUID, int]:
    """任务通过请求载荷里的镜头编号归属到分镜，任务表本身不存镜头列。"""
    if not storyboard_ids:
        return {}
    rows = db.execute(
        select(Shot.storyboard_id, func.count(func.distinct(GenerationTask.id)))
        .join(
            GenerationTask,
            GenerationTask.request_payload["shot_id"].astext == Shot.id.cast(String),
        )
        .where(Shot.storyboard_id.in_(storyboard_ids))
        .group_by(Shot.storyboard_id)
    ).all()
    return {storyboard_id: int(total or 0) for storyboard_id, total in rows}


def shot_ids_with_contracts(db: Session, shot_ids: list[UUID]) -> set[UUID]:
    if not shot_ids:
        return set()
    rows = db.scalars(
        select(ShotContract.shot_id).where(ShotContract.shot_id.in_(shot_ids)).distinct()
    ).all()
    return set(rows)


def latest_scene_versions(db: Session, scene_ids: list[UUID]) -> dict[UUID, int]:
    if not scene_ids:
        return {}
    rows = db.execute(
        select(SceneVersion.scene_id, func.max(SceneVersion.version_number))
        .where(SceneVersion.scene_id.in_(scene_ids))
        .group_by(SceneVersion.scene_id)
    ).all()
    return {scene_id: int(number) for scene_id, number in rows}


def list_scene_versions(db: Session, scene_id: UUID) -> list[SceneVersion]:
    return list(
        db.scalars(
            select(SceneVersion)
            .where(SceneVersion.scene_id == scene_id)
            .order_by(SceneVersion.version_number)
        ).all()
    )


def list_prop_versions(db: Session, prop_id: UUID) -> list[PropVersion]:
    return list(
        db.scalars(
            select(PropVersion)
            .where(PropVersion.prop_id == prop_id)
            .order_by(PropVersion.version_number)
        ).all()
    )


def latest_prop_versions(db: Session, prop_ids: list[UUID]) -> dict[UUID, PropVersion]:
    """每个道具取最新一版：台账只需要外观与版本号，不必回全部历史。"""
    if not prop_ids:
        return {}
    rows = db.execute(
        select(PropVersion.prop_id, func.max(PropVersion.version_number))
        .where(PropVersion.prop_id.in_(prop_ids))
        .group_by(PropVersion.prop_id)
    ).all()
    wanted = {(prop_id, int(number)) for prop_id, number in rows}
    versions = db.scalars(
        select(PropVersion).where(PropVersion.prop_id.in_(prop_ids))
    ).all()
    return {
        row.prop_id: row
        for row in versions
        if (row.prop_id, row.version_number) in wanted
    }


def list_shots(db: Session, storyboard_id: UUID) -> list[Shot]:
    return list(
        db.scalars(
            select(Shot).where(Shot.storyboard_id == storyboard_id).order_by(Shot.shot_number)
        ).all()
    )


def list_shot_contracts(db: Session, shot_id: UUID) -> list[ShotContract]:
    return list(
        db.scalars(
            select(ShotContract)
            .where(ShotContract.shot_id == shot_id)
            .order_by(ShotContract.version_number)
        ).all()
    )


def next_version_number(db: Session, model: type, owner_column, owner_id: UUID) -> int:
    current = db.scalar(select(func.max(model.version_number)).where(owner_column == owner_id))
    return int(current or 0) + 1


def episode_number_exists(db: Session, project_id: UUID, episode_number: int) -> bool:
    return (
        db.scalar(
            select(Episode.id).where(
                Episode.project_id == project_id, Episode.episode_number == episode_number
            )
        )
        is not None
    )


def shot_number_exists(db: Session, storyboard_id: UUID, shot_number: int) -> bool:
    return (
        db.scalar(
            select(Shot.id).where(
                Shot.storyboard_id == storyboard_id, Shot.shot_number == shot_number
            )
        )
        is not None
    )


def script_scene_number_exists(db: Session, version_id: UUID, scene_number: int) -> bool:
    return (
        db.scalar(
            select(ScriptScene.id).where(
                ScriptScene.script_version_id == version_id,
                ScriptScene.scene_number == scene_number,
            )
        )
        is not None
    )


def dialogue_order_exists(db: Session, scene_id: UUID, order_number: int) -> bool:
    return (
        db.scalar(
            select(ScriptDialogue.id).where(
                ScriptDialogue.script_scene_id == scene_id,
                ScriptDialogue.order_number == order_number,
            )
        )
        is not None
    )


def storyboard_version_exists(db: Session, episode_id: UUID, version_number: int) -> bool:
    return (
        db.scalar(
            select(Storyboard.id).where(
                Storyboard.episode_id == episode_id,
                Storyboard.version_number == version_number,
            )
        )
        is not None
    )


def project_asset_name_exists(db: Session, model: type, project_id: UUID, name: str) -> bool:
    return (
        db.scalar(select(model.id).where(model.project_id == project_id, model.name == name))
        is not None
    )


def get_script_review(db: Session, version_id: UUID) -> ScriptReview | None:
    return db.scalar(
        select(ScriptReview).where(ScriptReview.script_version_id == version_id)
    )


def list_script_reviews(db: Session, script_id: UUID) -> list[ScriptReview]:
    return list(
        db.scalars(
            select(ScriptReview)
            .where(ScriptReview.script_id == script_id)
            .order_by(ScriptReview.created_at.desc())
        ).all()
    )


def count_rows(db: Session, model: type, project_id: UUID) -> int:
    """项目内计数，用于生成可读业务编号。"""
    statement = select(func.count()).select_from(model).where(model.project_id == project_id)
    return int(db.scalar(statement) or 0)


def get_brief_by_code(db: Session, code: str) -> CreativeBrief | None:
    return db.scalar(select(CreativeBrief).where(CreativeBrief.code == code))


def latest_brief(db: Session, project_id: UUID) -> CreativeBrief | None:
    return db.scalar(
        select(CreativeBrief)
        .where(CreativeBrief.project_id == project_id)
        .order_by(CreativeBrief.created_at.desc())
        .limit(1)
    )


def get_plan_by_code(db: Session, code: str) -> CreativePlan | None:
    return db.scalar(select(CreativePlan).where(CreativePlan.code == code))


def list_plans(db: Session, project_id: UUID) -> list[CreativePlan]:
    """项目内创意方案，按编号升序保证页面展示顺序稳定。"""
    return list(
        db.scalars(
            select(CreativePlan)
            .where(CreativePlan.project_id == project_id)
            .order_by(CreativePlan.code)
        ).all()
    )


def list_scripts_in_project(db: Session, project_id: UUID) -> list[Script]:
    return list(
        db.scalars(
            select(Script)
            .join(Episode, Episode.id == Script.episode_id)
            .where(Episode.project_id == project_id)
            .order_by(Episode.episode_number, Script.created_at)
        ).all()
    )


def list_script_blocks(db: Session, version_id: UUID) -> list[ScriptBlock]:
    """一版正文的全部段落，按版本内编号升序，页面与导出共用这一顺序。"""
    return list(
        db.scalars(
            select(ScriptBlock)
            .where(ScriptBlock.script_version_id == version_id)
            .order_by(ScriptBlock.block_number)
        ).all()
    )


def latest_script_of_episode(db: Session, episode_id: UUID) -> Script | None:
    """一集可能有多份剧本（补写、返工），正文保存认最近创建的那一份。"""
    return db.scalar(
        select(Script)
        .where(Script.episode_id == episode_id)
        .order_by(Script.created_at.desc())
        .limit(1)
    )


def latest_script_version(db: Session, script_id: UUID) -> ScriptVersion | None:
    return db.scalar(
        select(ScriptVersion)
        .where(ScriptVersion.script_id == script_id)
        .order_by(ScriptVersion.version_number.desc())
        .limit(1)
    )
