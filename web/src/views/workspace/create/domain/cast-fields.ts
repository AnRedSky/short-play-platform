/**
 * 人物档案的字段视图：页面上标「待补」，定稿页按同一份字段算需求缺口，避免两处口径不一致。
 * 出场剧集与场次由正文推导，不在这里当档案字段。
 */
import type { Row } from '../../../../services/types.ts'

export interface CastFieldView {
  key: string
  label: string
  value: string
  missing: boolean
}

export const CAST_FIELDS: Array<{ key: string; label: string }> = [
  { key: 'identity', label: '身份与职业' },
  { key: 'setting', label: '基础设定' },
  { key: 'look', label: '外观与气质' },
  { key: 'personality', label: '性格与行为' },
  { key: 'arc', label: '剧情变化' },
  { key: 'costume', label: '服装与造型' },
  { key: 'state', label: '状态变化' },
]

/** 档案补丁优先，人物记录兜底；剧情变化以 growth 为同一件事的旧写法。 */
export function buildCastFieldViews(person: Row, patch: Record<string, string> = {}): CastFieldView[] {
  const text = (value: unknown) => String(value ?? '').trim()
  const valueOf = (key: string): string => {
    if (key === 'identity') return text(patch.identity) || text(patch.role) || text(person.role)
    if (key === 'setting') {
      const age = text(patch.age) || text(person.age)
      return [age && `${age} 岁`, text(patch.build) || text(person.build)].filter(Boolean).join(' · ')
    }
    if (key === 'look') return text(person.look) || text(patch.look)
    if (key === 'costume') return text(person.costume) || text(patch.costume)
    if (key === 'arc') return text(patch.arc) || text(patch.growth)
    return text(patch[key])
  }
  return CAST_FIELDS.map((field) => {
    const value = valueOf(field.key)
    return { ...field, value, missing: !value }
  })
}

/** 档案字段与编辑面板的字段名不完全同名：落到输入框前先换成面板认的键。 */
export const CAST_EDITOR_KEY: Record<string, string> = { setting: 'age', arc: 'growth' }
export function castEditorKey(key: string): string {
  return CAST_EDITOR_KEY[key] ?? key
}

/** 只列能补的项：空字段的名字，给卡片上一行小字与「去补」的落点用。 */
export function missingCastFields(person: Row, patch: Record<string, string> = {}): Array<{ key: string; label: string }> {
  return buildCastFieldViews(person, patch)
    .filter((field) => field.missing)
    .map((field) => ({ key: field.key, label: field.label }))
}
