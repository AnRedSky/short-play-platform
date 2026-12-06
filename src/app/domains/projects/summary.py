"""项目摘要与工作流聚合：概览页一次往返拿齐进度、阶段与可执行动作。"""

from typing import Any
from uuid import UUID

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.domains.assets.models import MediaAsset
from app.domains.creation.models import Character, CharacterVersion, CreativePlan, Episode
from app.domains.delivery.models import (
    DeliveryPackage,
    EpisodeOutput,
    FinalReview,
    TimelineVersion,
)
from app.domains.projects.models import Project
from app.domains.projects.service import serialize_project
from app.domains.projects.state_machine import (
    GATE_ACTIONS,
    PROJECT_STATUSES,
    STAGE_KEYS,
    STAGE_NAMES,
    STATUS_PHASE,
    allowed_actions,
    normalize_status,
    stage_index_of,
    stage_key_of,
    stage_name_of,
)
from app.domains.quality.models import QualityIssue, QualityReport

# 生产阶段链：key 与前端阶段条一致，页面据此渲染「已完成 / 当前 / 待开始」。
STAGE_PIPELINE: tuple[dict[str, str], ...] = (
    {
        "key": "script",
        "name": "剧本创作",
        "owner": "AI + 员工审核",
        "gate": "剧本审核通过并锁定",
        "out": "正式剧本版本",
    },
    {
        "key": "plan",
        "name": "导演规划",
        "owner": "AI",
        "gate": "镜头契约固化 + 资产就绪",
        "out": "镜头生产计划",
    },
    {
        "key": "video",
        "name": "视频生产",
        "owner": "AI",
        "gate": "镜头级质量通过",
        "out": "合格镜头素材",
    },
    {
        "key": "audio",
        "name": "音频字幕",
        "owner": "AI",
        "gate": "音频/字幕/口型校验",
        "out": "对白、音乐、字幕资产",
    },
    {
        "key": "post",
        "name": "后期合成",
        "owner": "AI",
        "gate": "播放完整性检查",
        "out": "分集成片",
    },
    {
        "key": "qc",
        "name": "质量检测",
        "owner": "AI",
        "gate": "无阻断项",
        "out": "质量报告",
    },
    {
        "key": "delivery",
        "name": "终审交付",
        "owner": "员工审核 + AI",
        "gate": "终审通过 + 集数完整",
        "out": "交付包与归档",
    },
)

# 状态到阶段的映射与服务端状态机同源：此处只保留本地别名，来源在 state_machine。
PHASE_TO_STAGE: dict[str, str] = {status: stage_key_of(status) for status in PROJECT_STATUSES}

if tuple(stage["key"] for stage in STAGE_PIPELINE) != STAGE_KEYS:  # pragma: no cover
    raise RuntimeError("阶段链与状态机的七段口径不一致，请先统一 STAGE_PIPELINE")

BLOCKING_STATUSES = frozenset({"已暂停", "异常中", "已终止"})


def _count(db: Session, model: Any, project_id: UUID, *conditions: Any) -> int:
    query = (
        select(func.count())
        .select_from(model)
        .where(model.project_id == project_id, *conditions)
    )
    return int(db.scalar(query) or 0)


def stage_chain(status: str) -> list[dict[str, Any]]:
    """七段阶段链：顺序取服务端唯一口径，逐段给出已完成／当前／待开始。"""
    current_key = stage_key_of(status)
    current_index = STAGE_KEYS.index(current_key)
    blocked = status in BLOCKING_STATUSES
    chain: list[dict[str, Any]] = []
    for index, stage in enumerate(STAGE_PIPELINE):
        if index < current_index:
            state = "done"
        elif index == current_index:
            state = "blocked" if blocked else "now"
        else:
            state = "todo"
        chain.append(
            {
                **stage,
                "index": index,
                "state": state,
                "current": index == current_index,
            }
        )
    return chain


def stage_view(status: str) -> dict[str, Any]:
    """阶段条数据：链、当前段键与名、段序号，前端直接渲染即可。"""
    key = stage_key_of(status)
    return {
        "stages": stage_chain(status),
        "current": {"key": key, "name": STAGE_NAMES[key], "index": stage_index_of(status)},
        "total": len(STAGE_KEYS),
    }


