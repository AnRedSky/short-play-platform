import { describe, expect, it } from 'vitest'
import { fileSizeText, localizeSizeUnit } from '../../src/composables/fileSize'

describe('文件体积的中文口径', () => {
  it('按量级换中文单位', () => {
    expect(fileSizeText(900)).toBe('900 字节')
    expect(fileSizeText(2048)).toBe('2 千字节')
    expect(fileSizeText(255 * 1024)).toBe('255 千字节')
    expect(fileSizeText(2 * 1024 * 1024)).toBe('2.0 兆字节')
    expect(fileSizeText(3 * 1024 * 1024 * 1024)).toBe('3.00 吉字节')
  })

  it('取不到体积时按调用方给的说法兜底', () => {
    expect(fileSizeText(0)).toBe('')
    expect(fileSizeText(0, { zeroText: '—' })).toBe('—')
    expect(fileSizeText(Number.NaN)).toBe('')
    expect(fileSizeText(undefined, { zeroText: '未记录' })).toBe('未记录')
  })

  it('不足一千字节不显示成 0 千字节，千字节可要求保留小数', () => {
    expect(fileSizeText(1024)).toBe('1 千字节')
    expect(fileSizeText(1280, { kiloDecimals: 1 })).toBe('1.3 千字节')
  })

  it('历史文案里的英文单位就地换掉，数字与量级不动', () => {
    expect(localizeSizeUnit('1920×1080 · PNG · 255 KB')).toBe('1920×1080 · PNG · 255 千字节')
    expect(localizeSizeUnit('837.5 MB')).toBe('837.5 兆字节')
    expect(localizeSizeUnit('1.2 GB')).toBe('1.2 吉字节')
    expect(localizeSizeUnit('未记录')).toBe('未记录')
  })
})
