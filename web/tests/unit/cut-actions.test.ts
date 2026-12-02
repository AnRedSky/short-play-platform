import { describe, expect, it, vi } from 'vitest'
import { postApi } from '../../src/services/post'
import { workbenchApi } from '../../src/services/workbench'
import {
  canFreeze,
  canRebuild,
  dirtyCount,
  freezeHint,
  mixSummary,
  sourceChanged,
  trackRows,
} from '../../src/views/workspace/create/domain/cut-actions'

const draft = {
  record_id: 'TL-1',
  version: 'TL-0001',
  status: '编辑中',
  stale: 2,
  sourceStale: false,
}

describe('剪辑阶段放行条件', () => {
  it('没有时间线不许重建，也不许冻结', () => {
    expect(canRebuild(null)).toBe(false)
    expect(canFreeze(null, [])).toBe(false)
    expect(freezeHint(null, [])).toContain('还没有时间线')
  })

  it('草稿且无拦截项才可冻结，拦截项逐条说清', () => {
    const blockers = [{ message: '剧本改过，先重建再冻结' }, { message: '有 2 个音频片段缺源' }]
    expect(canFreeze(draft, [])).toBe(true)
    expect(canFreeze(draft, blockers)).toBe(false)
    expect(freezeHint(draft, blockers)).toBe('剧本改过，先重建再冻结；有 2 个音频片段缺源')
  })

  it('已冻结的版本不再允许二次冻结', () => {
    const frozen = { ...draft, status: '已冻结' }
    expect(canFreeze(frozen, [])).toBe(false)
    expect(freezeHint(frozen, [])).toBe('本版已冻结，改动请新建版本')
  })

  it('标脏数与上游改动只认后端标记', () => {
    expect(dirtyCount(draft)).toBe(2)
    expect(dirtyCount(null)).toBe(0)
    expect(sourceChanged(draft)).toBe(false)
    expect(sourceChanged({ sourceStale: true })).toBe(true)
  })
})

describe('音频取源摘要与轨道行', () => {
  it('没有音频轨时直接说明，不编造条数', () => {
    expect(mixSummary(null)).toBe('本集时间线还没有音频轨')
    expect(mixSummary({ tracks: [], summary: { tracks: 0 } })).toBe('本集时间线还没有音频轨')
  })

  it('缺源与未绑定分别计数', () => {
    const audio = {
      tracks: [],
      summary: { tracks: 2, availableTracks: 1, items: 4, ready: 2, blocked: 1, unbound: 1 },
    }
    expect(mixSummary(audio)).toContain('音频轨 2 条，可用 1 条')
    expect(mixSummary(audio)).toContain('缺源或授权无效 1 个')
    expect(mixSummary(audio)).toContain('未绑定 1 个')
  })

  it('轨道行以视频轨起头，音频轨按后端状态列出', () => {
    const rows = trackRows(
      {
        tracks: [
          { kind: 'dialogue', name: '对白轨', itemCount: 3, state: '不可用', reason: '1 个片段缺源' },
        ],
      },
      '编辑中',
      5,
    )
    expect(rows[0]).toMatchObject({ key: 'video', count: 5, status: '编辑中' })
    expect(rows[1]).toMatchObject({ key: 'dialogue', count: 3, status: '不可用' })
    expect(rows[1].source).toBe('1 个片段缺源')
  })
})

describe('剪辑阶段经适配层落到服务', () => {
  it('聚合读取、重建、冻结与音频取源都走一条入口', async () => {
    vi.spyOn(postApi, 'cutStage').mockResolvedValue({ timeline: null } as never)
    vi.spyOn(postApi, 'rebuildTimeline').mockResolvedValue({} as never)
    vi.spyOn(postApi, 'freezeTimeline').mockResolvedValue({} as never)
    vi.spyOn(postApi, 'timelineAudio').mockResolvedValue({ tracks: [] } as never)

    await workbenchApi.cutStage('P1', 3)
    await workbenchApi.rebuildTimeline('TL-0003', 'P1')
    await workbenchApi.freezeTimeline('TL-0003')
    await workbenchApi.timelineAudio('TL-0003')

    expect(postApi.cutStage).toHaveBeenCalledWith('P1', 3)
    expect(postApi.rebuildTimeline).toHaveBeenCalledWith('TL-0003', 'P1')
    expect(postApi.freezeTimeline).toHaveBeenCalledWith('TL-0003')
    expect(postApi.timelineAudio).toHaveBeenCalledWith('TL-0003')
  })
})
