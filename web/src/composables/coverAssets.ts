import type { Row } from '../services/types.ts'

export type CoverRow = {
  asset: string
  label: string
  layoutCode: string
  resolution: string
  size: string
  scope: 'episode' | 'project'
  episode: number | null
  at: string
}

const LAYOUT_TEXT: Record<string, string> = {
  cover_vertical: '竖版封面',
  cover_horizontal: '横版宣传图',
  cover_square: '方图宣传图',
}

const REQUIRED_LAYOUTS = ['cover_vertical', 'cover_horizontal', 'cover_square']

/** 封面档位中文名：以档位表为准，后端未给名称时按代号兜底。 */
export function coverLabel(layoutCode: string, fallback = ''): string {
  return LAYOUT_TEXT[layoutCode] || fallback || '宣传图'
}

export function formatCoverSize(bytes: number): string {
  const value = Number(bytes) || 0
  if (value <= 0) return ''
  if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(Math.round(value / 1024), 1)} KB`
}

/** 已生成的封面清单：逐张给出用途、档位、分辨率与体积，页面不再自己算比例。 */
export function toCoverRows(rows?: Row[] | null): CoverRow[] {
  return (rows ?? [])
    .filter((row) => row && String(row.layout_code ?? '').trim())
    .map((row) => {
      const width = Number(row.width ?? 0)
      const height = Number(row.height ?? 0)
      const scope = String(row.scope ?? '') === 'project' ? 'project' : 'episode'
      const episode = scope === 'episode' ? Number(row.episode ?? 0) || null : null
      const base = coverLabel(String(row.layout_code ?? ''), String(row.label ?? ''))
      const label = episode ? `第 ${episode} 集${base}` : `整剧${base}`
      return {
        asset: String(row.asset ?? ''),
        label,
        layoutCode: String(row.layout_code ?? ''),
        resolution: width > 0 && height > 0 ? `${width}×${height}` : '',
        size: formatCoverSize(Number(row.size_bytes ?? 0)),
        scope,
        episode,
        at: String(row.at ?? ''),
      }
    })
}

/** 生成回执摘要：新出几张、复用几张，并说明是否带文字。 */
export function coverResultText(result?: Row | null): string {
  if (!result) return ''
  const created = Number(result.created ?? 0)
  const reused = Number(result.reused ?? 0)
  const parts = [`新生成 ${created} 张`]
  if (reused > 0) parts.push(`复用 ${reused} 张`)
  const fontHint = String(result.font_hint ?? '')
  if (fontHint) parts.push(fontHint)
  return `封面已就绪：${parts.join('，')}`
}

/** 缺档说明：只按同一用途（某集或整剧）比对档位，不同用途的封面不互相顶替。 */
export function missingCoverText(
  rows?: Row[] | null,
  scope: 'episode' | 'project' = 'episode',
  episode?: number | null,
): string {
  const scoped = toCoverRows(rows).filter((row) => {
    if (row.scope !== scope) return false
    return scope === 'project' || !episode || row.episode === Number(episode)
  })
  const existing = new Set(scoped.map((row) => row.layoutCode))
  const missing = REQUIRED_LAYOUTS.filter((code) => !existing.has(code))
  const target = scope === 'project' ? '整剧' : episode ? `第 ${episode} 集` : '本集'
  if (!missing.length) return `${target}三档封面齐备，可直接投放`
  return `${target}还缺 ${missing.map((code) => coverLabel(code)).join('、')}`
}

/** 清单分用途铺开：按集封面按集号升序在前，整剧封面在后。 */
export function groupCoverRows(rows?: Row[] | null): CoverRow[] {
  const all = toCoverRows(rows)
  return [...all].sort((left, right) => {
    if (left.scope !== right.scope) return left.scope === 'episode' ? -1 : 1
    if (left.scope === 'episode' && right.scope === 'episode') {
      return Number(left.episode ?? 0) - Number(right.episode ?? 0)
    }
    return REQUIRED_LAYOUTS.indexOf(left.layoutCode) - REQUIRED_LAYOUTS.indexOf(right.layoutCode)
  })
}
