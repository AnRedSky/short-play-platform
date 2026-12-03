import { describe, expect, it } from 'vitest'
import { formatDateTime } from '../../src/composables/formatDateTime'

describe('界面时间口径', () => {
  it('把带时区标记的时间串写成「年-月-日 时:分」', () => {
    const text = formatDateTime('2026-12-03T14:37:02.885269Z')
    expect(text).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
    expect(text).not.toContain('T')
    expect(text).not.toContain('Z')
    expect(text).not.toContain('.')
  })

  it('按本地时区还原，保持同一时刻', () => {
    const local = new Date(2026, 11, 3, 9, 5, 0)
    expect(formatDateTime(local.toISOString())).toBe('2026-12-03 09:05')
  })

  it('没有值时给破折号，解析不了时原样返回', () => {
    expect(formatDateTime('')).toBe('—')
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime(undefined)).toBe('—')
    expect(formatDateTime('不是时间')).toBe('不是时间')
  })
})
