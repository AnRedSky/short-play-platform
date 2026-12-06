import { describe, expect, it } from 'vitest'
import { auditScriptFlow } from '../../src/views/workspace/create/audit'

const planItems = JSON.stringify([
  {
    no: 1,
    sourceNos: [1],
    stage: '故事开端',
    title: '退回的信',
    goal: '确认退信来源',
    conflict: '林夏要真相，周沉要维持秩序',
    events: '退信出现\n第二封信被调包',
    characters: '林夏、周沉',
    development: '林夏从追问转为自证',
    result: '第一封信来源确认一半',
    hook: '信封上是林夏的字',
    status: '已确认',
  },
  {
    no: 2,
    sourceNos: [2],
    stage: '最终结局',
    title: '第二封',
    goal: '逼周沉说出调包者',
    conflict: '真相与关系的取舍',
    events: '两人对质\n第三封信出现',
    characters: '林夏、周沉',
    development: '周沉承担隐瞒后果',
    result: '两人承认彼此都在说谎',
    hook: '第三封信没有署名',
    status: '已确认',
  },
])

/** 一整集正文：单场、有目标、有动作与对白，审核不应再报场次级问题。 */
function scriptDoc(no: string, time: string, line: string): string {
  return JSON.stringify({
    scenes: [
      {
        id: `s-${no}`,
        no,
        location: '旧邮局 · 柜台',
        space: '内景',
        time,
        chars: ['林夏', '周沉'],
        goal: '确认退信来源',
        blocks: [
          { id: 'b1', type: 'action', speaker: '', tone: '', text: '林夏把信放在柜台上。' },
          { id: 'b2', type: 'dialogue', speaker: '林夏', tone: '压着火', text: line },
        ],
      },
    ],
    structureConfirmed: '2026-11-29 10:00',
  })
}

const complete = {
  project: {
    name: '测试剧',
    genre: '悬疑',
    audience: '都市观众',
    episodes: 2,
    duration: '90 秒',
    constraints: '无血腥镜头',
  },
  entry: 'idea',
  briefs: [{ note: '雨夜与错认' }],
  creativePlans: [{ selling: '一封信三次错认', theme: '信任', chosen: true }],
  characters: [
    { id: 'C1', name: '林夏', look: '瘦高', costume: '深灰风衣', forbid: '不得染亮色头发', motivation: '找真相' },
    { id: 'C2', name: '周沉', look: '短发', costume: '旧夹克', forbid: '不得戴首饰', motivation: '维持秩序' },
  ],
  episodeRows: [
    { no: 1, title: '退回的信', scenes: 4, shots: 10 },
    { no: 2, title: '第二封', scenes: 4, shots: 10 },
  ],
  states: [{ ep: 1 }, { ep: 2 }],
  reviews: [{ id: 'R1', positions: '第 1–2 集', result: '通过' }],
  shots: [
    { ep: 1, line: '这封信不是给我的。' },
    { ep: 2, line: '你早就知道是谁写的。' },
  ],
  script: { episodes: 2, scenes: 8, shots: 20, lines: 90, locked: true },
  content: {
    story: {
      oneLine: '一封退信让两个陌生人被迫互相追查。',
      synopsis: '林夏追查退信来源，却发现周沉一直在替她掩盖真相。',
      theme: '信任是否经得起善意的隐瞒。',
      background: '南方雨季的旧城区，熟人社会的面子与规则仍在起作用。',
      mainline: '林夏追信，周沉阻拦，两人在第三封信前摊牌。',
      conflict: '林夏要真相，周沉要维持秩序。',
      ending: '两人把信交还邮局，承认彼此都在说谎。',
      events: '退信出现\n第二封信被调包',
      relations: '林夏与周沉：旧同学，互相试探，第二集摊牌。',
      targetEpisodes: '2',
      targetDuration: '90 秒',
    },
    'story.confirm': { confirmed: 'yes' },
    'cast.C1': { motivation: '找回被隐瞒的真相', growth: '从追问别人转为承认自己的逃避' },
    'cast.C2': { motivation: '维持旧城区的平静', growth: '从替人遮掩转为承担后果' },
    'episode.1': { goal: '确认退信来源', hook: '信封上是林夏的字' },
    'episode.2': { goal: '逼周沉说出调包者', hook: '第三封信没有署名' },
    'episode.board': { items: planItems, targetCount: '2', updatedAt: '2026-11-29 10:00' },
    'episode.confirm': { confirmed: 'yes', by: '林知远', total: '2', version: '分集大纲 v1', note: '用户确认分集规划' },
    'script.1': { doc: scriptDoc('01', '夜', '这封信不是给我的。') },
    'script.2': { doc: scriptDoc('01', '日', '你早就知道是谁写的。') },
    'final.confirm': { confirmed: 'yes' },
    'final.handoff': { confirmed: 'yes' },
  },
  ep: 1,
}

