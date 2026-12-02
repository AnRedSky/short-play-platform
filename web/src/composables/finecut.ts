/** 精剪（CUT-11）：变速、转场、调色的取值口径与文案。
 *
 * 页面只管选值，边界与原因以后端回执为准；这里只放三件页面必须自洽的事：
 * 滑块与输入的取值规范、逐段草稿的合并、保存前的整轨载荷整理。
 */

export interface FinecutTransitionDraft {
  type: string
  durationMs: number
}

export interface FinecutColorDraft {
  brightness: number
  contrast: number
  saturation: number
  temperature: number
}

export interface FinecutItemDraft {
  asset: string
  label: string
  speed: number
  transition: FinecutTransitionDraft
  color: FinecutColorDraft
  sourceDurationMs: number
  effectiveDurationMs: number
  plain: boolean
}

export const FINECUT_SPEED_MIN = 0.5
export const FINECUT_SPEED_MAX = 2
export const FINECUT_SPEED_STEP = 0.05
export const FINECUT_TRANSITION_MIN_MS = 200
export const FINECUT_TRANSITION_MAX_MS = 1500
export const FINECUT_COLOR_MIN = -100
export const FINECUT_COLOR_MAX = 100

export const FINECUT_TRANSITIONS: { code: string; name: string }[] = [
  { code: 'none', name: '无' },
  { code: 'fade', name: '淡入淡出' },
  { code: 'dissolve', name: '叠化' },
  { code: 'wipeleft', name: '左侧擦除' },
  { code: 'slideup', name: '上滑' },
]

export const FINECUT_COLOR_FIELDS: { field: keyof FinecutColorDraft; name: string }[] = [
  { field: 'brightness', name: '亮度' },
  { field: 'contrast', name: '对比度' },
  { field: 'saturation', name: '饱和度' },
  { field: 'temperature', name: '色温' },
]

export function clampSpeed(value: number): number {
  if (!Number.isFinite(value)) return 1
  const clamped = Math.min(Math.max(value, FINECUT_SPEED_MIN), FINECUT_SPEED_MAX)
  return Math.round(clamped * 100) / 100
}

export function clampColor(value: number): number {
  if (!Number.isFinite(value)) return 0
  return Math.min(Math.max(Math.round(value), FINECUT_COLOR_MIN), FINECUT_COLOR_MAX)
}

export function clampTransitionMs(value: number): number {
  if (!Number.isFinite(value)) return FINECUT_TRANSITION_MIN_MS
  return Math.min(Math.max(Math.round(value), FINECUT_TRANSITION_MIN_MS), FINECUT_TRANSITION_MAX_MS)
}

export function emptyColor(): FinecutColorDraft {
  return { brightness: 0, contrast: 0, saturation: 0, temperature: 0 }
}

export function itemFromCard(card: Record<string, any>): FinecutItemDraft {
  const transition = (card.transition ?? {}) as Record<string, any>
  const color = (card.color ?? {}) as Record<string, any>
  return {
    asset: String(card.asset ?? ''),
    label: String(card.label ?? ''),
    speed: clampSpeed(Number(card.speed ?? 1)),
    transition: {
      type: String(transition.type ?? 'none'),
      durationMs: Number(transition.durationMs ?? 0),
    },
    color: {
      brightness: clampColor(Number(color.brightness ?? 0)),
      contrast: clampColor(Number(color.contrast ?? 0)),
      saturation: clampColor(Number(color.saturation ?? 0)),
      temperature: clampColor(Number(color.temperature ?? 0)),
    },
    sourceDurationMs: Number(card.sourceDurationMs ?? 0),
    effectiveDurationMs: Number(card.effectiveDurationMs ?? 0),
    plain: Boolean(card.plain),
  }
}

/** 逐段草稿转保存载荷：默认值不写进载荷，后端据此判断这一段有没有做精剪。 */
export function toSavePayload(items: FinecutItemDraft[]) {
  return items.map((item) => {
    const colorChanged = FINECUT_COLOR_FIELDS.some((entry) => Number(item.color[entry.field]) !== 0)
    const transitionChanged =
      item.transition.type !== 'none' && Number(item.transition.durationMs) > 0
    return {
      asset: item.asset,
      speed: Number(item.speed),
      transition: transitionChanged
        ? { type: item.transition.type, durationMs: Number(item.transition.durationMs) }
        : null,
      color: colorChanged ? { ...item.color } : null,
    }
  })
}

