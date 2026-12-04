import { describe, expect, it } from 'vitest'
import { isShotPending, qualityText, shotDurationText, shotStatusText } from '../../src/composables/shotStatus'

describe('shot status wording', () => {
  it('translates the backend draft code instead of printing it', () => {
    expect(shotStatusText('draft')).toBe('草稿')
    expect(shotStatusText('generating')).toBe('生成中')
    expect(shotStatusText('locked')).toBe('已固化')
  })

  it('keeps Chinese values and falls back only when empty', () => {
    expect(shotStatusText('候选')).toBe('候选')
    expect(shotStatusText('')).toBe('未开始')
    expect(shotStatusText(undefined, '—')).toBe('—')
  })

  it('counts drafts as pending so the header number is not always zero', () => {
    expect(isShotPending('draft')).toBe(true)
    expect(isShotPending('待生成')).toBe(true)
    expect(isShotPending('approved')).toBe(false)
    expect(isShotPending('已通过')).toBe(false)
  })

  it('maps quality codes to the same wording as the quality pages', () => {
    expect(qualityText('PASS')).toBe('通过')
    expect(qualityText('FAIL')).toBe('不通过')
    expect(qualityText('')).toBe('未质检')
  })

  it('writes durations in Chinese units so one page does not mix s and 秒', () => {
    expect(shotDurationText('5s')).toBe('5 秒')
    expect(shotDurationText('5')).toBe('5 秒')
    expect(shotDurationText('5 秒')).toBe('5 秒')
    expect(shotDurationText('')).toBe('—')
  })
})
