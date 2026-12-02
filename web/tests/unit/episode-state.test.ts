import { describe, expect, it } from 'vitest'
import {
  EPISODE_STATE_ORDER,
  EPISODE_STEP_ORDER,
  episodeStateCounts,
  episodeStateText,
  episodeStateTone,
  stepDone,
} from '../../src/composables/episodeState.ts'

const steps = EPISODE_STEP_ORDER.map((key, index) => ({ key, done: index < 3, index }))

describe('集状态口径', () => {
  it('五档与七步固定顺序和后端口径一致', () => {
    expect([...EPISODE_STATE_ORDER]).toEqual(['未开始', '进行中', '待成片', '已完成', '已阻塞'])
    expect([...EPISODE_STEP_ORDER]).toEqual([
      'script',
      'storyboard',
      'asset',
      'cut',
      'voice',
      'qc',
      'output',
    ])
  })

  it('步骤完成度只读后端派生结果', () => {
    const row = { no: 2, steps }
    expect(stepDone(row, 'script')).toBe(true)
    expect(stepDone(row, 'asset')).toBe(true)
    expect(stepDone(row, 'cut')).toBe(false)
    expect(stepDone(undefined, 'script')).toBe(false)
    expect(stepDone({ no: 3 }, 'script')).toBe(false)
  })

  it('一句话文案带集次、状态、进度与下一步', () => {
    expect(episodeStateText({ no: 2, status: '待成片', progress: '4 / 7', stepName: '声音' })).toBe(
      '第 2 集 · 待成片 · 4 / 7 · 下一步：声音',
    )
    expect(episodeStateText({ no: 1, status: '已完成', progress: '7 / 7' })).toContain('七步已全部完成')
    expect(episodeStateText(undefined)).toBe('暂无集状态')
  })

  it('状态配色覆盖五档，分布计数按固定顺序补齐', () => {
    expect(episodeStateTone('已完成')).toBe('done')
    expect(episodeStateTone('已阻塞')).toBe('danger')
    expect(episodeStateTone('待成片')).toBe('waiting')
    expect(episodeStateTone('进行中')).toBe('active')
    expect(episodeStateTone('未开始')).toBe('muted')
    expect(episodeStateTone(undefined)).toBe('muted')

    const counts = episodeStateCounts([{ status: '已完成' }, { status: '已完成' }, { status: '进行中' }, {}])
    expect(counts).toEqual({ 未开始: 1, 进行中: 1, 待成片: 0, 已完成: 2, 已阻塞: 0 })
  })
})