/** 变速后的时长：按倍率折算并取整，用于页面即时预告，最终以后端回执为准。 */
export function effectiveMs(sourceDurationMs: number, speed: number): number {
  const rate = clampSpeed(speed)
  return Math.max(Math.round(Number(sourceDurationMs || 0) / rate), 0)
}

export function finecutTotals(items: FinecutItemDraft[], firstTransitionIgnored = true) {
  let duration = 0
  let transitionMs = 0
  let changed = 0
  items.forEach((item, index) => {
    const span = effectiveMs(item.sourceDurationMs, item.speed)
    const overlap =
      index === 0 && firstTransitionIgnored
        ? 0
        : item.transition.type !== 'none'
          ? Number(item.transition.durationMs || 0)
          : 0
    duration += span - overlap
    transitionMs += overlap
    if (
      item.speed !== 1 ||
      overlap > 0 ||
      FINECUT_COLOR_FIELDS.some((entry) => Number(item.color[entry.field]) !== 0)
    ) {
      changed += 1
    }
  })
  return { durationMs: Math.max(duration, 0), transitionMs, changed }
}

export function finecutSummary(items: FinecutItemDraft[]): string {
  const totals = finecutTotals(items)
  if (!totals.changed) return '精剪参数均为默认值，成片按原样拼接'
  return `${totals.changed} 段做了精剪：转场合计 ${(totals.transitionMs / 1000).toFixed(1)} 秒，成片时长 ${(totals.durationMs / 1000).toFixed(1)} 秒`
}

export function speedLabel(speed: number): string {
  const rate = clampSpeed(speed)
  if (Math.abs(rate - 1) < 1e-6) return '原速'
  return rate > 1 ? `加快 ${rate.toFixed(2)} 倍` : `放慢 ${rate.toFixed(2)} 倍`
}

export function transitionLabel(type: string, durationMs: number): string {
  if (type === 'none' || !durationMs) return '无转场'
  const name = FINECUT_TRANSITIONS.find((entry) => entry.code === type)?.name ?? type
  return `${name} ${durationMs} 毫秒`
}

export function colorLabel(color: FinecutColorDraft): string {
  const parts = FINECUT_COLOR_FIELDS.filter((entry) => Number(color[entry.field]) !== 0).map(
    (entry) => `${entry.name}${Number(color[entry.field]) > 0 ? '+' : ''}${color[entry.field]}`,
  )
  return parts.length ? parts.join('、') : '未调色'
}

/** 精剪对齐口径：保存时音频轨与字幕轨是否跟着新时间轴走了、有没有条目被片尾截断。 */
export interface FinecutSync {
  aligned: boolean
  audio: { clips: number; moved: number }
  subtitle: { clips: number; moved: number }
  trimmed: number
  totalMs: number
  note: string
}

/** 后端回执的原始形状：字段可能缺失，统一在这里收口成上面那份口径。 */
interface RawSync {
  aligned?: unknown
  audio?: { clips?: unknown; moved?: unknown } | null
  subtitle?: { clips?: unknown; moved?: unknown } | null
  trimmed?: unknown
  totalMs?: unknown
  note?: unknown
}

function countOf(value: unknown): number {
  const parsed = Number(value ?? 0)
  return Number.isFinite(parsed) ? parsed : 0
}

export function syncFromCard(card: { sync?: unknown } | undefined): FinecutSync {
  const sync = (card?.sync ?? {}) as RawSync
  return {
    aligned: Boolean(sync.aligned),
    audio: { clips: countOf(sync.audio?.clips), moved: countOf(sync.audio?.moved) },
    subtitle: {
      clips: countOf(sync.subtitle?.clips),
      moved: countOf(sync.subtitle?.moved),
    },
    trimmed: countOf(sync.trimmed),
    totalMs: countOf(sync.totalMs),
    note: String(sync.note ?? ''),
  }
}

export function syncTone(sync: FinecutSync): 'ok' | 'warn' | 'muted' {
  if (!sync.aligned) return 'muted'
  return sync.trimmed > 0 ? 'warn' : 'ok'
}

export function syncLabel(sync: FinecutSync): string {
  if (!sync.aligned) return '尚未对齐（保存精剪后自动对齐）'
  const parts = [
    `音频 ${sync.audio.clips} 条（位移 ${sync.audio.moved} 条）`,
    `字幕 ${sync.subtitle.clips} 条（位移 ${sync.subtitle.moved} 条）`,
  ]
  if (sync.trimmed > 0) parts.push(`${sync.trimmed} 条越过片尾已截断`)
  return `已按新时间轴对齐：${parts.join('，')}`
}
