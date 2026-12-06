import { describe, expect, it } from 'vitest'
import {
  blockDiff,
  checkEpisodeScriptGate,
  continueSceneBlocks,
  describeDiff,
  expandBlockText,
  generateDialogueBlock,
  generateSceneBlocks,
  generateSceneStructure,
  normalizeScriptDoc,
  parseScriptDoc,
  readScriptDoc,
  rewriteBlockText,
  sceneChecks,
  serializeScriptDoc,
  type ScriptDoc,
  type ScriptScene,
} from '../../src/views/workspace/create/domain/episode-script'

const outline = {
  title: '第三封信',
  goal: '顾沉逼苏眠说出第三封信的来源',
  conflict: '顾沉要公开证据，苏眠坚持先查清来源',
  events: '顾沉拿到物证\n苏眠抢先解释物证来源',
  hook: '第三封信没有署名',
  characters: '顾沉、苏眠',
}

const input = {
  outline,
  characters: ['顾沉', '苏眠', '老周'],
  locations: ['旧城邮局 · 柜台', '出租屋 · 客厅'],
}

function scene(partial: Partial<ScriptScene> = {}): ScriptScene {
  return {
    id: 's1',
    no: '01',
    location: '旧城邮局 · 柜台',
    space: '内景',
    time: '夜',
    chars: ['顾沉'],
    goal: '拿到物证',
    blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '顾沉把信放在柜台上。' }],
    ...partial,
  }
}

