import { describe, expect, it } from 'vitest'

import {
  coverLabel,
  coverResultText,
  formatCoverSize,
  groupCoverRows,
  missingCoverText,
  toCoverRows,
} from '../../src/composables/coverAssets'

const rows = [
  {
    asset: '素材-000010',
    layout_code: 'cover_vertical',
    label: '竖版封面',
    scope: 'episode',
    episode: 1,
    width: 1080,
    height: 1920,
    size_bytes: 1024 * 1024 * 2,
  },
  {
    asset: '素材-000011',
    layout_code: 'cover_horizontal',
    label: '横版宣传图',
    scope: 'episode',
    episode: 1,
    width: 1920,
    height: 1080,
    size_bytes: 900 * 1024,
  },
  {
    asset: '素材-000020',
    layout_code: 'cover_horizontal',
    label: '横版宣传图',
    scope: 'project',
    width: 1920,
    height: 1080,
    size_bytes: 800 * 1024,
  },
]

describe('封面与宣传图展示', () => {
  it('逐张给出用途、档位、分辨率与体积', () => {
    const list = toCoverRows(rows)
    expect(list).toHaveLength(3)
    expect(list[0].label).toBe('第 1 集竖版封面')
    expect(list[0].resolution).toBe('1080×1920')
    expect(list[0].size).toBe('2.0 兆字节')
    expect(list[2].label).toBe('整剧横版宣传图')
    expect(list[1].size).toBe('900 千字节')
  })

  it('缺档说明按用途分别点名，不同用途的封面不互相顶替', () => {
    expect(missingCoverText(rows, 'episode', 1)).toBe('第 1 集还缺 方图宣传图')
    expect(missingCoverText(rows, 'project')).toBe('整剧还缺 竖版封面、方图宣传图')
    expect(
      missingCoverText(
        [...rows, { asset: '素材-000012', layout_code: 'cover_square', scope: 'episode', episode: 1 }],
        'episode',
        1,
      ),
    ).toBe('第 1 集三档封面齐备，可直接投放')
  })

  it('清单按用途铺开：按集在前、整剧在后', () => {
    const grouped = groupCoverRows(rows)
    expect(grouped.map((row) => row.scope)).toEqual(['episode', 'episode', 'project'])
    expect(grouped[0].label).toBe('第 1 集竖版封面')
  })

  it('生成回执写清新出与复用张数，字体缺失时带说明', () => {
    expect(coverResultText({ created: 2, reused: 1 })).toBe('封面已就绪：新生成 2 张，复用 1 张')
    expect(
      coverResultText({ created: 1, reused: 0, font_hint: '未找到中文字体，封面仅保留画面与压暗条' }),
    ).toContain('未找到中文字体')
    expect(coverResultText(null)).toBe('')
  })

  it('未知档位与空体积不抛错', () => {
    expect(coverLabel('cover_unknown')).toBe('宣传图')
    expect(coverLabel('cover_unknown', '自定义档')).toBe('自定义档')
    expect(formatCoverSize(0)).toBe('')
    expect(toCoverRows(undefined)).toEqual([])
  })
})
