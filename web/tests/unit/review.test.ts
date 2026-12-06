import { describe, expect, it } from 'vitest'
import { buildReviewIssues, missingRanges, reviewedEpisodeSet, writtenEpisodeSet } from '../../src/views/workspace/create/review'

const DIALOGUE_DOC = JSON.stringify({
  structureConfirmed: '',
  scenes: [
    {
      id: 's1',
      no: '01',
      location: '阁楼',
      space: '内景',
      time: '日',
      chars: ['苏晴'],
      goal: '让苏晴认出信上的笔迹',
      blocks: [
        { id: 'b1', type: 'dialogue', speaker: '苏晴', tone: '', text: '这字是我妈写的。' },
      ],
    },
  ],
})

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

  it('整集对白口径先看正文，不被没有台词的分镜判成哑剧', () => {
    const issues = buildReviewIssues({
      content: { 'script.1': { doc: DIALOGUE_DOC } },
      episodes: [{ no: 1, title: '第四封信', scenes: 1 }],
      shots: [{ ep: 1, no: 'SH-01', line: '' }],
      states: [],
      reviews: [],
      characters: [{ name: '苏晴' }],
      totalEpisodes: 1,
    })
    expect(issues.some((row) => row.title === '第 1 集没有对白')).toBe(false)
  })
})
