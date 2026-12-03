"""S7·DLV-11 整剧质检聚合：把逐集结论、规则命中与跨集一致性问题收成一份整剧报告。

口径取舍：
- 逐集结论只认发生在「单集级」的报告，且必须能从检测对象或版本里解析出集号；
  同一集跑过多次质检时只取最新一份，旧结论不重复计数（返工后仍然算未闭环会被覆盖），
  避免「一集修好又变差」的历史噪声冲高问题数。
- 规则聚合按「集」去重：同一条规则在一集里命中多个位置只算这一集命中，目标是回答
  「这条规则影响了几集」，而不是「一共报了多少条」。
- 跨集问题归并只看可查证的事实：角色视觉基线逐集偏离、角色维度质检项里点名的角色。
  不把「像不像」写进结论，也不替人判断某集是否该重拍。
"""

import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.creation import visual_baseline as baseline_service
from app.domains.creation.models import Character
from app.domains.delivery import consistency as consistency_service
from app.domains.quality import repository as quality_repo
from app.domains.quality.models import QualityReport
from app.utils.datetime import utcnow

RESULT_LABELS = {"PASS": "通过", "REVIEW_REQUIRED": "待复核", "FAIL": "未通过"}
# 交付一致性巡检里属于「还没做」的差异码：在整剧结论里降为待复核，不算未通过。
PENDING_CONSISTENCY_CODES = {"CONSISTENCY_REVIEW"}
CHARACTER_DIMENSIONS = ("人物一致性", "角色一致性")

_EPISODE_PATTERNS = (
    re.compile(r"第\s*(\d+)\s*集"),
    re.compile(r"\bEP\s*0*(\d+)\b", re.IGNORECASE),
    re.compile(r"\bE\s*0*(\d+)\b", re.IGNORECASE),
)


def episode_of(report: QualityReport) -> int | None:
    """从检测对象或版本里解析集号；两处都取不到时返回空，交给调用方归入未标集。"""
    for text in (report.object_label or "", report.version or ""):
        for pattern in _EPISODE_PATTERNS:
            match = pattern.search(text)
            if match:
                number = int(match.group(1))
                if number > 0:
                    return number
    return None


def _latest_episode_reports(reports: list[QualityReport]) -> tuple[dict[int, QualityReport], int]:
    """逐集取最新一份单集级报告，并统计无法归集到集号上的报告数量。"""
    latest: dict[int, QualityReport] = {}
    unscoped = 0
    for report in reports:
        if report.level != "单集级":
            unscoped += 1
            continue
        number = episode_of(report)
        if number is None:
            unscoped += 1
            continue
        latest[number] = report
    return latest, unscoped


def _rule_rows(reports: list[QualityReport]) -> list[dict]:
    """规则命中按集去重：一集命中多个位置只记一次，同时保留最重的那一档。"""
    bucket: dict[str, dict] = {}
    for number, report in reports_by_episode_sorted(reports):
        for issue in report.issues:
            row = bucket.setdefault(
                issue.rule_code,
                {
                    "rule": issue.rule_code,
                    "dimension": issue.dimension,
                    "episodes": [],
                    "items": 0,
                    "blocking": 0,
                    "review": 0,
                    "action": issue.action,
                    "auto": issue.auto_fix,
                },
            )
            row["items"] += 1
            if issue.blocking:
                row["blocking"] += 1
            else:
                row["review"] += 1
            if number not in row["episodes"]:
                row["episodes"].append(number)
    rows = list(bucket.values())
    for row in rows:
        row["episodes"].sort()
        row["episodeCount"] = len(row["episodes"])
        row["episodesText"] = "、".join(f"第 {number} 集" for number in row["episodes"])
    rows.sort(key=lambda row: (-row["blocking"], -row["episodeCount"], row["rule"]))
    return rows


def reports_by_episode_sorted(reports: list[QualityReport]) -> list[tuple[int, QualityReport]]:
    """报告按集号正序，供聚合与前端展示复用。"""
    numbered = [(episode_of(report), report) for report in reports]
    return sorted(
        [(int(number), report) for number, report in numbered if number is not None],
        key=lambda item: item[0],
    )


def _latest_scoped_reports(reports: list[QualityReport]) -> list[tuple[int, QualityReport]]:
    """角色归并的取样口径：任意层级里能定位到集号的报告，按「层级 + 集号」只留最新一份。

    角色不一致常落在资产级/镜头级质检上，不能只看单集级；但同一集同一层级返工后
    旧问题已经处理过，重复计入会让角色问题看起来越修越多。
    """
    latest: dict[tuple[str, int], QualityReport] = {}
    for report in reports:
        number = episode_of(report)
        if number is None:
            continue
        latest[(report.level, number)] = report
    return sorted(latest.items(), key=lambda item: (item[0][1], item[0][0]))