def _counts(db: Session, project: Project) -> dict[str, int]:
    outputs = _count(db, EpisodeOutput, project.id)
    delivered = int(
        db.scalar(
            select(func.count(distinct(EpisodeOutput.episode_number))).where(
                EpisodeOutput.project_id == project.id
            )
        )
        or 0
    )
    latest_review = db.scalar(
        select(FinalReview.decision)
        .where(FinalReview.project_id == project.id)
        .order_by(FinalReview.created_at.desc())
        .limit(1)
    )
    return {
        "episodes": _count(db, Episode, project.id),
        "timelines": _count(db, TimelineVersion, project.id),
        "outputs": outputs,
        "delivered_episodes": delivered,
        "assets": _count(db, MediaAsset, project.id),
        "reviews": _count(db, FinalReview, project.id),
        "deliveries": _count(db, DeliveryPackage, project.id),
        "quality_reports": _count(db, QualityReport, project.id),
        # 质检问题挂在报告下，按报告所属项目计数
        "quality_issues": int(
            db.scalar(
                select(func.count())
                .select_from(QualityIssue)
                .join(QualityReport, QualityIssue.report_id == QualityReport.id)
                .where(QualityReport.project_id == project.id)
            )
            or 0
        ),
        "latest_review_approved": 1 if latest_review == "approved" else 0,
    }


def _progress(project: Project, counts: dict[str, int]) -> dict[str, Any]:
    total = max(int(project.episodes or 0), counts["episodes"], 0)
    done = counts["delivered_episodes"]
    percent = 0 if total <= 0 else round(min(done, total) * 100 / total)
    return {"done": done, "total": total, "percent": percent}


def _quality_text(db: Session, project: Project) -> str:
    """概览里的质量指标取项目最近一份质检报告，没有报告才是「未开始」。

    项目实体上的质量字段从未被任何流程写入，直接读它会让跑过质检的项目也显示未开始。
    """
    from app.domains.quality import repository as quality_repo

    labels = {"PASS": "通过", "REVIEW_REQUIRED": "待复核", "FAIL": "未通过"}
    report = quality_repo.latest_report(db, project.id)
    if report is None:
        return "未开始"
    return labels.get(report.result or "", report.result or "未开始")


def _kpis(
    project: Project, counts: dict[str, int], progress: dict[str, Any], quality: str
) -> list[dict[str, str]]:
    return [
        {"label": "集数", "value": f"{progress['done']} / {progress['total']}"},
        {"label": "预算占用", "value": f"¥{float(project.actual or 0):,.0f}"},
        {"label": "预算总额", "value": f"¥{float(project.budget or 0):,.0f}"},
        {"label": "成片素材", "value": str(counts["assets"])},
        {"label": "质量", "value": quality},
    ]


