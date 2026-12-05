import { describe, expect, it } from 'vitest'
import { reviewStateLabel, reviewTrack, reviewTrackSummary } from '../../src/views/workspace/create/domain/review-track'

const base = {
  total: 6,
  written: [1, 2, 3, 4],
  passed: [1, 2],
  returned: [3],
}

describe('逐集审核进度', () => {
  it('四态按已通过、退回、待审、未写排序', () => {
    const track = reviewTrack(base)
    expect(track.cells.map((cell) => `${cell.no}:${cell.state}`)).toEqual([
      '1:passed',
      '2:passed',
      '3:returned',
      '4:waiting',
      '5:blank',
      '6:blank',
    ])
    expect(track.passed).toEqual([1, 2])
    expect(track.returned).toEqual([3])
    expect(track.waiting).toEqual([4])
    expect(track.blank).toEqual([5, 6])
  })

  it('下一待审先找待审的集', () => {
    expect(reviewTrack(base).next).toBe(4)
  })

  it('没有待审时退到退回的集', () => {
    expect(reviewTrack({ total: 6, written: [1, 2, 3], passed: [1, 2], returned: [3] }).next).toBe(3)
  })

  it('全过或全没正文时没有下一集', () => {
    expect(reviewTrack({ total: 4, written: [1, 2, 3, 4], passed: [1, 2, 3, 4], returned: [] }).next).toBeNull()
    expect(reviewTrack({ total: 4, written: [], passed: [], returned: [] }).next).toBeNull()
  })

  it('汇总写成一句话，全过时改口', () => {
    expect(reviewTrackSummary(reviewTrack(base))).toBe('已通过 2 集 · 退回 1 集 · 待审 1 集 · 未写 2 集')
    const done = reviewTrack({ total: 3, written: [1, 2, 3], passed: [1, 2, 3], returned: [] })
    expect(reviewTrackSummary(done)).toBe('全 3 集已全部通过审核')
  })

  it('状态词与格子标号对得上', () => {
    expect(reviewStateLabel('passed')).toBe('已通过')
    expect(reviewStateLabel('returned')).toBe('退回待改')
    expect(reviewStateLabel('waiting')).toBe('待审')
    expect(reviewStateLabel('blank')).toBe('未写正文')
  })
})
