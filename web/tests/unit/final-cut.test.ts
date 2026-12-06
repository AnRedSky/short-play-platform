import { describe, expect, it } from 'vitest'
import {
  buildFinalChecks,
  buildFinalRecord,
  buildFinalSummary,
  buildHandoffSnapshot,
  extractNeedGroups,
  handoffDrift,
  missingLabel,
  needGaps,
  readEpisodeScenes,
  readFinalDrift,
  readFinalRecords,
  readHandoffSnapshot,
  type NeedGroup,
} from '../../src/views/workspace/create/domain/final-cut'
import type { ContentStore } from '../../src/views/workspace/create/model'
import type { ScriptDoc, ScriptScene } from '../../src/views/workspace/create/domain/episode-script'
import type { Row } from '../../src/services/types.ts'

function scene(partial: Partial<ScriptScene> = {}): ScriptScene {
  return {
    id: 's1',
    no: '01',
    location: '旧邮局 · 柜台',
    space: '内景',
    time: '夜',
    chars: ['顾沉'],
    goal: '把信交出去',
    blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '顾沉把信放在柜台上。' }],
    ...partial,
  }
}

function doc(scenes: ScriptScene[]): ScriptDoc {
  return { scenes, structureConfirmed: '2026-11-29 10:00' }
}

function shot(partial: Partial<Row> = {}): Row {
  return { id: 'SH-01', ep: 1, scene: '01', chars: '顾沉', ambience: '', vfx: '', ...partial } as Row
}

const empty: ContentStore = {}

describe('readEpisodeScenes', () => {
  it('优先读取结构化正文', () => {
    const content: ContentStore = { 'script.3': { doc: JSON.stringify(doc([scene({ no: '02' })])) } }
    expect(readEpisodeScenes(content, 3, []).map((row) => row.no)).toEqual(['02'])
  })

  it('没有正文时按分镜搭骨架', () => {
    const rows = readEpisodeScenes(empty, 1, [shot(), shot({ id: 'SH-02', scene: '02' })])
    expect(rows).toHaveLength(2)
    expect(rows[0].chars).toEqual(['顾沉'])
  })
})

describe('missingLabel', () => {
  it('列出缺失集数，超过四集只给首集与总数', () => {
    expect(missingLabel([1, 2], 3)).toBe('缺 E03')
    expect(missingLabel([1], 6)).toBe('缺 E02 等 5 集')
    expect(missingLabel([1, 2, 3], 3)).toBe('')
  })
})

