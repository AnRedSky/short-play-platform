/**
 * 工作区内容的云端镜像判断。
 *
 * 本地内容仓是唯一可写的一份，云端只是镜像；这里只回答「进场时要不要用云端那份」，
 * 不承担合并——两份都有内容时以本地为准，避免把用户刚写的东西用旧快照盖掉。
 */
export interface CloudSnapshot {
  content: Record<string, Record<string, string>> | null
  revision: number
  updatedAt: string | null
}

export type HydrateDecision = 'skip' | 'load'

/** 本地为空、云端有内容时才载入；两边都有内容时不自动覆盖。 */
export function hydrateDecision(local: Record<string, unknown>, cloud: CloudSnapshot | null | undefined): HydrateDecision {
  if (!cloud || !cloud.revision) return 'skip'
  const payload = cloud.content ?? null
  if (!payload || !Object.keys(payload).length) return 'skip'
  if (Object.keys(local ?? {}).length) return 'skip'
  return 'load'
}

/** 云端状态说明：徽标上只写一句人能读懂的话，冲突与失败自带下一步动作。 */
export function cloudSyncLabel(state: string, at: string, revision: number): string {
  switch (state) {
    case 'syncing':
      return '云端同步中…'
    case 'synced':
      return at ? `云端已同步 · ${at}（第 ${revision} 版）` : '云端已同步'
    case 'failed':
      return '云端未同步 · 点此重试'
    case 'conflict':
      return '云端较新 · 点此覆盖'
    default:
      return '云端待同步'
  }
}

/** 云端时间戳按本机时区显示：后端存的是世界时，直接截字符串会差出时区。 */
export function clockLabel(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return String(iso).slice(11, 16)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`
}
