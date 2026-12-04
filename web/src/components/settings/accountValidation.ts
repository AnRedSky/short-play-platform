/** 个人资料与密码表单的纯校验：组件只负责展示，规则在这里被单元测试覆盖。 */
export interface ProfileDraft {
  fullName: string
  nickname: string
}

export interface PasswordDraft {
  current: string
  next: string
  confirm: string
}

export function validateProfileDraft(draft: ProfileDraft): string {
  const fullName = draft.fullName.trim()
  const nickname = draft.nickname.trim()
  if (!fullName) return '姓名不能为空'
  if (fullName.length > 200) return '姓名不能超过 200 个字符'
  if (nickname.length > 60) return '昵称不能超过 60 个字符'
  return ''
}

export function validatePasswordDraft(draft: PasswordDraft, minimum: number): string {
  if (!draft.current) return '请输入当前密码'
  if (!draft.next) return '请输入新密码'
  if (draft.next.length < minimum) return `新密码至少需要 ${minimum} 个字符`
  if (draft.next === draft.current) return '新密码不能与当前密码相同'
  if (draft.next !== draft.confirm) return '两次输入的新密码不一致'
  return ''
}
