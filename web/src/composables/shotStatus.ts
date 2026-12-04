/**
 * 镜头状态的中文口径。
 *
 * 后端镜头的初始状态是库里原样的 draft，确认后又会写成「候选」这类中文，
 * 同一个字段混着两种写法。直接把原值铺到分镜页，业务看到的是英文码，
 * 页头「几镜待生成」也按中文正则统计，draft 一条都数不进去，永远显示 0。
 */

const SHOT_STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  pending: '待生成',
  queued: '排队中',
  generating: '生成中',
  running: '生成中',
  planned: '已编排',
  ready: '待剪辑',
  approved: '已通过',
  locked: '已固化',
  archived: '已归档',
  failed: '生成失败',
  cancelled: '已取消',
}

/** 镜头状态说明：认得的英文码翻成中文，认不出的原样返回，空值给一句兜底。 */
export function shotStatusText(value: unknown, fallback = '未开始'): string {
  const code = String(value ?? '').trim()
  if (!code) return fallback
  return SHOT_STATUS_LABELS[code] ?? code
}

/** 还等着出画面的镜头：草稿与待生成都算，生成中与排队中也算。
 * 与页头「N 镜待生成」同一个口径，避免两个数字各算一套。
 */
export function isShotPending(value: unknown): boolean {
  const text = shotStatusText(value)
  return /草稿|待生成|生成中|排队中|待检|执行中/.test(text)
}

const QUALITY_LABELS: Record<string, string> = {
  pass: '通过',
  passed: '通过',
  fail: '不通过',
  failed: '不通过',
  pending: '待质检',
  unchecked: '未质检',
}

/** 镜头质检结论：PASS / FAIL 这类英文码翻成中文，与质检页的说法一致。 */
export function qualityText(value: unknown, fallback = '未质检'): string {
  const code = String(value ?? '').trim()
  if (!code) return fallback
  return QUALITY_LABELS[code.toLowerCase()] ?? code
}

/** 镜头时长：后端给的是「5s」这种写法，页头却写「10 秒」，同一页统一成中文单位。 */
export function shotDurationText(value: unknown, fallback = '—'): string {
  const raw = String(value ?? '').trim()
  if (!raw) return fallback
  const match = /^(\d+(?:\.\d+)?)\s*(?:s|sec|秒)?$/i.exec(raw)
  return match ? `${match[1]} 秒` : raw
}
