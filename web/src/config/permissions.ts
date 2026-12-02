/**
 * 权限与角色的中文口径，前端只做展示，不做授权判定。
 *
 * 真正的授权在后端；这里的两张表只回答界面上的两个问题：
 * 一、用户缺的是哪一个权限，用中文怎么说；
 * 二、哪个角色能给出这个权限，用户该去找谁。
 * 表与后端 `src/app/domains/roles/constants.py` 必须一致，由单元测试逐项比对。
 */

export const PERMISSION_LABELS: Record<string, string> = {
  'analytics.own': '查看本人项目的经营数据',
  'analytics.read': '查看企业整体经营数据',
  'asset.manage': '登记与维护素材',
  'asset.read': '查看素材库',
  'audit.export': '导出审计记录',
  'audit.read': '查看审计记录',
  'compliance.read': '查看合规规则与风险',
  'compliance.write': '配置合规规则',
  'cost.export': '导出成本账单',
  'cost.manage': '设定预算与成本阈值',
  'cost.read': '查看项目成本',
  'creation.write': '编写剧本与创作内容',
  'delivery.execute': '生成并交付成片',
  'delivery.read': '查看交付包',
  'director.write': '编排分镜与镜头',
  'enterprise.edit': '修改企业资料',
  'enterprise.read': '查看企业资料',
  'final.review': '执行最终成片审核',
  'grant.manage': '管理角色与成员授权',
  'models.manage': '管理全企业模型配置',
  'models.own': '管理本人模型资源',
  'notify.handle': '处理通知与升级事项',
  'org.manage': '管理组织架构与成员',
  'org.read': '查看组织架构与成员',
  'platform.config': '修改平台配置',
  'platform.read': '查看平台运行状态',
  'post.write': '进行后期与成片输出',
  'production.write': '执行生产与生成任务',
  'project.create': '新建项目',
  'project.manage': '管理项目成员与生命周期',
  'project.read': '查看项目与项目资源',
  'quality.operate': '执行质检与返工',
  'quality.read': '查看质检结果',
  'script.review': '审核剧本',
  'task.operate': '操作生产任务',
  'task.read': '查看生产任务',
}

export const ROLE_LABELS: Record<string, string> = {
  administrator: '平台管理员',
  admin: '企业管理员',
  ops: '系统运维',
  dept: '部门负责人',
  owner: '项目负责人',
  staff: '制作员工',
  auditor: '审计经营',
}

/** 与后端角色模板一一对应：每个角色默认拿到的权限。 */
export const ROLE_PERMISSIONS: Record<string, string[]> = {
  // 平台管理员在后端由全部权限码构成，不是另抄一份清单。
  administrator: Object.keys(PERMISSION_LABELS),
  ops: ['platform.read', 'platform.config'],
  admin: [
    'platform.read',
    'enterprise.read',
    'enterprise.edit',
    'org.read',
    'org.manage',
    'grant.manage',
    'project.read',
    'project.manage',
    'cost.read',
    'cost.export',
    'cost.manage',
    'models.manage',
    'delivery.read',
    'task.read',
    'compliance.write',
    'compliance.read',
    'analytics.read',
    'audit.read',
    'audit.export',
    'notify.handle',
  ],
  dept: [
    'enterprise.read',
    'org.read',
    'org.manage',
    'grant.manage',
    'project.read',
    'project.manage',
    'cost.read',
    'cost.manage',
    'delivery.read',
    'task.read',
    'compliance.write',
    'compliance.read',
    'analytics.read',
    'notify.handle',
  ],
  owner: [
    'project.read',
    'project.create',
    'project.manage',
    'creation.write',
    'script.review',
    'director.write',
    'production.write',
    'models.own',
    'quality.read',
    'quality.operate',
    'post.write',
    'final.review',
    'delivery.read',
    'delivery.execute',
    'task.read',
    'task.operate',
    'asset.read',
    'asset.manage',
    'cost.read',
    'compliance.write',
    'compliance.read',
    'analytics.own',
    'notify.handle',
  ],
  staff: [
    'project.read',
    'project.create',
    'creation.write',
    'director.write',
    'production.write',
    'quality.read',
    'quality.operate',
    'post.write',
    'delivery.read',
    'task.read',
    'task.operate',
    'asset.read',
    'models.own',
    'cost.read',
    'analytics.own',
    'notify.handle',
  ],
  auditor: [
    'enterprise.read',
    'org.read',
    'project.read',
    'cost.read',
    'cost.export',
    'analytics.read',
    'audit.read',
    'audit.export',
    'compliance.read',
    'quality.read',
    'delivery.read',
    'task.read',
  ],
}

/** 能给出该权限的角色（按固定顺序，便于在界面上稳定地列出）。 */
export function rolesForPermission(permission: string): string[] {
  return Object.keys(ROLE_PERMISSIONS).filter((role) => ROLE_PERMISSIONS[role].includes(permission))
}

export function permissionLabel(permission: string): string {
  return PERMISSION_LABELS[permission] ?? permission
}

/** 去哪个页面改权限：所有授权都收在「员工账号」与「角色与权限」两处。 */
export const PERMISSION_APPLY_PATH = '组织与成员 · 角色与权限'

/**
 * 缺少权限时给用户的一句话：缺什么、谁能给、去哪儿给。
 *
 * 不写「无权限」三个字了事——用户看得出按钮是灰的，需要知道的是下一步找谁。
 */
export function permissionHint(permission?: string | string[] | null): string {
  if (!permission) return ''
  const list = Array.isArray(permission) ? permission : [permission]
  const parts = list.map((code) => {
    const roles = rolesForPermission(code).map((role) => ROLE_LABELS[role] ?? role)
    const who = roles.length ? `由${roles.join('、')}持有` : '当前没有角色默认持有'
    return `「${permissionLabel(code)}」（${code}，${who}）`
  })
  return `需要${parts.join('或')}；请管理员在「${PERMISSION_APPLY_PATH}」授予`
}

/** 只读身份：一个写入类权限都没有的角色，界面上要明说只能看。 */
const WRITE_PERMISSIONS = [
  'creation.write',
  'director.write',
  'production.write',
  'post.write',
  'quality.operate',
  'project.manage',
  'grant.manage',
  'delivery.execute',
]

export function isReadOnlyPermissions(permissions: string[]): boolean {
  return !WRITE_PERMISSIONS.some((code) => permissions.includes(code))
}