describe('分集剧本领域', () => {
  it('旧版正文缺少内外景与场次目标时读入即补齐', () => {
    const legacy = JSON.stringify([
      { id: 's1', no: '01', location: '旧邮局', time: '夜 / 内', chars: '顾沉、苏眠', blocks: [{ type: 'dialogue', speaker: '苏眠', text: '信不是我写的。' }] },
    ])
    const doc = parseScriptDoc(legacy)
    expect(doc.scenes).toHaveLength(1)
    expect(doc.scenes[0].space).toBe('内景')
    expect(doc.scenes[0].chars).toEqual(['顾沉', '苏眠'])
    expect(doc.scenes[0].goal).toBe('')
    expect(doc.structureConfirmed).toBe('')
  })

  it('按单集大纲排出四场，人物与地点都取自上游设定', () => {
    const scenes = generateSceneStructure(input)
    expect(scenes).toHaveLength(4)
    expect(scenes[0].no).toBe('01')
    expect(scenes[0].location).toBe('旧城邮局 · 柜台')
    expect(scenes[1].location).toBe('出租屋 · 客厅')
    expect(scenes[0].chars).toEqual(['顾沉', '苏眠'])
    expect(scenes[2].goal).toContain('顾沉要公开证据')
    expect(scenes[3].goal).toContain('第三封信没有署名')
    expect(scenes.every((row) => row.blocks.length > 0)).toBe(true)
  })

  it('逐场生成只改本场，其它场次内容保持原样', () => {
    const scenes = [scene(), scene({ id: 's2', no: '02', location: '出租屋 · 客厅', goal: '摊牌' })]
    const blocks = generateSceneBlocks(scenes[1], input)
    const types = blocks.map((block) => block.type)
    expect(types).toContain('action')
    expect(types).toContain('dialogue')
    expect(types).toContain('behavior')
    expect(types).toContain('transition')
    expect(scenes[0].blocks).toHaveLength(1)
  })

  it('续写只追加段落，对白与扩写只产出候选文本', () => {
    const target = scene()
    const extra = continueSceneBlocks(target, input)
    expect(extra.length).toBeGreaterThan(0)
    expect(target.blocks).toHaveLength(1)

    const dialogue = generateDialogueBlock(target, input)
    expect(dialogue.type).toBe('dialogue')
    expect(dialogue.speaker).toBeTruthy()

    const expanded = expandBlockText(target.blocks[0])
    expect(expanded).toContain('顾沉把信放在柜台上。')
    expect(expanded.length).toBeGreaterThan(target.blocks[0].text.length)

    const rewritten = rewriteBlockText(target.blocks[0], 1)
    expect(rewritten).not.toBe(target.blocks[0].text)
    expect(blockDiff(target.blocks[0].text, rewritten)).toHaveLength(2)
  })

  it('场次检查能定位时间线、人物、场景与衔接问题', () => {
    const scenes = [
      scene({ no: '01', time: '夜', blocks: [] }),
      scene({ id: 's2', no: '02', time: '日', location: '出租屋 · 客厅', space: '外景', chars: ['陌生人'], goal: '' }),
    ]
    const checks = sceneChecks(scenes, ['顾沉', '苏眠'])
    const map = Object.fromEntries(checks.map((check) => [check.key, check]))
    expect(map.timeline.items.some((item) => item.includes('时间早于'))).toBe(false)
    expect(map.cast.items.some((item) => item.includes('不在人物体系'))).toBe(true)
    expect(map.continuity.ok).toBe(true)
    expect(map.link.items.some((item) => item.includes('转场'))).toBe(true)
    expect(map.link.items.some((item) => item.includes('场次目标'))).toBe(true)
  })

  it('同地点时间倒退与内外景不一致会被识别', () => {
    const scenes = [scene({ time: '夜', space: '内景' }), scene({ id: 's2', no: '02', time: '日', space: '外景' })]
    const checks = sceneChecks(scenes, ['顾沉'])
    const map = Object.fromEntries(checks.map((check) => [check.key, check]))
    expect(map.timeline.items[0]).toContain('时间早于')
    expect(map.continuity.items[0]).toContain('内外景不一致')
  })

  it('差异描述只说明变化，不会把整段原文倒出来', () => {
    const before = [scene()]
    const after = [scene({ goal: '换成公开对峙', blocks: [{ id: 'b1', type: 'action', speaker: '', tone: '', text: '顾沉把信推到桌子中间。' }] })]
    const diff = describeDiff(before, after)
    expect(diff.some((line) => line.includes('场次目标改为'))).toBe(true)
    expect(diff.some((line) => line.includes('1 段文字被改写'))).toBe(true)
    expect(diff.join('')).not.toContain('顾沉把信推到桌子中间')
  })

  it('场次结构未确认时门禁阻断，确认且内容齐备后放行', () => {
    const draft: ScriptDoc = { scenes: [scene(), scene({ id: 's2', no: '02', goal: '收束', blocks: [{ id: 'b2', type: 'dialogue', speaker: '顾沉', tone: '', text: '信是谁寄的？' }] })], structureConfirmed: '' }
    const blocked = checkEpisodeScriptGate(draft, ['顾沉'])
    expect(blocked.ok).toBe(false)
    expect(blocked.checks.find((check) => check.key === 'structure')?.ok).toBe(false)

    const passed = checkEpisodeScriptGate({ ...draft, structureConfirmed: '2026-11-29 10:00' }, ['顾沉'])
    expect(passed.ok).toBe(true)
    expect(passed.checks.every((check) => check.ok)).toBe(true)
  })

  it('地点是占位值时不算字段完整，门禁点名是哪几场', () => {
    const doc: ScriptDoc = {
      scenes: [
        scene(),
        scene({ id: 's2', no: '02', location: '未标注场景', blocks: [{ id: 'b2', type: 'dialogue', speaker: '顾沉', tone: '', text: '信是谁寄的？' }] }),
      ],
      structureConfirmed: '2026-11-29 10:00',
    }
    const result = checkEpisodeScriptGate(doc, ['顾沉'])
    const scenes = result.checks.find((check) => check.key === 'scenes')
    expect(result.ok).toBe(false)
    expect(scenes?.ok).toBe(false)
    expect(scenes?.note).toContain('1/2 场具备')
    expect(scenes?.note).toContain('第 02 场')
    expect(scenes?.note).toContain('占位')
  })

  it('有对白没标说话人时门禁拦住并报句数', () => {
    const doc: ScriptDoc = {
      scenes: [
        scene(),
        scene({
          id: 's2',
          no: '02',
          blocks: [
            { id: 'b2', type: 'dialogue', speaker: '', tone: '', text: '谁在外面？' },
            { id: 'b3', type: 'dialogue', speaker: '顾沉', tone: '', text: '是我。' },
          ],
        }),
      ],
      structureConfirmed: '2026-11-29 10:00',
    }
    const result = checkEpisodeScriptGate(doc, ['顾沉'])
    const blocks = result.checks.find((check) => check.key === 'blocks')
    expect(result.ok).toBe(false)
    expect(blocks?.ok).toBe(false)
    expect(blocks?.note).toContain('1 句对白没标说话人')
  })

  it('序列化后能无损读回，工作区缺省时不抛错', () => {
    const doc: ScriptDoc = { scenes: [scene()], structureConfirmed: '2026-11-29 10:00' }
    const round = parseScriptDoc(serializeScriptDoc(doc))
    expect(round.scenes[0].location).toBe('旧城邮局 · 柜台')
    expect(round.structureConfirmed).toBe('2026-11-29 10:00')
    expect(normalizeScriptDoc(null).scenes).toHaveLength(0)
    expect(readScriptDoc({}, 3).scenes).toHaveLength(0)
  })
})
