/**
 * 故事方案模板草稿：把创意方向、创作简报、人物与集数拼成七项可审阅的草稿。
 * 只生成草稿供人核对，不自动写入正式方案；已有内容一律不覆盖。
 */
export interface StoryDraftPlan {
  selling?: unknown
  theme?: unknown
  risk?: unknown
}

export interface StoryDraftInput {
  projectName: string
  genre: string
  audience: string
  brief: string
  plan?: StoryDraftPlan
  cast: string[]
  lastEpisodeTitle: string
}

export interface FilledDraft {
  values: Record<string, string>
  filled: string[]
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

/** 七项故事字段的草稿，键名与编辑面板、门禁一致。 */
export function draftStoryPanel(input: StoryDraftInput): Record<string, string> {
  const name = text(input.projectName).replace(/[《》]/g, '') || '本项目'
  const genre = text(input.genre) || '都市情感'
  const audience = text(input.audience) || '短剧观众'
  const brief = text(input.brief)
  const selling = text(input.plan?.selling)
  const theme = text(input.plan?.theme)
  const risk = text(input.plan?.risk)
  const cast = input.cast.map(text).filter(Boolean)
  const lead = cast[0] || '主角'
  const rival = cast[1] || '对手'
  const tail = text(input.lastEpisodeTitle) || '最后一集'

  const background = `${brief || `${genre}的旧城，楼道、夜雨与反复出现的同一空间构成统一影像基调。`} 主角是${lead}，与${rival}处在同一利益关系里。`
  const mainline = `${lead}为了${selling || '守住自己仅剩的生活秩序'}开始追查；${rival}则要维持现状。两人先合作、再互相试探，最终在一次公开场合被迫摊牌，关系发生不可逆变化。`
  const conflict = risk || `${lead}要真相与改变，${rival}要稳定与掩盖；每一次靠近答案，都会伤害一个仍想保护的人。`
  const ending = `最后一集回扣开场：${lead}得到答案却没有报复，而是把选择权交回给${rival}；${tail}的悬念在此收束。`

  return {
    oneLine: brief || `${lead}在${genre}里被一件旧事推着走，必须在真相与关系之间做一次不可撤回的选择。`,
    synopsis: [
      `开端：${lead}的日常被一件旧事打断，${rival}选择压下不处理。`,
      `发展：${lead}沿着线索反复求证，${rival}用关系与利益设置阻力，两人短暂合作后破裂。`,
      `高潮：一次公开场合把证据摆到台面，${lead}必须在公开真相与保护身边的人之间取舍。`,
      `结局：${lead}把选择权交回${rival}，两人各自承担代价，开场留下的问题得到回应。`,
    ].join('\n'),
    theme: theme || `人如何在失去掌控时，仍然选择相信或放手；${audience}能代入的是选择本身，而不是答案。`,
    background,
    mainline,
    conflict,
    ending,
  }
}

/** 只填空位：已经写过的字段保持原样，返回本次真正补上的键。 */
export function fillEmptyFields(base: Record<string, string>, draft: Record<string, string>): FilledDraft {
  const values = { ...base }
  const filled: string[] = []
  for (const [key, value] of Object.entries(draft)) {
    if (!text(values[key]) && text(value)) {
      values[key] = value
      filled.push(key)
    }
  }
  return { values, filled }
}
