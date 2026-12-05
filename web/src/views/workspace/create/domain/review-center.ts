/** 剧本审核轮次与建议候选：审核记录、退回复审、问题建议到正文候选的统一口径。 */
import type { ContentStore } from '../model'
import { describeDiff, rewriteBlockText, type ScriptBlock, type ScriptDoc } from './episode-script'
import type { ReviewIssue } from '../review'

export type ReviewScope = '全剧' | '单集'
export type ReviewResult = '通过' | '退回'

export interface ReviewRound {
  id: string
  round: number
  scope: ReviewScope
  episodes: number[]
  result: ReviewResult
  note: string
  by: string
  at: string
  total: number
  severe: number
  handled: number
  ignored: number
  version: string
}

export interface RoundInput {
  round: number
  scope: ReviewScope
  episodes: number[]
  result: ReviewResult
  note: string
  by: string
  at: string
  issues: ReviewIssue[]
  version: string
}

function text(value: unknown): string {
  return String(value ?? '').trim()
}

export function readReviewRounds(content: ContentStore): ReviewRound[] {
  const raw = text(content['review.round']?.items)
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed
      .map((row) => row as ReviewRound)
      .filter((row) => row && typeof row === 'object' && Number(row.round) > 0)
      .sort((left, right) => Number(right.round) - Number(left.round))
  } catch {
    return []
  }
}

export function nextRoundNo(content: ContentStore): number {
  const rounds = readReviewRounds(content)
  return rounds.reduce((max, row) => Math.max(max, Number(row.round) || 0), 0) + 1
}

/** 已通过轮次覆盖的集号：全剧通过覆盖全部，单集通过只覆盖本轮登记集。 */
export function passedEpisodeSet(rounds: ReviewRound[], total: number): number[] {
  const limit = Math.max(1, total)
  const found = new Set<number>()
  for (const round of rounds) {
    if (round.result !== '通过') continue
    if (round.scope === '全剧') {
      for (let no = 1; no <= limit; no += 1) found.add(no)
      continue
    }
    for (const no of round.episodes) if (no >= 1 && no <= limit) found.add(no)
  }
  return [...found].sort((left, right) => left - right)
}

/** 本地轮次给出的审核覆盖，与后端审核记录合并计算，避免单集通过后仍判为未审。 */
export function reviewedFromRounds(content: ContentStore, total: number): number[] {
  return passedEpisodeSet(readReviewRounds(content), total)
}

/**
 * 被退回、且到目前仍没通过的集：按时间正序走一遍轮次，
 * 单集退回只记该集，全剧退回记全部；之后任何一次通过都把对应集划掉。
 */
export function returnedEpisodeSet(rounds: ReviewRound[], total: number): number[] {
  const limit = Math.max(1, total)
  const all = Array.from({ length: limit }, (_, index) => index + 1)
  const returned = new Set<number>()
  const ordered = [...rounds].sort((left, right) => Number(left.round) - Number(right.round))
  for (const round of ordered) {
    const hits = round.scope === '全剧' ? all : round.episodes.filter((no) => no >= 1 && no <= limit)
    if (round.result === '退回') {
      for (const no of hits) returned.add(no)
      continue
    }
    for (const no of hits) returned.delete(no)
  }
  return [...returned].sort((left, right) => left - right)
}

export function scopeEpisodes(scope: ReviewScope, ep: number, total: number): number[] {
  if (scope === '单集') return [Math.min(Math.max(1, ep), Math.max(1, total))]
  return Array.from({ length: Math.max(1, total) }, (_, index) => index + 1)
}

/** 全剧审核看全部问题；单集审核只看本集与全剧级问题，审核覆盖属于全剧口径，不进入单集。 */
export function issueInScope(issue: ReviewIssue, scope: ReviewScope, ep: number): boolean {
  if (scope === '全剧') return true
  if (issue.id === 'review-coverage') return false
  if (!issue.episode) return true
  return issue.episode === ep
}

