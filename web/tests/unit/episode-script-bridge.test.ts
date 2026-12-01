/**
 * S3·SCR-14：工作台正文与按集读写的对账层。
 *
 * 写入把场次与段落摊平成一次按集保存；读回按场次号复原，正文一字不丢。
 * 云端为空时不能把本地骨架清掉，云端出错时也不能把用户写的东西推上去顶掉别人的版本。
 */
import { describe, expect, it } from 'vitest'

import {
  docFromEpisodeScript,
  loadEpisodeDoc,
  payloadFromDoc,
  saveEpisodeDoc,
  type EpisodeDocDeps,
} from '../../src/views/workspace/create/domain/episode-script-bridge'

const DOC = JSON.stringify({
  scenes: [
    {
      id: 's-1',
      no: '01',
      location: '旧书店',
      space: '内景',
      time: '夜',
      chars: ['林夏'],
      goal: '林夏夜访旧书店',
      blocks: [
        { id: 'b-1', type: 'action', speaker: '', tone: '', text: '雨夜，林夏冲进旧书店。' },
        { id: 'b-2', type: 'dialogue', speaker: '林夏', tone: '', text: '还有别的版本吗？' },
        { id: 'b-3', type: 'behavior', speaker: '店主', tone: '', text: '店主把书往身后藏了藏。' },
        { id: 'b-4', type: 'context', speaker: '', tone: '', text: '这段不提交：', },
      ],
    },
  ],
  structureConfirmed: '',
})

describe('本地正文转按集载荷', () => {
  it('场次与段落一一摊平，空段不提交', () => {
    const doc = JSON.parse(DOC) as { scenes: Array<{ blocks: Array<Record<string, string>> }> }
    doc.scenes[0].blocks[3].text = '   '
    const payload = payloadFromDoc(JSON.stringify(doc))
    expect(payload.scenes).toEqual([
      { scene_number: 1, location: '旧书店', time_of_day: '夜', summary: '林夏夜访旧书店' },
    ])
    expect(payload.blocks).toHaveLength(3)
    expect(payload.blocks[0]).toMatchObject({ block_type: '动作', scene_number: 1 })
    expect(payload.blocks[1]).toMatchObject({ block_type: '对白', speaker: '林夏' })
    expect(payload.blocks[2].block_type).toBe('动作')
  })

  it('坏正文不抛错，按空处理', () => {
    const payload = payloadFromDoc('not-json')
    expect(payload.scenes).toEqual([])
    expect(payload.blocks).toEqual([])
  })
})

describe('云端正文本地复原', () => {
  it('按场次号复原场次与段落，人物清单由说话人推回', () => {
    const doc = JSON.parse(
      docFromEpisodeScript({
        version_number: 3,
        scenes: [
          {
            scene_number: 1,
            location: '旧书店',
            time_of_day: '夜',
            summary: '林夏夜访',
            blocks: [
              { id: 'x-1', block_type: '动作', speaker: '', content: '雨夜。' },
              { id: 'x-2', block_type: '对白', speaker: '林夏', content: '还有吗？' },
            ],
          },
          { scene_number: 2, location: '街口', time_of_day: '外·夜', summary: '', blocks: [] },
        ],
        unbound_blocks: [{ id: 'x-9', block_type: '说明', speaker: '', content: '试播集' }],
      }),
    ) as { scenes: Array<Record<string, unknown>> }
    expect(doc.scenes).toHaveLength(3)
    expect(doc.scenes[0]).toMatchObject({ no: '01', location: '旧书店', time: '夜', goal: '林夏夜访' })
    expect(doc.scenes[0].chars).toEqual(['林夏'])
    expect(doc.scenes[1]).toMatchObject({ space: '外景' })
    expect(doc.scenes[2]).toMatchObject({ location: '未归场' })
  })

  it('云端没有段落时给空正文，页面保持本地骨架', () => {
    expect(docFromEpisodeScript({ scenes: [], unbound_blocks: [] })).toBe('')
  })
})

describe('按集读写', () => {
  function deps(overrides: Partial<EpisodeDocDeps> = {}): EpisodeDocDeps {
    return {
      readEpisodeScript: async () => ({ version_number: 2, scenes: [], unbound_blocks: [] }),
      saveEpisodeScript: async () => ({ version: { version_number: 3 } }),
      ...overrides,
    }
  }

  it('读取成功带回版本号', async () => {
    const result = await loadEpisodeDoc(deps(), 'ep-1')
    expect(result.ok).toBe(true)
    expect(result.versionNumber).toBe(2)
    expect(result.message).toBe('云端还没有这一集正文')
  })

  it('读取失败不抛错并说明原因', async () => {
    const result = await loadEpisodeDoc(
      deps({
        readEpisodeScript: async () => {
          throw new Error('网络异常')
        },
      }),
      'ep-1',
    )
    expect(result.ok).toBe(false)
    expect(result.doc).toBe('')
    expect(result.message).toBe('网络异常')
  })

  it('保存成功带回新版本号', async () => {
    let sent: Record<string, unknown> | null = null
    const result = await saveEpisodeDoc(
      deps({
        saveEpisodeScript: async (_id, payload) => {
          sent = payload
          return { version: { version_number: 4 } }
        },
      }),
      'ep-1',
      DOC,
    )
    expect(result).toMatchObject({ ok: true, versionNumber: 4 })
    expect((sent as unknown as { blocks: unknown[] }).blocks.length).toBe(4)
  })

  it('空正文不推送，避免顶掉云端内容', async () => {
    let called = false
    const result = await saveEpisodeDoc(
      deps({
        saveEpisodeScript: async () => {
          called = true
          return {}
        },
      }),
      'ep-1',
      '{"scenes":[],"structureConfirmed":""}',
    )
    expect(result.ok).toBe(false)
    expect(result.message).toBe('正文还是空的，先写一段再同步')
    expect(called).toBe(false)
  })

  it('冲突与普通失败给不同提示，都不丢本地改动', async () => {
    const conflict = await saveEpisodeDoc(
      deps({
        saveEpisodeScript: async () => {
          throw { code: 'SCRIPT_BLOCK_CONFLICT' }
        },
      }),
      'ep-1',
      DOC,
    )
    expect(conflict.ok).toBe(false)
    expect(conflict.message).toContain('留在本地')

    const broken = await saveEpisodeDoc(
      deps({
        saveEpisodeScript: async () => {
          throw new Error('服务不可用')
        },
      }),
      'ep-1',
      DOC,
    )
    expect(broken.message).toBe('云端同步失败：服务不可用')
  })
})
