import { describe, expect, it } from 'vitest'
import {
  countReviewConclusions,
  reviewStateLabel,
  reviewTrack,
  reviewTrackSummary,
} from '../../src/views/workspace/create/domain/review-track'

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

describe('审核结论统计', () => {
  it('后端记录与本机轮次合起来算，页头才不会写 0 条', () => {
    const count = countReviewConclusions(['通过', '退回返工'], ['通过', '通过', '退回'])
    expect(count.total).toBe(5)
    expect(count.passed).toBe(3)
    expect(count.returned).toBe(2)
    expect(count.fromServer).toBe(2)
    expect(count.fromLocal).toBe(3)
  })

  it('「不通过」「返工」不算通过，空值不计数', () => {
    const count = countReviewConclusions(['不通过', '返工', null], [undefined, '交付通过'])
    expect(count.returned).toBe(2)
    expect(count.passed).toBe(1)
    expect(count.total).toBe(3)
  })

  it('两边都没有记录时全为 0', () => {
    expect(countReviewConclusions([], [])).toEqual({ total: 0, passed: 0, returned: 0, fromServer: 0, fromLocal: 0 })
  })
})
