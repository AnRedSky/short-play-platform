import { describe, expect, it } from 'vitest'
import { traceHeadline, traceStepText, traceSummaryText } from '../../src/composables/deliveryTrace'

function step(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return { step: '成片', ok: true, label: 'EO-SP-1-E01', detail: '系统渲染', at: '2026-12-02', drifted: false, ...overrides }
}

describe('追溯索引呈现', () => {
  it('抬头给出集号与「六环齐全」，完整时不提断点', () => {
    expect(
      traceHeadline({ episode: 1, title: '邮局', complete: true, missing: [], drifted: [] }),
    ).toBe('第 1 集 · 邮局｜六环齐全')
  })

  it('断链时点名断在哪几环，漂移单独说明', () => {
    expect(
      traceHeadline({
        episode: 3,
        title: '',
        complete: false,
        missing: ['包内成片', '终审'],
        drifted: ['剧本版本'],
      }),
    ).toBe('第 3 集｜断在包内成片、终审；剧本版本已变更')
  })

  it('单环文本拼标识与说明，无标识时不留空括号', () => {
    expect(traceStepText(step())).toBe('成片 EO-SP-1-E01：系统渲染 · 2026-12-02')
    expect(traceStepText(step({ label: '', detail: '项目还没有终审记录', at: '' }))).toBe(
      '成片：项目还没有终审记录',
    )
  })

  it('汇总给出完整集数与断链集号', () => {
    expect(traceSummaryText([])).toBe('还没有成片，追溯链为空')
    expect(traceSummaryText([{ episode: 1, complete: true }, { episode: 2, complete: false }])).toBe(
      '1 / 2 集追溯链完整；断链：第 2 集',
    )
    expect(traceSummaryText([{ episode: 1, complete: true }])).toBe('1 / 1 集追溯链完整，可逐集展开')
  })
})
