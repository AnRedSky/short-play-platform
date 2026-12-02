import { describe, expect, it } from 'vitest'

import {
  baselineActionHint,
  baselineResultText,
  baselineSummary,
  toBaselineRows,
} from '../../src/composables/visualBaseline'

const rows = [
  {
    character_id: 'c1',
    character_name: '苏晚',
    baseline_version: 2,
    coverage: { episodes: 3, matched: 3, deviated: 0, pending: 0 },
    alert: '',
  },
  {
    character_id: 'c2',
    character_name: '陆时',
    baseline_version: 1,
    coverage: { episodes: 2, matched: 0, deviated: 1, pending: 1 },
    alert: '1 集偏离基线',
  },
  { character_id: 'c3', character_name: '阿骡', baseline_version: null, coverage: {}, alert: '尚未建立视觉基线' },
]

describe('角色视觉基线展示', () => {
  it('按覆盖情况分四种状态', () => {
    const list = toBaselineRows(rows)
    expect(list).toHaveLength(3)
    expect(list[0].tone).toBe('ok')
    expect(list[0].versionText).toBe('基线 v2')
    expect(list[1].tone).toBe('bad')
    expect(list[1].coverageText).toContain('偏离 1')
    expect(list[2].tone).toBe('idle')
    expect(list[2].hasBaseline).toBe(false)
    expect(list[2].coverageText).toBe('未挂到任何集')
  })

  it('已定基线但没挂集时提示待处理', () => {
    const list = toBaselineRows([
      { character_id: 'c9', character_name: '顾北', baseline_version: 1, coverage: {} },
    ])
    expect(list[0].tone).toBe('warn')
    expect(baselineActionHint(list[0])).toContain('挂到全剧')
    expect(baselineActionHint({ ...list[0], hasBaseline: false })).toBe('先定基线再挂集')
  })

  it('摘要取后端口径，缺失时给可读说明', () => {
    expect(baselineSummary({ text: '2 个角色，1 个已定基线' })).toBe('2 个角色，1 个已定基线')
    expect(baselineSummary(null)).toContain('尚未建立')
  })

  it('挂载回执先计数再点出第一处偏离', () => {
    expect(
      baselineResultText({
        checked: 3,
        matched: 2,
        pending: 0,
        deviated: 1,
        deviations: [{ episode_number: 2, reason: '基线素材已换版' }],
      }),
    ).toBe('本次校验 3 集：一致 2、待核 0、偏离 1；第 2 集：基线素材已换版')
    expect(baselineResultText(null)).toContain('未返回校验结果')
  })
})
