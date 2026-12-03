import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { toDepartmentRows, toUserRow } from '../../src/services/orgs/contract'
import { ROLE_LABELS } from '../../src/config/permissions'
import { SPECS } from '../../src/views/specs'
import {
  HANDOVER_LEDGER_COLUMNS,
  handoverArchiveText,
  handoverFileName,
  handoverLedgerCsv,
  handoverMonthLabel,
  handoverMonths,
  handoverMonthSummary,
  safeFileName,
  shortAccountId,
} from '../../src/views/specs'

function read(path: string) {
  return readFileSync(resolve(__dirname, '../..', path), 'utf8')
}

describe('账号离职闭环：真实字段与动作', () => {
  it('账号回执投影出姓名与在职状态，不再留空列', () => {
    const row = toUserRow({ id: 'u1', email: 'a@x', full_name: '张三', is_active: true })
    expect(row.name).toBe('张三')
    expect(row.status).toBe('在职')
    expect(String(row.email)).toBe('a@x')
  })

  it('停用账号投影成停用，缺姓名时给可读占位', () => {
    expect(toUserRow({ id: 'u2', email: 'b@x', full_name: null, is_active: false }).status).toBe('停用')
    expect(toUserRow({ id: 'u3', email: 'c@x', full_name: '  ' }).name).toBe('未填姓名')
  })

  it('员工账号以组织成员档案为源，列含部门与账号', () => {
    const spec = SPECS['/orgs/members']
    expect(spec.table.endpoint).toBe('/organizations/members')
    expect(spec.table.rowKey).toBe('user_id')
    const keys = spec.table.columns.map((column) => column.key)
    expect(keys).toEqual(['name', 'email', 'dept', 'status', 'user_id'])
    expect(keys).not.toContain('joined')
  })

  it('在职账号给改角色、调整部门与离职移交，停用账号按动作后果置灰', () => {
    const actions = SPECS['/orgs/members'].rowActions!
    const active = actions({ user_id: 'u1', name: '张三', email: 'a@x', status: '在职', dept: '制作组' })
    expect(active.map((action) => action.label)).toEqual(['改角色', '调整部门', '离职移交'])
    expect(active[0].permission).toBe('grant.manage')
    expect(active[1].permission).toBe('org.manage')
    expect(active[2].permission).toBe('org.manage')
    active.forEach((action) => expect(action.disabled).toBeUndefined())

    const stopped = actions({ user_id: 'u2', name: '李四', status: '停用' })
    expect(String(stopped[0].disabled)).toContain('已停用')
    expect(stopped[1].disabled).toBeUndefined()
    expect(String(stopped[2].disabled)).toContain('已停用')
  })

  it('账号概况按在职状态与部门归属统计', () => {
    const panel = SPECS['/orgs/members']
      .side!([
        { status: '在职', dept: '制作组' },
        { status: '停用', dept: '未分配部门' },
        { status: '在职', dept: '未分配部门' },
      ], {} as never)[0]
    expect(panel.items).toEqual([
      { label: '在职', value: '2 人' },
      { label: '停用', value: '1 人' },
      { label: '未分配部门', value: '2 人' },
      { label: '部门来源', value: '按组织成员档案' },
    ])
  })

  it('改角色读成员详情、只提交差异，调整部门只提交部门编号', () => {
    const source = readFileSync(resolve(__dirname, '../..', 'src/views/specs.ts'), 'utf8')
    expect(source).toContain('orgApi.memberDetail(userId)')
    expect(source).toContain('role_codes')
    expect(source).toContain('/assignments`, { user_id: userId }')
    expect(source).toContain('/assignments/${userId}')
    expect(source).toContain('/organizations/members/${userId}`, { department_id: departmentId || null }')
    expect(source).toContain('角色没有变化')
    expect(source).toContain('已解除部门归属')
  })

  it('角色中文名只有一份来源，顶栏不再自建映射表', () => {
    const session = readFileSync(resolve(__dirname, '../..', 'src/stores/session.ts'), 'utf8')
    expect(session).toContain("import { ROLE_LABELS } from '../config/permissions'")
    expect(session).not.toContain("administrator: '企业管理员'")
    expect(ROLE_LABELS.administrator).toBe('平台管理员')
    expect(ROLE_LABELS.admin).toBe('企业管理员')
  })
})

