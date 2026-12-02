"""S7·CUT-11 精剪：变速、转场、调色三类编辑动作的规则与效果计算。

三类动作都会改动成片节奏，口径必须一次说清：

* 变速只动播放速度，不动素材内容。倍率限定在零点五到两倍之间：再快会把动作压成
  幻灯片，再慢会让帧间重复明显，两类都不像成片，宁可让用户分成两段剪。
* 转场只作用在相邻两段之间，时长上限取前后两段效果时长各自的一半。转场是「叠加
  消耗」，一段三秒的镜头挂上一秒半转场就没剩几帧可看，所以按相邻段落算上限。
* 调色四个参数按百分制给：亮度、对比度、饱和度、色温，零表示不调。色温不按开尔文
  让用户填，是因为剪辑同学说的是「偏暖一点」，不是「降到四千八」。

重排口径：变速与转场会让后续片段的起点整体前移，保存精剪时按效果时长重写视频轨的
起止毫秒，时间线自身的时间轴与成片一致。

音画对齐口径：视频轨重排之后，音频轨与字幕轨若仍停在旧时间轴上，成片就会出现
「人在动、声音落后半拍」的错位。保存时按「旧时间点到新时间点」的分段映射一并重排：

* 对白、音乐与音效只平移起点，不按倍率折时长。变速只改画面节奏，把对白按倍率压短
  会变调，宁可让它顺延到下一段，也不动声音本身。
* 字幕起止都随画面缩放。字幕是文字，压短或拉长都不会失真，跟着画面走才对得上口型。
* 位移后越过片尾的条目按成片时长截断，并单独计数，N 条被截断这件事要能回显。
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


# 需要跟着视频轨一起重排的音频轨：对白、音乐、音效三类都按绝对毫秒落在时间轴上。
AUDIO_TRACK_KINDS = ("dialogue", "music", "sfx")
SUBTITLE_TRACK_KIND = "subtitle"

# 字幕最短展示时长：与渲染层保持一致，重排后短于它的字幕按这个下限兜住。
SUBTITLE_MIN_MS = 800


def build_time_map(video_items: list[dict], plans: list[dict]) -> list[dict]:
    """旧时间点到新时间点的分段映射：逐段记下重排前的起止与重排后的起止。

    变速让段内时间按倍率压缩，转场让段间产生叠加，所以只能逐段建映射，
    不能用一个总倍率整体缩放——那会把转场吃掉的那点时间也当成均匀压缩。
    """
    by_asset = {plan["asset"]: plan for plan in plans}
    segments: list[dict] = []
    for item in video_items:
        key = _key_of(item)
        plan = by_asset.get(key)
        if plan is None:
            continue
        old_start = max(int(item.get("start") or 0), 0)
        # 旧区间取片段当前存的起止：二次保存时它已经不是「起点加源时长」了，
        # 按源时长重算会把上一版的结果当成旧区间，映射一次就漂一次。
        stored_end = int(item.get("end") or 0)
        old_end = stored_end if stored_end > old_start else old_start + plan["sourceDurationMs"]
        if old_end <= old_start:
            continue
        segments.append(
            {
                "asset": key,
                "oldStart": old_start,
                "oldEnd": old_end,
                "newStart": plan["start"],
                "newEnd": plan["end"],
                "speed": plan["speed"] or DEFAULT_SPEED,
            }
        )
    segments.sort(key=lambda segment: segment["oldStart"])
    return segments


def remap_point(segments: list[dict], value_ms: int) -> int:
    """把一个旧时间点换算成新时间点；落在空隙或两头时按相邻段边界线性补齐。"""
    value = max(int(value_ms or 0), 0)
    if not segments:
        return value
    first, last = segments[0], segments[-1]
    if value <= first["oldStart"]:
        return max(value + (first["newStart"] - first["oldStart"]), 0)
    if value >= last["oldEnd"]:
        return last["newEnd"] + (value - last["oldEnd"])
    for segment in segments:
        if segment["oldStart"] <= value < segment["oldEnd"]:
            # 段内按比例落位：旧段与新区间的长度比就是这一段的实际压缩比，
            # 取比例而不是取倍率，二次保存时也不会把上一版的结果再折一次。
            old_span = segment["oldEnd"] - segment["oldStart"]
            new_span = segment["newEnd"] - segment["newStart"]
            ratio = (value - segment["oldStart"]) / old_span if old_span > 0 else 0.0
            return segment["newStart"] + int(round(ratio * new_span))
    for previous, following in zip(segments, segments[1:], strict=False):
        if previous["oldEnd"] <= value < following["oldStart"]:
            old_span = following["oldStart"] - previous["oldEnd"]
            new_span = following["newStart"] - previous["newEnd"]
            ratio = 0.0 if old_span <= 0 else (value - previous["oldEnd"]) / old_span
            return previous["newEnd"] + int(round(new_span * ratio))
    return value


def remap_tracks(
    tracks: list, segments: list[dict], total_ms: int
) -> tuple[list, dict]:
    """按视频轨的新时间轴重排音频轨与字幕轨，并回一份对齐口径的计数。

    视频轨与特效轨原样保留：前者已由精剪写回，后者不按时间轴取源。
    """
    stats = {
        "audioClips": 0,
        "audioMoved": 0,
        "subtitleClips": 0,
        "subtitleMoved": 0,
        "trimmed": 0,
        "totalMs": max(int(total_ms or 0), 0),
    }
    result: list = []
    for track in tracks or []:
        if not isinstance(track, dict):
            result.append(track)
            continue
        kind = str(track.get("kind") or "")
        items = track.get("items") or []
        if kind in AUDIO_TRACK_KINDS:
            rebuilt, moved = _remap_audio_items(items, segments, stats)
            stats["audioClips"] += len(rebuilt)
            stats["audioMoved"] += moved
            result.append({**track, "items": rebuilt})
            continue
        if kind == SUBTITLE_TRACK_KIND:
            rebuilt, moved = _remap_subtitle_items(items, segments, stats)
            stats["subtitleClips"] += len(rebuilt)
            stats["subtitleMoved"] += moved
            result.append({**track, "items": rebuilt})
            continue
        result.append(track)
    return result, stats


def _remap_audio_items(items: list, segments: list[dict], stats: dict) -> tuple[list, int]:
    rebuilt: list = []
    moved = 0
    total_ms = stats["totalMs"]
    for item in items:
        if not isinstance(item, dict) or "start" not in item:
            rebuilt.append(item)
            continue
        start = max(int(item.get("start") or 0), 0)
        end = max(int(item.get("end") or start), start)
        span = end - start
        new_start = remap_point(segments, start)
        new_end = new_start + span
        if total_ms and new_start >= total_ms:
            # 整段越过了新片尾：按片尾回顶，宁可压到最后一帧也不能凭空消失。
            stats["trimmed"] += 1
            new_end = total_ms
            new_start = max(total_ms - span, 0)
        elif total_ms and new_end > total_ms:
            stats["trimmed"] += 1
            new_end = total_ms
        if new_start != start:
            moved += 1
        rebuilt.append({**item, "start": new_start, "end": new_end})
    return rebuilt, moved


def _remap_subtitle_items(items: list, segments: list[dict], stats: dict) -> tuple[list, int]:
    rebuilt: list = []
    moved = 0
    total_ms = stats["totalMs"]
    for item in items:
        if not isinstance(item, dict):
            rebuilt.append(item)
            continue
        if "start" not in item:
            rebuilt.append(item)
            continue
        start = max(int(item.get("start") or 0), 0)
        end = max(int(item.get("end") or start), start)
        new_start = remap_point(segments, start)
        new_end = remap_point(segments, end)
        if total_ms and new_end > total_ms:
            # 字幕不许越过片尾：按片尾收回并计数，肉眼能看出被截断的是哪一条。
            stats["trimmed"] += 1
            new_end = total_ms
        if new_end - new_start < SUBTITLE_MIN_MS:
            # 最短展示时长只在还放得下时兜底；已经贴到片尾的最后一句保持压缩后的长度，
            # 不把它往前拽，否则最后一句会早于它该出现的那一刻。
            widened = new_start + SUBTITLE_MIN_MS
            if not total_ms or widened <= total_ms:
                new_end = widened
        if new_start != start or new_end != end:
            moved += 1
        rebuilt.append({**item, "start": new_start, "end": new_end})
    return rebuilt, moved


def sync_card(stats: dict | None, *, total_ms: int = 0) -> dict:
    """对齐口径回执：卡片与保存回执共用这一份，页面不必自己推算。"""
    if not stats:
        return {
            "aligned": False,
            "audio": {"clips": 0, "moved": 0},
            "subtitle": {"clips": 0, "moved": 0},
            "trimmed": 0,
            "totalMs": max(int(total_ms or 0), 0),
            "note": "还没有按新时间轴对齐过：保存精剪后，音频轨与字幕轨会一并重排",
        }
    aligned = bool(stats.get("audioMoved") or stats.get("subtitleMoved"))
    return {
        "aligned": aligned,
        "audio": {
            "clips": int(stats.get("audioClips") or 0),
            "moved": int(stats.get("audioMoved") or 0),
        },
        "subtitle": {
            "clips": int(stats.get("subtitleClips") or 0),
            "moved": int(stats.get("subtitleMoved") or 0),
        },
        "trimmed": int(stats.get("trimmed") or 0),
        "totalMs": max(int(stats.get("totalMs") or total_ms or 0), 0),
        "note": "对白、音乐与音效只按新时间轴平移，不做变速；字幕随画面缩放",
    }


def hints(totals: dict, sync: dict | None = None) -> list[str]:
    tips = ["变速与转场会改动成片节奏；保存时音频轨与字幕轨会按新时间轴一并重排"]
    if totals["transitionMs"]:
        tips.append("转场按相邻片段叠加计算，总时长已扣掉转场合计")
    if sync and sync.get("aligned"):
        audio = sync["audio"]
        subtitle = sync["subtitle"]
        tips.append(
            f"已对齐：音频 {audio['clips']} 条（位移 {audio['moved']} 条），"
            f"字幕 {subtitle['clips']} 条（位移 {subtitle['moved']} 条）"
        )
    if sync and sync.get("trimmed"):
        tips.append(f"{sync['trimmed']} 条越过片尾，已按成片时长截断，请复核结尾")
    tips.append("对白只平移不变速，字幕随画面缩放；仍建议导出前复核一遍音画对齐")
    return tips

