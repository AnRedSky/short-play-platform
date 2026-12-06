import { describe, expect, it } from 'vitest'
import { draftStoryPanel, fillEmptyFields } from '../../src/views/workspace/create/domain/story-draft'

const base = {
  projectName: '剧本画布验收项目',
  genre: '都市情感',
  audience: '通勤观众',
  brief: '第四封信到了，苏晴必须决定是否拆开。',
  plan: { selling: '一封迟到二十年的信', theme: '选择与承担', risk: '公开真相会伤到家人' },
  cast: ['苏晴', '陈总', '李明'],
  lastEpisodeTitle: '第 4 集《第四封信》',
}

describe('故事方案模板草稿', () => {
  it('七项门禁字段一次覆盖，句子里带人物与集名', () => {
    const draft = draftStoryPanel(base)
    expect(Object.keys(draft).sort()).toEqual(
      ['background', 'conflict', 'ending', 'mainline', 'oneLine', 'synopsis', 'theme'].sort(),
    )
    for (const value of Object.values(draft)) expect(value.trim().length).toBeGreaterThan(0)
    expect(draft.ending).toContain('第 4 集《第四封信》')
    expect(draft.mainline).toContain('苏晴')
  })

  it('已有内容不被覆盖，只补空白字段', () => {
    const draft = draftStoryPanel(base)
    const merged = fillEmptyFields({ oneLine: '我手写的一句话', theme: '  ' }, draft)
    expect(merged.values.oneLine).toBe('我手写的一句话')
    expect(merged.values.theme).toBe(draft.theme)
    expect(merged.filled).not.toContain('oneLine')
    expect(merged.filled).toContain('theme')
  })

  it('七项都写过时不再补任何一项', () => {
    const draft = draftStoryPanel(base)
    const merged = fillEmptyFields(draft, draft)
    expect(merged.filled).toEqual([])
    expect(merged.values).toEqual(draft)
  })
})
