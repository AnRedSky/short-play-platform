import { describe, expect, it } from 'vitest'

import { crossScopeSummary, reuseAction, toReuseRows } from '../../src/composables/assetSearch'
import type { Row } from '../../src/services/types.ts'

describe('跨项目素材口径', () => {
  it('检索摘要给出条数与覆盖项目数，只看收藏时标注', () => {
    const result: Row = { total: 3, scopeProjectCount: 2 }
    expect(crossScopeSummary(result)).toBe('共 3 条素材，覆盖 2 个项目')
    expect(crossScopeSummary({ ...result, favoritesOnly: true })).toBe(
      '共 3 条素材，覆盖 2 个项目（只看收藏）',
    )
    expect(crossScopeSummary({ total: 0, scopeProjectCount: 0 })).toBe('没有匹配的素材')
    expect(crossScopeSummary(undefined)).toBe('没有匹配的素材')
  })

  it('复用按钮区分本项目、其他项目与文案提示', () => {
    const own: Row = { projectId: 'p1', ownerName: '当前项目' }
    expect(reuseAction(own, 'p1')).toEqual({
      label: '已属于当前项目',
      disabled: true,
      hint: '这条素材就在当前项目里，可直接使用，无需复用。',
    })
    const other: Row = { projectId: 'p2', ownerName: '第一季项目' }
    const action = reuseAction(other, 'p1')
    expect(action.label).toBe('复用到当前项目')
    expect(action.disabled).toBe(false)
    // 文案必须写明「只建引用、不复制文件」，避免被理解成搬运素材。
    expect(action.hint).toContain('只建引用，不复制文件')
    expect(action.hint).toContain('第一季项目')
  })

  it('复用清单摊平引用条目，源素材缺失时点名', () => {
    const rows = toReuseRows({
      items: [
        {
          reference_id: 'r1',
          note: '第二季沿用',
          missing: false,
          asset: { title: '公用底图', code: '素材-000001' },
          owner_project: { name: '第一季项目' },
        },
        { reference_id: 'r2', missing: true, asset: null, owner_project: null },
      ],
    })
    expect(rows[0]).toMatchObject({
      referenceId: 'r1',
      name: '公用底图',
      ownerName: '第一季项目',
      note: '第二季沿用',
      missing: false,
    })
    expect(rows[1]).toMatchObject({ name: '（源素材已缺失）', missing: true })
    expect(toReuseRows(undefined)).toEqual([])
  })
})
