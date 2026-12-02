"""RND-09 成本分摊：把用量台账归集到集，并按统一口径折算人天。

本模块只做纯计算，不挂路由、不读页面：预研结论要能被复算，就必须有可跑的算法；
但在预算未立项前不进入生产主链，避免半成品口径影响对外报价。

分摊分两步。第一步直接归集：用量记录自带集号或镜头号的，直接计入该集，不做任何摊派。
第二步按权重分摊：项目级记录（素材检索、整剧转码、内容审核等）先按能力归成池，
再按该能力的权重基（镜头时长、镜头数、集时长、均分）在本项目各集之间按比例摊开。
金额一律摊到分，尾差由权重最大的集吸收，并在逐能力对账里单列，保证“分摊合计等于账单价”。
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")

BASIS_SHOT_SECONDS = "镜头时长"
BASIS_SHOT_COUNT = "镜头数"
BASIS_EPISODE_SECONDS = "集时长"
BASIS_EVEN = "均分"

# 能力到权重基：视频类跟着镜头走，语音与转码跟着集时长走，出图与审核跟着镜头数走，
# 文本类与素材无关，按集均分最不容易被质疑。
CAPABILITY_BASIS: dict[str, str] = {
    "video_generation": BASIS_SHOT_SECONDS,
    "video_edit": BASIS_SHOT_SECONDS,
    "lip_sync": BASIS_SHOT_SECONDS,
    "digital_human": BASIS_SHOT_SECONDS,
    "video_processing": BASIS_SHOT_SECONDS,
    "media_transcode": BASIS_EPISODE_SECONDS,
    "tts": BASIS_EPISODE_SECONDS,
    "asr": BASIS_EPISODE_SECONDS,
    "music_generation": BASIS_EPISODE_SECONDS,
    "image_generation": BASIS_SHOT_COUNT,
    "image_edit": BASIS_SHOT_COUNT,
    "visual_understanding": BASIS_SHOT_COUNT,
    "content_moderation": BASIS_SHOT_COUNT,
    "text_generation": BASIS_EVEN,
    "reasoning": BASIS_EVEN,
}

# 人天折算参数：系统没有工时填报，只能由人工动作反推。数值是可调口径，
# 随报表一起返回，避免“算出来的天数说不清依据”。
LABOR_EVENT_DAYS: dict[str, Decimal] = {
    "script_review": Decimal("0.5"),
    "storyboard_lock": Decimal("0.3"),
    "final_review": Decimal("0.5"),
    "delivery_pack": Decimal("0.2"),
}
SUBTITLE_SENTENCES_PER_DAY = Decimal("300")


@dataclass(frozen=True)
class EpisodeWeight:
    """一集的权重来源：成片时长、镜头时长与镜头数各自独立，缺哪个就在对应基上退让。"""

    episode_number: int
    output_seconds: float = 0.0
    shot_seconds: float = 0.0
    shots: int = 0


def allocation_basis(capability: str) -> str:
    return CAPABILITY_BASIS.get(capability, BASIS_EVEN)


def basis_weights(basis: str, weights: dict[int, EpisodeWeight]) -> tuple[dict[int, float], str]:
    """按基取权重；某一基在全项目都为 0 时退化为均分，并说明退化原因。"""
    values: dict[int, float] = {}
    for number, item in weights.items():
        if basis == BASIS_SHOT_COUNT:
            values[number] = float(item.shots)
        elif basis == BASIS_SHOT_SECONDS:
            values[number] = float(item.shot_seconds or item.output_seconds)
        elif basis == BASIS_EPISODE_SECONDS:
            values[number] = float(item.output_seconds or item.shot_seconds)
        else:
            values[number] = 1.0
    if basis != BASIS_EVEN and sum(values.values()) <= 0:
        return {number: 1.0 for number in weights}, f"{basis}无可用数据，按集均分"
    return values, ""


def _cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def _split(amount: Decimal, values: dict[int, float]) -> dict[int, Decimal]:
    """按权重把一笔金额摊到各集：先摊到分，差额由权重最大的集吸收。"""
    total = sum(values.values())
    if total <= 0 or not values:
        return {}
    shares = {
        number: _cents(amount * Decimal(str(weight)) / Decimal(str(total)))
        for number, weight in values.items()
    }
    gap = amount - sum(shares.values(), Decimal("0"))
    if gap != 0:
        target = max(values, key=lambda number: (values[number], number))
        shares[target] = shares[target] + gap
    return shares


def allocate(
    records: list[dict],
    weights: dict[int, EpisodeWeight],
    *,
    currency: str = "CNY",
) -> dict:
    """按集出成本表并做守恒校验。

    records 每项需带 capability、amount，可选 episode_number（台账集号）与 shot_episode
    （由镜头反查出的集号）。两者都没有即视为项目级记录，进入分摊池。
    """
    episodes = sorted(weights)
    direct = {number: Decimal("0") for number in episodes}
    allocated = {number: Decimal("0") for number in episodes}
    pools: dict[str, Decimal] = {}
    basis_notes: list[str] = []
    bill_by_capability: dict[str, Decimal] = {}
    direct_by_capability: dict[str, Decimal] = {}
    unassigned = Decimal("0")

    for row in records:
        capability = str(row.get("capability") or "unknown")
        amount = Decimal(str(row.get("amount") or 0))
        bill_by_capability[capability] = bill_by_capability.get(capability, Decimal("0")) + amount
        picked = row.get("episode_number")
        if picked is None:
            picked = row.get("shot_episode")
        if picked is not None and picked in direct:
            direct[picked] += amount
            direct_by_capability[capability] = (
                direct_by_capability.get(capability, Decimal("0")) + amount
            )
        else:
            pools[capability] = pools.get(capability, Decimal("0")) + amount

    for capability, amount in pools.items():
        basis = allocation_basis(capability)
        values, note = basis_weights(basis, weights)
        if not episodes:
            unassigned += amount
            continue
        if note:
            basis_notes.append(f"{capability}：{note}")
        for number, share in _split(amount, values).items():
            allocated[number] += share

    rows = []
    grand = sum(direct.values(), Decimal("0")) + sum(allocated.values(), Decimal("0"))
    for number in episodes:
        item = weights[number]
        total = direct[number] + allocated[number]
        minutes = Decimal(str(item.output_seconds or item.shot_seconds)) / Decimal("60")
        rows.append(
            {
                "episode_number": number,
                "direct": _cents(direct[number]),
                "allocated": _cents(allocated[number]),
                "total": _cents(total),
                "share": float(_cents(total / grand * Decimal("100"))) if grand else 0.0,
                "cost_per_minute": _cents(total / minutes) if minutes > 0 else None,
            }
        )

    capabilities = []
    mismatched = []
    for capability in sorted(bill_by_capability):
        bill = bill_by_capability[capability]
        direct_amount = direct_by_capability.get(capability, Decimal("0"))
        pool = pools.get(capability, Decimal("0"))
        settled = direct_amount + (pool if episodes else Decimal("0"))
        gap = _cents(bill - settled)
        if gap != 0:
            mismatched.append({"capability": capability, "gap": float(gap)})
        capabilities.append(
            {
                "capability": capability,
                "basis": allocation_basis(capability),
                "bill": _cents(bill),
                "direct": _cents(direct_amount),
                "allocated": _cents(settled - direct_amount),
                "total": _cents(settled),
                "gap": gap,
            }
        )

    return {
        "currency": currency,
        "episodes": rows,
        "capabilities": capabilities,
        "totals": {
            "bill": _cents(sum(bill_by_capability.values(), Decimal("0"))),
            "direct": _cents(sum(direct.values(), Decimal("0"))),
            "allocated": _cents(sum(allocated.values(), Decimal("0"))),
            "total": _cents(
                sum(direct.values(), Decimal("0")) + sum(allocated.values(), Decimal("0"))
            ),
            "unassigned": _cents(unassigned),
        },
        "reconciliation": {
            "ok": not mismatched and unassigned == 0,
            "mismatched": mismatched,
            "basis_notes": basis_notes,
            "rule": "逐能力分摊合计须等于账单价，尾差由权重最大的集吸收并在此列明",
        },
    }


def labor_days(events: dict[str, int], *, subtitle_sentences: int = 0) -> dict:
    """按人工动作反推折算人天：动作次数乘标准工时，字幕按句数折天。"""
    items = []
    total = Decimal("0")
    for name, days in LABOR_EVENT_DAYS.items():
        count = int(events.get(name, 0) or 0)
        if count <= 0:
            continue
        amount = days * count
        total += amount
        items.append({"event": name, "count": count, "days": float(amount)})
    if subtitle_sentences > 0:
        amount = (Decimal(subtitle_sentences) / SUBTITLE_SENTENCES_PER_DAY).quantize(CENT)
        total += amount
        items.append(
            {"event": "subtitle_proof", "count": subtitle_sentences, "days": float(amount)}
        )
    return {
        "items": items,
        "total_days": float(total.quantize(CENT)),
        "params": {
            **{name: float(days) for name, days in LABOR_EVENT_DAYS.items()},
            "subtitle_sentences_per_day": float(SUBTITLE_SENTENCES_PER_DAY),
        },
        "note": "折算人天由人工动作反推，用于产能与报价参考，不替代工时填报",
    }
