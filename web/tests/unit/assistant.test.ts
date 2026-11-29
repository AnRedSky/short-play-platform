import { describe, expect, it } from 'vitest'
import {
  buildAssistantContext,
  contextChips,
  contextPrompt,
  runAssistant,
} from '../../src/views/workspace/create/domain/assistant'
import type { ContentStore } from '../../src/views/workspace/create/model'
import type { ScriptScene } from '../../src/views/workspace/create/domain/episode-script'

function scene(partial: Partial<ScriptScene> = {}): ScriptScene {
  return {
    id: 'E17-S01',
    no: '01',
    location: '旧邮局 · 柜台',
    space: '内景',
    time: '夜',
    chars: ['顾沉', '苏眠'],
    goal: '交出第三封信',
    blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '顾沉把信推过去。' }],
    ...partial,
  }
}

const content: ContentStore = {
  story: { oneLine: '一个邮差追查自己被篡改的过去', mainline: '第三封信牵出旧案', conflict: '顾沉与苏眠互相隐瞒' },
  'story.confirm': { confirmed: '2026-11-29 09:00' },
  idea: { goal: '做一部 24 集的悬疑短剧' },
}

const episodes = [
  { no: 16, title: '第二封信', goal: '顾沉发现信封被换', hook: '' },
  { no: 17, title: '第三封信', goal: '顾沉交出第三封信', hook: '苏眠拿走了回执' },
  { no: 18, title: '邮局夜班', goal: '苏眠混进邮局', hook: '' },
]

const characters = [
  { name: '顾沉', identity: '邮局职员', costume: '深色外套' },
  { name: '苏眠', identity: '记者', costume: '米色风衣' },
]

describe('助手上下文', () => {
  it('按当前场次取上下文，并带上前后集与缺口', () => {
    const context = buildAssistantContext({ content, project: { name: '零城来信' }, ep: 17, episodes, scenes: [scene()], sceneId: 'E17-S01', characters })
    expect(context.project).toBe('零城来信')
    expect(context.goal).toBe('做一部 24 集的悬疑短剧')
    expect(context.scene?.no).toBe('01')
    expect(context.neighbours.map((row) => row.no)).toEqual([16, 18])
    expect(context.missing).toEqual([])
    expect(contextChips(context)).toContain('故事方案')
    expect(contextPrompt(context)).toContain('当前场次：第 01 场 旧邮局 · 柜台')
  })

  it('缺少场次与人物时把缺口列出来，不假装读过', () => {
    const context = buildAssistantContext({ content: {}, ep: 5, episodes: [], scenes: [], characters: [] })
    expect(context.scene).toBeNull()
    expect(context.missing).toContain('故事一句话')
    expect(context.missing).toContain('人物设定')
    expect(context.missing).toContain('本集场次')
    expect(contextChips(context)).toContain('未选场次')
  })
})

describe('助手三模式', () => {
  const context = buildAssistantContext({ content, project: { name: '零城来信' }, ep: 17, episodes, scenes: [scene()], sceneId: 'E17-S01', characters })

  it('分析模式只回传入的结论，不产出候选', () => {
    const result = runAssistant({ mode: 'analyze', instruction: '', context, findings: [{ level: '严重', label: '已离场仍出场', detail: '第 17 集' }] })
    expect(result.candidate).toBeNull()
    expect(result.findings).toHaveLength(1)
    expect(result.lead).toContain('1 条')
  })

  it('修改模式识别雨夜与收紧要求，候选只改场次目标', () => {
    const result = runAssistant({ mode: 'revise', instruction: '改成雨夜并收紧', context })
    expect(result.candidate?.target).toBe('scene-goal')
    expect(result.candidate?.after).toContain('雨夜')
    expect(result.candidate?.after).toContain('删掉铺垫')
    expect(result.candidate?.before).toBe('交出第三封信')
  })

  it('没有场次时修改模式不硬造候选', () => {
    const blank = buildAssistantContext({ content: {}, ep: 3, episodes: [], scenes: [], characters: [] })
    const result = runAssistant({ mode: 'revise', instruction: '改成雨夜', context: blank })
    expect(result.candidate).toBeNull()
    expect(result.title).toContain('缺少')
  })

  it('生成模式产出可直接落库的新场次草稿，人物取当前场次', () => {
    const result = runAssistant({ mode: 'generate', instruction: '生成一个新场次', context })
    expect(result.candidate?.target).toBe('scene')
    expect(result.candidate?.draft?.chars).toEqual(['顾沉', '苏眠'])
    expect(result.candidate?.draft?.blocks).toHaveLength(3)
    expect(result.candidate?.draft?.location).toBe('旧邮局 · 柜台')
  })
})
