/**
 * 进行中的生成任务要能跨页面保留。
 *
 * 生成本来就跑在后端，但页面一换（切分区、切集、离开工作区再回来），面板重新挂载，
 * 手里的任务号就丢了：任务还在跑、界面却像什么都没发生，只能重新点一次，既费时又重复计费。
 * 这里把「正在等的任务号」连同还原界面所需的最小上下文一起存进会话存储：
 * 标签页内切页面、刷新都能接上；换设备或关掉标签页则不再追。
 */
export interface PendingAssistTask {
  projectId: string
  taskId: string
  task: string
  taskLabel: string
  stageKey: string
  ep: number
  /** 集纲按区间排，恢复后采用时要沿用提交时的起点，否则集号会错位。 */
  planStart: number
  sceneId: string
  submittedAt: string
  modelLabel: string
}

const KEY = 'sp_assist_pending_v1'

function storage(): Storage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

export function readPending(projectId: string): PendingAssistTask | null {
  const store = storage()
  if (!store) return null
  const raw = store.getItem(KEY)
  if (!raw) return null
  try {
    const row = JSON.parse(raw) as PendingAssistTask
    if (!row?.taskId || !row.projectId) return null
    // 换了项目就不再提示：那条任务属于另一个项目，接进来只会写错地方。
    if (projectId && row.projectId !== projectId) return null
    return row
  } catch {
    return null
  }
}

export function savePending(row: PendingAssistTask): void {
  storage()?.setItem(KEY, JSON.stringify(row))
}

export function clearPending(): void {
  storage()?.removeItem(KEY)
}

/** 恢复时把「已过去多少秒」接上，别让界面从 0 重新数。 */
export function elapsedSince(submittedAt: string, now = Date.now()): number {
  const started = Date.parse(submittedAt)
  if (!started) return 0
  return Math.max(0, Math.round((now - started) / 1000))
}
