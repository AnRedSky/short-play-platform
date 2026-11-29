import type { Row } from '../../../mock/db'

export type AuditState = 'done' | 'partial' | 'empty'

export interface AuditCheck {
  label: string
  done: boolean
}

export interface AuditItem {
  key: string
  label: string
  target: string
  state: AuditState
  score: number
  total: number
  missing: string[]
  action: string
}

export interface FlowAudit {
  items: AuditItem[]
  score: number
  total: number
  percent: number
  next?: AuditItem
  blocking: number
}

interface AuditInput {
  project?: Row
  briefs: Row[]
  creativePlans: Row[]
  characters: Row[]
  episodeRows: Row[]
  states: Row[]
  reviews: Row[]
  script?: Row
  deliveryCount: number
  content: Record<string, Record<string, string>>
  ep: number
}

function item(key: string, label: string, target: string, checks: AuditCheck[], action = '去处理'): AuditItem {
  const score = checks.filter((check) => check.done).length
  const total = checks.length
  const missing = checks.filter((check) => !check.done).map((check) => check.label)
  const state: AuditState = score === 0 ? 'empty' : score === total ? 'done' : 'partial'
  return { key, label, target, state, score, total, missing, action }
}

function present(value: unknown): boolean {
  return String(value ?? '').trim().length > 0
}

/**
 * 剧本创作十步的完整性审计。
 * 规则全部从项目现有数据推导，用来驱动「下一步」而不是另存一份进度。
 */
export function auditScriptFlow(input: AuditInput): FlowAudit {
  const episodes = input.episodeRows
  const totalEpisodes = Math.max(1, Number(input.project?.episodes ?? episodes.length ?? 1))
  const chosen = input.creativePlans.find((row) => row.chosen) ?? input.creativePlans[0]
  const story = input.content.story ?? {}
  const idea = input.content.idea ?? {}
  const titleCount = episodes.filter((row) => present(row.title)).length
  const sceneCount = episodes.filter((row) => Number(row.scenes ?? 0) > 0).length
  const plotted = episodes.filter((row) => Number(row.scenes ?? 0) > 0 && Number(row.shots ?? 0) > 0).length
  const coveredStates = new Set(input.states.map((row) => Number(row.ep))).size
  const passedReview = input.reviews.some((row) => row.result === '通过' || row.result === '通过（有条件）')
  const missingTitles = episodes.filter((row) => !present(row.title)).slice(0, 3).map((row) => `第 ${row.no} 集缺少标题`)
  const missingPlot = episodes.filter((row) => Number(row.scenes ?? 0) === 0).slice(0, 3).map((row) => `第 ${row.no} 集缺少场次`)
  const cast = input.characters.slice(0, 2)
  const castChecks: AuditCheck[] = [
    { label: `核心人物至少 2 人（当前 ${input.characters.length} 人）`, done: input.characters.length >= 2 },
    ...cast.flatMap((person) => {
      const patch = input.content[`cast.${person.id}`] ?? {}
      const name = String(person.name ?? '人物')
      return [
        { label: `${name}缺少外观约束`, done: present(patch.look ?? person.look) },
        { label: `${name}缺少服装造型`, done: present(patch.costume ?? person.costume) },
        { label: `${name}缺少一致性禁忌`, done: present(patch.forbid ?? person.forbid) },
      ]
    }),
  ]

  const items: AuditItem[] = [
    item(
      'task',
      '创作任务',
      'task',
      [
        { label: '项目名称', done: present(input.project?.name) },
        { label: '题材与受众', done: present(input.project?.genre) && present(input.project?.audience) },
        { label: '集数与时长', done: Number(input.project?.episodes ?? 0) > 0 && present(input.project?.duration) },
        { label: '创作限制', done: present(input.project?.constraints) },
      ],
    ),
    item(
      'idea',
      '故事构思',
      'idea',
      [
        { label: '一句话创意或创作简报', done: input.briefs.length > 0 || present(idea.premise) },
        { label: '至少两套创意方向', done: input.creativePlans.length >= 2 },
        { label: '已选定一个方向', done: Boolean(chosen?.chosen) },
        { label: '核心卖点与开场钩子', done: present(idea.selling ?? chosen?.selling) && present(idea.hook ?? chosen?.hook) },
      ],
      '智能生成',
    ),
    item(
      'story',
      '故事方案',
      'story',
      [
        { label: '背景设定', done: present(story.background ?? input.briefs[0]?.note) },
        { label: '故事主线', done: present(story.mainline) || present(chosen?.selling) || episodes.length >= 3 },
        { label: '核心矛盾', done: present(story.conflict ?? chosen?.risk) },
        { label: '结局方向', done: present(story.ending) || episodes.some((row) => present(row.title)) },
      ],
      '智能生成',
    ),
    item('cast', '人物设计', 'cast', castChecks, '智能生成'),
    item(
      'plot',
      '剧情设计',
      'plot',
      [
        { label: `已有场次的集数（${plotted}/${totalEpisodes}）`, done: plotted >= totalEpisodes },
        ...missingPlot.map((label) => ({ label, done: false })),
      ],
      '智能生成',
    ),
    item(
      'state',
      '剧情状态',
      'state',
      [{ label: `分集状态覆盖（${coveredStates}/${totalEpisodes}）`, done: coveredStates >= totalEpisodes }],
    ),
    item(
      'episode',
      '分集规划',
      'episode',
      [
        { label: `集数标题完整（${titleCount}/${totalEpisodes}）`, done: titleCount >= totalEpisodes },
        { label: `场次规划覆盖（${sceneCount}/${totalEpisodes}）`, done: sceneCount >= totalEpisodes },
        ...missingTitles.map((label) => ({ label, done: false })),
      ],
      '智能生成',
    ),
    item(
      'script',
      '分集剧本',
      'script',
      [
        { label: '已有剧本版本', done: Boolean(input.script) },
        { label: '正文已覆盖全剧', done: Number(input.script?.writtenEpisodes ?? 0) >= totalEpisodes || Number(input.script?.scenes ?? 0) >= totalEpisodes },
        { label: '台词与场次非空', done: Number(input.script?.scenes ?? 0) > 0 && Number(input.script?.lines ?? 0) > 0 },
      ],
    ),
    item(
      'review',
      '剧本审核',
      'review',
      [
        { label: '至少一次审核通过', done: passedReview },
        { label: '正式版本已锁定', done: input.script?.locked === true },
      ],
    ),
    item(
      'deliver',
      '剧本定稿',
      'deliver',
      [
        { label: '定稿门禁已满足', done: input.script?.locked === true && passedReview },
        { label: '已生成交付记录', done: input.deliveryCount > 0 },
      ],
    ),
  ]

  const score = items.reduce((sum, row) => sum + row.score, 0)
  const total = items.reduce((sum, row) => sum + row.total, 0)
  const percent = total ? Math.round((score / total) * 100) : 0
  const next = items.find((row) => row.state !== 'done')
  const blocking = items.filter((row) => row.state === 'empty').length

  return { items, score, total, percent, next, blocking }
}
