"""S5·DLV-13 交付包追溯索引：每集成片都能回到剧本、计划、时间线与报告。

交付包冻结时把追溯链写进包内清单，接收方与审计在包里即可逐集展开；另提供两条读取
接口，既能看当前项目的最新成片，也能按已冻结的包回放当时的链。链上每一环都给出业务
标识、版本与时间，并在上游已经变化时直接说明「建版后计划已到 V3」这类差异，而不是只
给一串内部标识。
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.creation.models import Episode
from app.domains.delivery import repository as delivery_repo
from app.domains.delivery import service as delivery_service
from app.domains.delivery.constants import FINAL_APPROVED, FINAL_LABELS, TIMELINE_FROZEN
from app.domains.quality.models import QualityReport

# 追溯链固定六环：从成片往回走到剧本，再往下到报告与终审。
TRACE_STEPS = ("成片", "时间线", "计划版本", "剧本版本", "质检报告", "终审")


def _step(
    name: str,
    *,
    ok: bool,
    label: str,
    detail: str,
    at: str = "",
    drifted: bool = False,
) -> dict:
    return {
        "step": name,
        "ok": ok,
        "label": label,
        "detail": detail,
        "at": at,
        "drifted": drifted,
    }


def _episode_title(db: Session, project_id: Any, episode_number: int) -> str:
    title = db.scalar(
        select(Episode.title).where(
            Episode.project_id == project_id,
            Episode.episode_number == episode_number,
        )
    )
    return str(title or f"第 {episode_number} 集")


def _latest_output(db: Session, project: Any, episode_number: int) -> Any:
    outputs = delivery_service._latest_outputs(delivery_repo.list_outputs(db, project.id))
    return outputs.get(episode_number)


def _output_by_id(db: Session, raw: Any) -> Any:
    """包内清单存的是字符串标识，取不到或写法不对都当作「包内成片已不可追溯」。"""
    if not raw:
        return None
    try:
        return delivery_repo.get_output(db, UUID(str(raw)))
    except ValueError:
        return None


def _report_of(db: Session, report_id: Any) -> QualityReport | None:
    if report_id is None:
        return None
    return db.get(QualityReport, report_id)


def _size_label(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "0 字节"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} 千字节"
    return f"{size_bytes / 1024 / 1024:.1f} 兆字节"


def _snapshot_part(timeline: Any, key: str) -> dict:
    snapshot = getattr(timeline, "source_snapshot", None) or {}
    part = snapshot.get(key)
    return part if isinstance(part, dict) else {}


def _version_step(
    name: str,
    *,
    snapshot: dict,
    current: dict | None,
    unit: str,
) -> dict:
    """上游版本环：快照里记的是建版时用的那一版，当前值用来判断有没有漂移。"""
    if not snapshot:
        return _step(name, ok=False, label="", detail="时间线建版时未留下这一版的上游指纹")
    version = snapshot.get("version")
    status = str(snapshot.get("status") or "")
    detail = f"版本 V{version}，状态 {status or '未知'}"
    if unit and snapshot.get("contracts") is not None:
        shots = snapshot.get("shots") or []
        detail += f"，{len(shots)} 个镜头、{snapshot.get('contracts')} 条契约"
    now_version = (current or {}).get("version")
    drifted = bool(now_version and version and int(now_version) != int(version))
    if drifted:
        detail += f"；建版后当前已到 V{now_version}"
    at = str(snapshot.get("frozen_at") or snapshot.get("at") or "")
    return _step(name, ok=True, label=f"V{version}", detail=detail, at=at, drifted=drifted)


def episode_trace(
    db: Session,
    *,
    project: Any,
    episode_number: int,
    output: Any = None,
    review: Any = None,
) -> dict:
    """一集的追溯链：成片 → 时间线 → 计划版本 → 剧本版本 → 质检报告 → 终审。"""
    output = output if output is not None else _latest_output(db, project, episode_number)
    review = review if review is not None else delivery_repo.latest_review(db, project.id)
    timeline = getattr(output, "timeline", None) if output is not None else None
    steps: list[dict] = []

    if output is None:
        steps.append(
            _step("成片", ok=False, label="", detail="这一集还没有成片，追溯链从这里断开")
        )
    else:
        steps.append(
            _step(
                "成片",
                ok=True,
                label=f"EO-{project.code}-E{episode_number:02d}",
                detail=(
                    f"{delivery_service.SOURCE_LABELS.get(output.source, output.source)}，"
                    f"校验和 {output.checksum[:12]}，{_size_label(output.size_bytes)}"
                ),
                at=str(output.created_at or ""),
            )
        )

    if timeline is None:
        steps.append(
            _step("时间线", ok=False, label="", detail="成片没有挂时间线，回溯不到剪辑版本")
        )
    else:
        frozen = timeline.status == TIMELINE_FROZEN
        steps.append(
            _step(
                "时间线",
                ok=frozen,
                label=timeline.code,
                detail=(
                    f"{delivery_service._duration_label(timeline.duration_ms)}，"
                    f"{timeline.clip_count} 个片段，校验和 {timeline.checksum[:12]}"
                    + ("" if frozen else "；时间线已不是冻结态")
                ),
                at=str(timeline.frozen_at or ""),
            )
        )

    current = (
        delivery_service._episode_source(db, project.id, episode_number)
        if output is not None
        else {"script": None, "storyboard": None}
    )
    steps.append(
        _version_step(
            "计划版本",
            snapshot=_snapshot_part(timeline, "storyboard"),
            current=current.get("storyboard"),
            unit="镜头",
        )
        if timeline is not None
        else _step("计划版本", ok=False, label="", detail="没有时间线，无从取计划版本")
    )
    steps.append(
        _version_step(
            "剧本版本",
            snapshot=_snapshot_part(timeline, "script"),
            current=current.get("script"),
            unit="",
        )
        if timeline is not None
        else _step("剧本版本", ok=False, label="", detail="没有时间线，无从取剧本版本")
    )

    manual_report = _report_of(db, getattr(output, "quality_report_id", None)) if output else None
    review_report = _report_of(db, getattr(review, "quality_report_id", None)) if review else None
    report = manual_report or review_report
    if report is None:
        steps.append(
            _step(
                "质检报告",
                ok=False,
                label="",
                detail="这一集没有绑定质检报告，人工成片需要独立质检报告",
            )
        )
    else:
        source_text = "人工成片独立质检" if manual_report is not None else "整剧质检"
        steps.append(
            _step(
                "质检报告",
                ok=True,
                label=report.code,
                detail=f"{source_text}，等级 {report.level}，结论 {report.result}，"
                f"问题 {report.issue_count} 条",
                at=str(report.created_at or ""),
            )
        )

    # 终审快照逐集记的是字典（集号、输出、时间线、校验和），这里按输出标识判覆盖。
    reviewed = [
        str(item.get("output"))
        for item in (getattr(review, "reviewed_outputs", None) or [])
        if isinstance(item, dict)
    ]
    if review is None:
        steps.append(_step("终审", ok=False, label="", detail="项目还没有终审记录"))
    else:
        covers = output is not None and str(output.id) in reviewed
        approved = review.decision == FINAL_APPROVED
        detail = (
            f"结论 {FINAL_LABELS.get(review.decision, review.decision)}，覆盖 {len(reviewed)} 集"
        )
        if not covers:
            detail += "；终审快照未包含这一集"
        steps.append(
            _step(
                "终审",
                ok=bool(covers and approved),
                label=str(review.id)[:8],
                detail=detail,
                at=str(review.created_at or ""),
            )
        )

    missing = [row["step"] for row in steps if not row["ok"]]
    return {
        "episode": episode_number,
        "title": _episode_title(db, project.id, episode_number),
        "complete": not missing,
        "missing": missing,
        "drifted": [row["step"] for row in steps if row["drifted"]],
        "steps": steps,
    }


def project_trace(db: Session, project: Any) -> dict:
    """项目维度：逐集给出当前最新成片的追溯链，末了汇总断链的集。"""
    outputs = delivery_service._latest_outputs(delivery_repo.list_outputs(db, project.id))
    review = delivery_repo.latest_review(db, project.id)
    rows = [
        episode_trace(db, project=project, episode_number=number, output=output, review=review)
        for number, output in sorted(outputs.items())
    ]
    return {
        "project": project.code,
        "project_name": project.title,
        "episodes": rows,
        "summary": {
            "episodes": len(rows),
            "complete": sum(1 for row in rows if row["complete"]),
            "incomplete": [row["episode"] for row in rows if not row["complete"]],
            "drifted": [row["episode"] for row in rows if row["drifted"]],
        },
    }


def package_trace(db: Session, package: Any) -> dict:
    """包维度：按冻结清单逐集回放追溯链，包内成片已查不到时直接点名。"""
    project = package.project
    archived = [
        item for item in ((package.manifest or {}).get("items") or []) if isinstance(item, dict)
    ]
    review = delivery_repo.latest_review(db, project.id)
    rows: list[dict] = []
    for item in sorted(archived, key=lambda row: int(row.get("episode") or 0)):
        number = int(item.get("episode") or 0)
        output = _output_by_id(db, item.get("output_id"))
        trace = episode_trace(
            db, project=project, episode_number=number, output=output, review=review
        )
        trace["archived"] = {
            "file": item.get("file"),
            "checksum": item.get("checksum"),
            "source": item.get("source_text") or item.get("source"),
            "quality": item.get("quality"),
        }
        if output is None:
            trace["missing"] = ["包内成片"] + trace["missing"]
            trace["complete"] = False
        rows.append(trace)
    return {
        "package": package.code,
        "project": project.code,
        "frozen_at": str(package.frozen_at or ""),
        "episodes": rows,
        "summary": {
            "episodes": len(rows),
            "complete": sum(1 for row in rows if row["complete"]),
            "incomplete": [row["episode"] for row in rows if not row["complete"]],
            "drifted": [row["episode"] for row in rows if row["drifted"]],
        },
    }


def index_for_manifest(db: Session, project: Any, outputs: dict[int, Any]) -> list[dict]:
    """交付包冻结时写进清单的精简索引：六环齐全，只留可读字段。"""
    review = delivery_repo.latest_review(db, project.id)
    rows: list[dict] = []
    for number, output in sorted(outputs.items()):
        trace = episode_trace(
            db, project=project, episode_number=number, output=output, review=review
        )
        rows.append(
            {
                "episode": number,
                "complete": trace["complete"],
                "missing": trace["missing"],
                "steps": [
                    {
                        "step": step["step"],
                        "label": step["label"],
                        "detail": step["detail"],
                        "at": step["at"],
                    }
                    for step in trace["steps"]
                ],
            }
        )
    return rows