describe('离职台账：真实接口与数据推导', () => {
  it('台账读真实离职记录接口', () => {
    expect(SPECS['/orgs/handover'].table.endpoint).toBe('/orgs/handovers')
  })

  it('台账列把后端字段全部摊开，完成时间按本机时区读', () => {
    const columns = SPECS['/orgs/handover'].table.columns
    const keys = columns.map((column) => column.key)
    expect(keys).toEqual(['user', 'email', 'handoverTo', 'projects', 'owned', 'roles', 'projectGrants', 'sessions', 'status', 'at', 'note'])
    const at = columns.find((column) => column.key === 'at')!
    expect(String(at.format!({ at: '2026-12-03T04:05:00+00:00' }))).toBe('2026-12-03 12:05')
  })

  it('台账只列真实回收项，不再摆从不写入的资产与待办', () => {
    const keys = SPECS['/orgs/handover'].table.columns.map((column) => column.key)
    expect(keys).not.toContain('assets')
    expect(keys).not.toContain('tasks')
    expect(keys).toContain('roles')
    expect(keys).toContain('projectGrants')
    expect(keys).toContain('sessions')
  })

  it('后端台账回执补齐接手人与回收计数', () => {
    const service = read('../src/app/domains/governance/service.py')
    const block = service.slice(service.indexOf('def serialize_handover'), service.indexOf('def ', service.indexOf('def serialize_handover') + 10))
    for (const key of ['handoverTo', 'roles', 'grants', 'projectGrants', 'sessions', 'owned']) {
      expect(block, `缺少 ${key}`).toContain(`"${key}"`)
    }
  })

  it('移交概况按记录推导，不再写死四项打勾', () => {
    const spec = SPECS['/orgs/handover']
    const source = String(spec.side)
    expect(source).not.toContain('on: true')
    const panel = spec.side!([
      { projects: '1/2', status: '已闭环', at: '2026-12-03T04:05:00+00:00' },
      { projects: '0/0', status: '已闭环', at: '2026-12-02T04:05:00+00:00' },
    ], {} as never)[0]
    expect(panel.items[1]).toEqual({ label: '项目转移', value: '1 / 2' })
    expect(panel.items[2]).toEqual({ label: '已闭环', value: '2 条' })
    expect(String(panel.items[3].value)).toContain('2026-12-03')
  })

  it('空态告诉人第一条从哪来', () => {
    expect(String(SPECS['/orgs/handover'].emptyHint)).toContain('员工账号')
    expect(String(SPECS['/orgs/handover'].emptyHint)).toContain('离职移交')
  })
})

describe('部门与组织单元：编号换成人名，新建只提交后端认的字段', () => {
  const spec = SPECS['/orgs/departments']

  it('列只保留后端真实字段，且不把内部主键铺进列表', () => {
    expect(spec.table.columns.map((column) => column.key)).toEqual(['name', 'manager', 'parent', 'status'])
  })

  it('负责人与上级部门由编号解析成名称', () => {
    const rows = toDepartmentRows([
      { id: 'd1', name: '后期组', manager_user_id: 'u1', parent_id: null, is_active: true },
      { id: 'd2', name: '混音小组', manager_user_id: 'u2', parent_id: 'd1', is_active: false },
    ], [{ id: 'u1', name: '张三' }])
    expect(rows[0].manager).toBe('张三')
    expect(rows[0].parent).toBe('顶层部门')
    expect(rows[0].status).toBe('启用')
    expect(rows[1].manager).toBe('账号已不存在')
    expect(rows[1].parent).toBe('后期组')
    expect(rows[1].status).toBe('停用')
  })

  it('读不到账号表时说明读不到，不编造姓名', () => {
    const rows = toDepartmentRows([{ id: 'd1', name: '后期组', manager_user_id: 'u1' }], null)
    expect(rows[0].manager).toBe('账号名不可读')
    expect(rows[0].parent).toBe('顶层部门')
  })

  it('新建部门不再提交后端会拒的编码、成员、项目字段', () => {
    const action = spec.actions![0]
    expect(action.run).toBeTruthy()
    expect(action.post).toBeUndefined()
    const source = read('src/views/specs.ts')
    const block = source.slice(source.indexOf('async function openCreateDepartment'), source.indexOf('function openUnfreezeDialog'))
    expect(block).toContain('parent_id: parentId || null')
    expect(block).toContain('manager_user_id: managerId || null')
    expect(block).not.toContain("code:")
    expect(block).not.toContain('members:')
  })

  it('部门行内可调整、停用与恢复，停用点名部门并指出去哪里恢复', () => {
    const actions = spec.rowActions!
    const active = { id: 'd1', name: '后期组', status: '启用', parent_id: null, manager_user_id: null }
    expect(actions(active).map((action) => action.label)).toEqual(['调整', '停用', '恢复'])
    expect(actions(active)[1].danger).toBe(true)
    expect(String(actions(active)[2].disabled)).toContain('已是启用')

    const stopped = { id: 'd2', name: '旧组', status: '停用', parent_id: null, manager_user_id: null }
    expect(actions(stopped)[0].disabled).toContain('先恢复')
    expect(actions(stopped)[1].disabled).toContain('已停用')
    expect(actions(stopped)[2].disabled).toBeUndefined()

    const source = read('src/views/specs.ts')
    const block = source.slice(source.indexOf('async function deactivateDepartment'), source.indexOf('/**\n * 新增账号'))
    expect(block).toContain('停用部门 · ${name}')
    expect(block).toContain('含停用')
    expect(block).toContain('http.del')
    expect(block).toContain('/organizations/departments/${String(row.id)}`, { is_active: true }')
    expect(block).toContain('先恢复上级部门')
  })

  it('部门页可按范围取含停用记录，中文选项映射成后端参数', () => {
    const filters = spec.table.filters ?? []
    expect(filters.map((filter) => filter.key)).toEqual(['include_inactive'])
    expect(filters[0].values).toEqual({ 仅启用: 'false', 含停用: 'true' })
    const page = read('src/views/SpecPage.vue')
    // 固定映射与按数据现算的映射都要能生效：这里只要求页面统一走一份映射解析。
    expect(page).toContain('const map = typeof filter?.values === ')
    expect(page).toContain('params[key] = map?.[value] ?? value')
  })

  it('调整部门只提交名称、上级与负责人，并预填当前值', () => {
    const source = read('src/views/specs.ts')
    const block = source.slice(source.indexOf('async function openEditDepartment'), source.indexOf('async function deactivateDepartment'))
    expect(block).toContain('http.patch(`/organizations/departments/${String(row.id)}`')
    expect(block).toContain('parent_id: parentId || null')
    expect(block).toContain('manager_user_id: managerId || null')
    expect(block).toContain('value: row.parent_id ? String(row.parent_id)')
    expect(block).not.toContain('members:')
  })

  it('部门页取数时补一次账号表换人名', () => {
    expect(read('src/services/spec/index.ts')).toContain("'/departments': async (rows)")
  })

  it('空态指明第一条从哪来', () => {
    expect(String(spec.emptyHint)).toContain('新建部门')
    expect(String(spec.side)).not.toContain('on: true')
  })
})

