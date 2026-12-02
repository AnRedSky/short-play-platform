"""S7·CUT-11 精剪：变速、转场、调色三类编辑动作的规则与效果计算。

三类动作都会改动成片节奏，口径必须一次说清：

* 变速只动播放速度，不动素材内容。倍率限定在零点五到两倍之间：再快会把动作压成
  幻灯片，再慢会让帧间重复明显，两类都不像成片，宁可让用户分成两段剪。
* 转场只作用在相邻两段之间，时长上限取前后两段效果时长各自的一半。转场是「叠加
  消耗」，一段三秒的镜头挂上一秒半转场就没剩几帧可看，所以按相邻段落算上限。
* 调色四个参数按百分制给：亮度、对比度、饱和度、色温，零表示不调。色温不按开尔文
  让用户填，是因为剪辑同学说的是「偏暖一点」，不是「降到四千八」。

重排口径：变速与转场会让后续片段的起点整体前移，保存精剪时按效果时长重写视频轨的
起止毫秒，时间线自身的时间轴与成片一致；音频轨与字幕轨不会被悄悄挪动，卡片里明确
提示「改完请核对音画对齐」，宁可让人复核一次，也不做看不见的位移。
"""

from __future__ import annotations

import hashlib
import json

SPEED_MIN = 0.5
SPEED_MAX = 2.0

# 转场代号沿用 ffmpeg 的 xfade 名称，渲染层直接取用，避免两套名字互相翻译。
TRANSITIONS: dict[str, str] = {
    "none": "无",
    "fade": "淡入淡出",
    "dissolve": "叠化",
    "wipeleft": "左侧擦除",
    "slideup": "上滑",
}

TRANSITION_MIN_MS = 200
TRANSITION_MAX_MS = 1500

COLOR_FIELDS: dict[str, str] = {
    "brightness": "亮度",
    "contrast": "对比度",
    "saturation": "饱和度",
    "temperature": "色温",
}

COLOR_MIN = -100
COLOR_MAX = 100

# 未改动时的默认值：变速一倍、无转场、调色全零。
DEFAULT_SPEED = 1.0
DEFAULT_COLOR = {field: 0 for field in COLOR_FIELDS}


class FinecutError(Exception):
    """精剪参数不合法，由服务层翻译成校验错误回执。"""

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


def _speed(value) -> float:
    if value in (None, ""):
        return DEFAULT_SPEED
    try:
        speed = float(value)
    except (TypeError, ValueError):
        raise FinecutError("变速倍率必须是数字", details={"speed": value}) from None
    if speed < SPEED_MIN or speed > SPEED_MAX:
        raise FinecutError(
            f"变速倍率需在 {SPEED_MIN} 到 {SPEED_MAX} 之间",
            details={"speed": speed, "min": SPEED_MIN, "max": SPEED_MAX},
        )
    # 保留两位：页面滑块按零点零五步进，浮点噪声没必要写进校验和。
    return round(speed, 2)


def _transition(value) -> dict:
    if not value:
        return {"type": "none", "name": TRANSITIONS["none"], "durationMs": 0}
    if not isinstance(value, dict):
        raise FinecutError("转场写法应为对象", details={"transition": value})
    code = str(value.get("type") or "none").strip() or "none"
    if code not in TRANSITIONS:
        raise FinecutError(
            f"不支持的转场类型：{code}",
            details={"type": code, "allowed": list(TRANSITIONS)},
        )
    if code == "none":
        return {"type": "none", "name": TRANSITIONS["none"], "durationMs": 0}
    try:
        duration = int(value.get("durationMs") or 0)
    except (TypeError, ValueError):
        raise FinecutError("转场时长必须是整数毫秒", details={"transition": value}) from None
    if duration < TRANSITION_MIN_MS or duration > TRANSITION_MAX_MS:
        raise FinecutError(
            f"转场时长需在 {TRANSITION_MIN_MS} 到 {TRANSITION_MAX_MS} 毫秒之间",
            details={"durationMs": duration},
        )
    return {"type": code, "name": TRANSITIONS[code], "durationMs": duration}


def _color(value) -> dict:
    if not value:
        return dict(DEFAULT_COLOR)
    if not isinstance(value, dict):
        raise FinecutError("调色写法应为对象", details={"color": value})
    unknown = sorted(key for key in value if key not in COLOR_FIELDS)
    if unknown:
        raise FinecutError(
            f"不支持的调色参数：{'、'.join(unknown)}",
            details={"unknown": unknown, "allowed": list(COLOR_FIELDS)},
        )
    result = dict(DEFAULT_COLOR)
    for field, label in COLOR_FIELDS.items():
        raw = value.get(field)
        if raw in (None, ""):
            continue
        try:
            number = int(raw)
        except (TypeError, ValueError):
            raise FinecutError(
                f"{label}必须是整数", details={"field": field, "value": raw}
            ) from None
        if number < COLOR_MIN or number > COLOR_MAX:
            raise FinecutError(
                f"{label}需在 {COLOR_MIN} 到 {COLOR_MAX} 之间",
                details={"field": field, "value": number},
            )
        result[field] = number
    return result


def is_plain(speed: float, transition: dict, color: dict) -> bool:
    """是否等同于没做精剪：三项都是默认值时按原样拼接，不进转场链路。"""
    return (
        abs(speed - DEFAULT_SPEED) < 1e-6
        and transition.get("type") == "none"
        and all(not value for value in color.values())
    )


def _key_of(item: dict) -> str:
    for field in ("asset", "assetCode", "assetId", "id"):
        value = item.get(field)
        if value:
            return str(value)
    return ""


