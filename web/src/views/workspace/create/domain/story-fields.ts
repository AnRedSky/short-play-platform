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

export interface StoryEventLine {
  /** 空表示全剧通用、不绑某一集。 */
  episode: number | null
  text: string
}

const EPISODE_PREFIX = /^第\s*(\d+)\s*集\s*[｜|:：]\s*/

/** 关键事件按行存：换行、全角分号与半角分号都当作分隔，空白行丢掉。 */
export function readStoryEventLines(text: string | undefined): StoryEventLine[] {
  return String(text ?? '')
    .split(/\n|；|;/)
    .map((row) => row.trim())
    .filter(Boolean)
    .map((row) => {
      const hit = EPISODE_PREFIX.exec(row)
      return hit ? { episode: Number(hit[1]), text: row.slice(hit[0].length).trim() } : { episode: null as number | null, text: row }
    })
    .filter((row) => row.text)
}

/** 写回时一行一件；有集号写成「第 N 集｜事件」，空行一律丢掉。 */
export function writeStoryEventLines(rows: StoryEventLine[]): string {
  return rows
    .map((row) => {
      const text = row.text.trim()
      if (!text) return ''
      return row.episode ? `第${row.episode}集｜${text}` : text
    })
    .filter(Boolean)
    .join('\n')
}

/** 只取事件文字，给条数统计与生成上下文用，不把集号混进正文。 */
export function readStoryEvents(text: string | undefined): string[] {
  return readStoryEventLines(text).map((row) => row.text)
}

/** 某一集自己的事件：分集规划与分集剧本据此对照，不必自己再解析一遍。 */
export function storyEventsForEpisode(text: string | undefined, episode: number): string[] {
  return readStoryEventLines(text)
    .filter((row) => row.episode === episode)
    .map((row) => row.text)
}

/** 调整第几件：越界或原地不动都原样返回，调用方不必先判断边界。 */
export function moveRow<T>(rows: T[], from: number, to: number): T[] {
  if (from < 0 || from >= rows.length || to < 0 || to >= rows.length || from === to) return rows
  const next = [...rows]
  const [moved] = next.splice(from, 1)
  next.splice(to, 0, moved)
  return next
}
