import { describe, expect, it } from 'vitest'
import {
  clampColor,
  clampSpeed,
  colorLabel,
  effectiveMs,
  emptyColor,
  finecutSummary,
  finecutTotals,
  itemFromCard,
  speedLabel,
  syncFromCard,
  syncLabel,
  syncTone,
  toSavePayload,
  transitionLabel,
} from '../../src/composables/finecut'

function draft(overrides: Record<string, unknown> = {}) {
  return {
    asset: 'AST-000001',
    label: '镜头1',
    speed: 1,
    transition: { type: 'none', durationMs: 0 },
    color: emptyColor(),
    sourceDurationMs: 1500,
    effectiveDurationMs: 1500,
    plain: true,
    ...overrides,
  }
}

describe('精剪口径', () => {
  it('变速与调色取值夹在规则边界内', () => {
    expect(clampSpeed(2.5)).toBe(2)
    expect(clampSpeed(0.3)).toBe(0.5)
    expect(clampSpeed(1.234)).toBe(1.23)
    expect(clampSpeed(Number.NaN)).toBe(1)
    expect(clampColor(130)).toBe(100)
    expect(clampColor(-130)).toBe(-100)
    expect(clampColor(Number.NaN)).toBe(0)
  })

  it('默认值不写进保存载荷，改过的段才带参数', () => {
    const payload = toSavePayload([
      draft(),
      draft({
        asset: 'AST-000002',
        speed: 1.5,
        transition: { type: 'fade', durationMs: 400 },
        color: { ...emptyColor(), brightness: 10 },
      }),
    ])
    expect(payload[0]).toEqual({ asset: 'AST-000001', speed: 1, transition: null, color: null })
    expect(payload[1].transition).toEqual({ type: 'fade', durationMs: 400 })
    expect(payload[1].color).toEqual({ brightness: 10, contrast: 0, saturation: 0, temperature: 0 })
  })

  it('效果时长按倍率折算，转场从总时长里扣掉', () => {
    expect(effectiveMs(1500, 1.5)).toBe(1000)
    expect(effectiveMs(1500, 1)).toBe(1500)
    const totals = finecutTotals([
      draft(),
      draft({
        asset: 'AST-000002',
        speed: 1.5,
        transition: { type: 'fade', durationMs: 400 },
      }),
    ])
    expect(totals.durationMs).toBe(2100)
    expect(totals.transitionMs).toBe(400)
    expect(totals.changed).toBe(1)
    expect(finecutSummary([draft()])).toContain('默认值')
    expect(finecutSummary([draft({ speed: 2 })])).toContain('成片时长')
  })

  it('第一段没有上一段可接，转场不计入时长', () => {
    const totals = finecutTotals([
      draft({ transition: { type: 'fade', durationMs: 500 } }),
      draft({ asset: 'AST-000002' }),
    ])
    expect(totals.transitionMs).toBe(0)
    expect(totals.durationMs).toBe(3000)
  })

  it('后端精剪卡缺字段时按默认值还原', () => {
    const item = itemFromCard({ asset: 'AST-000009', speed: 1.5, transition: { type: 'fade' } })
    expect(item.speed).toBe(1.5)
    expect(item.transition).toEqual({ type: 'fade', durationMs: 0 })
    expect(item.color).toEqual(emptyColor())
    expect(item.sourceDurationMs).toBe(0)
  })

  it('参数文案说清当前档位', () => {
    expect(speedLabel(1)).toBe('原速')
    expect(speedLabel(1.5)).toBe('加快 1.50 倍')
    expect(speedLabel(0.75)).toBe('放慢 0.75 倍')
    expect(transitionLabel('fade', 300)).toBe('淡入淡出 300 毫秒')
    expect(transitionLabel('none', 0)).toBe('无转场')
    expect(colorLabel({ brightness: 10, contrast: -5, saturation: 0, temperature: 0 })).toBe(
      '亮度+10、对比度-5',
    )
    expect(colorLabel(emptyColor())).toBe('未调色')
  })

  it('音画对齐回执说清对齐条数与截断条数', () => {
    const pending = syncFromCard({})
    expect(pending.aligned).toBe(false)
    expect(syncTone(pending)).toBe('muted')
    expect(syncLabel(pending)).toContain('保存精剪后自动对齐')

    const aligned = syncFromCard({
      sync: {
        aligned: true,
        audio: { clips: 3, moved: 2 },
        subtitle: { clips: 5, moved: 4 },
        trimmed: 0,
        totalMs: 2100,
        note: '对白只平移不变速',
      },
    })
    expect(aligned.audio).toEqual({ clips: 3, moved: 2 })
    expect(syncTone(aligned)).toBe('ok')
    expect(syncLabel(aligned)).toContain('音频 3 条（位移 2 条）')
    expect(syncLabel(aligned)).not.toContain('截断')

    const trimmed = syncFromCard({
      sync: { aligned: true, audio: { clips: 1, moved: 1 }, subtitle: { clips: 1, moved: 1 }, trimmed: 2 },
    })
    expect(syncTone(trimmed)).toBe('warn')
    expect(syncLabel(trimmed)).toContain('2 条越过片尾已截断')
  })
})
