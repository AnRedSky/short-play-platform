import { describe, expect, it } from 'vitest'
import {
  buildImpactReport,
  buildSceneStates,
  continuityChecks,
  continuitySummary,
  nextTrackId,
  readStateTracks,
  stateAt,
  type StateTrack,
} from '../../src/views/workspace/create/domain/continuity'
import type { ContentStore } from '../../src/views/workspace/create/model'
import type { ScriptScene } from '../../src/views/workspace/create/domain/episode-script'
import type { Row } from '../../src/services/types.ts'

function scene(partial: Partial<ScriptScene> = {}): ScriptScene {
  return {
    id: 'E17-S01',
    no: '01',
    location: '旧邮局 · 柜台',
    space: '内景',
    time: '夜',
    chars: ['顾沉', '苏眠'],
    goal: '交出第三封信',
    blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '顾沉把第三封信放在柜台上。' }],
    ...partial,
  }
}

function track(partial: Partial<StateTrack> = {}): StateTrack {
  return {
    id: 'ST-001',
    ep: 17,
    scene: 'E17-S01',
    object: '人物',
    ref: '顾沉',
    from: '完整',
    to: '受伤',
    note: '被推下台阶',
    at: '2026-11-29 10:00',
    ...partial,
  }
}

function contentWith(docs: Record<number, ScriptScene[]>, extra: ContentStore = {}): ContentStore {
  const store: ContentStore = { ...extra }
  for (const [ep, scenes] of Object.entries(docs)) {
    store[`script.${ep}`] = { doc: JSON.stringify({ scenes, structureConfirmed: '' }) }
  }
  return store
}

const characters: Row[] = [
  { id: 'CH-01', name: '顾沉', role: '邮局职员', costume: '深色外套' } as Row,
  { id: 'CH-02', name: '苏眠', role: '记者', costume: '米色风衣' } as Row,
]

describe('状态记录', () => {
  it('读取时按集与场次排序，丢掉缺集或缺对象的记录', () => {
    const content: ContentStore = {
      'state.track': {
        items: JSON.stringify([
          { id: 'ST-002', ep: 18, scene: 'E18-S01', object: '道具', ref: '第三封信', to: '被撕开' },
          { id: 'ST-001', ep: 17, scene: 'E17-S01', object: '人物', ref: '顾沉', from: '完整', to: '受伤' },
          { id: 'ST-009', ep: 0, ref: '坏数据' },
        ]),
      },
    }
    const rows = readStateTracks(content)
    expect(rows.map((row) => row.id)).toEqual(['ST-001', 'ST-002'])
    expect(rows[1].object).toBe('道具')
  })

  it('编号在已有记录之后递增且不重复', () => {
    expect(nextTrackId([])).toBe('ST-001')
    expect(nextTrackId([track({ id: 'ST-001' }), track({ id: 'ST-003' })])).toBe('ST-004')
  })

  it('取对象在某场之前最近一次状态，没有变化时返回空', () => {
    const rows = [track(), track({ id: 'ST-002', ep: 19, scene: 'E19-S01', to: '恢复' })]
    expect(stateAt(rows, '人物', '顾沉', 18, 'E18-S01')).toBe('受伤')
    expect(stateAt(rows, '人物', '顾沉', 17, 'E17-S01')).toBe('受伤')
    expect(stateAt(rows, '道具', '第三封信', 18, 'E18-S01')).toBe('')
  })
})

describe('场次状态', () => {
  it('人物取档案与最新状态，服装按服装变化覆盖，道具按正文提及归位', () => {
    const content = contentWith({ 17: [scene()] })
    const rows = buildSceneStates({
      content,
      characters,
      props: [{ id: 'PR-01', name: '第三封信', owner: '顾沉', state: '完整' } as Row],
      scenes: [{ ep: 17, scene: scene() }],
      tracks: [track(), track({ id: 'ST-002', object: '服装', ref: '顾沉', from: '深色外套', to: '湿透的外套' })],
    })
    expect(rows[0].chars[0].identity).toBe('邮局职员')
    expect(rows[0].chars[0].state).toBe('受伤')
    expect(rows[0].chars[0].costume).toBe('湿透的外套')
    expect(rows[0].props[0].name).toBe('第三封信')
    expect(rows[0].tracks).toHaveLength(2)
  })
})

