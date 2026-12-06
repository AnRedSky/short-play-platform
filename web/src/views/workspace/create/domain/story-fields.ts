/**
 * 故事方案七项字段的展示口径。
 * 正式方案只认 story 里的字段；创意方向、创作简报与分集标题只能当起草素材，
 * 不能顶替正式字段，否则页面看起来写好了、审核却仍判缺失。
 */

export type StoryFieldKey = 'oneLine' | 'synopsis' | 'theme' | 'background' | 'mainline' | 'conflict' | 'ending'

export interface StoryFieldMeta {
  key: StoryFieldKey
  label: string
}

export interface StoryDraft {
  value: string
  /** 素材来源，例如「创意方向的卖点」「创作简报」。 */
  source: string
}

export interface StoryFieldView extends StoryFieldMeta {
  /** 正式字段有值就是正式值；否则放起草素材，供参考，不算已写。 */
  value: string
  source: string
  /** 正式字段是否为空。 */
  missing: boolean
}

export const STORY_FIELDS: StoryFieldMeta[] = [  { key: 'oneLine', label: '一句话故事' },
  { key: 'synopsis', label: '故事梗概' },
  { key: 'theme', label: '故事主题' },
  { key: 'background', label: '故事背景' },
  { key: 'mainline', label: '故事主线' },
  { key: 'conflict', label: '核心矛盾' },
  { key: 'ending', label: '结局方向' },
]

/** 按固定顺序给出七项字段的展示视图；空白按未写处理。 */
export function buildStoryFieldViews(
  story: Record<string, string> | undefined,
  drafts: Partial<Record<StoryFieldKey, StoryDraft>> = {},
): StoryFieldView[] {
  return STORY_FIELDS.map((field) => {
    const own = String(story?.[field.key] ?? '').trim()
    if (own) return { ...field, value: own, source: '', missing: false }
    const draftValue = String(drafts[field.key]?.value ?? '').trim()
    return {
      ...field,
      value: draftValue,
      source: draftValue ? String(drafts[field.key]?.source ?? '').trim() : '',
      missing: true,
    }
  })
}

/** 关键事件按行存：换行、全角分号与半角分号都当作分隔，空白行丢掉。 */
export function readStoryEvents(text: string | undefined): string[] {
  return String(text ?? '')
    .split(/\n|；|;/)
    .map((row) => row.trim())
    .filter(Boolean)
}

/** 写回时一行一件；空行不落库，避免列表里出现看不见的空条目。 */
export function writeStoryEvents(rows: string[]): string {
  return rows
    .map((row) => row.trim())
    .filter(Boolean)
    .join('\n')
}

/** 调整第几件：越界或原地不动都原样返回，调用方不必先判断边界。 */
export function moveStoryEvents(rows: string[], from: number, to: number): string[] {
  if (from < 0 || from >= rows.length || to < 0 || to >= rows.length || from === to) return rows
  const next = [...rows]
  const [moved] = next.splice(from, 1)
  next.splice(to, 0, moved)
  return next
}