describe('新增账号：一次建号并分配角色', () => {
  const spec = SPECS['/orgs/members']
  const source = read('src/views/specs.ts')
  const block = source.slice(source.indexOf('async function openCreateUser'), source.indexOf('function openUnfreezeDialog'))

  it('员工账号页给出新增入口，缺权限时置灰有提示', () => {
    const action = spec.actions![0]
    expect(action.label).toBe('新增账号')
    expect(action.permission).toBe('org.manage')
  })

  it('提交只带后端认的字段，角色按勾选换算成编号', () => {
    expect(block).toContain("http.post('/users'")
    expect(block).toContain('role_ids: roleIds')
    expect(block).toContain('department_id: departmentId || null')
    expect(block).not.toContain('permissions:')
  })

  it('角色以多选列出，并标明每个角色多少项权限', () => {
    expect(block).toContain('type: \'checkbox\'')
    expect(block).toContain('ROLE_PERMISSIONS')
    expect(block).toContain('ROLE_LABELS')
  })

  it('说明不选角色的后果，口令给出最少八位', () => {
    expect(block).toContain('不选角色则只能看到无权页面')
    expect(block).toContain('至少 8 位')
  })
})

describe('空值不冒充数据：质量与模型路由写清未配置', () => {
  const analytics = read('src/views/analytics/index.vue')
  const routing = SPECS['/models/routing']
  const cell = (key: string, row: Record<string, unknown>) => {
    const column = routing.table.columns.find((item) => item.key === key)!
    return column.format ? column.format(row as never) : row[key]
  }

  it('没有质检报告时写「未质检」而不是破折号', () => {
    expect(analytics).toContain("'未质检'")
  })

  it('未配路由时主模型与备选都写「未配置」', () => {
    expect(cell('routePrimary', { routePrimary: '' })).toBe('未配置')
    expect(cell('routeBackup', { routeBackup: '' })).toBe('未配置')
    expect(cell('routePrimary', { routePrimary: '文本大模型甲' })).toBe('文本大模型甲')
  })
})

