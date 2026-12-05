import { describe, expect, it } from 'vitest'
import {
  buildFixCandidate,
  buildRound,
  issueInScope,
  nextRoundNo,
  passedEpisodeSet,
  readReviewRounds,
  resultLabel,
  reviewedFromRounds,
  returnedEpisodeSet,
  roundScopeLabel,
  scopeEpisodes,
  type ReviewRound,
} from '../../src/views/workspace/create/domain/review-center'
import type { ReviewIssue } from '../../src/views/workspace/create/review'
import type { ScriptDoc } from '../../src/views/workspace/create/domain/episode-script'

const doc: ScriptDoc = {
  scenes: [
    {
      id: 's1',
      no: '01',
      location: '旧邮局 · 柜台',
      space: '内景',
      time: '夜',
      chars: ['林夏', '周沉'],
      goal: '',
      blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '林夏把信放在柜台上。' }],
    },
    {
      id: 's2',
      no: '02',
      location: '旧城区 · 天台',
      space: '外景',
      time: '深夜',
      chars: ['林夏'],
      goal: '收束本集',
      blocks: [
        { id: 'b2', type: 'action', speaker: '', tone: '', text: '风把信吹得发响。' },
        { id: 'b3', type: 'dialogue', speaker: '林夏', tone: '很轻', text: '这次我不问了。' },
      ],
    },
  ],
  structureConfirmed: '2026-11-29 10:00',
}

function issue(partial: Partial<ReviewIssue> = {}): ReviewIssue {
  return {
    id: 'scene-1-s1-goal',
    level: '严重',
    layer: '场次',
    title: '第 01 场没有场次目标',
    description: '空目标',
    suggestion: '把本场目标写成可验证的变化',
    episode: 1,
    scene: 's1',
    position: '第 1 集 / 第 01 场',
    target: 'script',
    handle: '待处理',
    fix: 'sceneGoal',
    ...partial,
  }
}

function round(partial: Partial<ReviewRound> = {}): ReviewRound {
  return {
    id: 'r1',
    round: 1,
    scope: '单集',
    episodes: [1],
    result: '通过',
    note: '',
    by: '顾沉',
    at: '2026-11-29 10:00',
    total: 0,
    severe: 0,
    handled: 0,
    ignored: 0,
    version: 'v4',
    ...partial,
  }
}

describe('被退回且仍未通过的集', () => {
  it('单集退回只记该集，之后的通过会把它划掉', () => {
    const rounds = [round({ round: 3, episodes: [2], result: '退回' }), round({ round: 4, episodes: [2], result: '通过' })]
    expect(returnedEpisodeSet(rounds, 4)).toEqual([])
  })

  it('全剧退回覆盖全部集，只留还没改完的那些', () => {
    const rounds = [round({ round: 1, scope: '全剧', episodes: [], result: '退回' }), round({ round: 2, episodes: [1], result: '通过' })]
    expect(returnedEpisodeSet(rounds, 4)).toEqual([2, 3, 4])
  })

  it('越界集号不算，全无退回时返回空', () => {
    expect(returnedEpisodeSet([round({ episodes: [9], result: '退回' })], 4)).toEqual([])
    expect(returnedEpisodeSet([], 4)).toEqual([])
  })
})

