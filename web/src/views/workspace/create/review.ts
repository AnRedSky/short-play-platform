/** 剧本工作台的审核口径：审核覆盖、剧本完成度与问题清单统一从这里计算。 */
import type { Row } from '../../../services/types.ts'
import { docFromShots, readScriptDoc } from './domain/episode-script'
import { reviewedFromRounds } from './domain/review-center'

export type IssueLevel = '严重' | '一般' | '建议'
export type IssueLayer = '故事' | '人物' | '分集' | '场次' | '内容质量'
export type IssueHandle = '待处理' | '已处理' | '已忽略'
/** 可自动生成候选的修订类型；为空表示只能人工修改。 */
export type IssueFix = 'dialogue' | 'sceneGoal' | 'transition' | 'blockText'

export interface ReviewIssue {
  id: string
  level: IssueLevel
  layer: IssueLayer
  title: string
  description: string
  suggestion: string
  episode: number
  scene?: string
  block?: string
  position: string
  target: string
  handle: IssueHandle
  /** 需要人工判断，不能一键处理。 */
  manual?: boolean
  fix?: IssueFix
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

/** 审核覆盖：后端审核记录与本地通过轮次合并，全剧通过覆盖全部，退回不算覆盖。 */
export function reviewedEpisodeSet(reviews: Row[], total: number, content?: Record<string, Record<string, string>>): number[] {
  const found = new Set<number>(content ? reviewedFromRounds(content, total) : [])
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

/**
 * 已写正文的集：以该集剧本场次数或本地正文草稿为准。
 * 镜头只能证明分镜排过，不能证明正文写过——分镜可能先于剧本存在，
 * 拿它计入会把「正文覆盖 0 集」错报成「1 集已写场次与台词」。
 */
export function writtenEpisodeSet(input: Pick<ReviewInput, 'episodes' | 'content'>): number[] {
  const found = new Set<number>()
  for (const episode of input.episodes) {
    // 有内容块才算写了正文：只有场次、没有内容的空壳集不能算完成。
    const blocks = Number(episode.blocks ?? NaN)
    const scenes = Number(episode.scenes ?? 0)
    if (blocks > 0 || (Number.isNaN(blocks) && scenes > 0)) found.add(Number(episode.no))
  }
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
    const scripted = readScriptDoc(input.content, no).scenes.some((scene) =>
      scene.blocks.some((block) => block.type === 'dialogue' && present(block.text)),
    )
    if (!lines && !scripted) {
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

  // 场次与内容块层面的问题：定位到具体场次与段落，可自动出候选的标记 fix 类型。
  const castNames = input.characters.map((row) => String(row.name ?? '')).filter(Boolean)
  for (const episode of episodes) {
    const no = Number(episode.no)
    const stored = readScriptDoc(input.content, no)
    const scenes = stored.scenes.length ? stored.scenes : docFromShots(shotsByEp.get(no) ?? [])
    scenes.forEach((scene, index) => {
      const label = `第 ${no} 集 / 第 ${scene.no} 场`
      if (!present(scene.goal)) {
        list.push(issue(input, {
          id: `scene-${no}-${scene.id}-goal`,
          level: '严重',
          layer: '场次',
          title: `第 ${scene.no} 场没有场次目标`,
          description: `${label}只有动作与台词，没有写明这一场要完成什么，审核无法判断本场是否必要。`,
          suggestion: `把「${scene.location || '本场'}」的目标写成一句可验证的变化，例如：让谁在这里失去什么。`,
          episode: no,
          scene: scene.id,
          position: label,
          target: 'script',
          fix: 'sceneGoal',
        }))
      }
      const firstBlock = scene.blocks.find((block) => present(block.text))
      if (!firstBlock) {
        list.push(issue(input, {
          id: `scene-${no}-${scene.id}-empty`,
          level: '严重',
          layer: '内容质量',
          title: `第 ${scene.no} 场没有可读内容`,
          description: `${label}是空白场次，进入定稿后会成为无法拍摄的空镜。`,
          suggestion: '补写动作描述，或删除该场并把必要信息并入相邻场次。',
          episode: no,
          scene: scene.id,
          position: `${label} / 内容`,
          target: 'script',
          manual: true,
        }))
      } else if (!scene.blocks.some((block) => block.type === 'dialogue' && present(block.text))) {
        list.push(issue(input, {
          id: `scene-${no}-${scene.id}-dialogue`,
          level: '一般',
          layer: '内容质量',
          title: `第 ${scene.no} 场缺少对白`,
          description: `${label}只有动作与说明，冲突没有通过人物说出口。`,
          suggestion: '补一句带潜台词的对白，让本场的目标由人物自己说出来。',
          episode: no,
          scene: scene.id,
          block: firstBlock.id,
          position: `${label} / 对白`,
          target: 'script',
          fix: 'dialogue',
        }))
      }
      const strangers = scene.chars.filter((name) => castNames.length > 0 && !castNames.includes(name))
      if (strangers.length) {
        list.push(issue(input, {
          id: `scene-${no}-${scene.id}-cast`,
          level: '一般',
          layer: '人物',
          title: `第 ${scene.no} 场出现体系外人物`,
          description: `${label}的出场人物「${strangers.join('、')}」不在人物体系里，行为与动机无法核对。`,
          suggestion: '补齐人物档案，或把该人物合并到已有角色。',
          episode: no,
          scene: scene.id,
          position: `${label} / 人物`,
          target: 'cast',
          manual: true,
        }))
      }
      const prev = scenes[index - 1]
      if (prev && present(prev.location) && present(scene.location) && prev.location !== scene.location) {
        const hasTransition = prev.blocks.some((block) => block.type === 'transition' && present(block.text))
        if (!hasTransition) {
          list.push(issue(input, {
            id: `scene-${no}-${prev.id}-transition`,
            level: '一般',
            layer: '场次',
            title: `第 ${prev.no} 场换场缺少转场`,
            description: `从「${prev.location}」换到「${scene.location}」没有转场说明，时间与空间关系不明确。`,
            suggestion: '补一句转场说明，写清切到什么时候、什么地方。',
            episode: no,
            scene: prev.id,
            position: `${label} / 转场`,
            target: 'script',
            fix: 'transition',
          }))
        }
      }
      const prevTime = prev ? present(prev.time) : false
      if (prev && prevTime && prev.location === scene.location) {
        const rank: Record<string, number> = { 凌晨: 0, 清晨: 1, 晨: 1, 上午: 2, 日: 2, 白天: 2, 午后: 3, 下午: 3, 黄昏: 4, 傍晚: 4, 夜: 5, 深夜: 5, 晚: 5 }
        const rankOf = (value: string) => Object.entries(rank).find(([key]) => value.includes(key))?.[1] ?? -1
        const rankA = rankOf(prev.time)
        const rankB = rankOf(scene.time)
        if (rankA >= 0 && rankB >= 0 && rankB < rankA) {
          list.push(issue(input, {
            id: `scene-${no}-${scene.id}-timeline`,
            level: '严重',
            layer: '场次',
            title: `第 ${scene.no} 场时间线倒置`,
            description: `同一地点里，第 ${prev.no} 场是${prev.time}，第 ${scene.no} 场却是${scene.time}，时间线前后矛盾。`,
            suggestion: '调整其中一场的时间标注，或修改场次顺序。',
            episode: no,
            scene: scene.id,
            position: `${label} / 时间`,
            target: 'script',
            manual: true,
          }))
        }
      }
    })
  }

  for (const state of input.states) {
    const blocks = (state.blocks ?? []) as string[]
    if (!blocks.length) continue
    const no = Number(state.no)
    list.push(issue(input, {
      id: `episode-${no}-blocked`,
      level: '严重',
      layer: '内容质量',
      title: `第 ${no} 集存在生产阻断`,
      description: blocks.join('；'),
      suggestion: '先在分集剧本处理阻断原因，再发起审核。',
      episode: no,
      position: `第 ${no} 集 / 状态`,
      target: 'script',
    }))
  }

  const reviewed = reviewedEpisodeSet(input.reviews, total, input.content)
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

/**
 * 问题清单的落点：整页步骤，或具体某一集、某一集某一场。
 * 与定稿前检查共用同一套跳转，界面只负责把落点交出去。
 */
export type IssueTarget =
  | { kind: 'step'; step: 'story' | 'cast' | 'episode' | 'review' | 'script' }
  | { kind: 'episode'; ep: number }
  | { kind: 'scene'; ep: number; scene: string; block?: string }

/** 按问题所属层级与目标给出落点；实在没有可去的地方时返回空，不造死按钮。 */
export function issueTarget(row: ReviewIssue): IssueTarget | null {
  const no = Number(row.episode ?? 0)
  if (row.target === 'story' || row.target === 'cast' || row.target === 'episode' || row.target === 'review') {
    return { kind: 'step', step: row.target }
  }
  if (row.target !== 'script' || no < 1) return null
  if (row.scene) return { kind: 'scene', ep: no, scene: row.scene, block: row.block || undefined }
  return { kind: 'episode', ep: no }
}

export function openIssueCount(issues: ReviewIssue[], level?: IssueLevel): number {
  return issues.filter((row) => row.handle === '待处理' && (!level || row.level === level)).length
}
