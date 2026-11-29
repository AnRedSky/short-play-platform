/** 剧本工作台的审核口径：审核覆盖、剧本完成度与问题清单统一从这里计算。 */
import type { Row } from '../../../mock/db'

export type IssueLevel = '严重' | '一般' | '建议'
export type IssueLayer = '故事' | '人物' | '分集' | '场次' | '内容质量'
export type IssueHandle = '待处理' | '已处理' | '已忽略'

export interface ReviewIssue {
  id: string
  level: IssueLevel
  layer: IssueLayer
  title: string
  description: string
  suggestion: string
  episode: number
  scene?: string
  position: string
  target: string
  handle: IssueHandle
}

export interface ReviewInput {
  project?: Row
  content: Record<string, Record<string, string>>
  episodes: Row[]
  shots: Row[]
  states: Row[]
  reviews: Row[]
  characters: Row[]
  totalEpisodes: number
}

function present(value: unknown): boolean {
  return String(value ?? '').trim().length > 0
}

/** 审核记录里的“E06–E09 / 全 24 集 / 第 3–5 集”统一展开成集号。 */
export function reviewedEpisodeSet(reviews: Row[], total: number): number[] {
  const found = new Set<number>()
  for (const review of reviews) {
    if (/退回|不通过|返工/.test(String(review.result ?? ''))) continue
    const text = String(review.positions ?? '')
    if (/全部|全\s*\d+\s*集/.test(text)) {
      for (let no = 1; no <= total; no += 1) found.add(no)
      continue
    }
    const rangeRegex = /(?:E|第)\s*(\d{1,2})\s*[–—\-~至]\s*(?:E|第)?\s*(\d{1,2})/g
    for (const match of text.matchAll(rangeRegex)) {
      const start = Number(match[1])
      const end = Number(match[2])
      if (!start || !end) continue
      for (let no = Math.min(start, end); no <= Math.max(start, end); no += 1) {
        if (no >= 1 && no <= total) found.add(no)
      }
    }
    for (const match of text.matchAll(/(?:E|第)\s*(\d{1,2})\s*(?:\/|集|、|,|，|\s)/g)) {
      const no = Number(match[1])
      if (no >= 1 && no <= total) found.add(no)
    }
  }
  return [...found].sort((left, right) => left - right)
}

/** 已写正文的集：以镜头、场次或本地补充内容任一存在为准。 */
export function writtenEpisodeSet(input: Pick<ReviewInput, 'episodes' | 'shots' | 'content'>): number[] {
  const found = new Set<number>()
  for (const episode of input.episodes) {
    if (Number(episode.scenes ?? 0) > 0 || Number(episode.shots ?? 0) > 0) found.add(Number(episode.no))
  }
  for (const shot of input.shots) found.add(Number(shot.ep))
  for (const [key, section] of Object.entries(input.content)) {
    const match = key.match(/^script\.(\d+)$/)
    if (!match) continue
    if (present(section.blocks) || present(section.note) || present(section.doc)) found.add(Number(match[1]))
  }
  return [...found].filter((no) => no >= 1).sort((left, right) => left - right)
}

export function missingRanges(list: number[], total: number): string {
  const missing: number[] = []
  for (let no = 1; no <= total; no += 1) if (!list.includes(no)) missing.push(no)
  if (!missing.length) return ''
  const ranges: string[] = []
  let start = missing[0]
  let prev = missing[0]
  for (const no of missing.slice(1)) {
    if (no === prev + 1) {
      prev = no
      continue
    }
    ranges.push(start === prev ? `E${String(start).padStart(2, '0')}` : `E${String(start).padStart(2, '0')}–E${String(prev).padStart(2, '0')}`)
    start = no
    prev = no
  }
  ranges.push(start === prev ? `E${String(start).padStart(2, '0')}` : `E${String(start).padStart(2, '0')}–E${String(prev).padStart(2, '0')}`)
  return ranges.join('、')
}

function handleOf(content: Record<string, Record<string, string>>, id: string): IssueHandle {
  const status = String(content[`review.issue.${id}`]?.status ?? '')
  if (status === 'fixed') return '已处理'
  if (status === 'ignored') return '已忽略'
  return '待处理'
}

function issue(
  input: ReviewInput,
  base: Omit<ReviewIssue, 'handle'>,
): ReviewIssue {
  return { ...base, handle: handleOf(input.content, base.id) }
}

