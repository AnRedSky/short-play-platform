/**
 * S4·WSP-06：视频阶段动作的前置判定。
 *
 * 页面按钮只按这里的结论置灰或放开，判定口径集中一处，避免同一个动作
 * 在任务列表、候选面板、失败清单里给出互相矛盾的可用性。
 */
import type { Row } from '../../../../services/types.ts'

/** 可暂停：排队中与执行中才谈得上暂停，已完成或失败的任务没有可停的进程。 */
export function canPause(status: unknown): boolean {
  const text = String(status ?? '')
  return /排队中|执行中|待派发|等待重试/.test(text)
}

/** 可重试：只有失败或取消的任务能重发，成功任务重发会白烧一次额度。 */
export function canRetry(status: unknown): boolean {
  const text = String(status ?? '')
  return /失败|已取消|取消/.test(text)
}

/** 候选可选中：后端标记可选且尚未选中，重复选中同一候选没有意义。 */
export function canPickCandidate(candidate: Row): boolean {
  return Boolean(candidate.selectable) && !candidate.selected
}

/** 提交生成用的提示词：优先镜头自带的提示词，其次描述，最后给一句兜底。 */
export function shotPrompt(shot: Row | undefined): string {
  const prompt = String(shot?.prompt ?? '').trim()
  if (prompt) return prompt
  const description = String(shot?.desc ?? shot?.description ?? '').trim()
  if (description) return description
  return '按分镜提示词生成镜头画面'
}

/** 最近任务的状态文字：没有任务时说「未生成」，避免面板出现空白格。 */
export function latestTaskText(shotRow: Row): string {
  const task = shotRow.latest_task as Row | null | undefined
  if (!task) return '未生成'
  const status = String(task.status ?? '')
  if (status === 'failed') return '失败'
  if (status === 'succeeded') return '已完成'
  return '进行中'
}
