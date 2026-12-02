import type { Row } from '../types.ts'

/**
 * 账号回执整形：后端只给 id / email / full_name / is_active，
 * 页面需要的“姓名、在职状态”由这里派生，部门与角色不在列表接口里，页面不再列空列。
 */
export function toUserRow(raw: unknown): Row {
  const user = (raw ?? {}) as {
    id?: string
    email?: string
    full_name?: string | null
    is_active?: boolean
  }
  return {
    ...user,
    name: user.full_name && String(user.full_name).trim() ? String(user.full_name) : '未填姓名',
    status: user.is_active === false ? '停用' : '在职',
  }
}

/** 后端回执是带时区的 ISO 串，台账里按本机时区读到分钟就够。 */
export function toLocalMoment(value: unknown): string {
  const text = String(value ?? '').trim()
  if (!text || text === '—') return '—'
  const parsed = new Date(text)
  if (Number.isNaN(parsed.getTime())) return text
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`
}
