"""试跑小样与批次包（S7·VID-14）。

两件事的共同前提是「一集几十个镜，整集提交之前得先证明这条路走得通」：

- 小样试跑：只挑少量镜头，时长与分辨率按小样档封顶，先把提示词、模型与
  出片效果验一遍。试跑任务带显式标记，与正式任务分开计数，正式批量提交
  也不会被还在跑的试跑挡住。
- 批次包：把一集的提交口径与结果打成一个可交付的档案（清单、逐镜表、
  说明三件），交出去就能对上「哪一镜、用什么参数、跑成什么、为什么失败」，
  不依赖任何人再去页面里逐镜截图。

两者都只读既有事实（分镜版本、任务、产物、失败原因），不改写任务状态。
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from uuid import UUID

from sqlalchemy.orm import Session

from app.domains.creation import repository as creation_repo
from app.domains.generation import repository as generation_repo
from app.domains.generation import service as generation_service
from app.domains.projects.models import Project
from app.public.exceptions import AppError, not_found, validation_error
from app.utils.datetime import utcnow

PACKAGE_VERSION = "1"
PILOT_CAPABILITY = "video_generation"
PILOT_MAX_SHOTS = 3
PILOT_SHOT_LIMIT_MAX = 10
PILOT_DURATION_SECONDS = 4
PILOT_RESOLUTION_SCALE = 0.5
PILOT_MIN_DIMENSION = 64

PACKAGE_JSON_NAME = "批次清单.json"
PACKAGE_CSV_NAME = "逐镜清单.csv"
PACKAGE_README_NAME = "说明.txt"

CSV_HEADER = (
    "镜号",
    "时长（秒）",
    "镜别",
    "提示词",
    "任务号",
    "任务状态",
    "尝试次数",
    "供应商",
    "模型",
    "小样试跑",
    "产物数",
    "产物路径",
    "失败码",
    "失败原因",
)

INFLIGHT_STATUSES = ("pending", "queued", "running", "retry_wait", "paused")
TERMINAL_STATUSES = ("succeeded", "failed", "cancelled")


def _scaled(value: int) -> int:
    """小样分辨率：减半、取偶、不低于下限，避免算出奇数尺寸被编码器拒绝。"""
    scaled = int(round(value * PILOT_RESOLUTION_SCALE))
    if scaled % 2:
        scaled -= 1
    return max(PILOT_MIN_DIMENSION, scaled)


def pilot_parameters(shot, parameters: dict | None) -> dict:
    """把一镜的正式参数压成小样档：时长封顶，宽高等比减半，其余原样保留。

    只做「降档」，不改提示词与模型选择：小样要验的正是正式那一组输入能不能出片，
    若连模型都换掉，验出来的结论对正式提交没有参考价值。
    """
    params = dict(parameters or {})
    source = int(params.get("duration_seconds") or getattr(shot, "duration_seconds", 0) or 0)
    if source <= 0:
        source = PILOT_DURATION_SECONDS
    params["duration_seconds"] = max(1, min(source, PILOT_DURATION_SECONDS))
    params["source_duration_seconds"] = source
    for key in ("width", "height"):
        value = params.get(key)
        if isinstance(value, int) and value > 0:
            params[key] = _scaled(value)
    resolution = params.get("resolution")
    if isinstance(resolution, str) and "x" in resolution.lower():
        parts = resolution.lower().split("x")
        if len(parts) == 2 and all(part.strip().isdigit() for part in parts):
            params["resolution"] = f"{_scaled(int(parts[0]))}x{_scaled(int(parts[1]))}"
    params["pilot"] = True
    params["pilot_duration_limit_seconds"] = PILOT_DURATION_SECONDS
    return params


def _episode_shots(db: Session, project: Project, episode_number: int) -> tuple[list, dict]:
    """本集当前分镜版本下的镜：没有分集或没有分镜都明确报错，不返回空批。"""
    episode = creation_repo.get_episode_by_number(db, project.id, episode_number)
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    storyboard = creation_repo.latest_storyboard(db, episode.id)
    if storyboard is None:
        raise not_found("该集还没有分镜版本，请先在分镜阶段建立计划")
    shots = creation_repo.list_shots(db, storyboard.id)
    brief = {
        "id": str(storyboard.id),
        "version": f"v{storyboard.version_number}",
        "locked": storyboard.locked_at is not None,
    }
    return shots, brief


def submit_pilot(
    db: Session,
    *,
    project: Project,
    episode_number: int,
    capability,
    prompt_template: str,
    parameters: dict,
    provider_code: str,
    model_code: str,
    max_attempts: int,
    shot_limit: int,
    shot_ids: list[UUID] | None,
    requested_by: UUID | None,
) -> dict:
    """按小样档提交少量镜头：逐镜给结论，失败项带原业务码与中文原因。"""
    capability_value = str(getattr(capability, "value", capability))
    if capability_value != PILOT_CAPABILITY:
        raise validation_error(
            "小样试跑只针对视频镜头；其他能力可直接提交正式任务",
            {"capability": capability_value},
        )
    limit = max(1, min(int(shot_limit or PILOT_MAX_SHOTS), PILOT_SHOT_LIMIT_MAX))
    shots, storyboard = _episode_shots(db, project, episode_number)
    if not shots:
        raise validation_error("本集没有可试跑的镜头")
    if shot_ids:
        wanted = set(shot_ids)
        unknown = wanted - {shot.id for shot in shots}
        if unknown:
            raise validation_error(
                "指定的镜头不在本集当前分镜版本内",
                {"shot_ids": [str(item) for item in sorted(unknown, key=str)]},
            )
        selected = [shot for shot in shots if shot.id in wanted]
        if len(selected) > limit:
            raise validation_error(
                f"小样最多 {limit} 镜，请减少选中镜头或调高上限",
                {"shot_limit": limit, "selected": len(selected)},
            )
    else:
        selected = shots[:limit]

    items: list[dict] = []
    created = existing = failed = 0
    for shot in selected:
        params = pilot_parameters(shot, parameters)
        params["episode_number"] = episode_number
        prompt = prompt_template or shot.prompt or shot.description or ""
        base = {
            "shot_id": str(shot.id),
            "shot_number": shot.shot_number,
            "duration_seconds": params["duration_seconds"],
            "source_duration_seconds": params["source_duration_seconds"],
        }
        try:
            task, was_created = generation_service.create_task(
                db,
                project_id=project.id,
                capability=capability,
                prompt=prompt,
                parameters=params,
                model_code=model_code,
                provider_code=provider_code,
                # 试跑用独立前缀：同一批重复点击仍落到同一组任务上，但不与正式批次互相命中。
                idempotency_key=(
                    f"pilot:{episode_number}:{shot.id}:"
                    f"{generation_repo.count_tasks_for_shot(db, shot.id) + 1}"
                ),
                requested_by=requested_by,
                shot_id=shot.id,
                max_attempts=max_attempts,
            )
        except AppError as exc:
            failed += 1
            items.append(
                {
                    **base,
                    "status": "failed",
                    "task_id": "",
                    "task_status": "",
                    "code": str(exc.code),
                    "message": exc.message,
                }
            )
            continue
        if was_created:
            # 标记写到请求体顶层：比对参数更快，也不会被后续参数合并覆盖掉。
            task.request_payload = {
                **(task.request_payload or {}),
                "pilot": True,
                "pilot_episode": episode_number,
            }
            created += 1
        else:
            existing += 1
        items.append(
            {
                **base,
                "status": "created" if was_created else "existing",
                "task_id": str(task.id),
                "task_status": task.status,
                "code": "",
                "message": "已提交试跑" if was_created else "同一批已试跑过，沿用原任务",
            }
        )

    failures = [item for item in items if item["status"] == "failed"]
    return {
        "mode": "pilot",
        "project_id": str(project.id),
        "episode_number": episode_number,
        "storyboard": storyboard,
        "pilot": {
            "shot_limit": limit,
            "selected": len(selected),
            "duration_limit_seconds": PILOT_DURATION_SECONDS,
            "resolution_scale": PILOT_RESOLUTION_SCALE,
        },
        "requested": len(selected),
        "created": created,
        "existing": existing,
        "failed": failed,
        "items": items,
        "failures": failures,
        "summary": _pilot_summary(len(selected), created, existing, failed),
        "hint": "试跑任务带小样标记，与正式任务分开计数；确认可用后再整集提交",
    }


def _pilot_summary(total: int, created: int, existing: int, failed: int) -> str:
    parts = [f"小样 {total} 镜"]
    if created:
        parts.append(f"新提交 {created}")
    if existing:
        parts.append(f"已在跑 {existing}")
    if failed:
        parts.append(f"未通过 {failed}")
    return "，".join(parts)


def _outputs_of(task) -> list[dict]:
    """任务产物：成功回执里带存储键与校验和，失败回执为空，这里原样透出。"""
    payload = task.result_payload or {}
    if not payload:
        return []
    if isinstance(payload.get("outputs"), list):
        return [item for item in payload["outputs"] if isinstance(item, dict)]
    if payload.get("storage_key") or payload.get("url"):
        return [dict(payload)]
    return []


def pilot_report(db: Session, *, project: Project, episode_number: int) -> dict:
    """本集小样试跑结论：逐镜最新试跑状态、失败原因与「能不能转正式」。"""
    episode = creation_repo.get_episode_by_number(db, project.id, episode_number)
    if episode is None:
        raise not_found("该集不存在，请先创建分集")
    tasks = generation_repo.list_pilot_tasks(
        db, project_id=project.id, episode_number=episode_number
    )
    # 同一镜可能试跑多次：报告只认最新一条，次数单独计数，避免旧失败盖住新结论。
    latest: dict[str, object] = {}
    counts: dict[str, int] = {}
    for task in tasks:
        shot_id = str((task.request_payload or {}).get("shot_id") or "")
        if not shot_id:
            continue
        latest[shot_id] = task
        counts[shot_id] = counts.get(shot_id, 0) + 1

    items: list[dict] = []
    for shot_id, task in latest.items():
        shot = creation_repo.get_shot(db, UUID(shot_id))
        params = (task.request_payload or {}).get("parameters") or {}
        outputs = _outputs_of(task)
        items.append(
            {
                "shot_id": shot_id,
                "shot_number": shot.shot_number if shot is not None else 0,
                "task_id": str(task.id),
                "status": task.status,
                "attempt_count": task.attempt_count,
                "pilot_runs": counts[shot_id],
                "duration_seconds": params.get("duration_seconds"),
                "source_duration_seconds": params.get("source_duration_seconds"),
                "resolution": params.get("resolution") or "",
                "error_code": task.error_code or "",
                "error_message": task.error_message or "",
                "outputs": outputs,
                "created_at": task.created_at.isoformat() if task.created_at else None,
            }
        )
    items.sort(key=lambda item: (item["shot_number"], item["created_at"] or ""))

    succeeded = sum(1 for item in items if item["status"] == "succeeded")
    failed = sum(1 for item in items if item["status"] in ("failed", "cancelled"))
    inflight = sum(1 for item in items if item["status"] in INFLIGHT_STATUSES)
    if not items:
        verdict, text = "empty", "本集还没有跑过小样，先挑少量镜头试跑再整集提交"
    elif inflight:
        verdict = "pending"
        text = f"小样 {len(items)} 镜，其中 {inflight} 镜还在跑，等结果出来再判断能否转正式"
    elif failed:
        verdict = "blocked"
        text = f"小样 {len(items)} 镜，成功 {succeeded} 镜、失败 {failed} 镜，先修失败镜头再转正式"
    else:
        verdict = "ready"
        text = f"小样 {len(items)} 镜全部成功，可转整集正式提交"
    return {
        "mode": "pilot",
        "project_id": str(project.id),
        "episode_number": episode_number,
        "verdict": verdict,
        "text": text,
        "totals": {
            "shots": len(items),
            "succeeded": succeeded,
            "failed": failed,
            "inflight": inflight,
            "runs": sum(counts.values()),
        },
        "items": items,
    }


def _package_rows(db: Session, shots: list, *, include_pilot: bool) -> list[dict]:
    rows: list[dict] = []
    for shot in shots:
        task = generation_repo.latest_task_for_shot(
            db, shot.id, include_pilot=include_pilot
        )
        outputs = _outputs_of(task) if task is not None else []
        params = ((task.request_payload or {}).get("parameters") or {}) if task else {}
        rows.append(
            {
                "shot_number": shot.shot_number,
                "duration_seconds": shot.duration_seconds,
                "shot_size": shot.shot_size or "",
                "prompt": shot.prompt or shot.description or "",
                "task_id": str(task.id) if task is not None else "",
                "task_status": task.status if task is not None else "",
                "attempt_count": task.attempt_count if task is not None else 0,
                "provider_code": task.provider_code if task is not None else "",
                "model_code": task.model_code if task is not None else "",
                "pilot": generation_repo.is_pilot(task) if task is not None else False,
                "parameters": params,
                "outputs": outputs,
                "error_code": (task.error_code or "") if task is not None else "",
                "error_message": (task.error_message or "") if task is not None else "",
            }
        )
    return rows


def batch_package(
    db: Session,
    *,
    project: Project,
    episode_number: int,
    include_pilot: bool = False,
) -> dict:
    """一集的批次包清单：逐镜口径与结果，附统计口径与说明。"""
    shots, storyboard = _episode_shots(db, project, episode_number)
    rows = _package_rows(db, shots, include_pilot=include_pilot)
    succeeded = sum(1 for row in rows if row["task_status"] == "succeeded")
    failed = sum(1 for row in rows if row["task_status"] in ("failed", "cancelled"))
    inflight = sum(1 for row in rows if row["task_status"] in INFLIGHT_STATUSES)
    with_task = sum(1 for row in rows if row["task_id"])
    outputs = sum(len(row["outputs"]) for row in rows)
    pilot_rows = sum(1 for row in rows if row["pilot"])
    return {
        "package_version": PACKAGE_VERSION,
        "generated_at": utcnow().isoformat(),
        "project": {
            "id": str(project.id),
            "code": project.code,
            "title": project.title,
        },
        "episode_number": episode_number,
        "storyboard": storyboard,
        "include_pilot": include_pilot,
        "shots": rows,
        "totals": {
            "shots": len(rows),
            "with_task": with_task,
            "succeeded": succeeded,
            "failed": failed,
            "inflight": inflight,
            "outputs": outputs,
            "pilot_rows": pilot_rows,
        },
        "files": [
            {"name": PACKAGE_JSON_NAME, "kind": "清单"},
            {"name": PACKAGE_CSV_NAME, "kind": "逐镜表"},
            {"name": PACKAGE_README_NAME, "kind": "说明"},
        ],
        "hint": (
            "只含本集当前分镜版本下的镜头；每镜取最近一条"
            + ("含小样试跑的" if include_pilot else "不含小样试跑的")
            + "任务，失败原因按后端原始回执照录"
        ),
    }


def package_csv(package: dict) -> str:
    """逐镜表：一行一镜，末行合计，表头中文，带 BOM 以便表格软件直接打开。"""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for row in package["shots"]:
        paths = ";".join(
            str(item.get("storage_key") or item.get("url") or "") for item in row["outputs"]
        )
        writer.writerow(
            [
                row["shot_number"],
                row["duration_seconds"],
                row["shot_size"],
                row["prompt"],
                row["task_id"],
                row["task_status"],
                row["attempt_count"],
                row["provider_code"],
                row["model_code"],
                "是" if row["pilot"] else "否",
                len(row["outputs"]),
                paths,
                row["error_code"],
                row["error_message"],
            ]
        )
    totals = package["totals"]
    writer.writerow(
        [
            "合计",
            sum(int(row["duration_seconds"] or 0) for row in package["shots"]),
            "—",
            f"{totals['shots']} 镜",
            f"已提交 {totals['with_task']}",
            f"成功 {totals['succeeded']}／失败 {totals['failed']}",
            sum(int(row["attempt_count"] or 0) for row in package["shots"]),
            "—",
            "—",
            f"小样 {totals['pilot_rows']}",
            totals["outputs"],
            "—",
            "—",
            "—",
        ]
    )
    return buffer.getvalue()


def package_readme(package: dict) -> str:
    totals = package["totals"]
    storyboard = package["storyboard"] or {}
    return "\n".join(
        [
            "短剧批次包说明",
            "",
            f"包版本：{package['package_version']}",
            f"生成时间：{package['generated_at']}",
            f"项目：{package['project']['code']} {package['project']['title']}",
            f"集号：第 {package['episode_number']} 集",
            "分镜版本：{version}（{state}）".format(
                version=storyboard.get("version", "—"),
                state="已固化" if storyboard.get("locked") else "未固化",
            ),
            "",
            f"本包共 {totals['shots']} 镜：已提交 {totals['with_task']}、"
            f"成功 {totals['succeeded']}、失败 {totals['failed']}、"
            f"在途 {totals['inflight']}，产物 {totals['outputs']} 件。",
            f"小样试跑：{'包含' if package['include_pilot'] else '不包含'}"
            f"（共 {totals['pilot_rows']} 镜带小样标记）。",
            "",
            "文件说明：",
            f"1. {PACKAGE_JSON_NAME}：机器可读清单，含逐镜参数与产物存储键。",
            f"2. {PACKAGE_CSV_NAME}：逐镜表，一行一镜，末行合计，可直接交给对账或交付方。",
            f"3. {PACKAGE_README_NAME}：本说明。",
            "",
            "口径：",
            "每镜只取最近一条符合条件的任务，失败原因按后端原始回执照录，不改写为笼统提示；",
            "镜头范围以本集当前分镜版本为准，切换分镜版本后需重新导出。",
        ]
    )


def package_zip(package: dict) -> bytes:
    """三件打包：清单、逐镜表、说明，一次下载即可交付。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            PACKAGE_JSON_NAME,
            json.dumps(package, ensure_ascii=False, indent=2),
        )
        archive.writestr(PACKAGE_CSV_NAME, package_csv(package))
        archive.writestr(PACKAGE_README_NAME, package_readme(package))
    return buffer.getvalue()
