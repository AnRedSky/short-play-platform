import type { Row } from '../services/types.ts'

/**
 * 分集时长只认真实数据：时间线里最靠后的片段终点，其次是时间线自带的时长文案。
 *
 * 早前这一页把「集数 × 一点五分钟」当成时长合计展示，那是在没有数据时凭空造一个数；
 * 这里宁可给「—」，也不按集数估算。
 */
export function parseDurationText(value: unknown): number | null {
  const text = String(value ?? '').trim()
  if (!text || text === '—' || text === '-') return null
  // 00:12 / 01:02:03
  const clock = text.match(/^(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?$/)
  if (clock) {
    const [, first, second, third] = clock
    return third === undefined
      ? (Number(first) * 60 + Number(second)) * 1000
      : (Number(first) * 3600 + Number(second) * 60 + Number(third)) * 1000
  }
  const numbers: Record<string, number> = {}
  const pattern = /(\d+(?:\.\d+)?)\s*(小时|时|分钟|分|秒)/g
  let match: RegExpExecArray | null
  while ((match = pattern.exec(text)) !== null) {
    const unit = match[2]
    const scale = unit === '小时' || unit === '时' ? 3600000 : unit === '秒' ? 1000 : 60000
    numbers[scale] = Number(match[1]) * scale
  }
  const total = Object.values(numbers).reduce((sum, part) => sum + part, 0)
  return total > 0 ? total : null
}

/** 时间线里所有轨道的片段终点取最大值；没有片段说明这一集还没有可计时的内容。 */
export function timelineDurationMs(timeline: Row | null | undefined): number | null {
  if (!timeline) return null
  const tracks = Array.isArray(timeline.trackItems) ? (timeline.trackItems as Row[]) : []
  let end = 0
  for (const track of tracks) {
    const items = Array.isArray(track.items) ? (track.items as Row[]) : []
    for (const item of items) {
      const value = Number(item.end ?? 0)
      if (Number.isFinite(value) && value > end) end = value
    }
  }
  if (end > 0) return end
  return parseDurationText(timeline.duration)
}

export function episodeDurationMs(row: Row, timeline: Row | null | undefined): number | null {
  return timelineDurationMs(timeline) ?? parseDurationText(row.duration)
}

export interface DurationTotals {
  totalMs: number
  covered: number
  missing: number
}

/** 合计只累加真的有数据的那几集，并如实报出还有几集算不出来。 */
export function durationTotals(rows: Row[], timelineFor: (row: Row) => Row | null | undefined): DurationTotals {
  let totalMs = 0
  let covered = 0
  for (const row of rows) {
    const value = episodeDurationMs(row, timelineFor(row))
    if (value === null) continue
    totalMs += value
    covered += 1
  }
  return { totalMs, covered, missing: Math.max(rows.length - covered, 0) }
}

/** 与渲染成功提示同一口径：不足一分钟只给秒，一小时内给分秒，超过一小时补上小时。 */
export function formatDurationText(ms: number): string {
  const seconds = Math.max(Math.round(ms / 1000), 0)
  if (seconds < 60) return `${seconds} 秒`
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) {
    return `${minutes} 分 ${String(seconds % 60).padStart(2, '0')} 秒`
  }
  const hours = Math.floor(minutes / 60)
  return `${hours} 小时 ${String(minutes % 60).padStart(2, '0')} 分`
}
