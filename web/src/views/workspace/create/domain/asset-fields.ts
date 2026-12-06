/** 场景与道具档案的缺口口径：卡片上标什么缺、编辑面板补什么，共用这一份。 */
import type { Row } from '../../../../services/types.ts'

function filled(value: unknown): boolean {
  return Boolean(String(value ?? '').trim())
}

/** 场景四项：定稿页取「空间与陈设」作场景描述、取「光线」作状态变化。 */
export const SCENE_ARCHIVE_FIELDS = [
  { key: 'layout', label: '布局' },
  { key: 'light', label: '光线' },
  { key: 'color', label: '色调' },
  { key: 'props', label: '陈设' },
] as const

/** 道具三项：外观取最新版本，说明与归属决定交接时怎么用。 */
export const PROP_ARCHIVE_FIELDS = [
  { key: 'look', label: '外观' },
  { key: 'description', label: '说明' },
  { key: 'owner', label: '归属' },
] as const

export function sceneArchiveGaps(row: Row): string[] {
  return SCENE_ARCHIVE_FIELDS.filter((field) => !filled(row[field.key])).map((field) => field.label)
}

export function propArchiveGaps(row: Row): string[] {
  return PROP_ARCHIVE_FIELDS.filter((field) => !filled(row[field.key])).map((field) => field.label)
}