describe('剧本创作六区审计', () => {
  it('故事、人物、分集、正文、审核与定稿齐备时达到 100%', () => {
    const audit = auditScriptFlow(complete)
    expect(audit.percent).toBe(100)
    expect(audit.next).toBeUndefined()
    expect(audit.items).toHaveLength(6)
    expect(audit.items.every((row) => row.state === 'done')).toBe(true)
  })

  it('分集规划未确认时，分集区转为待确认、分集剧本仍然阻塞', () => {
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'episode.confirm': {},
      },
    })
    const episode = audit.items.find((row) => row.key === 'episode')
    const script = audit.items.find((row) => row.key === 'script')
    // 集纲四项内容都齐，只差用户点确认：这一档要和「内容没写完」分开显示。
    expect(episode?.state).toBe('review')
    expect(episode?.awaiting).toEqual(['分集大纲已由用户确认'])
    expect(script?.state).toBe('partial')
    expect(script?.missing).toContain('分集规划已确认')
  })

  it('故事内容写齐但未点确认时算待确认，并计入内容已备', () => {
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'story.confirm': {},
      },
    })
    const story = audit.items.find((row) => row.key === 'story')
    expect(story?.state).toBe('review')
    expect(story?.awaiting).toEqual(['故事方案已由用户确认'])
    expect(story?.missing).toEqual(['故事方案已由用户确认'])
    expect(audit.awaiting).toBe(1)
    expect(audit.contentReady).toBe(6)
    // 数字口径不变：确认项缺失仍然扣分，进度条不会因为改了标签而跳变。
    expect(audit.percent).toBeLessThan(100)
  })

  it('空项目从创作首页开始，而不是直接指向定稿', () => {
    const audit = auditScriptFlow({
      project: {},
      entry: '',
      briefs: [],
      creativePlans: [],
      characters: [],
      episodeRows: [],
      states: [],
      reviews: [],
      shots: [],
      content: {},
      ep: 1,
    })
    expect(audit.percent).toBe(0)
    expect(audit.next?.key).toBe('home')
    expect(audit.items.find((row) => row.key === 'home')?.state).toBe('empty')
  })

  it('审核只覆盖部分剧集时，审核区与定稿门禁同时阻塞', () => {
    const audit = auditScriptFlow({
      ...complete,
      project: { ...complete.project, episodes: 4 },
      episodeRows: complete.episodeRows,
      reviews: [{ id: 'R1', positions: 'E01–E02', result: '通过' }],
      content: {
        ...complete.content,
        'final.confirm': {},
        'final.handoff': {},
      },
    })
    const review = audit.items.find((row) => row.key === 'review')
    const deliver = audit.items.find((row) => row.key === 'deliver')
    expect(review?.state).toBe('partial')
    expect(review?.missing.some((line) => line.includes('审核覆盖'))).toBe(true)
    expect(deliver?.state).toBe('partial')
    expect(deliver?.missing).toContain('全剧审核已覆盖')
  })

  it('生产需求未交接不再挡住定稿区，交接由定稿页门禁单独判', () => {
    const audit = auditScriptFlow({
      ...complete,
      content: { ...complete.content, 'final.handoff': {} },
    })
    const deliver = audit.items.find((row) => row.key === 'deliver')
    expect(deliver?.state).toBe('done')
    expect(deliver?.total).toBe(5)
    expect(deliver?.missing).toHaveLength(0)
  })

  it('定稿未确认时定稿区仍是待确认而不是待完善', () => {
    const audit = auditScriptFlow({
      ...complete,
      content: { ...complete.content, 'final.confirm': {}, 'final.handoff': {} },
    })
    const deliver = audit.items.find((row) => row.key === 'deliver')
    expect(deliver?.state).toBe('review')
    expect(deliver?.awaiting).toEqual(['用户已确认定稿'])
  })

  it('阶段名写进七段之外时不算结构覆盖，并点名到集', () => {
    const items = JSON.parse(planItems).map((row, index) => (index === 1 ? { ...row, stage: '矛盾升级' } : row))
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'episode.board': { ...complete.content['episode.board'], items: JSON.stringify(items) },
      },
    })
    const episode = audit.items.find((row) => row.key === 'episode')
    expect(episode?.state).toBe('partial')
    expect(episode?.missing.some((line) => line.includes('阶段名不在七段内') && line.includes('第 2 集'))).toBe(true)
  })

  it('阶段名带编号前缀仍认作标准名', () => {
    const items = JSON.parse(planItems).map((row, index) => (index === 1 ? { ...row, stage: '07 最终结局' } : row))
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'episode.board': { ...complete.content['episode.board'], items: JSON.stringify(items) },
      },
    })
    const episode = audit.items.find((row) => row.key === 'episode')
    expect(episode?.state).toBe('done')
    expect(episode?.missing).toHaveLength(0)
  })

  it('集纲某集缺结尾悬念时仍算过，只在名称里报八项全齐几集', () => {
    const items = JSON.parse(planItems).map((row, index) => (index === 1 ? { ...row, hook: '' } : row))
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'episode.board': { ...complete.content['episode.board'], items: JSON.stringify(items) },
      },
    })
    const episode = audit.items.find((row) => row.key === 'episode')
    expect(episode?.state).toBe('done')
    expect(episode?.missing).toHaveLength(0)
    expect(episode?.score).toBe(episode?.total)
  })

  it('集纲缺事件这类核心项时点名缺哪几集', () => {
    const items = JSON.parse(planItems).map((row, index) => (index === 1 ? { ...row, events: '' } : row))
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'episode.board': { ...complete.content['episode.board'], items: JSON.stringify(items) },
      },
    })
    const episode = audit.items.find((row) => row.key === 'episode')
    expect(episode?.state).toBe('partial')
    expect(episode?.missing.some((line) => line.includes('1/2 集') && line.includes('缺第 2 集'))).toBe(true)
  })

  it('人物动机与成长不足两人齐备时点名缺的人物', () => {
    const audit = auditScriptFlow({
      ...complete,
      content: {
        ...complete.content,
        'cast.C2': { motivation: '维持旧城区的平静' },
      },
    })
    const story = audit.items.find((row) => row.key === 'story')
    expect(story?.state).toBe('partial')
    expect(story?.missing.some((line) => line.includes('1/2 人齐备') && line.includes('周沉'))).toBe(true)
  })

  it('三人中两人齐备即通过，第三人的缺口只做提示不阻塞', () => {
    const audit = auditScriptFlow({
      ...complete,
      characters: [
        ...complete.characters,
        { id: 'C3', name: '老邮差', look: '佝偻', costume: '绿制服', forbid: '不得戴现代手表', motivation: '守住邮局的旧规矩' },
      ],
      content: {
        ...complete.content,
        'cast.C3': { motivation: '守住邮局的旧规矩' },
      },
    })
    const story = audit.items.find((row) => row.key === 'story')
    expect(story?.state).toBe('done')
    expect(story?.missing).toHaveLength(0)
    // 缺口写进检查项名称里，进度条不再因为配角没写成长而掉档。
    expect(story?.score).toBe(story?.total)
  })

  it('后端剧本汇总落后时，按工作区正文的场次与台词判完成', () => {
    const audit = auditScriptFlow({
      ...complete,
      script: { ...complete.script, scenes: 1, lines: 0 },
    })
    const script = audit.items.find((row) => row.key === 'script')
    expect(script?.state).toBe('done')
    expect(script?.missing).toHaveLength(0)
    expect(script?.score).toBe(script?.total)
    expect(script?.missing.some((line) => line.includes('台词与场次'))).toBe(false)
  })

  it('本机轮次已全剧通过时，后端审核为空也不再卡住审核与定稿', () => {
    const audit = auditScriptFlow({
      ...complete,
      reviews: [],
      script: { ...complete.script, locked: false },
      content: {
        ...complete.content,
        'review.round': {
          items: JSON.stringify([{ round: 1, scope: '全剧', episodes: [1, 2], result: '通过' }]),
        },
      },
    })
    const review = audit.items.find((row) => row.key === 'review')
    const deliver = audit.items.find((row) => row.key === 'deliver')
    expect(review?.state).toBe('done')
    expect(review?.missing).toHaveLength(0)
    expect(deliver?.state).toBe('done')
    expect(deliver?.missing).toHaveLength(0)
    expect(deliver?.missing.some((line) => line.includes('锁定'))).toBe(false)
    expect(audit.percent).toBe(100)
  })
})
