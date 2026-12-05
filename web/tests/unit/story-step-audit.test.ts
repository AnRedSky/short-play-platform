import { describe, expect, it } from 'vitest'
import { auditStorySteps } from '../../src/views/workspace/create/audit'

/** 故事创作二级页签的状态口径：按页签自己的字段判，不拿六区的 key 去猜。 */

describe('故事创作页签状态', () => {
  it('只采用故事方案时，概述页签成稿、主线仍待开始', () => {
    const steps = auditStorySteps({
      project: { genre: '都市', episodes: 3 } as never,
      characters: [],
      content: {
        story: {
          oneLine: '一个替人写信的女孩收到了写给自己的旧信。',
          synopsis: '顾沉在旧邮局替人代笔，某天收到一封三十年前写给自己的信。',
          theme: '替别人说话时，才敢承认自己想要什么。',
        },
      },
    })
    expect(steps.idea.state).toBe('done')
    expect(steps.story.state).toBe('empty')
    expect(steps.cast.state).toBe('empty')
  })

  it('三项只写了一项时算待完善，不冒充成稿', () => {
    const steps = auditStorySteps({
      characters: [],
      content: { story: { oneLine: '一个替人写信的女孩。' } },
    })
    expect(steps.idea.state).toBe('partial')
    expect(steps.idea.missing).toEqual(['故事梗概', '故事主题'])
  })

  it('主线三项齐全才算主线成稿', () => {
    const base = { characters: [], content: { story: { background: '九十年代旧邮局', mainline: '顾沉找写信人' } } }
    const partial = auditStorySteps(base)
    expect(partial.story.state).toBe('partial')
    expect(partial.story.missing).toEqual(['核心冲突'])

    const done = auditStorySteps({
      characters: [],
      content: {
        story: { background: '九十年代旧邮局', mainline: '顾沉找写信人', conflict: '真相与师徒情' },
      },
    })
    expect(done.story.state).toBe('done')
  })

  it('人物身份读后端角色字段，目标读本地补充，两人齐才算成稿', () => {
    const steps = auditStorySteps({
      content: { 'cast.a': { motivation: '找到写信人' }, 'cast.b': {} },
      characters: [
        { id: 'a', name: '顾沉', role: '代笔人', goal: '' },
        { id: 'b', name: '林默', role: '', goal: '抢回旧信' },
      ],
    })
    // 身份只有一人补全，目标两人都有：身份仍缺人，所以不判成稿。
    expect(steps.cast.state).toBe('partial')
    expect(steps.cast.missing).toEqual(['人物身份'])
  })

  it('关键事件按条数分档，一件算完善、两件才算成稿', () => {
    const one = auditStorySteps({ characters: [], content: { story: { events: '退信出现' } } })
    expect(one.plot.state).toBe('partial')

    const two = auditStorySteps({
      characters: [],
      content: { story: { events: '退信出现\n第二封信被调包' } },
    })
    expect(two.plot.state).toBe('done')
  })

  it('人物关系看关系表本身：有类型与变化才算成稿', () => {
    const bare = auditStorySteps({
      characters: [],
      content: { story: { relations: '顾沉 → 老周：师徒' } },
    })
    // 只有一对人和关系类型，没写变化节点：仍是待完善。
    expect(bare.relations.state).toBe('partial')
    expect(bare.relations.missing).toEqual(['关系有类型与变化'])

    const structured = auditStorySteps({
      characters: [],
      content: {
        'story.relationships': {
          items: JSON.stringify([
            { id: 'relation-1', from: '顾沉', to: '老周', type: '师徒', startEp: '2', change: '第 8 集反目' },
            { id: 'relation-2', from: '顾沉', to: '林默', type: '对手', startEp: '3', change: '第 12 集和解' },
          ]),
        },
      },
    })
    expect(structured.relations.state).toBe('done')
  })

  it('创作规划回退读项目集数与时长', () => {
    const steps = auditStorySteps({
      project: { episodes: 3, duration: '90 秒' } as never,
      characters: [],
      content: {},
    })
    expect(steps.state.state).toBe('done')
  })
})
