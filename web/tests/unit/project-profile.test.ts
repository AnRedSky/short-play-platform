import { describe, expect, it } from 'vitest'
import type { Row } from '../../src/services/types.ts'
import { profileOptions, profileSummaryText } from '../../src/composables/projectProfile'

describe('项目画像口径', () => {
  it('分布摘要取前三个题材，未标注单列提示待回填', () => {
    const dimension: Row = {
      key: 'genre',
      label: '题材',
      total: 9,
      items: [
        { value: '悬疑', projects: 5 },
        { value: '言情', projects: 2 },
        { value: '科幻', projects: 1 },
        { value: '未标注', projects: 1 },
      ],
    }
    expect(profileSummaryText(dimension)).toBe(
      '题材分布：悬疑 5 个 · 言情 2 个 · 科幻 1 个；未标注 1 个待回填',
    )
    expect(profileSummaryText(undefined)).toBe('题材分布：暂无数据')
    expect(profileSummaryText({ items: [] })).toBe('题材分布：暂无数据')
  })

  it('筛选选项去重并跳过空值，不产生空筛选项', () => {
    const rows: Row[] = [
      { genre: '悬疑' },
      { genre: '悬疑' },
      { genre: '' },
      { genre: '科幻' },
      {},
    ]
    expect(profileOptions(rows, 'genre')).toEqual(['悬疑', '科幻'])
    expect(profileOptions(rows, 'audience')).toEqual([])
  })
})