describe('剧本审核领域', () => {
  it('全剧范围覆盖全部集数，单集范围只取当前集', () => {
    expect(scopeEpisodes('全剧', 3, 24)).toHaveLength(24)
    expect(scopeEpisodes('单集', 3, 24)).toEqual([3])
    expect(scopeEpisodes('单集', 99, 24)).toEqual([24])
  })

  it('单集审核只包含本集问题与全剧级问题', () => {
    const local = issue({ episode: 2 })
    const global = issue({ id: 'story-oneLine', episode: 0 })
    const coverage = issue({ id: 'review-coverage', episode: 0 })
    expect(issueInScope(local, '单集', 2)).toBe(true)
    expect(issueInScope(local, '单集', 3)).toBe(false)
    expect(issueInScope(global, '单集', 3)).toBe(true)
    expect(issueInScope(coverage, '单集', 3)).toBe(false)
    expect(issueInScope(coverage, '全剧', 3)).toBe(true)
    expect(issueInScope(local, '全剧', 3)).toBe(true)
  })

  it('通过轮次折算成审核覆盖，退回不计入', () => {
    const single = round({ round: 1, scope: '单集', episodes: [3], result: '通过' })
    const back = round({ round: 2, scope: '单集', episodes: [5], result: '退回' })
    const all = round({ round: 3, scope: '全剧', episodes: [1, 2, 3, 4, 5, 6], result: '通过' })
    expect(passedEpisodeSet([single], 6)).toEqual([3])
    expect(passedEpisodeSet([single, back], 6)).toEqual([3])
    expect(passedEpisodeSet([all], 6)).toEqual([1, 2, 3, 4, 5, 6])
    expect(passedEpisodeSet([back], 6)).toEqual([])
    expect(reviewedFromRounds({ 'review.round': { items: JSON.stringify([single, back]) } }, 6)).toEqual([3])
    expect(reviewedFromRounds({}, 6)).toEqual([])
  })

  it('审核轮次按轮次倒序读取，空内容按第一轮起算', () => {
    const rows: ReviewRound[] = [
      { id: 'a', round: 1, scope: '全剧', episodes: [1, 2], result: '退回', note: '第二集节奏拖', by: '林知远', at: '2026-11-29 10:00', total: 6, severe: 2, handled: 3, ignored: 0, version: 'v3' },
      { id: 'b', round: 2, scope: '单集', episodes: [2], result: '通过', note: '已按意见修改', by: '林知远', at: '2026-11-29 11:00', total: 2, severe: 0, handled: 2, ignored: 0, version: 'v4' },
    ]
    const content = { 'review.round': { items: JSON.stringify(rows) } }
    const read = readReviewRounds(content)
    expect(read.map((row) => row.round)).toEqual([2, 1])
    expect(nextRoundNo(content)).toBe(3)
    expect(nextRoundNo({})).toBe(1)
    expect(readReviewRounds({ 'review.round': { items: '不是数组' } })).toEqual([])
  })

  it('轮次统计问题总数、严重数与处理情况', () => {
    const round = buildRound({
      round: 3,
      scope: '单集',
      episodes: [2],
      result: '通过',
      note: '',
      by: '林知远',
      at: '2026-11-29 12:00',
      issues: [
        issue({ level: '严重', handle: '已处理' }),
        issue({ id: 'b', level: '一般', handle: '已忽略' }),
        issue({ id: 'c', level: '一般' }),
      ],
      version: 'v5',
    })
    expect(round.total).toBe(3)
    expect(round.severe).toBe(1)
    expect(round.handled).toBe(1)
    expect(round.ignored).toBe(1)
    expect(roundScopeLabel(round)).toBe('第 2 集')
    expect(resultLabel('退回', '单集')).toBe('退回返工')
    expect(resultLabel('通过', '全剧')).toBe('全剧通过')
  })

  it('场次目标缺失可生成候选，只补目标不动内容', () => {
    const built = buildFixCandidate(issue(), doc)
    expect(built).not.toBeNull()
    expect(built?.doc.scenes[0].goal).toContain('不可撤回')
    expect(built?.doc.scenes[0].blocks).toHaveLength(1)
    expect(built?.diff.some((line) => line.includes('场次目标改为'))).toBe(true)
  })

  it('缺对白可生成候选，换场缺转场也能补一句', () => {
    const dialogue = buildFixCandidate(issue({ fix: 'dialogue', scene: 's1', level: '一般' }), doc)
    expect(dialogue?.doc.scenes[0].blocks.some((block) => block.type === 'dialogue')).toBe(true)
    const transition = buildFixCandidate(issue({ fix: 'transition', scene: 's1', level: '一般' }), doc)
    expect(transition?.doc.scenes[0].blocks.some((block) => block.type === 'transition')).toBe(true)
    expect(transition?.doc.scenes[1].blocks).toHaveLength(2)
  })

  it('需要人工处理的问题不生成候选，避免替用户做取舍', () => {
    expect(buildFixCandidate(issue({ manual: true, fix: 'dialogue' }), doc)).toBeNull()
    expect(buildFixCandidate(issue({ fix: undefined }), doc)).toBeNull()
    expect(buildFixCandidate(issue({ scene: '不存在' }), { scenes: [], structureConfirmed: '' })).toBeNull()
  })
})
