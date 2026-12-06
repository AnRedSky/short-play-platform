import { describe, expect, it } from 'vitest'
import { isUnfilled, sceneFieldGaps } from '../../src/views/workspace/create/domain/unfilled'
import type { ScriptScene } from '../../src/views/workspace/create/domain/episode-script'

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

describe('占位值判定', () => {
  it('空值与导入占位名都算没写', () => {
    expect(isUnfilled('')).toBe(true)
    expect(isUnfilled('   ')).toBe(true)
    expect(isUnfilled(null)).toBe(true)
    expect(isUnfilled('未标注场景')).toBe(true)
    expect(isUnfilled('未标注说话人')).toBe(true)
    expect(isUnfilled('待定')).toBe(true)
    expect(isUnfilled('旧邮局 · 柜台')).toBe(false)
    expect(isUnfilled('未标注场景（旧城）')).toBe(false)
  })
})

describe('场次缺口', () => {
  it('地点与说话人都齐全时没有缺口', () => {
    expect(
      sceneFieldGaps(
        scene({ blocks: [{ id: 'b1', type: 'dialogue', speaker: '顾沉', tone: '', text: '信我留下了。' }] }),
      ),
    ).toEqual([])
  })

  it('地点为空或占位时点出地点未写', () => {
    expect(sceneFieldGaps(scene({ location: '' }))).toEqual(['地点未写'])
    expect(sceneFieldGaps(scene({ location: '未标注场景' }))).toEqual(['地点未写'])
  })

  it('有对白没标说话人才算缺口，空对白不算', () => {
    const rows = sceneFieldGaps(
      scene({
        blocks: [
          { id: 'b1', type: 'dialogue', speaker: '', tone: '', text: '谁在外面？' },
          { id: 'b2', type: 'dialogue', speaker: '', tone: '', text: '   ' },
          { id: 'b3', type: 'action', speaker: '', tone: '', text: '门被推开。' },
        ],
      }),
    )
    expect(rows).toEqual(['1 句未标说话人'])
  })

  it('两类缺口一起报，没有场次时返回空', () => {
    expect(
      sceneFieldGaps(scene({ location: '未标注场景', blocks: [{ id: 'b1', type: 'dialogue', speaker: '', tone: '', text: '是我。' }] })),
    ).toEqual(['地点未写', '1 句未标说话人'])
    expect(sceneFieldGaps(null)).toEqual([])
  })
})
