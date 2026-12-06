import { describe, expect, it } from 'vitest'
import { checkFinalGate, checkHandoffGate, checkReviewGate, checkStoryGate } from '../../src/views/workspace/create/domain/gates'
import {
  readStoryPlan,
  readStoryRelations,
  relationSummary,
  readEpisodePlans,
  readScriptDocument,
  structuredEpisodeSet,
} from '../../src/views/workspace/create/domain/contracts'
import type { ReviewIssue } from '../../src/views/workspace/create/review'

const completeStory = {
  oneLine: '一句话',
  synopsis: '梗概',
  theme: '主题',
  background: '背景',
  mainline: '主线',
  conflict: '冲突',
  ending: '结局',
  relations: '主角与对手',
}

function severeIssue(handle: ReviewIssue['handle'] = '待处理'): ReviewIssue {
  return {
    id: 'severe-1',
    level: '严重',
    layer: '人物',
    title: '人物动机不足',
    description: '缺少动机',
    suggestion: '补动机',
    episode: 1,
    position: '第 1 集',
    target: 'cast',
    handle,
  }
}

describe('剧本工作台门禁', () => {
  it('结构完整、正文覆盖且没有严重问题时允许提交审核', () => {
    const gate = checkReviewGate({
      story: completeStory,
      characterCount: 2,
      totalEpisodes: 2,
      writtenCount: 2,
      issues: [severeIssue('已处理')],
    })
    expect(gate.ok).toBe(true)
    expect(gate.blockers).toEqual([])
  })

  it('存在未处理严重问题或正文未覆盖时阻断审核提交', () => {
    const gate = checkReviewGate({
      story: completeStory,
      characterCount: 2,
      totalEpisodes: 3,
      writtenCount: 2,
      issues: [severeIssue()],
    })
    expect(gate.ok).toBe(false)
    expect(gate.blockers.join(' ')).toContain('全剧正文覆盖')
    expect(gate.blockers.join(' ')).toContain('严重问题处理')
  })

  it('故事字段缺失或人物关系为空时阻断审核提交', () => {
    const gate = checkReviewGate({
      story: { ...completeStory, ending: '', relations: '' },
      characterCount: 1,
      totalEpisodes: 1,
      writtenCount: 1,
      issues: [],
    })
    expect(gate.ok).toBe(false)
    expect(gate.blockers.join(' ')).toContain('结局方向')
    expect(gate.blockers.join(' ')).toContain('人物与关系可审')
  })

  it('故事七字段、核心人物、关系与关键事件齐全才允许确认方案', () => {
    const ready = checkStoryGate({
      story: {
        oneLine: '一句话',
        synopsis: '梗概',
        theme: '主题',
        background: '背景',
        mainline: '主线',
        conflict: '冲突',
        ending: '结局',
        relations: '主角 → 对手：旧友',
      },
      characterCount: 2,
      relationCount: 1,
      eventCount: 2,
    })
    expect(ready.ok).toBe(true)
    expect(ready.blockers).toEqual([])

    const blocked = checkStoryGate({
      story: { ...completeStory, ending: '', relations: '' },
      characterCount: 1,
      relationCount: 0,
      eventCount: 1,
    })
    expect(blocked.ok).toBe(false)
    expect(blocked.blockers.join(' ')).toContain('结局方向')
    expect(blocked.blockers.join(' ')).toContain('核心人物')
    expect(blocked.blockers.join(' ')).toContain('人物关系')
    expect(blocked.blockers.join(' ')).toContain('关键事件')
  })

  it('正文、审核或锁定状态任一不足都不能确认定稿', () => {
    const ready = checkFinalGate({
      hasScript: true,
      totalEpisodes: 2,
      writtenCount: 2,
      reviewedCount: 2,
      severeOpen: 0,
      locked: true,
    })
    expect(ready.ok).toBe(true)

    const blocked = checkFinalGate({
      hasScript: true,
      totalEpisodes: 2,
      writtenCount: 2,
      reviewedCount: 1,
      severeOpen: 0,
      locked: false,
    })
    expect(blocked.ok).toBe(false)
    expect(blocked.blockers.join(' ')).toContain('全剧审核覆盖')
    expect(blocked.blockers.join(' ')).toContain('锁定为下游基准')
  })

  it('未确认定稿或生产需求缺失时不能交接', () => {
    const needs = [
      { key: '人物', note: '', items: ['主角'] },
      { key: '场景', note: '', items: ['邮局'] },
      { key: '道具', note: '', items: ['信件'] },
      { key: '服装', note: '', items: ['雨衣'] },
    ]
    const blocked = checkHandoffGate({
      hasScript: true,
      finalConfirmed: '',
      needs,
      requiredKeys: ['人物', '场景', '道具', '服装', '声音'],
    })
    expect(blocked.ok).toBe(false)
    expect(blocked.blockers.join(' ')).toContain('定稿已确认')
    expect(blocked.blockers.join(' ')).toContain('声音')

    const ready = checkHandoffGate({
      hasScript: true,
      finalConfirmed: '2026-11-29 10:00',
      needs: [...needs, { key: '声音', note: '', items: ['环境雨声'] }],
      requiredKeys: ['人物', '场景', '道具', '服装', '声音'],
    })
    expect(ready.ok).toBe(true)
  })

  it('有未写地点或未标说话人的正文时，需求类不算齐备', () => {
    const needs = [
      { key: '人物', note: '', items: ['主角'] },
      { key: '场景', note: '另有 6 场未写地点', items: ['邮局'], pending: 6 },
      { key: '道具', note: '', items: ['信件'] },
      { key: '服装', note: '', items: ['雨衣'] },
      { key: '声音', note: '另有 2 段对白未标说话人', items: ['环境雨声'], pending: 2 },
    ]
    const blocked = checkHandoffGate({
      hasScript: true,
      finalConfirmed: '2026-11-29 10:00',
      needs,
      requiredKeys: ['人物', '场景', '道具', '服装', '声音'],
    })
    expect(blocked.ok).toBe(false)
    expect(blocked.blockers.join(' ')).toContain('场景 6 条、声音 2 条待补')

    const ready = checkHandoffGate({
      hasScript: true,
      finalConfirmed: '2026-11-29 10:00',
      needs: needs.map((row) => ({ ...row, pending: 0 })),
      requiredKeys: ['人物', '场景', '道具', '服装', '声音'],
    })
    expect(ready.ok).toBe(true)
  })
})