describe('角色与权限：只列后端有的字段，权限数按真实模板算', () => {
  const spec = SPECS['/orgs/roles']
  const columns = spec.table.columns
  const cell = (key: string, row: Record<string, unknown>) => {
    const column = columns.find((item) => item.key === key)!
    return column.format ? column.format(row as never) : row[key]
  }

  it('去掉后端没有的作用域与职责列', () => {
    expect(columns.map((item) => item.key)).toEqual(['code', 'name', 'permCount', 'desc'])
  })

  it('权限数优先取角色详情，读不到才标为映射值', () => {
    expect(cell('permCount', { code: 'administrator', permCount: 36 })).toBe('36 项')
    expect(cell('permCount', { code: 'administrator' })).toBe('36 项（映射值）')
    expect(cell('permCount', { code: 'admin', permCount: 20 })).toBe('20 项')
    expect(cell('permCount', { code: 'admin' })).toBe('20 项（映射值）')
  })

  it('两个管理员角色中文名不重名', () => {
    expect(cell('name', { code: 'administrator', name: 'Administrator' })).toBe('平台管理员')
    expect(cell('name', { code: 'admin', name: 'Admin' })).toBe('企业管理员')
  })

  it('角色点开能看到按码逐个中文名的权限清单', () => {
    const source = String(spec.rowClick)
    expect(source).toContain('permissionLabel')
    expect(source).toContain('权限清单')
  })
})

describe('项目成员授权：按项目看成员与角色', () => {
  const spec = SPECS['/orgs/grants']
  const columns = spec.table.columns
  const cell = (key: string, row: Record<string, unknown>) => {
    const column = columns.find((item) => item.key === key)!
    return column.format ? column.format(row as never) : row[key]
  }

  it('列出成员、账号、角色、授权时间与成员状态', () => {
    expect(columns.map((column) => column.key)).toEqual([
      'projectName',
      'project',
      'userName',
      'userId',
      'role',
      'grantedAt',
      'userActive',
    ])
    expect(cell('role', { roleCode: 'editor' })).toBe('剪辑')
    expect(cell('role', { roleCode: 'unknown-code' })).toBe('unknown-code')
    expect(cell('userActive', { userActive: false })).toBe('账号已停用')
    expect(cell('grantedAt', { grantedAt: '2026-12-03T04:12:27.155704Z' })).toMatch(/^2026-12-03 \d{2}:\d{2}$/)
  })

  it('概况按数据统计，含账号已停用的授权', () => {
    const panel = spec.side!([
      { project: 'A', userId: 'a@x', userActive: true },
      { project: 'A', userId: 'b@x', userActive: false },
      { project: 'B', userId: 'a@x', userActive: true },
    ], {} as never)[0]
    expect(panel.items[0]).toEqual({ label: '授权条数', value: 3 })
    expect(panel.items[1]).toEqual({ label: '涉及项目', value: 2 })
    expect(panel.items[2]).toEqual({ label: '涉及成员', value: 2 })
    expect(panel.items[3]).toEqual({ label: '账号已停用', value: 1 })
  })

  it('侧栏按项目汇总人数与负责人，点一行就收敛到该项目', () => {
    const located: string[] = []
    const panels = spec.side!([
      { project: 'WSP03CHECK', projectName: '甲项目', userId: 'a@x', userName: '张三', roleCode: 'owner', userActive: true },
      { project: 'WSP03CHECK', projectName: '甲项目', userId: 'b@x', userName: '李四', roleCode: 'writer', userActive: true },
      { project: 'VID12CHECK', projectName: '乙项目', userId: 'c@x', userName: '王五', roleCode: 'owner', userActive: false },
    ], { locate: (id: string) => located.push(id) } as never)
    const byProject = panels.find((panel) => panel.title === '按项目看成员')!
    expect(byProject.type).toBe('list')
    expect(byProject.items).toEqual([
      expect.objectContaining({ label: '甲项目', value: '2 人 · 负责人 张三' }),
      expect.objectContaining({ label: '乙项目', value: '1 人 · 负责人 王五 · 停用 1' }),
    ])
    byProject.items[0].run!()
    expect(located).toEqual(['WSP03CHECK'])
  })

  it('平铺列表可一键收敛到某个项目', () => {
    expect(spec.table.search).toBe(true)
    const actions = spec.actions ?? []
    expect(actions.map((action) => action.label)).toContain('只看某个项目')
    const source = read('src/views/specs.ts')
    // 选项来自当前列表里的真实项目，不改接口、不写死项目清单。
    expect(source).toContain('const projects = new Map<string, string>()')
    expect(source).toContain('ctx.locate?.(code)')
  })

  it('负责人不能直接降级，改角色与回收都走真实接口', () => {    const actions = spec.rowActions!
    const owner = actions({ projectId: 'p1', userUuid: 'u1', roleCode: 'owner', userActive: true })
    expect(owner.map((action) => action.label)).toEqual(['改角色', '设为本项目负责人', '回收授权'])
    expect(String(owner[0].disabled)).toContain('设为本项目负责人')
    expect(String(owner[1].disabled)).toContain('已经是项目负责人')
    expect(String(owner[2].disabled)).toContain('先转移负责人')
    expect(owner[2].danger).toBe(true)

    const editor = actions({ projectId: 'p1', userUuid: 'u1', roleCode: 'editor', userActive: true })
    expect(editor[0].disabled).toBeUndefined()
    expect(editor[1].disabled).toBeUndefined()

    const stoppedUser = actions({ projectId: 'p1', userUuid: 'u1', roleCode: 'writer', userActive: false })
    expect(String(stoppedUser[0].disabled)).toContain('账号已停用')
    expect(String(stoppedUser[1].disabled)).toContain('账号已停用')

    const source = read('src/views/specs.ts')
    expect(source).toContain('/projects/${projectId}/members/${userUuid}`, { project_role: next }')
    expect(source).toContain('/projects/${projectId}/members/${userUuid}`)')
    expect(source).toContain('/projects/${projectId}/owner`, { user_id: userUuid }')
    expect(source).toContain('要恢复只能重新授权')
  })
})