/** 用项目现有数据生成审核问题，不另存一套“审核通过”状态。 */
export function buildReviewIssues(input: ReviewInput): ReviewIssue[] {
  const total = Math.max(1, Number(input.totalEpisodes))
  const story = input.content.story ?? {}
  const list: ReviewIssue[] = []

  const storyChecks: Array<[string, string, string]> = [
    ['oneLine', '一句话故事', '补写一句话故事，说明人物、处境与核心悬念'],
    ['synopsis', '故事梗概', '补写故事梗概，至少覆盖开端、发展、高潮与结局'],
    ['theme', '故事主题', '补写故事主题，明确人物选择背后的价值判断'],
    ['background', '故事背景', '补写故事发生的地域、时代与关系规则'],
    ['mainline', '故事主线', '补写主角目标、阻力升级与阶段结果'],
    ['conflict', '核心矛盾', '补写谁与谁为了什么正面冲突'],
    ['ending', '结局方向', '补写结局如何收束并回扣开场钩子'],
  ]
  for (const [key, title, suggestion] of storyChecks) {
    if (present(story[key])) continue
    list.push(issue(input, {
      id: `story-${key}`,
      level: '严重',
      layer: '故事',
      title: `故事方案缺少「${title}」`,
      description: `当前故事方案中的${title}为空，无法作为分集规划与剧本创作的有效依据。`,
      suggestion,
      episode: 0,
      position: '故事方案',
      target: 'story',
    }))
  }

  const castCount = input.characters.length
  if (castCount < 2) {
    list.push(issue(input, {
      id: 'cast-count',
      level: '严重',
      layer: '人物',
      title: '核心人物不足',
      description: '故事至少需要主角与一个核心关系人物。',
      suggestion: '补齐主角与对手／配角的身份、目标与动机。',
      episode: 0,
      position: '人物体系',
      target: 'cast',
    }))
  } else if (!present(input.content.story?.relations)) {
    list.push(issue(input, {
      id: 'cast-relations',
      level: '一般',
      layer: '人物',
      title: '人物关系尚未建立',
      description: '人物关系为空，连续性检查无法判断关系变化。',
      suggestion: '补充人物关系的类型、起点与变化时间。',
      episode: 0,
      position: '人物关系',
      target: 'cast',
    }))
  }

  const episodes = [...input.episodes].sort((left, right) => Number(left.no) - Number(right.no))
  for (const episode of episodes) {
    const no = Number(episode.no)
    if (!present(episode.title)) {
      list.push(issue(input, {
        id: `episode-${no}-title`,
        level: '严重',
        layer: '分集',
        title: `第 ${no} 集缺少集名`,
        description: '集名为空，分集导航与审核定位无法准确引用该集。',
        suggestion: '补写本集集名，并保持与前后的命名节奏一致。',
        episode: no,
        position: `第 ${no} 集 / 集名`,
        target: 'episode',
      }))
    }
    if (Number(episode.scenes ?? 0) === 0) {
      list.push(issue(input, {
        id: `episode-${no}-empty`,
        level: '严重',
        layer: '分集',
        title: `第 ${no} 集没有场次`,
        description: '该集只有集级信息，没有可分场拍摄的正文结构。',
        suggestion: '先补本集剧情目标与关键事件，再拆分场次。',
        episode: no,
        position: `第 ${no} 集 / 场次`,
        target: 'script',
      }))
    }
  }

  const shotsByEp = new Map<number, Row[]>()
  for (const shot of input.shots) {
    const no = Number(shot.ep)
    shotsByEp.set(no, [...(shotsByEp.get(no) ?? []), shot])
  }
  for (const [no, shots] of shotsByEp) {
    const lines = shots.filter((shot) => present(shot.line)).length
    if (!lines) {
      list.push(issue(input, {
        id: `episode-${no}-lines`,
        level: '一般',
        layer: '场次',
        title: `第 ${no} 集没有对白`,
        description: '整集只有动作描述，人物关系与冲突无法通过台词推进。',
        suggestion: '为关键场次补写对白，至少让主角与对手各表达一次选择。',
        episode: no,
        position: `第 ${no} 集 / 全部场次`,
        target: 'script',
      }))
    }
  }

  for (const state of input.states) {
    if (!state.blocked) continue
    const no = Number(state.ep)
    list.push(issue(input, {
      id: `episode-${no}-blocked`,
      level: '严重',
      layer: '内容质量',
      title: `第 ${no} 集存在生产阻断`,
      description: String(state.note ?? '分集状态被标记为受阻，剧本不能进入定稿。'),
      suggestion: '先在分集剧本处理阻断原因，再发起审核。',
      episode: no,
      position: `第 ${no} 集 / 状态`,
      target: 'script',
    }))
  }

  const reviewed = reviewedEpisodeSet(input.reviews, total)
  if (reviewed.length < total) {
    list.push(issue(input, {
      id: 'review-coverage',
      level: '严重',
      layer: '分集',
      title: `审核覆盖不足（${reviewed.length}/${total} 集）`,
      description: `仍有 ${missingRanges(reviewed, total)} 未进入有效审核，不能以局部审核代表全剧通过。`,
      suggestion: '先完成全部剧集的单集审核，再发起全剧审核。',
      episode: 0,
      position: '全剧审核范围',
      target: 'review',
    }))
  }

  for (const review of input.reviews) {
    if (!/退回|不通过|返工/.test(String(review.result ?? ''))) continue
    list.push(issue(input, {
      id: `review-${review.id}`,
      level: '严重',
      layer: '内容质量',
      title: `审核未通过：${review.node || review.id}`,
      description: String(review.note ?? '审核记录未给出原因。'),
      suggestion: '按审核记录逐条修订，并重新提交该范围审核。',
      episode: 0,
      position: String(review.positions ?? '全剧'),
      target: 'review',
    }))
  }

  return list
}

export function openIssueCount(issues: ReviewIssue[], level?: IssueLevel): number {
  return issues.filter((row) => row.handle === '待处理' && (!level || row.level === level)).length
}