describe('剧本工作台本地契约', () => {
  it('按固定字段读取故事方案', () => {
    const story = readStoryPlan({ story: { oneLine: '一句话', mainline: '主线' } })
    expect(story.oneLine).toBe('一句话')
    expect(story.mainline).toBe('主线')
    expect(story.ending).toBe('')
  })

  it('结构化人物关系优先于旧文本，并可回写摘要', () => {
    const rows = [
      { id: 'r1', from: '林默', to: '周岚', type: '旧友', startEp: '1', change: '第 8 集反目' },
      { id: 'r2', from: '周岚', to: '陈叔', type: '上下级', startEp: '3', change: '' },
    ]
    const content = {
      'story.relationships': { items: JSON.stringify(rows) },
      story: { relations: '旧文本关系' },
    }
    expect(readStoryRelations(content)).toHaveLength(2)
    expect(readStoryRelations(content)[0].type).toBe('旧友')
    expect(readStoryPlan(content).relations).toContain('林默 → 周岚')
    expect(readStoryPlan(content).relations).not.toContain('旧文本关系')
    expect(relationSummary(rows)).toContain('第 1 集起')
  })

  it('结构化关系缺失或损坏时回退旧文本关系', () => {
    expect(readStoryRelations({ story: { relations: '林默 → 周岚：旧友' } })[0].from).toBe('林默')
    expect(readStoryRelations({ 'story.relationships': { items: '不是数组' } })).toEqual([])
  })

  it('解析数组与对象两种结构化正文，并统计已写集数', () => {
    const content = {
      'script.1': {
        doc: JSON.stringify([{ no: '1', location: '邮局', chars: '主角', blocks: [{ type: 'action', text: '推门' }] }]),
      },
      'script.2': {
        doc: JSON.stringify({ scenes: [{ no: '1', space: '内', goal: '交信', blocks: [] }] }),
      },
    }
    expect(readScriptDocument(content, 1)?.scenes[0]?.blocks[0]?.text).toBe('推门')
    expect(readScriptDocument(content, 2)?.scenes[0]?.goal).toBe('交信')
    expect(structuredEpisodeSet(content, 2)).toEqual([1, 2])
  })

  it('无法解析的正文不冒充结构化内容', () => {
    expect(readScriptDocument({ 'script.1': { doc: '普通文本' } }, 1)).toBeNull()
  })

  it('剧集规划合并服务端骨架与本地字段', () => {
    const plans = readEpisodePlans(
      [
        { no: 2, title: '第二集' },
        { no: 1, title: '第一集' },
      ],
      { 'episode.1': { goal: '找到信' }, 'episode.confirm.1': { confirmed: '已确认' } },
    )
    expect(plans.map((plan) => plan.no)).toEqual([1, 2])
    expect(plans[0].goal).toBe('找到信')
    expect(plans[0].confirmed).toBe(true)
  })
})