describe('离职动作的实现约束', () => {
  const service = read('src/services/orgs/index.ts')
  const specs = read('src/views/specs.ts')
  const page = read('src/views/SpecPage.vue')
  const specService = read('src/services/spec/index.ts')
  const css = read('src/styles/app.css')

  it('员工档案只列账号真实字段，不再摆空的产出与成本列', () => {
    const keys = SPECS['/orgs/member'].table.columns.map((column) => column.key)
    expect(keys).toEqual(['name', 'email', 'status', 'id'])
    expect(keys).not.toContain('cost')
    expect(keys).not.toContain('delivered')
  })

  it('员工档案的权限清单区分生效权限与历史权限码，并标出权限来源角色', () => {
    const specs = read('src/views/specs.ts')
    const block = specs.slice(specs.indexOf('async function openAccountPermissions'), specs.indexOf('/** 组织内账号表读一次'))
    expect(block).toContain('历史权限码')
    expect(block).toContain('服务端已不校验')
    expect(block).toContain('/users/${userId}')
    expect(block).toContain('/organizations/members/${userId}')
    expect(block).toContain('/roles/${String(role.id)}')
    expect(block).toContain('未归入任何角色（直接授予）')
    expect(block).toContain('只生效一次')
  })

  it('离职走组织成员离职接口，台账走组织离职记录', () => {
    expect(service).toContain('/organizations/members/${userId}/offboard')
    expect(service).toContain('/organizations/offboarding')
  })

  it('账号列表接上真实回执投影', () => {
    expect(specService).toContain("'/users': toUserRow")
  })

  it('离职弹窗点名对象与后果，接手人必填且只能选在职账号', () => {
    const block = specs.slice(specs.indexOf('function openOffboard'), specs.indexOf('function openUnfreezeDialog'))
    expect(block).toContain('此操作不可撤销')
    expect(block).toContain('`离职移交 · ${name}`')
    expect(block).toContain("required: true")
    expect(block).toContain("String(item.status) === '在职'")
    expect(block).toContain('确认离职并停用')
    expect(block).toContain('orgApi.offboard')
  })

  it('没有接手人时不动手，直接说原因', () => {
    const block = specs.slice(specs.indexOf('function openOffboard'), specs.indexOf('function openUnfreezeDialog'))
    expect(block).toContain('没有可选的接手人')
  })

  it('禁用的动作不发请求，按钮置灰并把原因放进悬停提示', () => {
    expect(page).toContain('actionBlockedReason(action)')
    expect(page).toContain('Boolean(action.disabled)')
    expect(page).toContain('ui.toast(action.disabled')
    expect(css).toContain('.table td .link-btn:disabled')
  })
})

