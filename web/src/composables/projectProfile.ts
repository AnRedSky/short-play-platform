import type { Row } from '../services/types.ts'

/** 画像分布摘要：前三个题材按项目数排序，未标注单列并标出待回填。 */
export function profileSummaryText(dimension: Row | undefined): string {
  const items = ((dimension?.items as Row[] | undefined) ?? []).filter(
    (item) => String(item.value ?? '') !== '',
  )
  if (!items.length) return '题材分布：暂无数据'
  const top = items
    .slice(0, 3)
    .map((item) => `${item.value} ${Number(item.projects ?? 0)} 个`)
    .join(' · ')
  const unlabeled = items.find((item) => String(item.value) === '未标注')
  const tail = unlabeled ? `；未标注 ${Number(unlabeled.projects ?? 0)} 个待回填` : ''
  return `题材分布：${top}${tail}`
}

/** 画像筛选项直接取项目自身的画像值；空值不进入选项，避免筛出空结果。 */
export function profileOptions(rows: Row[], field: string): string[] {
  return [...new Set(rows.map((row) => String(row[field] ?? '')))].filter(Boolean)
}

/** 覆盖率摘要：四维均值给一个总览，括号里逐维度摊开，便于直接看出哪一维拖后腿。 */
export function coverageText(coverage: Row | undefined): string {
  const dims = ((coverage?.dimensions as Row[] | undefined) ?? []).filter(
    (row) => String(row.key ?? '') !== '',
  )
  if (!dims.length) return ''
  const rates = dims.map((row) => Number(row.coverage ?? 0))
  const average = Math.round(rates.reduce((sum, rate) => sum + rate, 0) / rates.length)
  const detail = dims.map((row) => `${row.label} ${Number(row.coverage ?? 0)}%`).join(' · ')
  return `画像覆盖率 ${average}%（${detail}）`
}
