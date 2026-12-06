import { describe, expect, it } from 'vitest'

import {
  statementHintsOf,
  statementSummary,
  toStatementRows,
} from '../../src/composables/costStatement'

const groups = [
  {
    capability: 'tts',
    name: '语音合成',
    unit: '千字符',
    unit_text: '千字符',
    entries: 2,
    quantity: 50,
    amount: 15,
    failed_entries: 0,
    failed_amount: 0,
    confirmed_amount: 15,
    pending_amount: 0,
    unit_mismatch_entries: 0,
    recorded_units: ['千字符'],
  },
  {
    capability: 'video_generation',
    name: '视频生成',
    unit: '秒',
    unit_text: '秒',
    entries: 2,
    quantity: 1,
    amount: 38,
    failed_entries: 1,
    failed_amount: 0,
    confirmed_amount: 38,
    pending_amount: 0,
    unit_mismatch_entries: 1,
    recorded_units: ['次'],
  },
]

describe('账单口径展示', () => {
  it('逐能力给出单位、金额与对账状态；失败调用标注不计费', () => {
    const rows = toStatementRows(groups)
    expect(rows).toHaveLength(2)
    expect(rows[0].unit).toBe('千字符')
    expect(rows[0].amount).toBe('¥15')
    expect(rows[0].failed).toBe('—')
    expect(rows[1].failed).toBe('1 笔 · 不计费')
    expect(rows[1].reconciliation).toContain('已确认 ¥38')
  })

  it('旧口径留下的失败金额照实显示，不掩盖', () => {
    const legacy = [{ ...groups[1], failed_amount: 12, pending_amount: 12, confirmed_amount: 26 }]
    const rows = toStatementRows(legacy)
    expect(rows[0].failed).toBe('1 笔 · ¥12')
    expect(rows[0].reconciliation).toContain('待对账 ¥12')
  })

  it('单位与字典不一致时写清按什么记、字典按什么算', () => {
    const rows = toStatementRows(groups)
    expect(rows[0].unitNote).toBe('一致')
    expect(rows[1].unitNote).toBe('1 条按「次」记，字典按「秒」')
  })

  it('摘要与提示直接取自后端口径，无记录时给可读说明', () => {
    expect(
      statementSummary({
        totals: { entries: 3, amount: 53, failed_entries: 1, failed_amount: 0 },
        reconciliation: { confirmed: 53 },
      }),
    ).toBe('共 3 条用量、金额 ¥53，失败 1 条（不计费）；已确认 ¥53')
    expect(statementSummary({ totals: { entries: 1, amount: 38 } })).toBe(
      '共 1 条用量、金额 ¥38，没有失败调用；已确认 ¥0',
    )
    expect(statementSummary(null)).toContain('暂无用量记录')
    expect(statementHintsOf({ hints: ['口径不一致', ''] })).toEqual(['口径不一致'])
    expect(statementHintsOf(undefined)).toEqual([])
  })

  it('空分组不抛错', () => {
    expect(toStatementRows(undefined)).toEqual([])
  })
})
