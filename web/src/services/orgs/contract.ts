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

/**
 * 组织成员回执整形：后端给 user_id、user_name、user_email、department_name 与在职标记，
 * 页面按人读，所以统一成姓名、邮箱、部门、状态四列。
 */
export function toMemberRow(raw: unknown): Row {
  const member = (raw ?? {}) as {
    id?: string
    user_id?: string
    user_name?: string | null
    user_email?: string | null
    department_name?: string | null
    is_active?: boolean
  }
  return {
    ...member,
    name: member.user_name && String(member.user_name).trim() ? String(member.user_name) : '未填姓名',
    email: String(member.user_email ?? ''),
    dept: member.department_name && String(member.department_name).trim() ? String(member.department_name) : '未分配部门',
    status: member.is_active === false ? '停用' : '在职',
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

/**
 * 部门回执只给编号、名称、上级编号、负责人编号与启停标记；
 * 直接把编号摆到表里没人看得懂，这里用账号与部门两份列表换成人名。
 */
export function toDepartmentRows(rows: Row[], users: Row[] | null): Row[] {
  const userName = users ? new Map(users.map((user) => [String(user.id), String(user.name ?? user.email ?? '')])) : null
  const departmentName = new Map(rows.map((row) => [String(row.id), String(row.name ?? '')]))
  return rows.map((row) => ({
    ...row,
    name: String(row.name ?? '未命名部门'),
    manager: row.manager_user_id
      ? (userName ? userName.get(String(row.manager_user_id)) ?? '账号已不存在' : '账号名不可读')
      : '未指定',
    parent: row.parent_id ? departmentName.get(String(row.parent_id)) ?? '上级部门已删除' : '顶层部门',
    status: row.is_active === false ? '停用' : '启用',
  }))
}
