/**
 * S3·SCR-16：多人编辑冲突控制的前端口径。
 *
 * 保存前给每段带上基准位置，服务端据此三方合并；撞到同一段才报冲突，冲突清单要能原样
 * 翻成中文提示，合并结果也要说清楚，不能让用户以为自己的提交悄悄覆盖了别人。
 */
import { describe, expect, it } from 'vitest'

import {
  describeMerge,
  fromApiBlockType,
  fromServerBlocks,
  parseBlockConflict,
  readMergeMeta,
  toApiBlockType,
  toSavePayload,
} from '../../src/views/workspace/create/domain/script-sync'

const baseline = {
  'b-1': { blockNumber: 1, revision: 1, blockId: 'b-1' },
  'b-2': { blockNumber: 2, revision: 3, blockId: 'b-2' },
}

describe('段落保存载荷', () => {
  it('本地六类段落翻成服务端五类', () => {
    expect(toApiBlockType('action')).toBe('动作')
    expect(toApiBlockType('behavior')).toBe('动作')
    expect(toApiBlockType('dialogue')).toBe('对白')
    expect(toApiBlockType('narration')).toBe('旁白')
    expect(toApiBlockType('context')).toBe('说明')
    expect(toApiBlockType('transition')).toBe('转场')
    expect(fromApiBlockType('说明')).toBe('context')
    expect(fromApiBlockType('未知类型')).toBe('action')
  })

  it('有基准的段带上段号与修订号，新段不带', () => {
    const payload = toSavePayload(
      [
        { id: 'b-1', type: 'action', speaker: '', text: '雨夜，旧书店。' },
        { id: 'b-2', type: 'dialogue', speaker: ' 林夏 ', text: '还有别的版本吗？' },
        { id: 'b-9', type: 'transition', speaker: '', text: '切至街口' },
      ],
      baseline,
    )
    expect(payload).toEqual([
      { blockType: '动作', speaker: '', content: '雨夜，旧书店。', baseBlockNumber: 1, baseRevision: 1 },
      {
        blockType: '对白',
        speaker: '林夏',
        content: '还有别的版本吗？',
        baseBlockNumber: 2,
        baseRevision: 3,
      },
      { blockType: '转场', speaker: '', content: '切至街口' },
    ])
  })

  it('空段不提交，避免服务端整单拒绝', () => {
    const payload = toSavePayload(
      [
        { id: 'b-1', type: 'action', speaker: '', text: '   ' },
        { id: 'b-2', type: 'dialogue', speaker: '林夏', text: '留下。' },
      ],
      baseline,
    )
    expect(payload).toHaveLength(1)
    expect(payload[0].content).toBe('留下。')
  })

  it('服务端段落读回后生成新的基准位置', () => {
    const { blocks, baseline: mark } = fromServerBlocks([
      {
        id: 'v3-1',
        block_number: 1,
        block_type: '对白',
        speaker: '林夏',
        content: '留下。',
        revision: 2,
      },
    ])
    expect(blocks[0]).toMatchObject({ id: 'v3-1', type: 'dialogue', text: '留下。' })
    expect(mark['v3-1']).toEqual({ blockNumber: 1, revision: 2, blockId: 'v3-1' })
  })
})

describe('冲突与合并提示', () => {
  it('冲突清单翻成中文提示', () => {
    const report = parseBlockConflict({
      code: 'SCRIPT_BLOCK_CONFLICT',
      message: '正文有段落被他人改过',
      details: {
        base_version: 2,
        latest_version: 3,
        blocks: [
          { block_number: 2, reason: '该段已被他人修改' },
          { block_number: 4, reason: '该段已被他人删除' },
        ],
      },
    })
    expect(report).not.toBeNull()
    expect(report?.headline).toBe('正文有段落被同事改过，未保存')
    expect(report?.latestVersion).toBe(3)
    expect(report?.blocks).toHaveLength(2)
    expect(report?.detail).toContain('第 2 段：该段已被他人修改')
    expect(report?.detail).toContain('第 4 段：该段已被他人删除')
    expect(report?.detail).toContain('最新已到第 3 版')
  })

  it('别的错误码不当作冲突处理', () => {
    expect(parseBlockConflict({ code: 'SCRIPT_VERSION_LOCKED' })).toBeNull()
    expect(parseBlockConflict(null)).toBeNull()
    expect(parseBlockConflict({ code: 'SCRIPT_BLOCK_CONFLICT' })?.detail).toBe(
      '请刷新正文后重试。',
    )
  })

  it('合并过的保存要说清楚合了哪一版', () => {
    const meta = readMergeMeta({ merged: true, basedOn: 2, latestVersion: 3, blocks: 12 })
    expect(meta).toEqual({ merged: true, basedOn: 2, latestVersion: 3, blocks: 12 })
    expect(describeMerge(meta)).toBe('已保存为第 4 版，并合入第 3 版的同事改动')
    expect(describeMerge(readMergeMeta({ merged: false, latestVersion: 3 }))).toBe(
      '已保存为第 3 版',
    )
  })

  it('缺字段的合并回执不抛错', () => {
    expect(readMergeMeta(undefined)).toEqual({
      merged: false,
      basedOn: 0,
      latestVersion: 0,
      blocks: 0,
    })
  })
})
