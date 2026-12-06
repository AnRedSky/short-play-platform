import { describe, expect, it } from 'vitest'
import { buildCastFieldViews, missingCastFields } from '../../src/views/workspace/create/domain/cast-fields'

describe('buildCastFieldViews', () => {
  it('七项固定顺序，人物记录与档案补丁合并取值', () => {
    const rows = buildCastFieldViews(
      { name: '苏晴', age: 28, build: '偏瘦', look: '短发，总穿深色外套' },
      { identity: '调查记者', personality: '先沉默再行动' },
    )
    expect(rows.map((row) => row.label)).toEqual([
      '身份与职业',
      '基础设定',
      '外观与气质',
      '性格与行为',
      '剧情变化',
      '服装与造型',
      '状态变化',
    ])
    expect(rows.find((row) => row.key === 'identity')).toMatchObject({ value: '调查记者', missing: false })
    expect(rows.find((row) => row.key === 'setting')?.value).toBe('28 岁 · 偏瘦')
    expect(rows.find((row) => row.key === 'look')).toMatchObject({ value: '短发，总穿深色外套', missing: false })
  })

  it('档案补丁优先于旧人物记录，编辑外观与服装后卡片立刻回显新值', () => {
    const rows = buildCastFieldViews(
      { name: '苏晴', look: '旧版短发', costume: '旧版深色外套' },
      { look: '齐肩短发，旧呢外套', costume: '深灰呢外套与黑通勤包' },
    )
    expect(rows.find((row) => row.key === 'look')?.value).toBe('齐肩短发，旧呢外套')
    expect(rows.find((row) => row.key === 'costume')?.value).toBe('深灰呢外套与黑通勤包')
  })

  it('剧情变化接受旧写法的 growth，不因字段改名就算缺', () => {
    const rows = buildCastFieldViews({ name: '苏晴' }, { growth: '从第 3 集开始不再相信父亲' })
    expect(rows.find((row) => row.key === 'arc')).toMatchObject({ value: '从第 3 集开始不再相信父亲', missing: false })
  })

  it('空白按未写处理，缺口只列可补的档案字段', () => {
    const rows = buildCastFieldViews({ name: '陈总', age: 52 }, { personality: '   ' })
    expect(rows.filter((row) => row.missing).map((row) => row.key)).toEqual([
      'identity',
      'look',
      'personality',
      'arc',
      'costume',
      'state',
    ])
    expect(missingCastFields({ name: '陈总', age: 52 }, { personality: '   ' })[0]).toEqual({ key: 'identity', label: '身份与职业' })
  })
})
