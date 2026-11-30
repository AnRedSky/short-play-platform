import type { Row } from '../../mock/db'

export interface RightRecordDto {
  id: string
  code: string
  project_id: string
  project_code: string
  subject: string
  kind: string
  owner: string
  proof: string
  scope_note: string
  region: string
  term: string
  commercial: string
  expires_on?: string | null
  status: string
}

function pick(row: Record<string, unknown>, ...keys: string[]): string {
  for (const key of keys) {
    const value = row[key]
    if (value !== undefined && value !== null && value !== '') return String(value)
  }
  return '—'
}

function asRecord(row: unknown): Record<string, unknown> {
  return (row ?? {}) as Record<string, unknown>
}

/** 期限一列按业务口径展示：固定期限写到期日，随项目只写口径，不再由页面拼字符串。 */
function termText(row: Record<string, unknown>): string {
  const term = pick(row, 'term')
  const expires = pick(row, 'expires_on', 'expires')
  if (term === '固定期限' || expires !== '—') {
    return expires !== '—' ? `至 ${expires}` : term
  }
  if (term === '随项目') return '随项目'
  return term
}

export function toRightRow(input: unknown): Row {
  const row = asRecord(input)
  return {
    id: pick(row, 'code', 'id'),
    recordId: row.id ?? undefined,
    project: pick(row, 'project_code', 'project'),
    subject: pick(row, 'subject'),
    type: pick(row, 'kind', 'type'),
    owner: pick(row, 'owner'),
    term: termText(row),
    commercial: pick(row, 'commercial'),
    status: pick(row, 'status'),
    proof: pick(row, 'proof'),
    region: pick(row, 'region'),
  }
}

/** 页面只提交用户填的事实，区域、期限与商用口径由默认值补齐，不再由页面伪造常量。 */
export function toRightBody(payload: Record<string, unknown>) {
  return {
    project: String(payload.project ?? ''),
    subject: String(payload.subject ?? ''),
    kind: String(payload.type ?? '生成内容'),
    owner: String(payload.owner ?? ''),
    proof: String(payload.proof ?? ''),
  }
}
