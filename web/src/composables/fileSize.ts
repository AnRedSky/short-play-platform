/**
 * 文件体积的中文口径。
 *
 * 后端一律给字节数，页面各处的换算散在五个文件里，单位写法也不统一
 * （有的写 KB、有的写 千字节）。这里收成一处：单位用中文，
 * 一兆以下按千字节、四舍五入后至少 1 千字节，避免 0.4 千字节这类读不懂的数。
 */
export type FileSizeOptions = {
  /** 取不到体积时显示什么，默认空串；表格里更适合给破折号。 */
  zeroText?: string
  /** 不足一兆时保留几位小数，默认不保留。 */
  kiloDecimals?: number
}

const KILO = 1024
const MEGA = KILO * 1024
const GIGA = MEGA * 1024

export function fileSizeText(bytes: number | null | undefined, options: FileSizeOptions = {}): string {
  const value = Number(bytes ?? 0)
  const { zeroText = '', kiloDecimals = 0 } = options
  if (!Number.isFinite(value) || value <= 0) return zeroText
  if (value >= GIGA) return `${(value / GIGA).toFixed(2)} 吉字节`
  if (value >= MEGA) return `${(value / MEGA).toFixed(1)} 兆字节`
  if (value < KILO) return `${Math.round(value)} 字节`
  const kilo = value / KILO
  const shown = kiloDecimals > 0 ? kilo.toFixed(kiloDecimals) : String(Math.round(kilo))
  return `${Number(shown) < 1 ? 1 : shown} 千字节`
}

/** 把后端或历史文案里的英文单位换掉，数字与量级不动。 */
export function localizeSizeUnit(text: string): string {
  return String(text ?? '')
    .replace(/\bGB\b/g, '吉字节')
    .replace(/\bMB\b/g, '兆字节')
    .replace(/\bKB\b/g, '千字节')
    .replace(/\bB\b/g, '字节')
}