describe('buildFinalChecks', () => {
  it('六项全过时返回 ok', () => {
    const rows = buildFinalChecks({
      written: [1, 2],
      total: 2,
      scenes: [{ ep: 1, scene: scene() }, { ep: 2, scene: scene() }],
      severeOpen: 0,
      storyConfirmed: true,
      planConfirmed: true,
      dirty: false,
    })
    expect(rows.map((row) => row.key)).toEqual(['episodes', 'empty-scene', 'blank-block', 'severe', 'upstream', 'saved'])
    expect(rows.every((row) => row.ok)).toBe(true)
  })

  it('分别识别未完成剧集、空白场次、缺内容场次、严重问题、上游待确认与未保存', () => {
    const rows = buildFinalChecks({
      written: [1],
      total: 3,
      scenes: [
        { ep: 1, scene: scene({ blocks: [] }) },
        { ep: 1, scene: scene({ id: 's2', blocks: [{ id: 'b2', type: 'action', speaker: '', tone: '', text: '  ' }] }) },
      ],
      severeOpen: 2,
      storyConfirmed: false,
      planConfirmed: true,
      dirty: true,
    })
    expect(rows.filter((row) => !row.ok).map((row) => row.key)).toEqual([
      'episodes',
      'empty-scene',
      'blank-block',
      'severe',
      'upstream',
      'saved',
    ])
    expect(rows[0].note).toContain('1/3 集有正文')
    expect(rows[4].note).toContain('故事方案')
  })

  it('未过项带落点：缺集去第一处缺的集，空白场次进该场，严重问题进审核', () => {
    const rows = buildFinalChecks({
      written: [1],
      total: 3,
      scenes: [
        { ep: 1, scene: scene({ blocks: [] }) },
        { ep: 1, scene: scene({ id: 's2', blocks: [{ id: 'b2', type: 'action', speaker: '', tone: '', text: '  ' }] }) },
      ],
      severeOpen: 2,
      storyConfirmed: false,
      planConfirmed: true,
      dirty: true,
    })
    const of = (key: string) => rows.find((row) => row.key === key)?.target
    expect(of('episodes')).toEqual({ kind: 'episode', ep: 2 })
    expect(of('empty-scene')).toEqual({ kind: 'scene', ep: 1, scene: 's1' })
    expect(of('blank-block')).toEqual({ kind: 'scene', ep: 1, scene: 's2' })
    expect(of('severe')).toEqual({ kind: 'step', step: 'review' })
    expect(of('upstream')).toEqual({ kind: 'step', step: 'story' })
    expect(of('saved')).toEqual({ kind: 'step', step: 'script' })
  })

  it('有场次没内容的空壳集算未过，并指向那一集', () => {
    const rows = buildFinalChecks({
      written: [1],
      total: 4,
      scenes: [{ ep: 1, scene: scene() }],
      severeOpen: 0,
      storyConfirmed: true,
      planConfirmed: true,
      dirty: false,
      episodeStats: [
        { no: 1, scenes: 8, blocks: 20 },
        { no: 2, scenes: 8, blocks: 0 },
        { no: 3, scenes: 0, blocks: 0 },
        { no: 4, scenes: 0, blocks: 0 },
      ],
    })
    const check = rows.find((row) => row.key === 'empty-scene')
    expect(check?.ok).toBe(false)
    expect(check?.note).toContain('第 2 集 8 个场次没有内容块')
    expect(check?.target).toEqual({ kind: 'episode', ep: 2 })
  })

  it('故事与分集都已确认，但上游改动待分析时仍不能算通过', () => {
    const rows = buildFinalChecks({
      written: [1, 2],
      total: 2,
      scenes: [{ ep: 1, scene: scene() }, { ep: 2, scene: scene() }],
      severeOpen: 0,
      storyConfirmed: true,
      planConfirmed: true,
      upstreamPending: true,
      dirty: false,
    })
    const check = rows.find((row) => row.key === 'upstream')
    expect(check?.ok).toBe(false)
    expect(check?.note).toContain('上游修改')
    expect(check?.target).toEqual({ kind: 'step', step: 'story' })
  })

  it('已过项不带落点，故事已确认时上游落点改分集规划', () => {
    const rows = buildFinalChecks({
      written: [1, 2],
      total: 2,
      scenes: [{ ep: 1, scene: scene() }, { ep: 2, scene: scene() }],
      severeOpen: 0,
      storyConfirmed: true,
      planConfirmed: false,
      dirty: false,
    })
    expect(rows.find((row) => row.key === 'episodes')?.target).toBeUndefined()
    expect(rows.find((row) => row.key === 'severe')?.target).toBeUndefined()
    expect(rows.find((row) => row.key === 'upstream')?.target).toEqual({ kind: 'step', step: 'episode' })
  })
})

describe('buildFinalSummary', () => {
  it('统计场次、内容块与台词', () => {
    const summary = buildFinalSummary({
      episodes: 24,
      scenes: [
        { ep: 1, scene: scene() },
        {
          ep: 2,
          scene: scene({
            blocks: [
              { id: 'b2', type: 'dialogue', speaker: '顾沉', tone: '', text: '信在桌上。' },
              { id: 'b3', type: 'dialogue', speaker: '苏眠', tone: '', text: '' },
            ],
          }),
        },
      ],
      written: 2,
      reviewed: 1,
      severe: 0,
      open: 3,
    })
    expect(summary).toEqual({ episodes: 24, scenes: 2, blocks: 3, written: 2, reviewed: 1, severe: 0, open: 3, lines: 1 })
  })
})

