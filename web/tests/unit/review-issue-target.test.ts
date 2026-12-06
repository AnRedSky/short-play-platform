import { describe, expect, it } from 'vitest'
import { issueTarget, type ReviewIssue } from '../../src/views/workspace/create/review'

/** 造一条问题：只带落点判定需要的字段，其余给稳定的默认值。 */
function issue(patch: Partial<ReviewIssue>): ReviewIssue {
  return {
    id: 'issue-1',
    level: '严重',
    layer: '场次',
    title: '示例问题',
    description: '',
    suggestion: '',
    episode: 1,
    position: '第 1 集 / 第 01 场',
    target: 'script',
    handle: '待处理',
    ...patch,
  }
}

describe('issueTarget', () => {
  it('故事类问题回故事创作', () => {
    const row = issue({ layer: '故事', episode: 0, target: 'story', position: '故事方案' })
    expect(issueTarget(row)).toEqual({ kind: 'step', step: 'story' })
  })

  it('人物类问题回人物体系', () => {
    const row = issue({ layer: '人物', episode: 0, target: 'cast', position: '人物体系' })
    expect(issueTarget(row)).toEqual({ kind: 'step', step: 'cast' })
  })

  it('集级缺集名回分集规划', () => {
    const row = issue({ layer: '分集', target: 'episode', position: '第 2 集 / 集名' })
    expect(issueTarget(row)).toEqual({ kind: 'step', step: 'episode' })
  })

  it('场次类问题带回该集该场与该段', () => {
    const row = issue({ episode: 2, scene: 'scene-9', block: 'block-3' })
    expect(issueTarget(row)).toEqual({ kind: 'scene', ep: 2, scene: 'scene-9', block: 'block-3' })
  })

  it('只有集号时落该集，没有任何位置时不给落点', () => {
    expect(issueTarget(issue({ episode: 3, scene: undefined }))).toEqual({ kind: 'episode', ep: 3 })
    expect(issueTarget(issue({ episode: 0, target: 'script' }))).toBeNull()
    expect(issueTarget(issue({ target: 'unknown' }))).toBeNull()
  })
})