describe('离职台账：能看到回收了哪几个项目与角色', () => {
  const spec = SPECS['/orgs/handover']
  const panel = spec.rowPanel!

  it('详情字段覆盖转出项目、回收项目、回收角色与授权计数', () => {
    expect(panel.fields.map((field) => field.key)).toEqual([
      'user',
      'email',
      'handoverTo',
      'handoverEmail',
      'status',
      'at',
      'projects',
      'transferredProjects',
      'revokedProjects',
      'roles',
      'revokedRoles',
      'grants',
      'projectGrants',
      'sessions',
      'note',
    ])
    const at = panel.fields.find((field) => field.key === 'at')!
    expect(at.format!({ at: '2026-12-03T04:12:27.155704Z' } as never)).toMatch(/^2026-12-03 \d{2}:\d{2}$/)
  })

  it('导出的留档文本逐项对应已留档字段，缺档如实写', () => {
    const text = handoverArchiveText({
      user: '离职核对账号',
      email: 'offboard-check@local',
      handoverTo: '测试账号',
      handoverEmail: 'test',
      status: '已闭环',
      at: '2026-12-03T00:12:27.155704Z',
      projects: '0/0',
      transferredProjects: '—',
      revokedProjects: '未留档项目编号',
      roles: 1,
      revokedRoles: '未留档角色编码',
      grants: 1,
      projectGrants: 0,
      sessions: 1,
      note: '核对离职闭环',
    } as never)
    expect(text).toContain('离职员工：离职核对账号')
    expect(text).toContain('回收角色数：1')
    expect(text).toContain('回收的角色：未留档角色编码')
    expect(text).toContain('回收授权的项目：未留档项目编号')
    expect(text).toContain('说明：核对离职闭环')
    expect(text).toContain('不做补算')
  })

  it('只有导出留档，没有会改数据的动作', () => {
    expect(panel.hint).toContain('记录写入时留档')
    const actions = spec.rowActions!({ user: '张三', email: 'a@x', at: '2026-12-03T04:12:27Z' } as never)
    expect(actions.map((action) => action.label)).toEqual(['导出留档'])
    expect(actions[0].danger).toBeUndefined()
    const source = read('src/views/specs.ts')
    // 导出的文本必须覆盖已留档的字段，且写明未留档不补算。
    for (const key of ['transferredProjects', 'revokedProjects', 'revokedRoles', 'projectGrants', 'sessions']) {
      expect(source).toContain(`\${row.${key} ?? '—'}`)
    }
    expect(source).toContain('不做补算')
  })
})

describe('离开时导出的留档文件', () => {
  const source = readFileSync(resolve(__dirname, '../..', 'src/views/specs.ts'), 'utf8')

  it('文件名带上人与离职日，归档时不用再点开看', () => {
    expect(handoverFileName({ user: '张三', at: '2026-12-03T05:00:00Z' })).toBe('离职移交-张三-2026-12-03.txt')
  })

  it('姓名里有斜杠、星号这类非法字符时换掉，不让整次下载被判非法', () => {
    expect(handoverFileName({ user: '张三/李四*', at: '2026-12-03T05:00:00Z' })).toBe(
      '离职移交-张三_李四_-2026-12-03.txt',
    )
    expect(safeFileName('a\\b:c?"d<e>f|g')).toBe('a_b_c__d_e_f_g')
  })

  it('姓名为空或时间缺失时写明「未填姓名」「未写时间」，不出现空名文件', () => {
    expect(handoverFileName({ user: '', at: '' })).toBe('离职移交-未填姓名-未写时间.txt')
    expect(handoverFileName({ user: '..', at: '—' })).toBe('离职移交-未填姓名-未写时间.txt')
  })

  it('超长姓名截到 120 个字符以内，不撑爆文件系统上限', () => {
    expect(safeFileName('王'.repeat(200)).length).toBe(120)
  })

  it('下载对象地址等一拍再释放，避免部分浏览器把未落盘的下载掐断', () => {
    const save = source.slice(source.indexOf('function saveBlob'), source.indexOf('function downloadTextFile'))
    expect(save).toContain('setTimeout(() => URL.revokeObjectURL(url), 1000)')
    expect(save).not.toMatch(/link\.remove\(\)\s*\n\s*URL\.revokeObjectURL/)
    expect(save).toContain('link.download = safeFileName(filename)')
  })

  it('两处下载走同一个实现，失败时给出可重试的提示而不是静默无反应', () => {
    expect(source).toContain('saveBlob(new Blob([content]')
    expect(source).toContain('saveBlob(blob, `齐备度-${row.id}.csv`)')
    expect(source).toContain('没能导出，请重试')
    expect(source).toContain('的齐备度清单没能导出，请重试')
  })
})