def _character_rows(
    db: Session,
    *,
    project_id: UUID,
    reports: list[QualityReport],
) -> tuple[list[dict], int]:
    """同角色跨集问题归并：基线偏离集 + 角色维度质检项，合成一条角色级问题。"""
    characters = list(
        db.scalars(
            select(Character)
            .where(Character.project_id == project_id)
            .order_by(Character.name)
        )
    )
    rows: list[dict] = []
    unmatched = 0
    issue_by_character: dict[str, list[dict]] = {character.name: [] for character in characters}
    for (_, number), report in _latest_scoped_reports(reports):
        for issue in report.issues:
            if issue.dimension not in CHARACTER_DIMENSIONS:
                continue
            hit = next(
                (name for name in issue_by_character if name and name in issue.location), None
            )
            if hit is None:
                unmatched += 1
                continue
            issue_by_character[hit].append(
                {
                    "episode": number,
                    "rule": issue.rule_code,
                    "dimension": issue.dimension,
                    "location": issue.location,
                    "blocking": issue.blocking,
                    "action": issue.action,
                }
            )

    for character in characters:
        baseline = baseline_service.latest_baseline(db, character.id)
        deviated: list[int] = []
        pending: list[int] = []
        if baseline is not None:
            for link in baseline_service.list_links(db, baseline.id):
                if link.status == baseline_service.LINK_DEVIATION:
                    deviated.append(link.episode_number)
                elif link.status == baseline_service.LINK_PENDING:
                    pending.append(link.episode_number)
        issues = issue_by_character.get(character.name, [])
        if not deviated and not issues and not pending:
            continue
        episodes = sorted({*deviated, *(item["episode"] for item in issues)})
        blocking = sum(1 for item in issues if item["blocking"])
        parts = []
        if deviated:
            parts.append(
                "视觉基线偏离第 " + "、".join(str(number) for number in sorted(deviated)) + " 集"
            )
        if issues:
            rule_count = len({item["rule"] for item in issues})
            parts.append(f"质检命中 {len(issues)} 处（{rule_count} 条规则）")
        if pending:
            parts.append("待核第 " + "、".join(str(number) for number in sorted(pending)) + " 集")
        rows.append(
            {
                "character": character.name,
                "baselineVersion": baseline.baseline_version if baseline is not None else None,
                "episodes": episodes,
                "episodesText": "、".join(f"第 {number} 集" for number in episodes) or "—",
                "deviated": sorted(deviated),
                "pending": sorted(pending),
                "issues": issues,
                "issueCount": len(issues),
                "blocking": blocking,
                "level": "阻断" if blocking or deviated else "告警",
                "text": "；".join(parts) or "仅记录待核集",
            }
        )
    rows.sort(key=lambda row: (-len(row["episodes"]), -row["issueCount"], row["character"]))
    return rows, unmatched


def _consistency_findings(db: Session, project: Any) -> list[dict]:
    """项目级一致性巡检（成片/时间线/终审/交付包）纳入整剧报告，按集归并展示。"""
    findings = consistency_service.audit_project(db, project)
    rows = []
    for finding in findings:
        rows.append(
            {
                "code": finding["code"],
                "level": finding["level"],
                "episode": finding["episode"],
                "text": finding["text"],
            }
        )
    rows.sort(key=lambda row: (row["episode"] or 0, row["code"]))
    return rows