describe('连续性检查', () => {
  it('体系外人物与已离场仍出场都算严重', () => {
    const content = contentWith({ 17: [scene({ chars: ['顾沉', '陌生人'] })] })
    const issues = continuityChecks({
      content,
      characters,
      props: [],
      scenes: [{ ep: 17, scene: scene({ chars: ['顾沉', '陌生人'] }) }],
      tracks: [track({ to: '离场' })],
    })
    const titles = issues.map((row) => row.title).join('｜')
    expect(titles).toContain('体系外人物「陌生人」')
    expect(titles).toContain('已离场，本场仍然出场')
    expect(issues.filter((row) => row.level === '严重').length).toBe(2)
  })

  it('同场人物缺关系定义只给提示，同地点时间倒置算严重', () => {
    const cast = [...characters, { id: 'CH-03', name: '老周', role: '邮局老职工' } as Row]
    const content = contentWith(
      {
        17: [scene({ id: 'E17-S01', no: '01', time: '夜' }), scene({ id: 'E17-S02', no: '02', time: '清晨' })],
      },
      { 'story.relationships': { items: JSON.stringify([{ from: '顾沉', to: '苏眠', relation: '旧识' }]) } },
    )
    const issues = continuityChecks({
      content,
      characters: cast,
      props: [],
      scenes: [
        { ep: 17, scene: scene({ id: 'E17-S01', no: '01', time: '夜', chars: ['顾沉', '苏眠', '老周'] }) },
        { ep: 17, scene: scene({ id: 'E17-S02', no: '02', time: '清晨' }) },
      ],
      tracks: [],
    })
    expect(issues.some((row) => row.level === '提示' && row.title.includes('缺少关系定义'))).toBe(true)
    expect(issues.some((row) => row.level === '严重' && row.title.includes('时间线倒置'))).toBe(true)
  })

  it('道具归属不在体系给一般，状态前后接不上给严重，汇总按等级计数', () => {
    const content = contentWith({})
    const issues = continuityChecks({
      content,
      characters,
      props: [{ id: 'PR-09', name: '旧钥匙', owner: '陌生人' } as Row],
      scenes: [],
      tracks: [track({ to: '受伤' }), track({ id: 'ST-002', ep: 19, scene: 'E19-S01', from: '痊愈', to: '失踪' })],
    })
    const summary = continuitySummary(issues)
    expect(issues.some((row) => row.check === '道具归属是否正确' && row.level === '一般')).toBe(true)
    expect(issues.some((row) => row.check === '前后场是否存在逻辑冲突' && row.level === '严重')).toBe(true)
    expect(summary.severe).toBe(1)
    expect(summary.normal).toBe(1)
  })
})

describe('上游修改影响', () => {
  const episodes: Row[] = [
    { no: 17, title: '第三封信', goal: '顾沉交出第三封信', events: '', characters: '顾沉', development: '', result: '', hook: '' } as Row,
    { no: 18, title: '邮局夜班', goal: '苏眠混进邮局', events: '', characters: '苏眠', development: '', result: '', hook: '' } as Row,
  ]

  it('旧值仍在正文算直接冲突，涉及对象算可能需要修改，大纲提及算仅需复核', () => {
    const report = buildImpactReport({
      object: '顾沉',
      field: '身份',
      from: '邮局职员',
      to: '退伍军人',
      characters,
      props: [],
      scenes: [
        { ep: 17, scene: scene({ goal: '顾沉以邮局职员身份交出第三封信' }) },
        { ep: 18, scene: scene({ id: 'E18-S01', no: '01', chars: ['苏眠'], location: '邮局后门', goal: '苏眠等顾沉', blocks: [] }) },
      ],
      episodes,
    })
    expect(report.counts['直接冲突']).toBeGreaterThanOrEqual(1)
    expect(report.items.some((row) => row.cls === '可能需要修改' && row.ep === 18)).toBe(true)
    expect(report.items.some((row) => row.cls === '仅需复核')).toBe(true)
    expect(report.untouched).toBeGreaterThanOrEqual(0)
  })

  it('旧值没有留在正文时，只有相关场次进入可能需要修改', () => {
    const report = buildImpactReport({
      object: '顾沉',
      field: '身份',
      from: '旧身份',
      to: '新身份',
      characters,
      props: [],
      scenes: [{ ep: 17, scene: scene() }],
      episodes: [],
    })
    expect(report.counts['直接冲突']).toBe(0)
    expect(report.items.every((row) => row.cls === '可能需要修改')).toBe(true)
    expect(report.untouched).toBe(0)
  })
})
