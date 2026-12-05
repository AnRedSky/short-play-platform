/**
 * 候选结果库：保留的生成结果先存在本机内容仓，超出上限的老条目会被挤掉。
 *
 * 上限从 12 提到 40：一次六集集纲就占一条，十二条在一轮创作里很容易满；
 * 并且不再静默丢弃——满了先说出挤掉了哪条，再给一份可导出的整库文本。
 */
export interface AssistCandidate {
  title: string
  model: string
  text: string
  at: string
}

export const CANDIDATE_LIMIT = 40

export interface AppendResult {
  rows: AssistCandidate[]
  /** 被挤掉的条目，用于提示用户；没满时为空。 */
  dropped: AssistCandidate[]
}

/** 追加一条候选；同一标题、同一时间的重复提交不再重复入库。 */
export function appendCandidate(
  rows: AssistCandidate[],
  row: AssistCandidate,
  limit: number = CANDIDATE_LIMIT,
): AppendResult {
  const exists = rows.some((item) => item.at === row.at && item.title === row.title)
  const next = exists ? [...rows] : [...rows, row]
  const over = Math.max(0, next.length - Math.max(1, limit))
  return {
    rows: over ? next.slice(over) : next,
    dropped: over ? next.slice(0, over) : [],
  }
}

/** 候选区标题下的一句说明：随条数变化，满了给处置办法。 */
export function candidateShelfNote(count: number, limit: number = CANDIDATE_LIMIT): string {
  if (count <= 0) return '还没有保留任何候选'
  if (count >= limit) return `已保留 ${count}/${limit} 条，再保留会挤掉最早的一条；需要留存请先导出`
  return `已保留 ${count}/${limit} 条，可展开看原文、复制或删除`
}

/** 导入失败时给出的一句话原因；导入成功但跳过若干条时也用同一字段说明。 */
export interface ParseResult {
  candidates: AssistCandidate[]
  /** 结构不对、正文为空等原因被跳过的条数。 */
  invalid: number
  /** 整个文件不可用时给出原因，此时 candidates 为空。 */
  reason?: string
}

function normalizeCandidate(raw: unknown, fallbackAt: string): AssistCandidate | null {
  if (!raw || typeof raw !== 'object') return null
  const item = raw as Record<string, unknown>
  const text = typeof item.text === 'string' ? item.text.trim() : ''
  if (!text) return null
  const title = typeof item.title === 'string' && item.title.trim() ? item.title.trim() : '未命名候选'
  const model = typeof item.model === 'string' && item.model.trim() ? item.model.trim() : '未知来源'
  const at = typeof item.at === 'string' && item.at.trim() ? item.at.trim() : fallbackAt
  return { title, model, text, at }
}

/**
 * 读回导出的候选文件：既认整库格式（带 candidates 数组），也认纯数组，
 * 还容许单条候选对象，方便用户手工拼一份。正文为空的条目按坏数据处理并计数。
 */
export function parseCandidateFile(text: string, fallbackAt: string): ParseResult {
  const source = (text || '').replace(/^\uFEFF/, '').trim()
  if (!source) return { candidates: [], invalid: 0, reason: '文件是空的，没有可导入的内容' }
  let data: unknown
  try {
    data = JSON.parse(source)
  } catch {
    return { candidates: [], invalid: 0, reason: '不是可读的候选文件，请选导出时下载的那份' }
  }
  const list = Array.isArray(data)
    ? data
    : data && typeof data === 'object' && Array.isArray((data as Record<string, unknown>).candidates)
      ? ((data as Record<string, unknown>).candidates as unknown[])
      : [data]
  let invalid = 0
  const candidates: AssistCandidate[] = []
  for (const raw of list) {
    const row = normalizeCandidate(raw, fallbackAt)
    if (row) candidates.push(row)
    else invalid += 1
  }
  if (!candidates.length) {
    return { candidates: [], invalid, reason: '文件里没有带正文的候选，无法导入' }
  }
  return { candidates, invalid }
}

export interface MergeResult {
  rows: AssistCandidate[]
  added: number
  duplicate: number
  dropped: AssistCandidate[]
}

/** 把导入的条目合并进现有候选库：同标题同时间算重复，超出上限仍按先来后到挤掉最早。 */
export function mergeCandidates(
  rows: AssistCandidate[],
  incoming: AssistCandidate[],
  limit: number = CANDIDATE_LIMIT,
): MergeResult {
  let next = [...rows]
  let added = 0
  let duplicate = 0
  for (const row of incoming) {
    if (next.some((item) => item.at === row.at && item.title === row.title)) {
      duplicate += 1
      continue
    }
    next.push(row)
    added += 1
  }
  const over = Math.max(0, next.length - Math.max(1, limit))
  const dropped = over ? next.slice(0, over) : []
  if (over) next = next.slice(over)
  return { rows: next, added, duplicate, dropped }
}

/** 导出成一份可回读的整库文本：带项目号、导出时间与条数，方便对比与归档。 */
export function candidatesToJson(
  rows: AssistCandidate[],
  meta: { projectId: string; projectName?: string; exportedAt: string },
): string {
  return JSON.stringify(
    {
      format: 1,
      projectId: meta.projectId,
      projectName: meta.projectName ?? '',
      exportedAt: meta.exportedAt,
      count: rows.length,
      candidates: rows,
    },
    null,
    2,
  )
}

/** 导出文件名：项目短码 + 到分钟的时间，落到下载目录里一眼能认出是哪一份。 */
export function candidatesFileName(projectCode: string, stamp: string): string {
  const code = projectCode.trim() || 'workspace'
  return `候选结果-${code}-${stamp || 'export'}.json`
}

/** 文件名里的时间戳：年月日时分各补两位，避免 12 月 5 日写成 125。 */
export function exportStamp(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}${pad(date.getHours())}${pad(date.getMinutes())}`
}
