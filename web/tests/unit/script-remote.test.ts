/**
 * S3·SCR-14（增量）：工作台正文读写切换与双写过渡。
 *
 * 正文以服务端为准，但断网或接口异常时不能白屏——退回本地副本并明说「还没同步」；
 * 保存失败（尤其冲突）必须把用户这一版留在本地，绝不能一声不响地丢掉。
 */
import { beforeEach, describe, expect, it } from 'vitest'

import {
  readConflictDraft,
  readScript,
  saveScript,
  type ScriptRemoteDeps,
  type ScriptRemoteOptions,
} from '../../src/views/workspace/create/domain/script-remote'
import type { BlockBaseline } from '../../src/views/workspace/create/domain/script-sync'

const VERSION = 'ver-3'

function installStorage() {
  const store = new Map<string, string>()
  const storage = {
    getItem: (key: string) => (store.has(key) ? (store.get(key) as string) : null),
    setItem: (key: string, value: string) => {
      store.set(key, String(value))
    },
    removeItem: (key: string) => {
      store.delete(key)
    },
  }
  return storage
}

const options: ScriptRemoteOptions = {
  toLocal: (rows) => {
    const baseline: Record<string, BlockBaseline> = {}
    const blocks = rows.map((row) => {
      baseline[row.id] = {
        blockNumber: row.block_number,
        revision: row.revision,
        blockId: row.id,
      }
      return {
        id: row.id,
        type: 'action' as const,
        speaker: row.speaker,
        text: row.content,
      }
    })
    return { blocks, baseline }
  },
}

const ROWS = [
  { id: 'b-1', block_number: 1, block_type: '动作', speaker: '', content: '雨夜，旧书店。', revision: 1 },
  { id: 'b-2', block_number: 2, block_type: '对白', speaker: '林夏', content: '还有吗？', revision: 2 },
]

function deps(overrides: Partial<ScriptRemoteDeps> = {}): ScriptRemoteDeps & { saved: unknown[] } {
  const saved: unknown[] = []
  return {
    saved,
    loadBlocks: async () => ROWS,
    saveBlocks: async (_versionId, payload) => {
      saved.push(payload)
      return { blocks: ROWS, merge: { merged: false, basedOn: 2, latestVersion: 3, blocks: 2 } }
    },
    storage: installStorage(),
    ...overrides,
  }
}

describe('正文读取', () => {
  beforeEach(() => {
    installStorage()
  })

  it('远端可用时以远端为准并留一份本地副本', async () => {
    const gateway = deps()
    const result = await readScript(VERSION, gateway, options)
    expect(result.source).toBe('remote')
    expect(result.draft.blocks).toHaveLength(2)
    expect(result.draft.baseline['b-2']).toEqual({ blockNumber: 2, revision: 2, blockId: 'b-2' })
    const cached = await readScript(VERSION, { ...gateway, loadBlocks: async () => { throw new Error('断网') } }, options)
    expect(cached.source).toBe('local')
    expect(cached.draft.blocks.map((row) => row.text)).toEqual(['雨夜，旧书店。', '还有吗？'])
  })

  it('远端异常且没有本地副本时给空稿并带上失败原因', async () => {
    const gateway = deps({
      loadBlocks: async () => {
        throw new Error('正文接口不可用')
      },
    })
    const result = await readScript(VERSION, gateway, options)
    expect(result.source).toBe('empty')
    expect(result.draft.blocks).toEqual([])
    expect(result.error).toBe('正文接口不可用')
  })

  it('关掉双写就不在本地留副本', async () => {
    const gateway = deps()
    await readScript(VERSION, gateway, { ...options, mirrorToLocal: false })
    const result = await readScript(
      VERSION,
      { ...gateway, loadBlocks: async () => { throw new Error('断网') } },
      options,
    )
    expect(result.source).toBe('empty')
  })
})

describe('正文保存', () => {
  beforeEach(() => {
    installStorage()
  })

  it('保存成功按回执重建基准', async () => {
    const gateway = deps()
    const draft = {
      blocks: [{ id: 'b-1', type: 'action' as const, speaker: '', text: '雨夜，旧书店。' }],
      baseline: { 'b-1': { blockNumber: 1, revision: 1, blockId: 'b-1' } },
      savedAt: '',
    }
    const result = await saveScript(VERSION, draft, gateway, options)
    expect(result.ok).toBe(true)
    expect(result.merge.latestVersion).toBe(3)
    expect(gateway.saved[0]).toEqual({
      blocks: [{ blockType: '动作', speaker: '', content: '雨夜，旧书店。', baseBlockNumber: 1, baseRevision: 1 }],
    })
  })

  it('空正文不发请求', async () => {
    const gateway = deps()
    const result = await saveScript(
      VERSION,
      { blocks: [{ id: 'b-1', type: 'action', speaker: '', text: '   ' }], baseline: {}, savedAt: '' },
      gateway,
      options,
    )
    expect(result.ok).toBe(false)
    expect(result.message).toBe('正文还是空的，先写一段再保存')
    expect(gateway.saved).toHaveLength(0)
  })

  it('冲突时保留本地这一版并回传冲突清单', async () => {
    const gateway = deps({
      saveBlocks: async () => {
        throw {
          code: 'SCRIPT_BLOCK_CONFLICT',
          details: {
            base_version: 2,
            latest_version: 3,
            blocks: [{ block_number: 2, reason: '该段已被他人修改' }],
          },
        }
      },
    })
    const draft = {
      blocks: [{ id: 'b-2', type: 'dialogue' as const, speaker: '林夏', text: '还有别的版本吗？' }],
      baseline: { 'b-2': { blockNumber: 2, revision: 2, blockId: 'b-2' } },
      savedAt: '',
    }
    const result = await saveScript(VERSION, draft, gateway, options)
    expect(result.ok).toBe(false)
    expect(result.conflict?.blocks[0].reason).toBe('该段已被他人修改')
    expect(result.message).toContain('第 2 段')
    expect(readConflictDraft(gateway, VERSION)?.blocks[0].text).toBe('还有别的版本吗？')
  })

  it('普通失败也留住本地草稿', async () => {
    const gateway = deps({
      saveBlocks: async () => {
        throw new Error('网络中断')
      },
    })
    const draft = {
      blocks: [{ id: 'b-1', type: 'action' as const, speaker: '', text: '雨夜。' }],
      baseline: {},
      savedAt: '',
    }
    const result = await saveScript(VERSION, draft, gateway, options)
    expect(result.ok).toBe(false)
    expect(result.conflict).toBeNull()
    expect(result.message).toBe('网络中断')
    expect(readConflictDraft(gateway, VERSION)).not.toBeNull()
  })
})
