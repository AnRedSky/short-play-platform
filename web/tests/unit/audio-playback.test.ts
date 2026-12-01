import { describe, expect, it } from 'vitest'
import { canPreview, clampRatio, describePlaybackError, formatClock } from '../../src/composables/audioPlayback'

describe('音频试听逻辑', () => {
  it('进度比例限定在 0 到 1 之间', () => {
    expect(clampRatio(5, 10)).toBe(0.5)
    expect(clampRatio(-1, 10)).toBe(0)
    expect(clampRatio(20, 10)).toBe(1)
    expect(clampRatio(5, 0)).toBe(0)
  })

  it('时长按分秒展示', () => {
    expect(formatClock(0)).toBe('0:00')
    expect(formatClock(65)).toBe('1:05')
    expect(formatClock(Number.NaN)).toBe('0:00')
  })

  it('播放失败给出中文提示', () => {
    expect(describePlaybackError(2)).toContain('加载失败')
    expect(describePlaybackError(4)).toContain('无法播放')
    expect(describePlaybackError(undefined)).toContain('稍后重试')
  })

  it('没有真实文件不给播放入口', () => {
    expect(canPreview(null)).toBe(false)
    expect(canPreview('—')).toBe(false)
    expect(canPreview('AS-0001')).toBe(true)
  })
})