def build_series_report(db: Session, *, project: Any) -> dict:
    """整剧级报告：集覆盖、逐集结论、规则命中、角色归并、一致性差异与结论口径。"""
    reports = quality_repo.list_project_reports(db, project.id)
    latest, unscoped = _latest_episode_reports(reports)
    planned = int(project.episodes or 0)
    max_number = max([planned, *latest.keys()], default=planned)

    episodes: list[dict] = []
    counts = {"PASS": 0, "REVIEW_REQUIRED": 0, "FAIL": 0}
    missing: list[int] = []
    for number in range(1, max_number + 1):
        report = latest.get(number)
        if report is None:
            missing.append(number)
            episodes.append(
                {
                    "episode": number,
                    "report": None,
                    "result": None,
                    "resultLabel": "未质检",
                    "issues": 0,
                    "fail": 0,
                    "at": None,
                    "note": "",
                }
            )
            continue
        counts[report.result] = counts.get(report.result, 0) + 1
        episodes.append(
            {
                "episode": number,
                "report": report.code,
                "result": report.result,
                "resultLabel": RESULT_LABELS.get(report.result, report.result),
                "issues": report.issue_count,
                "fail": report.fail_count,
                "at": report.created_at.strftime("%Y-%m-%d %H:%M") if report.created_at else None,
                "note": report.note,
            }
        )

    considered = list(latest.values())
    rules = _rule_rows(considered)
    characters, unmatched = _character_rows(db, project_id=project.id, reports=reports)
    findings = _consistency_findings(db, project)
    # 「这一集还没有通过终审」是还没做，不是做坏了：在整剧结论里按待复核计，
    # 否则同一份回执一边提示「按待复核处理」，一边把总结论写成未通过。
    for row in findings:
        if row["code"] in PENDING_CONSISTENCY_CODES and row["level"] == "阻断":
            row["level"] = "待复核"
    blockers = [row for row in findings if row["level"] == "阻断"]
    pending = [row for row in findings if row["level"] == "待复核"]

    issue_total = sum(report.issue_count for report in considered)
    fail_total = sum(report.fail_count for report in considered)
    # 角色级阻断不走合集结论，但意味着这个角色在不止一集出了问题、需要整剧回看，
    # 所以与逐集阻断、交付一致性阻断一起算整剧未通过。
    character_blockers = [row for row in characters if row["level"] == "阻断"]
    if counts["FAIL"] or blockers or character_blockers:
        result = "FAIL"
    elif counts["REVIEW_REQUIRED"] or missing or characters or pending:
        result = "REVIEW_REQUIRED"
    else:
        result = "PASS"

    hints: list[str] = []
    if missing:
        numbers = "、".join(f"第 {number} 集" for number in missing)
        hints.append(f"尚未出结论的集：{numbers}，整剧结论按待复核处理")
    if pending:
        episodes_text = "、".join(
            f"第 {row['episode']} 集" for row in pending if row.get("episode")
        )
        hints.append(
            f"{episodes_text or '有集'}尚未通过终审，终审通过后整剧结论才成立"
        )
    if counts["FAIL"]:
        hints.append(f"{counts['FAIL']} 集存在阻断项，需返工后重新质检才算闭环")
    if character_blockers:
        names = "、".join(row["character"] for row in character_blockers)
        hints.append(f"角色级阻断：{names}，需按角色整剧回看后重检")
    if characters and not character_blockers:
        names = "、".join(row["character"] for row in characters[:3])
        more = f" 等 {len(characters)} 个角色" if len(characters) > 3 else ""
        hints.append(f"{names}{more} 存在跨集一致性问题，建议按角色统一回看相关集")
    if unmatched:
        hints.append(f"{unmatched} 条角色维度问题未点名角色，未纳入归并，请在问题定位里补角色名")
    if unscoped:
        hints.append(f"{unscoped} 份非单集级报告未纳入逐集统计，另有目录级结论可单独查看")
    if not considered:
        hints.append("项目还没有单集级质检报告，先按集跑质检再生成整剧报告")

    coverage = (
        f"{max_number} 集计划，{len(considered)} 集已出结论"
        f"（通过 {counts['PASS']}、待复核 {counts['REVIEW_REQUIRED']}、未通过 {counts['FAIL']}），"
        f"未质检 {len(missing)} 集"
    )
    text = (
        f"整剧结论「{RESULT_LABELS.get(result, result)}」：{coverage}；"
        f"命中问题 {issue_total} 项（阻断 {fail_total}），涉及 {len(rules)} 条规则、"
        f"{len(characters)} 个角色；交付一致性差异 {len(findings)} 条"
        f"（阻断 {len(blockers)}、待终审 {len(pending)}）"
    )

    return {
        "project": project.code,
        "projectName": project.title,
        "result": result,
        "resultLabel": RESULT_LABELS.get(result, result),
        "plannedEpisodes": planned,
        "coveredEpisodes": len(considered),
        "missingEpisodes": missing,
        "unscopedReports": unscoped,
        "totals": {
            "episodes": max_number,
            "covered": len(considered),
            "pass": counts["PASS"],
            "review": counts["REVIEW_REQUIRED"],
            "fail": counts["FAIL"],
            "missing": len(missing),
            "issues": issue_total,
            "blocking": fail_total,
            "rules": len(rules),
            "characters": len(characters),
            "consistency": len(findings),
            "consistencyBlocking": len(blockers),
            "consistencyPending": len(pending),
        },
        "episodes": episodes,
        "rules": rules,
        "characters": characters,
        "consistency": findings,
        "coverage": coverage,
        "conclusion": text,
        "hints": hints,
        "at": utcnow().strftime("%Y-%m-%d %H:%M"),
    }
