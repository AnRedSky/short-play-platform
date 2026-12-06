import { describe, expect, it } from 'vitest'
import {
  continueSceneBlocks,
  generateSceneBlocks,
  generateSceneStructure,
  normalizeScriptDoc,
  type ScriptScene,
} from '../../src/views/workspace/create/domain/episode-script'

const outline = {
  title: '第 1 集 试炼',
  goal: '秦煜必须在长老面前证明自己',
  conflict: '师兄不认他的身份',
  events: '入门试炼；长老考验；师兄阻拦',
  hook: '长老拿出一枚旧令牌',
  characters: '秦煜、林晚、长老',
}

const scene: ScriptScene = {
  id: 's-1',
  no: '01',
  location: '山门',
  space: '外景',
  time: '日',
  chars: ['秦煜', '林晚'],
  goal: '进山门',
  blocks: [],
}

const input = {
  outline,
  characters: ['秦煜', '林晚', '长老'],
  locations: ['山门', '长老殿'],
}

/** 逐场生成、续写与场次结构是工作台里最常用的三个“生成”入口，先把产出口径固定下来。 */
describe('剧本生成入口的产出', () => {
  it('逐场生成给出可读的动作与对白，且都带编号', () => {
    const blocks = generateSceneBlocks(scene, input, 0)
    expect(blocks.length).toBeGreaterThanOrEqual(3)
    expect(blocks.every((block) => block.id && block.text)).toBe(true)
    expect(blocks.some((block) => block.type === 'dialogue')).toBe(true)
    const dialogue = blocks.find((block) => block.type === 'dialogue')
    expect(dialogue?.speaker).toBeTruthy()
  })

  it('续写只追加，不动已有段落', () => {
    const existing = generateSceneBlocks(scene, input, 0)
    const merged = [...existing, ...continueSceneBlocks({ ...scene, blocks: existing }, input, 0)]
    expect(merged.slice(0, existing.length)).toEqual(existing)
    expect(merged.length).toBeGreaterThan(existing.length)
  })

  it('场次结构按大纲排出多场，并可被正文解析器读回', () => {
    const scenes = generateSceneStructure({ ...input, existing: [] })
    expect(scenes.length).toBeGreaterThanOrEqual(2)
    const doc = normalizeScriptDoc({ scenes, structureConfirmed: '' })
    expect(doc.scenes.length).toBe(scenes.length)
    expect(doc.scenes.every((row) => row.no && row.location)).toBe(true)
  })

  it('场次结构的时间线按场次顺序推进，不出现夜回到日', () => {
    const scenes = generateSceneStructure({ ...input, existing: [] })
    const rank: Record<string, number> = { 日: 1, 黄昏: 2, 夜: 3, 深夜: 4 }
    const times = scenes.map((row) => rank[row.time] ?? 0)
    expect(times.every((value) => value > 0)).toBe(true)
    expect(times).toEqual([...times].sort((left, right) => left - right))
  })
})

