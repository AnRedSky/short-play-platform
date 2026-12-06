/** 剧本状态文案：后端原始状态与定稿结果统一在这里翻译，页头不直接露英文值。 */
import type { Row } from '../../../../services/types.ts'

const LABELS: Record<string, string> = {
  draft: '草稿',
  reviewing: '审核中',
  approved: '已通过',
  rejected: '已退回',
}

export function scriptStatusLabel(script?: Row, finalConfirmed = false): string {
  if (finalConfirmed) return '已定稿'
  const raw = String(script?.status ?? '').trim()
  return LABELS[raw] ?? (raw || '未建版')
}

/** 版本号统一写成「第 N 版」，不把后端原始 v4 直接摆到界面上。 */
export function scriptVersionText(version: unknown): string {
  const raw = String(version ?? '')
    .replace(/^v/i, '')
    .trim()
  return raw ? `第 ${raw} 版` : '未建版'
}
