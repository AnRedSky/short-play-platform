import { describe, expect, it } from 'vitest'
import { missingRanges, reviewedEpisodeSet, writtenEpisodeSet } from '../../src/views/workspace/create/review'

describe('剧本审核口径', () => {
  it('把 E06–E09 展开为四集，而不是只识别区间两端', () => {
    const reviews = [
      { result: '通过', positions: 'E06–E09' },
      { result: '退回', positions: 'E10–E12' },
    ]
    expect(reviewedEpisodeSet(reviews, 24)).toEqual([6, 7, 8, 9])
  })

  it('支持全剧范围与第几集写法', () => {
    expect(reviewedEpisodeSet([{ result: '通过', positions: '全 24 集' }], 24)).toHaveLength(24)
    expect(reviewedEpisodeSet([{ result: '通过', positions: '第 3–5 集' }], 24)).toEqual([3, 4, 5])
  })

  it('正文覆盖只认场次数与本地正文，分镜不再算作写过', () => {
    const written = writtenEpisodeSet({
      episodes: [
        { no: 1, scenes: 3 },
        { no: 2, scenes: 0, shots: 2 },
      ],
      content: { 'script.3': { blocks: '第三集正文' } },
    })
    expect(written).toEqual([1, 3])
  })

  it('缺失集按连续区间合并', () => {
    expect(missingRanges([1, 2, 6], 8)).toBe('E03–E05、E07–E08')
  })

  it('本地通过轮次并入审核覆盖，退回轮不会算作已审', () => {
    const content = {
      'review.round': {
        items: JSON.stringify([
          { round: 2, scope: '单集', episodes: [17], result: '通过', id: 'a' },
          { round: 1, scope: '单集', episodes: [17], result: '退回', id: 'b' },
        ]),
      },
    }
    expect(reviewedEpisodeSet([], 24, content)).toEqual([17])
    expect(reviewedEpisodeSet([{ result: '通过', positions: 'E06–E09' }], 24, content)).toEqual([6, 7, 8, 9, 17])
    expect(reviewedEpisodeSet([], 24)).toEqual([])
  })
})