describe('整本台账导出为逗号分隔表', () => {
  const rows = [
    {
      user: '张三',
      email: 'zhang@local',
      handoverTo: '李四',
      handoverEmail: 'li@local',
      status: '已闭环',
      at: '2026-12-03T05:00:00Z',
      projects: '1/1',
      owned: '1',
      transferredProjects: 'WSP03CHECK',
      revokedProjects: 'WSP03CHECK',
      roles: '1',
      revokedRoles: '剪辑',
      grants: '1',
      projectGrants: '0',
      sessions: '1',
      note: '正常离职',
    },
    {
      user: '王五',
      email: 'wang@local',
      handoverTo: '李四, 兼岗',
      handoverEmail: 'li@local',
      status: '已闭环',
      at: '2026-12-01T05:00:00Z',
      projects: '0/0',
      owned: '0',
      transferredProjects: '—',
      revokedProjects: '未留档项目编号',
      roles: '0',
      revokedRoles: '—',
      grants: '0',
      projectGrants: '0',
      sessions: '1',
      note: '备注里有"引号"和\n换行',
    },
  ]

  it('首行固定表头，开头带字节序标记，表格软件打开不乱码', () => {
    const csv = handoverLedgerCsv([])
    expect(csv.startsWith('\ufeff')).toBe(true)
    expect(csv.slice(1).split('\r\n')[0]).toBe(HANDOVER_LEDGER_COLUMNS.join(','))
  })

  it('每条记录一行，字段按表头顺序对应', () => {
    const lines = handoverLedgerCsv(rows).slice(1).split('\r\n')
    expect(lines).toHaveLength(3)
    expect(lines[1].startsWith('张三,zhang@local,李四,li@local,已闭环,')).toBe(true)
    expect(lines[1]).toContain('WSP03CHECK')
  })

  it('含逗号、引号、换行的值整体加引号，引号成对转义', () => {
    const lines = handoverLedgerCsv(rows).slice(1).split('\r\n')
    const joined = lines.slice(1).join('\r\n')
    expect(joined).toContain('"李四, 兼岗"')
    expect(joined).toContain('"备注里有""引号""和\n换行"')
    // 一条记录即使带换行也只占一行记录：换行被引号包住，不会把表撑错列。
    expect(lines).toHaveLength(3)
  })

  it('空值与未留档口径原样保留，不补算成 0', () => {
    const lines = handoverLedgerCsv([{ user: '赵六', status: '已闭环', revokedProjects: '未留档项目编号' }])
      .slice(1)
      .split('\r\n')
    expect(lines[1]).toContain('赵六,—,—,—')
    expect(lines[1]).toContain('未留档项目编号')
  })

  it('台账页给出「导出台账」入口，缺权限时按钮灰带有说明', () => {
    const spec = SPECS['/orgs/handover']
    const action = (spec.actions ?? []).find((item) => item.label === '导出台账')
    expect(action?.permission).toBe('enterprise.read')
    expect(typeof action?.run).toBe('function')
  })

  it('导出用表格类型的文件与当天日期命名，空台账不生成空文件', () => {
    const specsSource = read('src/views/specs.ts')
    expect(specsSource).toContain("type: 'text/csv;charset=utf-8'")
    expect(specsSource).toContain('`离职移交台账-${todayStamp()}.csv`')
    expect(specsSource).toContain('当前没有可导出的离职记录')
  })
})


describe('台账按月汇总', () => {
  it('同一个月合并计数，转出项目与回收角色各自累加', () => {
    const summary = handoverMonthSummary([
      { at: '2026-12-03T05:00:00Z', projects: '1/1', roles: '2' },
      { at: '2026-12-01T05:00:00Z', projects: '0/2', roles: '1' },
      { at: '2026-11-20T05:00:00Z', projects: '2/2', roles: '0' },
    ])
    expect(summary).toEqual([
      { label: '2026年12月', value: '2 人 · 转出 1 个项目 · 回收角色 3' },
      { label: '2026年11月', value: '1 人 · 转出 2 个项目 · 回收角色 0' },
    ])
  })

  it('时间没写的记录单独归到「未写时间」，不塞进任何一个月', () => {
    const summary = handoverMonthSummary([{ at: '', projects: '0/0', roles: '0' }])
    expect(summary).toEqual([{ label: '未写时间', value: '1 人 · 转出 0 个项目 · 回收角色 0' }])
  })

  it('台账页侧栏给出按月汇总，条目不做成可点的假入口', () => {
    const spec = SPECS['/orgs/handover']
    const panels = String(spec.side)
    expect(panels).toContain('handoverMonthSummary')
    const rendered = (spec.side as (rows: unknown[]) => Array<{ title: string; items: Array<{ run?: unknown }> }>)(
      [{ at: '2026-12-03T05:00:00Z', projects: '1/1', roles: '1' }],
    )
    const panel = rendered.find((item) => item.title === '按月汇总')
    expect(panel?.items.length).toBe(1)
    expect(panel?.items.every((item) => item.run === undefined)).toBe(true)
  })
})


