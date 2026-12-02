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
