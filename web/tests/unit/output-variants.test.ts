import { describe, expect, it } from 'vitest'

import {
  formatVariantSize,
  toVariantRows,
  variantRoleText,
  variantsHint,
  variantsSummary,
} from '../../src/composables/outputVariants'

const rows = [
  {
    profile_code: 'master_vertical',
    label: '竖版主片 1080P',
    role: 'master',
    width: 1080,
    height: 1920,
    bitrate_kbps: 8000,
    size_bytes: 12 * 1024 * 1024,
  },
  {
    profile_code: 'horizontal_1080',
    label: '横版 1080P',
    role: 'variant',
    width: 1920,
    height: 1080,
    bitrate_kbps: 8000,
    size_bytes: 11 * 1024 * 1024,
  },
  {
    profile_code: 'preview_vertical',
    label: '竖版预览 540P',
    role: 'preview',
    width: 540,
    height: 960,
    bitrate_kbps: 1800,
    size_bytes: 2 * 1024 * 1024,
  },
]

describe('成片多规格展示', () => {
  it('逐档给出用途、分辨率、码率与体积', () => {
    const list = toVariantRows(rows)
    expect(list).toHaveLength(3)
    expect(list[0].roleText).toBe('主片')
    expect(list[0].resolution).toBe('1080×1920')
    expect(list[0].bitrate).toBe('8 兆比特每秒')
    expect(list[0].size).toBe('12.0 兆字节')
    expect(list[2].text).toBe('竖版预览 540P · 540×960 · 预览档')
  })

  it('汇总说明档位数量与逐档名称', () => {
    expect(variantsSummary(rows)).toBe(
      '共 3 档：竖版主片 1080P（1080×1920）、横版 1080P（1920×1080）、竖版预览 540P（540×960）',
    )
    expect(variantsSummary([])).toBe('')
  })

  it('无档位与仅主片时给出可操作说明', () => {
    expect(variantsHint([])).toContain('重新渲染')
    expect(variantsHint([rows[0]])).toContain('只有主片一档')
    expect(variantsHint(rows)).toContain('共 3 档')
  })

  it('体积与用途文案兜底不抛错', () => {
    expect(formatVariantSize(0)).toBe('')
    expect(formatVariantSize(2048)).toBe('2 千字节')
    expect(variantRoleText('unknown')).toBe('unknown')
    expect(toVariantRows(undefined)).toEqual([])
  })
})