describe('台账月份筛选与可点汇总', () => {
  it('月份选项只列真有记录的月，倒序且去重', () => {
    expect(
      handoverMonths([
        { at: '2026-12-03T05:00:00Z' },
        { at: '2026-10-09T05:00:00Z' },
        { at: '2026-12-01T05:00:00Z' },
        { at: '—' },
      ]),
    ).toEqual(['2026-12', '2026-10'])
  })

  it('月份按中文习惯显示，值仍给后端「年-月」', () => {
    expect(handoverMonthLabel('2026-12')).toBe('2026年12月')
    expect(handoverMonthLabel('2026-01')).toBe('2026年1月')
  })

  it('点一个月这一行，就把台账收敛到该月；后端参数是年-月', () => {
    const calls: Array<[string, string]> = []
    const ctx = { filter: (key: string, value: string) => calls.push([key, value]) } as never
    const items = handoverMonthSummary(
      [
        { at: '2026-12-03T05:00:00Z', projects: '1/1', roles: '1' },
        { at: '2026-11-20T05:00:00Z', projects: '0/0', roles: '0' },
      ],
      ctx,
    )
    const december = items[0] as { run?: () => void }
    december.run?.()
    expect(calls).toEqual([['month', '2026-12']])
  })

  it('「未写时间」不是真实月份，不给点', () => {
    const ctx = { filter: () => undefined } as never
    const items = handoverMonthSummary([{ at: '', projects: '0/0', roles: '0' }], ctx)
    expect((items[0] as { run?: () => void }).run).toBeUndefined()
  })

  it('台账页的月份筛选选项按数据现算，展示走中文格式', () => {
    const spec = SPECS['/orgs/handover']
    const month = (spec.table.filters ?? []).find((item) => item.key === 'month')
    expect(typeof month?.options).toBe('function')
    expect(typeof month?.format).toBe('function')
    const options = (month!.options as (rows: unknown[]) => string[])([{ at: '2026-12-03T05:00:00Z' }])
    expect(options).toEqual(['2026-12'])
  })

  it('规格页支持按数据现算的筛选项，并把筛选态交给表格', () => {
    const page = read('src/views/SpecPage.vue')
    expect(page).toContain('function filterOptions(filter')
    expect(page).toContain('typeof filter?.values === ')
    expect(page).toContain("filter: (key: string, value: string) => {")
  })

  /**
   * 台账上「时间范围」与「月份」能同时给，取同时满足的部分；
   * 而点侧栏月份会清掉其余筛选。这层关系不在界面上写，只能靠反复试出来。
   */
  it('台账写明筛选之间是可以并存还是要互相顶掉', () => {
    const spec = SPECS['/orgs/handover']
    expect(spec.filterNote).toContain('可以同时给')
    expect(spec.filterNote).toContain('取同时满足的部分')
    expect(spec.filterNote).toContain('「按月汇总」')
    // 说明里点名的位置必须真存在：侧栏卡片与月份下拉都在这一页。
    expect((spec.side?.([], {} as never) ?? []).some((item) => item.title === '按月汇总')).toBe(true)
    expect((spec.table.filters ?? []).some((item) => item.key === 'month')).toBe(true)
    expect(read('src/views/SpecPage.vue')).toContain('v-if="spec.filterNote"')
  })

  it('两个以上筛选的页面必须交代条件关系，不能让人靠试', () => {
    for (const [path, spec] of Object.entries(SPECS)) {
      if ((spec.table.filters?.length ?? 0) < 2) continue
      expect(spec.filterNote, `${path} 有两个以上筛选，却没有说明它们怎么一起生效`).toBeTruthy()
    }
  })

  /**
   * 列表里的账号编号只露前八位：整段三十六位既占宽又没人能用它查东西，
   * 但截断必须在页头写明，不能让人以为账号真的只有八位。
   */
  it('账号编号只露前八位，并在页头写明是截断的', () => {
    for (const path of ['/orgs/members', '/orgs/member']) {
      const spec = SPECS[path]
      const column = spec.table.columns.find((item) => item.label === '账号编号')
      expect(column, `${path} 缺账号编号列`).toBeTruthy()
      expect(column?.width).toBe('96px')
      expect(typeof column?.format).toBe('function')
      expect(column?.format?.({ user_id: '515574e9-a8ff-4263-8687-e265970849fb', id: '515574e9-a8ff-4263-8687-e265970849fb' })).toBe('515574e9')
      expect(spec.desc).toContain('前八位')
    }
  })

  it('账号编号截断保留原值与缺值口径', () => {
    expect(shortAccountId('515574e9-a8ff-4263-8687-e265970849fb')).toBe('515574e9')
    expect(shortAccountId('short')).toBe('short')
    expect(shortAccountId('   ')).toBe('—')
    expect(shortAccountId(undefined)).toBe('—')
  })
})