export function buildRound(input: RoundInput): ReviewRound {
  return {
    id: `RV-${String(input.round).padStart(2, '0')}-${Date.now().toString(36).slice(-4)}`,
    round: input.round,
    scope: input.scope,
    episodes: [...input.episodes].sort((left, right) => left - right),
    result: input.result,
    note: input.note,
    by: input.by,
    at: input.at,
    total: input.issues.length,
    severe: input.issues.filter((row) => row.level === '严重').length,
    handled: input.issues.filter((row) => row.handle === '已处理').length,
    ignored: input.issues.filter((row) => row.handle === '已忽略').length,
    version: input.version,
  }
}

export function roundScopeLabel(round: ReviewRound): string {
  if (round.scope === '全剧') return '全剧'
  if (!round.episodes.length) return '单集'
  return round.episodes.length === 1 ? `第 ${round.episodes[0]} 集` : `第 ${round.episodes[0]}–${round.episodes[round.episodes.length - 1]} 集`
}

export interface FixCandidate {
  issueId: string
  title: string
  note: string
  diff: string[]
  doc: ScriptDoc
}

const DIALOGUE_SEEDS = [
  '这件事，你打算什么时候告诉我？',
  '我可以不问，但你要自己说。',
  '你要的答案，我给不了。',
]

const TRANSITION_SEEDS = [
  '切至同一地点的第二天清晨，光线比刚才冷。',
  '画面拉远，声音先切到下一个空间，再切入人物。',
]

/**
 * 按问题类型生成正文候选：只改本场相关段落，返回改前改后差异。
 * 需要人工判断的问题不生成候选，避免 AI 替用户做取舍。
 */
export function buildFixCandidate(issue: ReviewIssue, doc: ScriptDoc): FixCandidate | null {
  if (issue.manual || !issue.fix) return null
  const scenes = doc.scenes.map((scene) => ({ ...scene, blocks: scene.blocks.map((block) => ({ ...block })) }))
  if (!scenes.length) return null
  const index = issue.scene ? scenes.findIndex((scene) => scene.id === issue.scene) : 0
  const at = index >= 0 ? index : 0
  const scene = scenes[at]
  const before = JSON.stringify(doc)
  const speaker = scene.chars[0] || ''

  if (issue.fix === 'sceneGoal') {
    const lead = scene.chars[0] || '主角'
    scene.goal = `${lead}在${scene.location || '当前地点'}把上一场的疑问推进到不可撤回的一步`
  } else if (issue.fix === 'dialogue') {
    const block: ScriptBlock = {
      id: `b-${Date.now().toString(36)}`,
      type: 'dialogue',
      speaker,
      tone: '压着火，语速偏慢',
      text: DIALOGUE_SEEDS[at % DIALOGUE_SEEDS.length],
    }
    scene.blocks = [...scene.blocks, block]
  } else if (issue.fix === 'transition') {
    const block: ScriptBlock = {
      id: `b-${Date.now().toString(36)}`,
      type: 'transition',
      speaker: '',
      tone: '',
      text: TRANSITION_SEEDS[at % TRANSITION_SEEDS.length],
    }
    scene.blocks = [...scene.blocks, block]
  } else if (issue.fix === 'blockText') {
    const target = scene.blocks.find((block) => block.id === issue.block) ?? scene.blocks[0]
    if (!target) return null
    target.text = rewriteBlockText(target, 1)
  }

  const after = JSON.stringify(scenes)
  if (before === after) return null
  return {
    issueId: issue.id,
    title: `采纳建议 · ${issue.title}`,
    note: '候选只替换本场相关段落，采用前原正文保持不变。',
    diff: describeDiff(doc.scenes, scenes),
    doc: { scenes, structureConfirmed: doc.structureConfirmed },
  }
}

/** 审核结论标签：全剧通过、单集通过、退回返工。 */
export function resultLabel(result: ReviewResult, scope: ReviewScope): string {
  if (result === '退回') return '退回返工'
  return scope === '全剧' ? '全剧通过' : '单集通过'
}
