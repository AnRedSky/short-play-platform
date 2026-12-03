import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  durationTotals,
  formatDurationText,
  parseDurationText,
  timelineDurationMs,
} from '../../src/composables/episodeDuration'
import { toEpisodeRow } from '../../src/services/post/contract'
import { episodesEmptyCopy } from '../../src/composables/episodeEmpty'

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

describe('分集表空态说准话', () => {
  it('一集没建且没有时间线时，给建集的下一步', () => {
    const copy = episodesEmptyCopy(0, [])
    expect(copy.title).toBe('这个项目还没有分集')
    expect(copy.hint).toContain('剧本')
  })

  it('已有时间线但没建集时，如实说明时间线存在、分集要补', () => {
    const copy = episodesEmptyCopy(0, [{ ep: 1, version: 'TL-1' }, { ep: 2, version: 'TL-2' }])
    expect(copy.title).toBe('还没有建集，但已有时间线')
    expect(copy.hint).toContain('第 1、2 集')
    expect(copy.hint).toContain('共 2 条')
    expect(copy.hint).toContain('不会在这里自动成行')
  })

  it('有集时不再展示空态文案', () => {
    expect(episodesEmptyCopy(2, [{ ep: 1 }]).title).toBe('这个项目还没有分集')
  })
})

describe('短时长不写成「0 分 01 秒」', () => {
  it('不足一分钟只给秒，一分钟以上仍给分秒', () => {
    expect(formatDurationText(1200)).toBe('1 秒')
    expect(formatDurationText(59000)).toBe('59 秒')
    expect(formatDurationText(60000)).toBe('1 分 00 秒')
    expect(formatDurationText(3723000)).toBe('1 小时 02 分')
  })
})

describe('场次与镜头取接口值', () => {
  it('接口给数字就显示数字，没给就留「—」，不写零', () => {
    expect(toEpisodeRow({ id: 'e1', episode_number: 1, title: '第一集', scenes: 4, shots: 12 }).scenes).toBe(4)
    expect(toEpisodeRow({ id: 'e1', episode_number: 1, title: '第一集', scenes: 4, shots: 12 }).shots).toBe(12)
    expect(toEpisodeRow({ id: 'e2', episode_number: 2, title: '第二集', scenes: null, shots: 2 }).scenes).toBe('—')
    expect(toEpisodeRow({ id: 'e2', episode_number: 2, title: '第二集', scenes: null, shots: 2 }).shots).toBe(2)
  })
})

describe('分集表口径说明', () => {
  it('表前写明三列来源与破折号含义，不让人猜', () => {
    const page = readFileSync(resolve(__dirname, '../../src/views/post/episodes/index.vue'), 'utf8')
    expect(page).toContain('class="table-note"')
    expect(page).toContain('最新剧本版本')
    expect(page).toContain('最新分镜版本')
    expect(page).toContain('最靠后的片段终点')
    expect(page).toContain('那不是零')
    const css = readFileSync(resolve(__dirname, '../../src/styles/app.css'), 'utf8')
    expect(css).toContain('.table-note')
  })
})