def _source_ms(item: dict) -> int:
    """片段源时长：优先取首次保存时钉下的源时长，避免二次保存把效果时长当源时长。"""
    pinned = int(item.get("sourceDurationMs") or 0)
    if pinned > 0:
        return pinned
    span = int(item.get("end") or 0) - int(item.get("start") or 0)
    return max(span, 0)


def normalize(payload_items: list[dict], *, video_items: list[dict]) -> dict:
    """按视频轨实际片段校验并归一逐段编辑，同时算出重排后的起止毫秒。

    只接受视频轨上真实存在的片段：传了不存在的引用直接拒绝，而不是静默丢弃，
    否则用户以为改了，成片却没变。
    """
    by_key: dict[str, dict] = {}
    order: list[str] = []
    for item in video_items:
        key = _key_of(item)
        if not key:
            continue
        if key not in by_key:
            order.append(key)
        by_key[key] = item

    payload_by_key: dict[str, dict] = {}
    for entry in payload_items or []:
        if not isinstance(entry, dict):
            raise FinecutError("逐段精剪写法应为对象", details={"item": entry})
        ref = str(entry.get("asset") or entry.get("code") or entry.get("id") or "").strip()
        if not ref:
            raise FinecutError("逐段精剪缺少片段引用", details={"item": entry})
        if ref not in by_key:
            raise FinecutError(
                f"视频轨上没有这个片段：{ref}", details={"asset": ref}
            )
        payload_by_key[ref] = entry

    plans: list[dict] = []
    cursor = 0
    previous_effective = 0
    for index, key in enumerate(order):
        source = by_key[key]
        entry = payload_by_key.get(key) or {}
        try:
            speed = _speed(entry.get("speed"))
            transition = _transition(entry.get("transition"))
            color = _color(entry.get("color"))
        except FinecutError as error:
            raise FinecutError(
                error.message, details={**error.details, "asset": key}
            ) from None
        source_ms = _source_ms(source)
        effective = int(round(source_ms / speed))
        if index == 0 and transition["type"] != "none":
            # 第一段没有「上一段」可接，转场无处落，直接在卡片里说明而不是报错。
            transition = {"type": "none", "name": TRANSITIONS["none"], "durationMs": 0}
        if transition["durationMs"]:
            limit = min(effective, previous_effective) // 2
            if transition["durationMs"] > limit:
                raise FinecutError(
                    f"转场时长超过相邻片段可用长度（上限 {limit} 毫秒）",
                    details={
                        "asset": key,
                        "durationMs": transition["durationMs"],
                        "limitMs": limit,
                    },
                )
        start = cursor - transition["durationMs"]
        start = max(start, 0)
        end = start + effective
        plans.append(
            {
                "asset": key,
                "speed": speed,
                "transition": transition,
                "color": color,
                "sourceDurationMs": source_ms,
                "effectiveDurationMs": effective,
                "start": start,
                "end": end,
                "plain": is_plain(speed, transition, color),
            }
        )
        cursor = end
        previous_effective = effective

    total_ms = plans[-1]["end"] if plans else 0
    transition_ms = sum(plan["transition"]["durationMs"] for plan in plans)
    return {
        "items": plans,
        "totals": {
            "clips": len(plans),
            "sourceMs": sum(plan["sourceDurationMs"] for plan in plans),
            "effectiveMs": sum(plan["effectiveDurationMs"] for plan in plans),
            "transitionMs": transition_ms,
            "durationMs": total_ms,
            "changed": sum(1 for plan in plans if not plan["plain"]),
        },
    }


def digest(totals: dict, items: list[dict]) -> str:
    """精剪指纹：参数一变就换指纹，成片与冻结记录据此判断是否同一版节奏。"""
    payload = {
        "totals": totals,
        "items": [
            {
                "asset": item["asset"],
                "speed": item["speed"],
                "transition": item["transition"],
                "color": item["color"],
            }
            for item in items
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def apply_to_items(items: list[dict], plans: list[dict]) -> list[dict]:
    """把归一后的编辑写回视频轨片段：编辑参数与重排后的起止毫秒一起落。"""
    by_asset = {plan["asset"]: plan for plan in plans}
    result: list[dict] = []
    for item in items:
        key = _key_of(item)
        plan = by_asset.get(key)
        if plan is None:
            result.append(item)
            continue
        updated = dict(item)
        if plan["plain"]:
            updated.pop("edits", None)
        else:
            updated["edits"] = {
                "speed": plan["speed"],
                "transition": {
                    "type": plan["transition"]["type"],
                    "durationMs": plan["transition"]["durationMs"],
                },
                "color": plan["color"],
            }
        updated["sourceDurationMs"] = plan["sourceDurationMs"]
        updated["start"] = plan["start"]
        updated["end"] = plan["end"]
        result.append(updated)
    return result


def summary(totals: dict) -> str:
    if not totals["changed"]:
        return "精剪参数均为默认值，成片按原样拼接"
    return (
        f"{totals['changed']} 段做了精剪：源时长 {totals['sourceMs'] / 1000:.1f} 秒，"
        f"转场合计 {totals['transitionMs'] / 1000:.1f} 秒，"
        f"成片时长 {totals['durationMs'] / 1000:.1f} 秒"
    )


def hints(totals: dict) -> list[str]:
    tips = ["变速与转场会改动成片节奏；音频轨与字幕轨仍按原时间轴，保存后请核对音画对齐"]
    if totals["transitionMs"]:
        tips.append("转场按相邻片段叠加计算，总时长已扣掉转场合计")
    return tips