def _recent_outputs(db: Session, project: Project, limit: int = 5) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(EpisodeOutput)
        .where(EpisodeOutput.project_id == project.id)
        .order_by(EpisodeOutput.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(row.id),
            "episode_number": int(row.episode_number),
            "status": row.status,
            "asset_id": str(row.asset_id) if row.asset_id else "",
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def _recent_deliveries(db: Session, project: Project, limit: int = 3) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(DeliveryPackage)
        .where(DeliveryPackage.project_id == project.id)
        .order_by(DeliveryPackage.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": str(row.id),
            "code": row.code,
            "status": row.status,
            "episode_count": int(row.episode_count or 0),
            "file_count": int(row.file_count or 0),
            "size_bytes": int(row.size_bytes or 0),
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def _status_catalog() -> list[dict[str, Any]]:
    """十五个状态的定义表：含义、进入条件与出口动作，全部由状态机推导。"""
    # 同一个动作会在多个状态注册（如「终止项目」「暂停派发」），
    # 进入条件按标签去重保序：重复铺六遍同一句话只会让人误以为点错了。
    incoming: dict[str, list[str]] = {}
    for actions in GATE_ACTIONS.values():
        for action in actions:
            if action.next == "__prev__":
                continue
            labels = incoming.setdefault(action.next, [])
            if action.label not in labels:
                labels.append(action.label)
    catalog: list[dict[str, Any]] = []
    for status in PROJECT_STATUSES:
        actions = GATE_ACTIONS.get(status, ())
        catalog.append(
            {
                "name": status,
                "mean": STATUS_PHASE.get(status, status),
                "stage": stage_name_of(status),
                "enter": "、".join(incoming.get(status, [])) or "人工创建或系统推导",
                "end": "、".join(action.label for action in actions) or "终态，不可回退",
                # 出口动作随状态下发：页面据此判断「这一步能不能推」，不再本地留一份状态机。
                "next": [action.as_dict() for action in actions],
                "actionCount": len(actions),
            }
        )
    return catalog


def _characters(db: Session, project: Project) -> list[dict[str, Any]]:
    """人物档案：创作工作台直接用摘要里的人物列表，不再单独取一次。"""
    rows = db.scalars(
        select(Character)
        .where(Character.project_id == project.id)
        .order_by(Character.created_at)
    ).all()
    counts: dict[UUID, int] = {}
    if rows:
        counts = {
            character_id: int(total)
            for character_id, total in db.execute(
                select(CharacterVersion.character_id, func.count(CharacterVersion.id))
                .where(CharacterVersion.character_id.in_([row.id for row in rows]))
                .group_by(CharacterVersion.character_id)
            ).all()
        }
    return [
        {
            "id": str(row.id),
            "name": row.name,
            "role": row.role,
            "age": row.age,
            "appearance": row.appearance,
            "costume": row.costume,
            "goal": row.goal,
            "description": row.description,
            "status": row.status,
            "version_count": int(counts.get(row.id, 0)),
        }
        for row in rows
    ]


def _creative_plans(db: Session, project: Project) -> list[dict[str, Any]]:
    """创意方向：创作工作台的方案对比直接消费摘要，不再单独取一次。"""
    rows = db.scalars(
        select(CreativePlan)
        .where(CreativePlan.project_id == project.id)
        .order_by(CreativePlan.code)
    ).all()
    return [
        {
            "id": row.code,
            "record": str(row.id),
            "title": row.title,
            "selling": row.selling,
            "theme": row.theme,
            "hook": row.hook,
            "risk": row.risk,
            "score": row.score,
            "chosen": row.status == "已选定",
            "status": row.status,
            "engine": row.engine,
        }
        for row in rows
    ]


def _episode_rows(db: Session, project: Project) -> list[dict[str, Any]]:
    from app.domains.creation import repository as creation_repo

    rows = db.scalars(
        select(Episode)
        .where(Episode.project_id == project.id)
        .order_by(Episode.episode_number)
    ).all()
    # 场次与内容块都取该集最新版本：旧版本的数字不能代表现在这一稿。
    scenes = _latest_count_by_episode(creation_repo.scene_counts_by_episode(db, project.id))
    blocks = _latest_count_by_episode(creation_repo.block_counts_by_episode(db, project.id))
    return [
        {
            "no": row.episode_number,
            "record_id": str(row.id),
            "title": row.title,
            "summary": row.synopsis,
            "status": row.status,
            "scenes": scenes.get(row.id, 0),
            "blocks": blocks.get(row.id, 0),
        }
        for row in rows
    ]


def _latest_count_by_episode(rows: list[tuple[UUID, int, int]]) -> dict[UUID, int]:
    """按集取最新版本的条数：同一集多版时只留版本号最大的一条。"""
    latest: dict[UUID, tuple[int, int]] = {}
    for episode_id, version, count in rows:
        current = latest.get(episode_id)
        if current is None or version >= current[0]:
            latest[episode_id] = (version, count)
    return {episode_id: count for episode_id, (_, count) in latest.items()}


def _episode_state_rows(db: Session, project: Project) -> list[dict[str, Any]]:
    """集状态：七步进度由真实对象派生，页面与报表读同一份结果。"""
    from app.domains.projects import episode_state as episode_state_service

    return episode_state_service.build_episode_states(db, project)


def _project_shots(db: Session, project: Project) -> list[dict[str, Any]]:
    """工作台分镜页要按集铺镜头：这里复用导演页的同一口径，避免两套序列化。"""
    from app.domains.creation import service as creation_service

    return creation_service.list_project_shots(db, project=project, limit=400)


def _project_locations(db: Session, project: Project) -> list[dict[str, Any]]:
    """场景档案：工作台要按地点名补场景描述与光线，此前只有场地页取得到。"""
    from app.domains.creation import service as creation_service

    return creation_service.list_project_locations(db, project.id)


def _project_props(db: Session, project: Project) -> list[dict[str, Any]]:
    """道具与服装台账：六类需求里的「道具」「服装」靠这一份数据。"""
    from app.domains.creation import service as creation_service

    return creation_service.list_project_props(db, project.id)


def _script_rows(db: Session, project: Project) -> list[dict[str, Any]]:
    """剧本页要「一集一份、带最新版本」：这里给最新版本摘要，场次单独给。"""
    from app.domains.creation.models import Script, ScriptVersion

    rows = db.execute(
        select(Script, Episode, ScriptVersion)
        .join(Episode, Script.episode_id == Episode.id)
        .outerjoin(ScriptVersion, ScriptVersion.script_id == Script.id)
        .where(Episode.project_id == project.id)
        .order_by(Episode.episode_number, ScriptVersion.version_number)
    ).all()
    latest: dict[UUID, tuple[Script, Episode, ScriptVersion | None]] = {}
    for script, episode, version in rows:
        current = latest.get(script.id)
        if current is None or (
            version is not None
            and (current[2] is None or version.version_number >= current[2].version_number)
        ):
            latest[script.id] = (script, episode, version)
    return [
        {
            "id": f"SC-{project.code}-E{episode.episode_number:02d}",
            "record_id": str(script.id),
            "ep": episode.episode_number,
            "title": script.title,
            "version": f"v{version.version_number}" if version else "—",
            "version_id": str(version.id) if version else "",
            "status": version.status if version else script.status,
            "words": len(version.content) if version else 0,
        }
        for script, episode, version in latest.values()
    ]


def _dialogue_rows(db: Session, project: Project) -> list[dict[str, Any]]:
    """配音页按集列对白：只取每集最新剧本版本，避免同一句出现多次。"""
    from app.domains.creation.models import (
        Script,
        ScriptDialogue,
        ScriptScene,
        ScriptVersion,
    )

    rows = db.execute(
        select(ScriptDialogue, ScriptScene, ScriptVersion, Episode)
        .join(ScriptScene, ScriptDialogue.script_scene_id == ScriptScene.id)
        .join(ScriptVersion, ScriptScene.script_version_id == ScriptVersion.id)
        .join(Script, ScriptVersion.script_id == Script.id)
        .join(Episode, Script.episode_id == Episode.id)
        .where(Episode.project_id == project.id)
        .order_by(Episode.episode_number, ScriptVersion.version_number, ScriptDialogue.order_number)
    ).all()
    newest: dict[UUID, int] = {}
    for _, _, version, episode in rows:
        newest[episode.id] = max(newest.get(episode.id, 0), version.version_number)
    return [
        {
            "id": f"DL-{project.code}-E{episode.episode_number:02d}-{dialogue.order_number:02d}",
            "record_id": str(dialogue.id),
            "ep": episode.episode_number,
            "scene": f"SC-{scene.scene_number:02d}",
            "no": f"D{dialogue.order_number:02d}",
            "character": dialogue.character_name,
            "text": dialogue.content,
            "status": "待配音",
        }
        for dialogue, scene, version, episode in rows
        if version.version_number == newest.get(episode.id, 0)
    ]


def _audio_rows(db: Session, project: Project) -> dict[str, list[dict[str, Any]]]:
    from app.domains.audio import repository as audio_repo
    from app.domains.audio import service as audio_service

    assets, _ = audio_repo.list_audio_assets(db, project_ids=[project.id], limit=200)
    voices, _ = audio_repo.list_voice_profiles(db, project_ids=[project.id], limit=100)
    subtitles, _ = audio_repo.list_subtitles(db, project_ids=[project.id], limit=100)
    return {
        "audioAssets": [audio_service.serialize_audio_asset(row) for row in assets],
        "voiceProfiles": [audio_service.serialize_voice_profile(row) for row in voices],
        "subtitles": [audio_service.serialize_subtitle(row) for row in subtitles],
    }


def _timeline_rows(db: Session, project: Project) -> list[dict[str, Any]]:
    from app.domains.delivery import repository as delivery_repo
    from app.domains.delivery import service as delivery_service

    return [
        delivery_service.serialize_timeline(row)
        for row in delivery_repo.list_timelines(db, project.id, None)
    ]


def build_summary(db: Session, project: Project) -> dict[str, Any]:
    """项目概览：实体、计数、阶段链、指标，以及工作台七阶段直接要用的集合。

    工作台一次往返拿齐分集、镜头、剧本、对白、音频与时间线，页面不再为空转；
    集合都按项目范围截断，避免大项目把响应撑大。
    """
    status = normalize_status(project.status)
    counts = _counts(db, project)
    progress = _progress(project, counts)
    episodes = _episode_rows(db, project)
    view = stage_view(status)
    return {
        "project": serialize_project(project),
        "phase": STATUS_PHASE.get(status, status),
        "stage": view["current"],
        "counts": counts,
        "progress": progress,
        "stages": view["stages"],
        "kpis": _kpis(project, counts, progress, _quality_text(db, project)),
        "characters": _characters(db, project),
        "locations": _project_locations(db, project),
        "props": _project_props(db, project),
        "creativePlans": _creative_plans(db, project),
        "episodes": episodes,
        "episodeStates": _episode_state_rows(db, project),
        "shots": _project_shots(db, project),
        "scripts": _script_rows(db, project),
        "dialogues": _dialogue_rows(db, project),
        **_audio_rows(db, project),
        "timelines": _timeline_rows(db, project),
        "recent": {
            "outputs": _recent_outputs(db, project),
            "deliveries": _recent_deliveries(db, project),
        },
    }


def build_workflow(
    db: Session, project: Project, permissions: frozenset[str] | set[str]
) -> dict[str, Any]:
    """工作流视图：阶段链 + 当前身份可执行的治理动作 + 进度。"""
    status = normalize_status(project.status)
    counts = _counts(db, project)
    progress = _progress(project, counts)
    view = stage_view(status)
    return {
        "project": serialize_project(project),
        "status": status,
        "phase": STATUS_PHASE.get(status, status),
        "stage": view["current"],
        "stages": view["stages"],
        "states": _status_catalog(),
        "allowed_actions": allowed_actions(status, permissions),
        "progress": progress,
        "kpis": _kpis(project, counts, progress, _quality_text(db, project)),
    }

