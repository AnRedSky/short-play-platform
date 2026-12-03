import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  durationTotals,
  formatDurationText,
  parseDurationText,
  timelineDurationMs,
} from '../../src/composables/episodeDuration'

function timeline(items: Array<{ start: number; end: number }>, duration = '') {
  return {
    duration,
    trackItems: [{ kind: 'video', items: items.map((item, index) => ({ id: `V${index}`, ...item })) }],
  }
}

describe('分集时长只认真实数据', () => {
  it('时间线取最靠后的片段终点，没有片段就退回时长文案', () => {
    expect(timelineDurationMs(timeline([{ start: 0, end: 1200 }]))).toBe(1200)
    expect(timelineDurationMs(timeline([{ start: 0, end: 900 }, { start: 900, end: 65400 }]))).toBe(65400)
    expect(timelineDurationMs({ duration: '1 分 05 秒', trackItems: [] })).toBe(65000)
    expect(timelineDurationMs({ duration: '', trackItems: [] })).toBeNull()
    expect(timelineDurationMs(null)).toBeNull()
  })

  it('时长文案认得出分秒、时钟写法与纯秒，认不出就留空', () => {
    expect(parseDurationText('1 分 05 秒')).toBe(65000)
    expect(parseDurationText('1 秒')).toBe(1000)
    expect(parseDurationText('01:02:03')).toBe(3723000)
    expect(parseDurationText('00:12')).toBe(12000)
    expect(parseDurationText('90 秒')).toBe(90000)
    expect(parseDurationText('—')).toBeNull()
    expect(parseDurationText('')).toBeNull()
    expect(parseDurationText('待补')).toBeNull()
  })

  it('合计只累加有数据的那几集，缺几集如实报出', () => {
    const timelines: Record<string, ReturnType<typeof timeline> | null> = {
      '1': timeline([{ start: 0, end: 60000 }]),
      '2': null,
      '3': timeline([{ start: 0, end: 90000 }]),
    }
    const rows = [
      { id: '1', duration: '—' },
      { id: '2', duration: '—' },
      { id: '3', duration: '—' },
    ]
    const totals = durationTotals(rows, (row) => timelines[String(row.id)])
    expect(totals.covered).toBe(2)
    expect(totals.missing).toBe(1)
    expect(totals.totalMs).toBe(150000)
    expect(formatDurationText(totals.totalMs)).toBe('2 分 30 秒')
  })

  it('一集都没有数据时合计为 0 集覆盖，不给伪造数字', () => {
    const totals = durationTotals([{ id: '1', duration: '—' }], () => null)
    expect(totals).toEqual({ totalMs: 0, covered: 0, missing: 1 })
  })

  it('分集页统计卡与「时长」列同源，不再按集数估算', () => {
    const page = readFileSync(resolve(__dirname, '../../src/views/post/episodes/index.vue'), 'utf8')
    expect(page).toContain('durationTotals(')
    expect(page).toContain('成片时长合计')
    expect(page).not.toMatch(/episodes\.length\s*\*\s*1\.5/)
    expect(page).not.toContain("label: '时长合计'")
  })
})
