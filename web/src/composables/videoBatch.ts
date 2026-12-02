import type { Row } from '../services/types.ts'

/**
 * 按集批量提交的口径。
 *
 * 一集提交完页面要能回答两件事：这一批做了什么、哪几镜没成且为什么。
 * 因此汇总直接取后端的那一句中文，失败清单逐镜摊开，重提只带该镜。
 */
export interface BatchFailure {
  shotId: string
  shotNumber: number
  message: string
  code: string
}

export interface BatchView {
  summary: string
  limit: number
  inflight: number
  used: number
  failures: BatchFailure[]
}

export function toBatchView(result: Row | null | undefined): BatchView | null {
  if (!result) return null
  const concurrency = (result.concurrency ?? {}) as Row
  const items = Array.isArray(result.items) ? (result.items as Row[]) : []
  const failures = items
    .filter((item) => String(item.status ?? '') === 'failed')
    .map((item) => ({
      shotId: String(item.shot_id ?? ''),
      shotNumber: Number(item.shot_number ?? 0),
      message: String(item.message ?? '') || '后端未给出失败原因',
      code: String(item.code ?? ''),
    }))
  return {
    summary: String(result.summary ?? '') || '未收到逐镜结论',
    limit: Number(concurrency.limit ?? 0),
    inflight: Number(concurrency.inflight ?? 0),
    used: Number(concurrency.used ?? 0),
    failures,
  }
}

/** 批量结果里的失败项提示：没有失败时给一句可继续操作的话，不留空白区。 */
export function batchFailureHint(view: BatchView | null): string {
  if (!view) return ''
  if (!view.failures.length) return '本批没有未通过的镜头，可继续在任务列表查看进度。'
  return `${view.failures.length} 镜未通过，可逐镜重提，不必整集重来。`
}
