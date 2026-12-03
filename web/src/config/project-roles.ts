/**
 * 项目角色与服务端取值一一对应：后端只认这些英文码，界面按中文读。
 * 放在配置里是因为项目授权页、项目成员页与邀请弹窗都要用同一套中文名。
 */
export const PROJECT_ROLES = ['owner', 'producer', 'writer', 'director', 'editor', 'viewer'] as const

export const PROJECT_ROLE_LABELS: Record<string, string> = {
  owner: '项目负责人',
  producer: '制片',
  writer: '编剧',
  director: '导演',
  editor: '剪辑',
  viewer: '只读',
}

export function projectRoleLabel(code: unknown): string {
  const key = String(code ?? '')
  return PROJECT_ROLE_LABELS[key] ?? (key || '未指定')
}