describe('extractNeedGroups', () => {
  const content: ContentStore = {
    'cast.CH-01': { identity: '退休邮差', personality: '寡言', arc: '从隐瞒到坦白', state: '手部有旧伤' },
    'final.need.人物-CH-01': { note: '需要常年穿旧工装' },
  }
  const characters = [
    { id: 'CH-01', name: '顾沉', age: 52, look: '清瘦', costume: '旧工装', status: '退休邮差' },
    { id: 'CH-02', name: '苏眠', age: 26, look: '短发', costume: '风衣', status: '记者' },
  ] as Row[]
  const locations = [{ id: 'LC-01', name: '旧邮局 · 柜台', layout: '木质柜台', light: '冷光' }] as Row[]
  const props = [
    { id: 'PR-01', name: '第三封信', type: '关键道具', look: '泛黄', owner: '顾沉', state: '被撕开', consistency: '信封样式统一', refs: 'E01、E06' },
    { id: 'PR-02', name: '旧围巾', type: '服装道具', look: '灰色羊毛', owner: '顾沉' },
  ] as Row[]
  const scenes = [
    { ep: 1, scene: scene() },
    { ep: 6, scene: scene({ id: 's6', no: '03', chars: ['顾沉', '苏眠'], blocks: [{ id: 'b6', type: 'dialogue', speaker: '苏眠', tone: '', text: '信是谁寄的？' }] }) },
  ]

  it('提取六类需求，服装类道具单列', () => {
    const groups = extractNeedGroups({ content, characters, locations, props, shots: [shot({ ambience: '远处火车鸣笛', vfx: '雨夜高反差' })], scenes })
    expect(groups.map((group) => group.key)).toEqual(['人物', '场景', '道具', '服装', '声音', '视觉'])
    expect(groups[0].items[0].fields.map((row) => row.key)).toEqual([
      'identity',
      'setting',
      'look',
      'personality',
      'episodes',
      'scenes',
      'arc',
      'costume',
      'state',
    ])
    expect(groups[0].items[0].fields.find((row) => row.key === 'episodes')?.value).toBe('第 1–6 集')
    expect(groups[0].items[0].note).toBe('需要常年穿旧工装')
    expect(groups[1].items.map((row) => row.name)).toEqual(['旧邮局 · 柜台'])
    expect(groups[2].items.map((row) => row.name)).toEqual(['第三封信'])
    expect(groups[3].items.map((row) => row.name)).toEqual(['旧围巾'])
    expect(groups[4].items.map((row) => row.name)).toEqual(['苏眠 对白', '远处火车鸣笛'])
    expect(groups[5].items.map((row) => row.name)).toEqual(['雨夜高反差'])
  })

  it('正文没出场的预留人物不进生产需求，档案补丁优先旧记录', () => {
    const groups = extractNeedGroups({
      content: {
        'cast.CH-01': { look: '新版清瘦，戴旧眼镜', costume: '深灰长衫' },
        'cast.CH-02': { look: '新版短发' },
      },
      characters,
      locations,
      props: [],
      shots: [],
      scenes: [{ ep: 1, scene: scene() }],
    })
    expect(groups[0].items.map((row) => row.name)).toEqual(['顾沉'])
    const fields = groups[0].items[0].fields
    expect(fields.find((row) => row.key === 'look')?.value).toBe('新版清瘦，戴旧眼镜')
    expect(fields.find((row) => row.key === 'costume')?.value).toBe('深灰长衫')
  })

  it('缺字段记“待补”，缺口按类统计', () => {
    const groups = extractNeedGroups({ content: {}, characters, locations, props: [], shots: [], scenes: [{ ep: 1, scene: scene() }] })
    const gaps = needGaps(groups)
    expect(gaps.find((row) => row.key === '道具')?.empty).toBe(true)
    expect(gaps.find((row) => row.key === '人物')?.missing).toBeGreaterThan(0)
    expect(groups[0].items[0].fields.find((row) => row.key === 'personality')?.value).toBe('待补')
  })

  it('导入占位的地点与说话人不算需求项，只记缺口', () => {
    const rows = extractNeedGroups({
      content: {},
      characters: [],
      locations: [],
      props: [],
      shots: [],
      scenes: [
        { ep: 1, scene: scene() },
        { ep: 2, scene: scene({ id: 's2', no: '02', location: '未标注场景', chars: [] }) },
      ],
    })
    expect(rows[1].items.map((row) => row.name)).toEqual(['旧邮局 · 柜台'])
    expect(rows[1].note).toContain('另有 1 场未写地点（E02 第 02 场）')

    const onlyPlaceholder = extractNeedGroups({
      content: {},
      characters: [],
      locations: [],
      props: [],
      shots: [],
      scenes: [{ ep: 1, scene: scene({ location: '未标注场景' }) }],
    })
    expect(onlyPlaceholder[1].items).toHaveLength(0)

    const voices = extractNeedGroups({
      content: {},
      characters: [],
      locations: [],
      props: [],
      shots: [],
      scenes: [
        {
          ep: 1,
          scene: scene({
            blocks: [
              { id: 'b1', type: 'dialogue', speaker: '', tone: '', text: '谁在外面？' },
              { id: 'b2', type: 'dialogue', speaker: '苏眠', tone: '', text: '是我。' },
            ],
          }),
        },
      ],
    })
    expect(voices[4].items.map((row) => row.name)).toEqual(['苏眠 对白'])
    expect(voices[4].note).toContain('另有 1 段对白未标说话人')
  })

  it('待补位置带集号与场次，可据此跳回去补', () => {
    const rows = extractNeedGroups({
      content: {},
      characters: [],
      locations: [],
      props: [],
      shots: [],
      scenes: [
        { ep: 1, scene: scene() },
        { ep: 2, scene: scene({ id: 's2', no: '02', location: '未标注场景', chars: [] }) },
        {
          ep: 3,
          scene: scene({
            id: 's3',
            no: '05',
            blocks: [{ id: 'b9', type: 'dialogue', speaker: '', tone: '', text: '谁在外面？' }],
          }),
        },
      ],
    })
    expect(rows[1].gaps).toEqual([{ ep: 2, sceneId: 's2', no: '02', label: '地点未写' }])
    expect(rows[4].gaps).toEqual([{ ep: 3, sceneId: 's3', no: '05', blockId: 'b9', label: '未标说话人' }])
    expect(rows[0].gaps).toBeUndefined()
  })
})

