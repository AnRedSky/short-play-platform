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

export type HydrateDecision = 'skip' | 'load' | 'newer'

/** 「云端较新时自动载入」的开关存在本机：这是个人使用习惯，不上云、不跟账号走。 */
export const CLOUD_AUTO_LOAD_KEY = 'sp_cloud_auto_load_v1'

export function readCloudAutoLoad(storage?: Pick<Storage, 'getItem'> | null): boolean {
  if (!storage) return false
  try {
    return storage.getItem(CLOUD_AUTO_LOAD_KEY) === 'yes'
  } catch {
    return false
  }
}

export function writeCloudAutoLoad(storage: Pick<Storage, 'setItem' | 'removeItem'> | null, on: boolean): void {
  if (!storage) return
  try {
    if (on) storage.setItem(CLOUD_AUTO_LOAD_KEY, 'yes')
    else storage.removeItem(CLOUD_AUTO_LOAD_KEY)
  } catch {
    // 存不进本机就按默认（本机优先）走，不改用户内容。
  }
}

export interface HydrateOptions {
  /** 用户是否允许「云端较新时自动载入」，默认不允许。 */
  autoLoad?: boolean
  /** 本机这份内容的写入时间（ISO），用于判断哪边更新。 */
  localUpdatedAt?: string | null
}

function newerThan(cloudAt: string | null, localAt: string | null | undefined): boolean {
  if (!cloudAt || !localAt) return false
  const cloud = Date.parse(cloudAt)
  const local = Date.parse(localAt)
  if (Number.isNaN(cloud) || Number.isNaN(local)) return false
  return cloud > local
}

/**
 * 进场时要不要用云端那份。
 *
 * - 本地为空、云端有内容：载入（原来就有的恢复路径）；
 * - 两边都有内容：只有云端更新时间更晚、且用户开了「自动载入」才载入；
 * - 云端更新但没开开关：返回 `newer`，让徽标提示「点此载入」，不擅自覆盖。
 */
export function hydrateDecision(
  local: Record<string, unknown>,
  cloud: CloudSnapshot | null | undefined,
  options: HydrateOptions = {},
): HydrateDecision {
  if (!cloud || !cloud.revision) return 'skip'
  const payload = cloud.content ?? null
  if (!payload || !Object.keys(payload).length) return 'skip'
  if (!Object.keys(local ?? {}).length) return 'load'
  if (!newerThan(cloud.updatedAt, options.localUpdatedAt)) return 'skip'
  return options.autoLoad ? 'load' : 'newer'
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
    case 'newer':
      return '云端较新 · 点此载入'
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
