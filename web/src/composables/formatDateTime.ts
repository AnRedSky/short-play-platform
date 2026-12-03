/**
 * 界面上的时间一律按本地时区写成「年-月-日 时:分」。
 * 后端回执是带时区标记的标准时间串，直接铺出来既多一串微秒，也容易被读成本地时间。
 */
export function formatDateTime(value: unknown): string {
  if (value === undefined || value === null || value === '') return '—'
  const text = String(value)
  const parsed = new Date(text)
  if (Number.isNaN(parsed.getTime())) return text
  const pad = (input: number) => String(input).padStart(2, '0')
  return (
    `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}` +
    ` ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
  )
}
