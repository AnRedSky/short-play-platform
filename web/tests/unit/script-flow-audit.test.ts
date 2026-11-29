import { describe, expect, it } from 'vitest'
import { auditScriptFlow } from '../../src/views/workspace/create/audit'

const complete = {
  project: {
    name: '测试剧',
    genre: '悬疑',
    audience: '都市观众',
    episodes: 2,
    duration: '90 秒',
    constraints: '无血腥镜头',
  },
  briefs: [{ note: '雨夜与错认' }],
  creativePlans: [
    { selling: '一封信三次错认', theme: '信任', hook: '退回的信封', risk: '中段需收紧', chosen: true },
    { selling: '另一套方向', theme: '错过', hook: '同一张车票', risk: '时间线', chosen: false },
  ],
  characters: [
    { id: 'C1', name: '林夏', look: '瘦高', costume: '深灰风衣', forbid: '不得染亮色头发', motivation: '找真相' },
    { id: 'C2', name: '周沉', look: '短发', costume: '旧夹克', forbid: '不得戴首饰', motivation: '维持秩序' },
  ],
  episodeRows: [
    { no: 1, title: '退回的信', scenes: 4, shots: 10 },
    { no: 2, title: '第二封', scenes: 4, shots: 10 },
  ],
  states: [{ ep: 1 }, { ep: 2 }],
  reviews: [{ result: '通过' }],
  script: { episodes: 2, scenes: 8, shots: 20, lines: 90, locked: true },
  deliveryCount: 1,
  content: {},
  ep: 1,
}

describe('剧本创作十步审计', () => {
  it('内容齐备时达到 100% 且没有下一步阻塞', () => {
    const audit = auditScriptFlow(complete)
    expect(audit.percent).toBe(100)
    expect(audit.next).toBeUndefined()
    expect(audit.items.every((row) => row.state === 'done')).toBe(true)
  })

  it('空项目把「故事构思」作为下一步，而不是直接指向定稿', () => {
    const audit = auditScriptFlow({
      ...complete,
      briefs: [],
      creativePlans: [],
      characters: [],
      episodeRows: [],
      states: [],
      reviews: [],
      script: undefined,
      deliveryCount: 0,
      content: {},
    })
    expect(audit.percent).toBeLessThan(30)
    expect(audit.next?.key).toBe('idea')
    expect(audit.items.find((row) => row.key === 'idea')?.state).toBe('empty')
  })

  it('人物缺口会定位到具体字段，而不是只报「人物未完成」', () => {
    const audit = auditScriptFlow({
      ...complete,
      characters: [
        { id: 'C1', name: '林夏' },
        { id: 'C2', name: '周沉', look: '短发', costume: '旧夹克', forbid: '不得戴首饰', motivation: '维持秩序' },
      ],
    })
    const cast = audit.items.find((row) => row.key === 'cast')
    expect(cast?.state).toBe('partial')
    expect(cast?.missing.some((line) => line.includes('外观约束'))).toBe(true)
  })
})