describe('定稿记录与漂移', () => {
  it('定稿记录按时间倒序读取，坏数据返回空', () => {
    const record = buildFinalRecord({
      version: 'v4',
      by: '林知远',
      at: '2026-11-29 10:00:00',
      summary: { episodes: 24, scenes: 62, blocks: 240, written: 24, reviewed: 24, severe: 0, open: 0, lines: 130 },
      note: '全剧通过',
    })
    expect(record.id.startsWith('FD-')).toBe(true)
    const content: ContentStore = {
      'final.record': { items: JSON.stringify([record, { ...record, id: 'FD-old', at: '2026-11-01 09:00:00' }]) },
    }
    expect(readFinalRecords(content).map((row) => row.id)).toEqual([record.id, 'FD-old'])
    expect(readFinalRecords({ 'final.record': { items: '不是数组' } })).toEqual([])
    expect(readFinalRecords(empty)).toEqual([])
  })

  it('漂移登记读出时间与集数', () => {
    expect(readFinalDrift({ 'final.drift': { at: '2026-11-29 12:00:00', ep: '17' } })).toEqual({ at: '2026-11-29 12:00:00', ep: '17' })
    expect(readFinalDrift(empty)).toEqual({ at: '', ep: '' })
  })
})

describe('生产交接快照', () => {
  function groupsOf(): NeedGroup[] {
    const characters = [{ id: 'CH-01', name: '顾沉', look: '清瘦' }] as Row[]
    const locations = [{ id: 'LC-01', name: '旧邮局 · 柜台', layout: '木质柜台' }] as Row[]
    const props = [{ id: 'PR-01', name: '第三封信', type: '关键道具', owner: '顾沉' }] as Row[]
    return extractNeedGroups({
      content: {},
      characters,
      locations,
      props,
      shots: [shot({ ambience: '远处火车鸣笛', vfx: '雨夜高反差' })],
      scenes: [{ ep: 1, scene: scene() }],
    })
  }

  it('交接时把六类需求的条目名存成快照', () => {
    const snapshot = buildHandoffSnapshot({ at: '2026-12-06 10:00:00', by: '林知远', version: 'v4', groups: groupsOf() })
    expect(snapshot.version).toBe('v4')
    expect(snapshot.groups.map((row) => row.key)).toEqual(['人物', '场景', '道具', '服装', '声音', '视觉'])
    expect(snapshot.groups[0].items).toContain('顾沉')
    expect(snapshot.groups[1].items).toEqual(['旧邮局 · 柜台'])
  })

  it('快照存成字符串后可原样读回，老记录与坏数据按无快照处理', () => {
    const snapshot = buildHandoffSnapshot({ at: '2026-12-06 10:00:00', by: '林知远', version: 'v4', groups: groupsOf() })
    const content: ContentStore = {
      'final.handoff': { confirmed: snapshot.at, by: snapshot.by, version: 'v4', groups: JSON.stringify(snapshot.groups) },
    }
    const back = readHandoffSnapshot(content)
    expect(back?.groups[1].items).toEqual(['旧邮局 · 柜台'])
    expect(readHandoffSnapshot({ 'final.handoff': { confirmed: '2026-12-01 09:00:00', note: '已交接：人物 6 项' } })).toBeNull()
    expect(readHandoffSnapshot({ 'final.handoff': { confirmed: 'x', groups: '不是数组' } })).toBeNull()
    expect(readHandoffSnapshot(empty)).toBeNull()
  })

  it('需求条目或剧本版本变了就判过期，并写明变了什么', () => {
    const groups = groupsOf()
    const snapshot = buildHandoffSnapshot({ at: '2026-12-06 10:00:00', by: '林知远', version: 'v4', groups })
    expect(handoffDrift(snapshot, groups, 'v4').changed).toBe(false)

    expect(handoffDrift(snapshot, groups, 'v5').reasons).toEqual(['剧本版本 v4 → v5'])

    const replaced: NeedGroup[] = groups.map((row) =>
      row.key === '人物' ? { ...row, items: [...row.items, { ...row.items[0], id: '人物-新', name: '老邮差' }] } : row,
    )
    const drift = handoffDrift(snapshot, replaced, 'v4')
    expect(drift.changed).toBe(true)
    expect(drift.reasons[0]).toBe('人物新增 1 项（老邮差）')

    const dropped = groups.filter((row) => row.key !== '声音')
    expect(handoffDrift(snapshot, dropped, 'v4').reasons).toContain('声音需求整类消失')
    expect(handoffDrift(null, groups, 'v4').changed).toBe(false)
  })
})
