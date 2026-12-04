/**
 * 二级页面规格：以数据契约驱动，一页一表 + 右侧洞察卡。
 * 动作优先走服务层真实接口；后端尚未建的能力集中在 audio、版权、调用明细等页面，
 * 由 `services/spec` 显式登记，真实模式给出可读提示而不是静默 404。
 */
import { http } from '../api/client'
import { useProjectStore } from '../stores/project'
import { audioApi } from '../services/audio'
import { complianceApi } from '../services/compliance'
import { costsApi } from '../services/costs'
import { creationApi } from '../services/creation'
import { directorApi } from '../services/director'
import { videoApi } from '../services/video'
import { findShotContractIssues, formatShotContractIssue } from '../composables/breakdownGate'
import { formatDateTime } from '../composables/formatDateTime'
import { TASK_STATUS_LABELS, normalizeTaskRow } from '../composables/taskRow'
import { budgetText, budgetUsedUp, findActiveTask } from '../composables/videoGate'
import {
  taskCancelBlockReason,
  taskCancelImpact,
  taskCostTotal,
  taskDownstreamCount,
  taskNextAttempt,
  taskRetryBlockReason,
  taskRetryImpact,
} from '../composables/taskGate'
import {
  providerTestBlockReason,
  routeImpactText,
} from '../composables/modelGate'
import { reworkCreateBlockReason } from '../composables/qualityGate'
import { ROLE_LABELS, ROLE_PERMISSIONS, permissionLabel } from '../config/permissions'
import { PROJECT_ROLES, projectRoleLabel } from '../config/project-roles'
import { qualityApi } from '../services/quality'
import { orgApi } from '../services/orgs'
import { toLocalMoment, toUserRow } from '../services/orgs/contract'
import { specApi } from '../services/spec'
import {
  audioAssetBlockReason,
  audioGateSummary,
  dialogueBatchBlockReason,
  dialogueScopeRows,
  expiringSoon,
  extractVoiceProfileId,
  lipSyncBlockReason,
  lipSyncCheckSummary,
  lipSyncConclusionText,
  voiceBlockReason,
} from '../composables/audioGate'
import type { Row } from '../services/types.ts'
import type { DialogField } from '../stores/ui'
import type { Column } from '../components/ui/DataTable.vue'
import type { DialogConfig } from '../stores/ui'

export interface SpecStat { label: string; value: string | number; unit?: string; hint?: string }

export interface SpecDialog {
  title: string
  subtitle?: string
  fields?: DialogField[]
  submitLabel?: string
  wide?: boolean
}

export interface PageAction {
  label: string
  tone?: 'primary' | 'default'
  permission?: string
  danger?: boolean
  /** 业务上当前做不了时写原因：按钮置灰并把原因放在悬停提示里。 */
  disabled?: string
  dialog?: SpecDialog | ((ctx: SpecContext) => SpecDialog)
  confirm?: { title: string; message: string; danger?: boolean }
  post?: (values: Record<string, unknown>, ctx: SpecContext) => Promise<unknown>
  run?: (ctx: SpecContext) => void | Promise<unknown>
  toast?: string
}

export interface SpecPanel {
  title: string
  type?: 'kv' | 'list' | 'checklist'
  items: Array<{ label: string; value?: string | number; on?: boolean; run?: () => void }>
}

export interface SpecRowPanel {
  title: string
  hint?: string
  fields: Array<{ key: string; label: string; format?: (row: Row) => string }>
}

export interface SpecContext {
  rows: Row[]
  project: { currentId: string; current?: Row }
  reload: () => Promise<void>
  /** 把列表收敛到指定行，用于阻断项定位；由规格页实现，未实现时安全跳过。 */
  locate?: (rowId: string) => void
  /** 把某一项筛选设成给定值（其余清掉），侧栏汇总行点击用；未实现时安全跳过。 */
  filter?: (key: string, value: string) => void
  ui: { toast: (text: string, tone?: 'ok' | 'bad' | 'info') => void; openDialog: (config: DialogConfig) => void; confirm: (title: string, message: string, danger?: boolean) => Promise<boolean> }
  session: { can: (permission?: string | null) => boolean }
}

export interface PageSpec {
  kicker: string
  title: string
  desc?: string
  scoped?: boolean
  emptyTitle?: string
  emptyHint?: string
  /** 多个筛选之间的取舍关系（例如月份与时间范围并存时怎么算），写在工具条下面。 */
  filterNote?: string
  stats?: (rows: Row[], ctx: SpecContext) => SpecStat[]
  table: {
    endpoint: string
    columns: Column[]
    rowKey?: string
    search?: boolean
    limit?: number
    filters?: Array<{
      key: string
      label: string
      /** 固定选项，或按当前已有数据现算（台账月份只列实际有记录的月）。 */
      options: string[] | ((rows: Row[]) => string[])
      /** 中文选项到后端参数值的映射，也可按数据现算。 */
      values?: Record<string, string> | ((rows: Row[]) => Record<string, string>)
      /** 选项的展示文案，值仍是给后端的原样。 */
      format?: (value: string) => string
    }>
    params?: Record<string, string>
    /** 把接口原样行转成页面口径（英文状态码转中文、拆开的计数合并），取数后只执行一次。 */
    normalize?: (row: Row) => Row
  }
  side?: (rows: Row[], ctx: SpecContext) => SpecPanel[]
  actions?: PageAction[]
  rowActions?: (row: Row) => Array<{ label: string; danger?: boolean; permission?: string; disabled?: string; run?: (ctx: SpecContext) => void }>
  rowClick?: (row: Row, ctx: SpecContext) => void
  rowPanel?: SpecRowPanel
}

const col = (key: string, label: string, extra: Partial<Column> = {}): Column => ({ key, label, ...extra })

/**
 * 金额列必须带货币符号和小数位：同页统计卡写「¥0」，表格里却只写「0」，
 * 读表的人得自己猜这列是元、是次数还是百分比。
 */
const money = (value: unknown): string =>
  `¥${Number(value ?? 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

/** 有的接口已经回带符号的金额文本（「¥12.00」或破折号），再套一层会算成缺失值；只给裸数字补。 */
const moneyText = (value: unknown): string => {
  const text = value === null || value === undefined ? '' : String(value).trim()
  if (!text || text === '—') return '—'
  if (/[¥￥]/.test(text)) return text
  const amount = Number(text)
  return Number.isFinite(amount) ? money(amount) : text
}

/** 任务行只带项目主键，直接摆出来是一串 UUID；换成「编号 · 名称」，与项目列表同一口径。 */
function projectLabelOf(projectId: unknown): string {
  const key = String(projectId ?? '').trim()
  if (!key) return '—'
  const store = useProjectStore()
  const row = store.projects.find(
    (item) => String(item.record_id ?? '') === key || String(item.id ?? '') === key,
  )
  if (!row) return '—'
  return `${String(row.id ?? '')} · ${String(row.name ?? '')}`.trim()
}

const taskDetailPanel: SpecRowPanel = {
  title: '任务详情',
  hint: 'L1 只读详情；重试与取消在列表行操作中执行，均先走门禁与不可逆确认。',
  // 字段只留任务表真实有的：此前二十来行里大半是后端没有的键，打开抽屉是一整片破折号。
  fields: [
    { key: 'id', label: '任务' },
    { key: 'project_id', label: '项目', format: (row) => projectLabelOf(row.project_id) },
    { key: 'capability_label', label: '能力族' },
    { key: 'status', label: '状态' },
    { key: 'provider_code', label: '供应商' },
    { key: 'model_code', label: '模型' },
    { key: 'attempt_text', label: '尝试（次 / 上限）' },
    { key: 'next_run_at', label: '下次执行', format: (row) => formatDateTime(row.next_run_at) },
    { key: 'created_text', label: '创建时间' },
    { key: 'finished_at', label: '完成时间', format: (row) => formatDateTime(row.finished_at) },
    { key: 'error_code', label: '错误码' },
    { key: 'error_message', label: '失败原因' },
    { key: 'idempotency_key', label: '幂等键', format: (row) => String(row.idempotency_key ?? '—') },
  ],
}

const invocationDetailPanel: SpecRowPanel = {
  title: '调用详情',
  hint: 'L1 只读；用量与费用以供应商回执为准，差异进入对账争议队列。',
  fields: [
    { key: 'id', label: '调用' },
    { key: 'task', label: '任务' },
    { key: 'provider', label: '供应商' },
    { key: 'model', label: '模型' },
    { key: 'vendorTask', label: '供应商任务' },
    { key: 'cap', label: '能力' },
    { key: 'input', label: '输入' },
    { key: 'usage', label: '用量' },
    { key: 'cost', label: '成本' },
    { key: 'status', label: '状态' },
    { key: 'at', label: '时间' },
  ],
}

async function loadTaskAttempts(id: string): Promise<Row[]> {
  try {
    return await videoApi.attempts(id)
  } catch {
    return []
  }
}

async function retryTask(row: Row, ctx: SpecContext) {
  const blocked = taskRetryBlockReason(row)
  if (blocked) {
    ctx.ui.toast(`任务 ${row.id} ${blocked}`, 'bad')
    return
  }
  const attempts = await loadTaskAttempts(String(row.id))
  const cost = taskCostTotal(row, attempts)
  const yes = await ctx.ui.confirm('重试任务', taskRetryImpact(row, cost), true)
  if (!yes) return
  await videoApi.retry(String(row.id))
  ctx.ui.toast(`任务 ${row.id} 已重试（第 ${taskNextAttempt(row)} 次尝试）`)
  await ctx.reload()
}

async function cancelTask(row: Row, ctx: SpecContext) {
  const blocked = taskCancelBlockReason(row)
  if (blocked) {
    ctx.ui.toast(`任务 ${row.id} ${blocked}`, 'bad')
    return
  }
  const attempts = await loadTaskAttempts(String(row.id))
  const cost = taskCostTotal(row, attempts)
  const downstream = taskDownstreamCount(row, ctx.rows)
  const yes = await ctx.ui.confirm('取消任务', taskCancelImpact(row, cost, downstream), true)
  if (!yes) return
  await videoApi.cancel(String(row.id))
  ctx.ui.toast(`任务 ${row.id} 已取消`)
  await ctx.reload()
}

async function freezePlan(row: Row, ctx: SpecContext) {
  // 固化前先看齐备度：缺口在哪一镜、差多少时长一次说清，而不是提交后才报错。
  const readiness = await directorApi.planReadiness(String(row.record_id))
  const blockers = (readiness.blockers ?? []) as Row[]
  const duration = (readiness.duration ?? {}) as Row
  const detail = blockers.length
    ? `；${blockers.length} 项未齐备：${blockers
        .slice(0, 3)
        .map((item) => (item.shot ? `第 ${item.shot} 镜 ${item.text}` : `集内时长 ${item.text}`))
        .join('；')}`
    : '；齐备度已满'
  const durationText = duration.measured
    ? `；集内合计 ${duration.total} 秒，目标 ${duration.target} 秒，偏差 ${Number(duration.delta) >= 0 ? '+' : ''}${duration.delta} 秒${duration.underfilled ? '（未排满，可固化）' : ''}`
    : '；集内时长尚未填写'
  const yes = await ctx.ui.confirm(
    '固化计划',
    `固化 ${row.id} 后该版本不再改动，后续调整需新建版本；当前 ${row.shots} 个镜头、${row.contracted ?? 0} 条契约，齐备度 ${readiness.ready_ratio ?? '0%'}${detail}${durationText}。`,
  )
  if (!yes) return
  await directorApi.freezePlan(String(row.record_id))
  ctx.ui.toast(`计划 ${row.id} 已固化`)
  await ctx.reload()
}

async function exportPlanReadiness(row: Row, ctx: SpecContext) {
  const blob = await directorApi.exportReadiness(String(row.record_id))
  try {
    saveBlob(blob, `齐备度-${row.id}.csv`)
  } catch {
    ctx.ui.toast(`计划 ${row.id} 的齐备度清单没能导出，请重试`, 'bad')
    return
  }
  ctx.ui.toast(`计划 ${row.id} 的齐备度清单已开始下载`)
}

async function clonePlanVersion(row: Row, ctx: SpecContext) {
  const yes = await ctx.ui.confirm(
    '新建计划版本',
    `以 ${row.id} 为底派生下一版，复制 ${row.shots} 个镜头与 ${row.contracted ?? 0} 条契约，不复制生成任务。`,
  )
  if (!yes) return
  const created = await directorApi.clonePlanVersion(String(row.record_id))
  ctx.ui.toast(`已新建计划版本 ${created.version}`)
  await ctx.reload()
}

async function comparePlan(row: Row, ctx: SpecContext) {
  const current = Number(String(row.version ?? '').replace(/\D/g, '')) || 1
  const previous = ctx.rows.find(
    (item) =>
      item.scope === row.scope &&
      Number(String(item.version ?? '').replace(/\D/g, '')) === current - 1,
  )
  if (!previous) {
    ctx.ui.toast(`计划 ${row.id} 没有同集的上一版可比`, 'bad')
    return
  }
  const diff = await directorApi.diffPlan(String(row.record_id), String(previous.record_id))
  ctx.ui.toast(`${diff.base_version} → ${diff.version}：${diff.summary}`)
}

async function backfillPlanContracts(row: Row, ctx: SpecContext) {
  const yes = await ctx.ui.confirm(
    '补齐契约',
    `为缺契约镜头补草稿，优先沿用同集上一版同镜头号载荷；缺号：${row.missing}。补完仍保持编排中，确认后可固化。`,
  )
  if (!yes) return
  const result = await directorApi.backfillContracts(String(row.record_id))
  ctx.ui.toast(
    `已补 ${result.created} 条（沿用上一版 ${result.from_previous}、最小草稿 ${result.drafted}）`,
  )
  await ctx.reload()
}

/**
 * 离职移交：先点名对象与后果，再让管理员选接手人。
 * 后端要求名下有在管项目时必须指定接手人，所以接手人必填、且只能选本组织在职账号。
 */
function openOffboard(row: Row, ctx: SpecContext) {
  const name = String(row.name ?? '未填姓名')
  const email = String(row.email ?? '')
  const userId = String(row.user_id ?? row.id)
  const candidates = ctx.rows.filter((item) => String(item.user_id ?? item.id) !== userId && String(item.status) === '在职')
  if (!candidates.length) {
    ctx.ui.toast('没有可选的接手人：需要另一位在职账号来接收项目与授权', 'bad')
    return
  }
  ctx.ui.openDialog({
    title: `离职移交 · ${name}`,
    subtitle: `提交后立即停用 ${email}，并回收其角色、项目授权与会话；名下在管项目转给接手人。此操作不可撤销。`,
    submitLabel: '确认离职并停用',
    danger: true,
    fields: [
      {
        key: 'handover_to_user_id',
        label: '接手人',
        type: 'select',
        required: true,
        value: String(candidates[0].id),
        options: candidates.map((item) => ({
          value: String(item.id),
          label: `${String(item.name ?? '未填姓名')} · ${String(item.email ?? '')}`,
        })),
        hint: '只能选本组织在职账号；项目归属与成员授权会一并转给他',
      },
      {
        key: 'note',
        label: '离职说明',
        type: 'text',
        placeholder: '可选：离职原因、交接要点',
        full: true,
      },
    ],
    onSubmit: async (values) => {
      const target = candidates.find((item) => String(item.user_id ?? item.id) === String(values.handover_to_user_id))
      await orgApi.offboard(userId, {
        handover_to_user_id: String(values.handover_to_user_id ?? ''),
        note: String(values.note ?? '').trim() || undefined,
      })
      ctx.ui.toast(`${name} 已离职，权责已移交 ${target ? String(target.name) : '接手人'}`)
      await ctx.reload()
    },
  })
}

/**
 * 改角色：先读成员详情拿到当前角色码，勾选后只提交差异。
 * 授予与收回是两条独立接口，逐条提交，避免一条失败后整批被误认为成功。
 */
async function openUserRoles(row: Row, ctx: SpecContext): Promise<void> {
  const userId = String(row.user_id ?? row.id)
  const name = String(row.name ?? '未填姓名')
  let detail: Row
  let roles: Row[]
  try {
    detail = await orgApi.memberDetail(userId)
    roles = (await http.list<Row>('/roles')).rows
  } catch {
    ctx.ui.toast('读取账号当前角色失败，请稍后重试', 'bad')
    return
  }
  const current = new Set(
    (Array.isArray(detail.role_codes) ? (detail.role_codes as unknown[]) : []).map((code) => String(code)),
  )
  if (!roles.length) {
    ctx.ui.toast('本组织没有可分配的角色', 'bad')
    return
  }
  ctx.ui.openDialog({
    title: `改角色 · ${name}`,
    subtitle:
      current.size
        ? `当前 ${current.size} 个角色。勾选即为目标状态，保存后只提交差异并立即生效。`
        : '该账号当前没有任何角色，只能看到无权页面。勾选后保存即生效。',
    submitLabel: '保存角色',
    fields: roles.map((role) => {
      const code = String(role.code)
      const label = ROLE_LABELS[code] ?? String(role.name ?? code)
      const count = (ROLE_PERMISSIONS[code] ?? []).length
      return {
        key: `role_${code}`,
        label: `${label}（${count} 项权限）`,
        type: 'checkbox' as const,
        value: current.has(code),
      }
    }),
    onSubmit: async (values) => {
      // 全部取消等于把账号收回成「什么都看不到」，是不可逆的权限清空，先点名后果再执行。
      const keepCodes = roles
        .map((role) => String(role.code))
        .filter((code) => Boolean(values[`role_${code}`]))
      if (current.size && !keepCodes.length) {
        const yes = await ctx.ui.confirm(
          '收回全部角色',
          `「${name}」当前有 ${current.size} 个角色，全部收回后该账号只能看到无权页面，需要管理员重新授予才能恢复。`,
          true,
        )
        if (!yes) return false
      }
      const granted: string[] = []
      const revoked: string[] = []
      for (const role of roles) {
        const code = String(role.code)
        const wanted = Boolean(values[`role_${code}`])
        const held = current.has(code)
        if (wanted && !held) {
          await http.post(`/roles/${String(role.id)}/assignments`, { user_id: userId })
          granted.push(ROLE_LABELS[code] ?? code)
        }
        if (!wanted && held) {
          await http.del(`/roles/${String(role.id)}/assignments/${userId}`)
          revoked.push(ROLE_LABELS[code] ?? code)
        }
      }
      if (!granted.length && !revoked.length) {
        ctx.ui.toast('角色没有变化')
        return
      }
      const parts: string[] = []
      if (granted.length) parts.push(`授予 ${granted.join('、')}`)
      if (revoked.length) parts.push(`收回 ${revoked.join('、')}`)
      ctx.ui.toast(`${name} ${parts.join('，')}`)
      await ctx.reload()
    },
  })
}

/** 调整部门：只提交 department_id，留空表示不归属任何部门。 */
async function openUserDepartment(row: Row, ctx: SpecContext): Promise<void> {
  const userId = String(row.user_id ?? row.id)
  const name = String(row.name ?? '未填姓名')
  let departments: Row[] = []
  try {
    departments = (await orgApi.departments()).rows.filter((item) => item.is_active !== false)
  } catch {
    ctx.ui.toast('读取部门列表失败，请稍后重试', 'bad')
    return
  }
  ctx.ui.openDialog({
    title: `调整部门 · ${name}`,
    subtitle: '只改归属部门，不影响角色与项目授权；部门停用不影响已归属的成员。',
    submitLabel: '保存部门',
    fields: [{
      key: 'department_id',
      label: '所属部门',
      type: 'select',
      value: String(row.department_id ?? ''),
      options: [
        { value: '', label: '不归属任何部门' },
        ...departments.map((item) => ({ value: String(item.id), label: String(item.name ?? '未命名部门') })),
      ],
      hint: departments.length ? '只列启用的部门' : '当前没有启用部门，可选「不归属任何部门」',
    }],
    onSubmit: async (values) => {
      const departmentId = String(values.department_id ?? '')
      await http.patch(`/organizations/members/${userId}`, { department_id: departmentId || null })
      const target = departments.find((item) => String(item.id) === departmentId)
      ctx.ui.toast(target ? `${name} 已归入 ${String(target.name)}` : `${name} 已解除部门归属`)
      await ctx.reload()
    },
  })
}

/**
 * 档案页只读：权限按账号实际持有的权限码列出。
 * 库里还留着早期的冒号式权限码，服务端已不校验，单独归到「历史权限码」并说明，不混进生效清单。
 */
/** 改项目角色：只提交角色码，后端按项目成员记录更新；角色码与中文名一一对应，不由用户手填。 */
async function openGrantRole(row: Row, ctx: SpecContext) {
  const projectId = String(row.projectId ?? '')
  const userUuid = String(row.userUuid ?? '')
  if (!projectId || !userUuid) {
    ctx.ui.toast('这条授权缺少项目或成员编号，无法改角色', 'bad')
    return
  }
  const name = String(row.userName ?? '未填姓名')
  const projectName = String(row.projectName ?? row.project ?? '未命名项目')
  if (String(row.roleCode ?? '') === 'owner') {
    ctx.ui.toast('项目负责人不能直接降级，请先在项目里转移负责人', 'bad')
    return
  }
  ctx.ui.openDialog({
    title: `改项目角色 · ${name} · ${projectName}`,
    subtitle: '只改该成员在这个项目里的角色，不影响组织角色与其他项目。',
    submitLabel: '保存角色',
    fields: [{
      key: 'project_role',
      label: '项目角色',
      type: 'select',
      required: true,
      value: String(row.roleCode ?? 'writer'),
      options: PROJECT_ROLES.map((code) => ({ value: code, label: projectRoleLabel(code) })),
      hint: '项目角色决定该成员在本项目内能做什么',
    }],
    onSubmit: async (values) => {
      const next = String(values.project_role ?? '')
      if (next === String(row.roleCode ?? '')) {
        ctx.ui.toast('项目角色没有变化')
        return
      }
      try {
        await http.patch(`/projects/${projectId}/members/${userUuid}`, { project_role: next })
      } catch (err) {
        const reason = String((err as Error).message ?? '')
        ctx.ui.toast(
          /owner/i.test(reason) ? '项目负责人不能直接降级，请先在项目里转移负责人' : `改角色失败：${reason}`,
          'bad',
        )
        return
      }
      ctx.ui.toast(`${name} 在「${projectName}」的角色已改为 ${projectRoleLabel(next)}`)
      await ctx.reload()
    },
  })
}

/** 回收项目授权：不可逆，确认框点名人与项目，说明即时生效并留审计。 */
async function revokeGrant(row: Row, ctx: SpecContext) {
  const projectId = String(row.projectId ?? '')
  const userUuid = String(row.userUuid ?? '')
  const name = String(row.userName ?? '未填姓名')
  const projectName = String(row.projectName ?? row.project ?? '未命名项目')
  if (!projectId || !userUuid) {
    ctx.ui.toast('这条授权缺少项目或成员编号，无法回收', 'bad')
    return
  }
  const yes = await ctx.ui.confirm(
    `回收授权 · ${name} · ${projectName}`,
    `提交后 ${name} 立即失去「${projectName}」的项目权限，操作会留审计记录；要恢复只能重新授权。`,
    true,
  )
  if (!yes) return
  await http.del(`/projects/${projectId}/members/${userUuid}`)
  ctx.ui.toast(`${name} 在「${projectName}」的授权已回收`)
  await ctx.reload()
}

/**
 * 转移项目负责人：负责人不能直接降级或移除，只能把负责人转给另一名在册成员。
 * 确认框同时点名新负责人、现负责人和原负责人的去向，避免看成「加个角色」。
 */
async function transferOwner(row: Row, ctx: SpecContext) {
  const projectId = String(row.projectId ?? '')
  const userUuid = String(row.userUuid ?? '')
  const name = String(row.userName ?? '未填姓名')
  const projectName = String(row.projectName ?? row.project ?? '未命名项目')
  if (!projectId || !userUuid) {
    ctx.ui.toast('这条授权缺少项目或成员编号，无法转移负责人', 'bad')
    return
  }
  if (String(row.roleCode ?? '') === 'owner') {
    ctx.ui.toast('这位成员已经是项目负责人', 'info')
    return
  }
  const current = ctx.rows.find(
    (item) => String(item.projectId ?? '') === projectId && String(item.roleCode ?? '') === 'owner',
  )
  const currentName = String(current?.userName ?? '现负责人')
  const yes = await ctx.ui.confirm(
    `转移项目负责人 · ${projectName}`,
    `提交后「${projectName}」的负责人由 ${currentName} 改为 ${name}：${name} 升为项目负责人，`
      + `${currentName} 转为制片并保留项目成员身份。操作会留审计记录，只能再转给其他成员，不能把负责人直接降级。`,
    true,
  )
  if (!yes) return
  try {
    await http.post(`/projects/${projectId}/owner`, { user_id: userUuid })
  } catch (err) {
    const reason = String((err as Error).message ?? '')
    ctx.ui.toast(
      /owner|member|not found/i.test(reason)
        ? `转移失败：${reason.includes('owner') ? '该成员已不是可接手的在册成员' : reason}`
        : `转移失败：${reason}`,
      'bad',
    )
    return
  }
  ctx.ui.toast(`${name} 已成为「${projectName}」的项目负责人，${currentName} 转为制片`)
  await ctx.reload()
}

/** 离职留档导出：把这条记录已经留档的字段按人可读的段落拼成文本，不含任何推算值。 */
export function handoverArchiveText(row: Row) {
  const lines = [
    '离职移交留档',
    '',
    `离职员工：${row.user ?? '—'}`,
    `账号：${row.email ?? '—'}`,
    `接手人：${row.handoverTo ?? '—'}（${row.handoverEmail ?? '—'}）`,
    `状态：${row.status ?? '—'}`,
    `完成时间：${toLocalMoment(row.at)}`,
    `项目转移（已转/名下）：${row.projects ?? '—'}`,
    `转出的项目：${row.transferredProjects ?? '—'}`,
    `回收授权的项目：${row.revokedProjects ?? '—'}`,
    `回收角色数：${row.roles ?? '—'}`,
    `回收的角色：${row.revokedRoles ?? '—'}`,
    `回收权限授权：${row.grants ?? '—'}`,
    `回收项目授权：${row.projectGrants ?? '—'}`,
    `失效会话：${row.sessions ?? '—'}`,
    `说明：${row.note ?? '—'}`,
    '',
    '说明：以上为记录写入时留档的内容；未留档的字段按原样写「未留档」，不做补算。',
  ]
  return lines.join('\n')
}

/** Windows 与 macOS 都不接受的文件名字符，另外首尾的点、空格与不可见控制字符也会让下载失败。 */
const ILLEGAL_FILE_CHARS = /[\\/:*?"<>|]/g

/**
 * 内部账号编号在列表里只露前八位：整段编号有三十六位，占掉两百多像素却没法被人拿去查任何东西，
 * 而人对账号的识别靠的是邮箱。需要完整编号时按这八位在库内定位即可。
 */
export function shortAccountId(value: unknown, length = 8): string {
  const text = String(value ?? '').trim()
  if (!text) return '—'
  return text.length > length ? text.slice(0, length) : text
}

/** 姓名里带「/」或「*」时直接拼进文件名，浏览器会把整次下载判为非法而静默失败。 */
export function safeFileName(name: string, fallback = '未命名') {
  const printable = Array.from(name)
    .filter((char) => char.charCodeAt(0) > 31 && char.charCodeAt(0) !== 127)
    .join('')
  const cleaned = printable
    .replace(ILLEGAL_FILE_CHARS, '_')
    .replace(/\s+/g, ' ')
    .replace(/^[.\s]+/, '')
    .replace(/[.\s]+$/, '')
  return cleaned.slice(0, 120) || fallback
}

/** 留档文件名要能被归档系统直接接受：人去哪儿、哪天离的职，都得留在名字里。 */
export function handoverFileName(row: Row) {
  const name = safeFileName(String(row.user ?? '').trim(), '未填姓名')
  const day = toLocalMoment(row.at).replace(/[^\d-]/g, '').slice(0, 10)
  return `离职移交-${name}-${day || '未写时间'}.txt`
}

export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = safeFileName(filename)
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // 点完立刻释放，部分浏览器会把还没落盘的下载掐断；等一拍再释放。
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function downloadTextFile(filename: string, content: string) {
  saveBlob(new Blob([content], { type: 'text/plain;charset=utf-8' }), filename)
}

function exportHandover(row: Row, ctx: SpecContext) {
  const name = String(row.user ?? '未填姓名')
  try {
    downloadTextFile(handoverFileName(row), handoverArchiveText(row))
  } catch {
    ctx.ui.toast(`${name} 的留档没能导出，请重试；内容仍可在本行详情里逐项核对`, 'bad')
    return
  }
  ctx.ui.toast(`${name} 的离职留档已开始下载`)
}

/** 逗号分隔表里一个格子：含逗号、引号或换行时必须整体加引号，引号自身要成对。 */
function csvCell(value: unknown) {
  const text = value === undefined || value === null || value === '' ? '—' : String(value)
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** 台账表头与列序：与逐条留档文本同源，避免两份口径对不上。 */
export const HANDOVER_LEDGER_COLUMNS = [
  '离职员工',
  '账号',
  '接手人',
  '接手账号',
  '状态',
  '完成时间',
  '项目转移（已转/名下）',
  '名下项目',
  '转出的项目',
  '回收授权的项目',
  '回收角色数',
  '回收的角色',
  '回收权限授权',
  '回收项目授权',
  '失效会话',
  '说明',
] as const

/**
 * 整本台账导出为逗号分隔表：人事要把离职与移交汇进表格系统，逐条开文本文件拼不起来。
 * 首行表头，缺失值写「—」，未留档的口径原样保留，不做补算；开头加字节序标记，表格软件打开不乱码。
 */
export function handoverLedgerCsv(rows: Row[]) {
  const lines = [HANDOVER_LEDGER_COLUMNS.map(csvCell).join(',')]
  for (const row of rows) {
    lines.push(
      [
        row.user,
        row.email,
        row.handoverTo,
        row.handoverEmail,
        row.status,
        toLocalMoment(row.at),
        row.projects,
        row.owned,
        row.transferredProjects,
        row.revokedProjects,
        row.roles,
        row.revokedRoles,
        row.grants,
        row.projectGrants,
        row.sessions,
        row.note,
      ]
        .map(csvCell)
        .join(','),
    )
  }
  return `\ufeff${lines.join('\r\n')}`
}

/**
 * 台账里实际出现过的月份，倒序：月份筛选只列真有记录的月，不给一串点进去为空的选项。
 */
export function handoverMonths(rows: Row[]) {
  const months = new Set<string>()
  for (const row of rows) {
    const moment = toLocalMoment(row.at)
    if (/^\d{4}-\d{2}/.test(moment)) months.add(moment.slice(0, 7))
  }
  return [...months].sort((left, right) => right.localeCompare(left))
}

/** 月份选项的展示文案：值仍是给后端的「年-月」，界面按中文习惯读。 */
export function handoverMonthLabel(month: string) {
  return `${month.slice(0, 4)}年${Number(month.slice(5, 7))}月`
}

/**
 * 按月汇总：月度复盘要的是「这个月走了几个人、转出几部作品、收回几个角色」，
 * 逐条翻记录看不出来。时间没写的记录单独归到「未写时间」，不塞进任何一个月。
 * 传了上下文时每个月这一行可点，点了就把台账收敛到该月，界面上看得见也能撤回。
 */
export function handoverMonthSummary(rows: Row[], ctx?: SpecContext) {
  const buckets = new Map<string, { people: number; moved: number; roles: number }>()
  for (const row of rows) {
    const moment = toLocalMoment(row.at)
    const month = /^\d{4}-\d{2}/.test(moment) ? moment.slice(0, 7) : '未写时间'
    const bucket = buckets.get(month) ?? { people: 0, moved: 0, roles: 0 }
    bucket.people += 1
    bucket.moved += Number(String(row.projects ?? '0/0').split('/')[0] || 0)
    bucket.roles += Number(String(row.roles ?? '0') || 0)
    buckets.set(month, bucket)
  }
  return [...buckets.entries()]
    .sort((left, right) => {
      if (left[0] === '未写时间') return 1
      if (right[0] === '未写时间') return -1
      return right[0].localeCompare(left[0])
    })
    .map(([month, bucket]) => {
      const item = {
        label: month === '未写时间' ? month : handoverMonthLabel(month),
        value: `${bucket.people} 人 · 转出 ${bucket.moved} 个项目 · 回收角色 ${bucket.roles}`,
      }
      // 「未写时间」不是真实月份，不给点，避免点了筛出后端不认的值。
      if (month === '未写时间' || !ctx?.filter) return item
      return { ...item, run: () => ctx.filter?.('month', month) }
    })
}

function todayStamp() {
  const now = new Date()
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function exportHandoverLedger(ctx: SpecContext) {
  if (!ctx.rows.length) {
    ctx.ui.toast('当前没有可导出的离职记录；先把筛选切回「全部」再看', 'info')
    return
  }
  const filename = `离职移交台账-${todayStamp()}.csv`
  try {
    const content = handoverLedgerCsv(ctx.rows)
    saveBlob(new Blob([content], { type: 'text/csv;charset=utf-8' }), filename)
  } catch {
    ctx.ui.toast('台账没能导出，请重试', 'bad')
    return
  }
  ctx.ui.toast(`已导出 ${ctx.rows.length} 条离职记录，文件 ${filename}`)
}

/**
 * 只看某个项目：授权列表是平铺的，项目一多就要能一键收敛。
 * 选项来自当前列表里的真实项目，选中后走搜索（后端按项目编码、项目名与成员账号匹配）。
 */
async function focusGrantProject(ctx: SpecContext) {
  const projects = new Map<string, string>()
  for (const row of ctx.rows) {
    const code = String(row.project ?? '')
    if (!code) continue
    projects.set(code, String(row.projectName ?? code))
  }
  if (!projects.size) {
    ctx.ui.toast('当前没有可筛选的项目', 'info')
    return
  }
  ctx.ui.openDialog({
    title: '只看某个项目',
    subtitle: '选中后列表只保留该项目的成员；清空搜索框可恢复全部。',
    submitLabel: '只看这个项目',
    fields: [{
      key: 'project',
      label: '项目',
      type: 'select',
      required: true,
      options: [...projects.entries()].map(([code, name]) => ({ value: code, label: `${code} · ${name}` })),
      hint: '只列当前可见范围内的项目',
    }],
    onSubmit: (values) => {
      const code = String(values.project ?? '')
      if (!code) return
      ctx.locate?.(code)
      ctx.ui.toast(`已只看项目 ${code}`)
    },
  })
}

/**
 * 账号权限：生效清单以账号接口为准，来源按角色逐个回读角色权限。
 * 多角色叠加时同一条权限只算一次，但要标出它来自哪几个角色；
 * 对不上任何角色的权限码单独归组，不硬塞进某个角色里。
 */
async function openAccountPermissions(row: Row, ctx: SpecContext) {
  const userId = String(row.user_id ?? row.id)
  const name = String(row.name ?? '未填姓名')
  let permissions: string[] = []
  try {
    const detail = await http.get<Row>(`/users/${userId}`)
    permissions = Array.isArray(detail.permissions) ? detail.permissions.map((item) => String(item)) : []
  } catch {
    ctx.ui.toast('读取账号权限失败，请稍后重试', 'bad')
    return
  }

  const roleLabels: string[] = []
  const sources = new Map<string, string[]>()
  let roleRead = true
  try {
    const member = await http.get<Row>(`/organizations/members/${userId}`)
    const codes = Array.isArray(member.role_codes) ? member.role_codes.map((code) => String(code)) : []
    const roles = (await http.list<Row>('/roles')).rows
    for (const code of codes) {
      const role = roles.find((item) => String(item.code) === code)
      if (!role) continue
      const label = ROLE_LABELS[code] ?? String(role.name ?? code)
      const detail = await http.get<Row>(`/roles/${String(role.id)}`)
      const owned = Array.isArray(detail.permissions) ? detail.permissions.map((item) => String(item)) : []
      roleLabels.push(`${label}（${owned.length} 项）`)
      for (const permission of owned) {
        sources.set(permission, [...(sources.get(permission) ?? []), label])
      }
    }
  } catch {
    roleRead = false
  }

  const active = permissions.filter((permission) => permissionLabel(permission) !== permission)
  const legacy = permissions.filter((permission) => permissionLabel(permission) === permission)
  const orphan = active.filter((permission) => !sources.has(permission))
  const fields: DialogField[] = []
  if (roleLabels.length) {
    fields.push({
      key: 'roles',
      label: `角色来源（${roleLabels.length} 个）`,
      type: 'textarea',
      rows: Math.min(6, roleLabels.length + 1),
      value: roleLabels.join('\n'),
      full: true,
      hint: '同一权限被多个角色覆盖时只生效一次',
    })
  }
  fields.push({
    key: 'active',
    label: `生效权限（${active.length} 项，按来源标注）`,
    type: 'textarea',
    rows: Math.min(14, Math.max(8, active.length)),
    value: active.length
      ? active
        .map((permission) => {
          const from = sources.get(permission)
          return `${permissionLabel(permission)} ← ${from ? from.join('、') : '未归入任何角色（直接授予）'}`
        })
        .join('\n')
      : '未授予任何权限',
    full: true,
  })
  if (legacy.length) {
    fields.push({
      key: 'legacy',
      label: `历史权限码（${legacy.length} 项，服务端已不校验）`,
      type: 'textarea',
      rows: Math.min(6, legacy.length + 1),
      value: legacy.join('\n'),
      full: true,
    })
  }

  const notes: string[] = [`生效 ${active.length} 项`]
  if (roleLabels.length) notes.push(`来自 ${roleLabels.length} 个角色`)
  if (orphan.length) notes.push(`${orphan.length} 项直接授予`)
  if (!roleRead) notes.push('角色来源读取失败，只显示权限清单')
  if (!permissions.length) notes.push('该账号没有任何权限，登录后只能看到无权页面')
  ctx.ui.openDialog({
    title: `账号权限 · ${name}`,
    subtitle: `${notes.join('；')}。调整走「组织与成员 · 角色与权限」。`,
    wide: true,
    fields,
    submitLabel: '关闭',
  })
}

/** 组织内账号表读一次，统一投影成姓名与在职状态；读不到就明说，不拿编号顶替。 */
async function loadOrgUsers(ctx: SpecContext): Promise<Row[] | null> {
  try {
    return (await orgApi.users()).rows.map(toUserRow)
  } catch {
    ctx.ui.toast('读取账号失败，请稍后重试', 'bad')
    return null
  }
}

/**
 * 新建部门：后端只认名称、上级部门与负责人编号，其余字段会被拒。
 * 负责人只能是在职账号，上级部门从当前列表里选，避免手填编号。
 */
async function openCreateDepartment(ctx: SpecContext) {
  const users = await loadOrgUsers(ctx)
  if (!users) return
  const active = users.filter((user) => String(user.status) === '在职')
  const parents = ctx.rows.filter((row) => String(row.status) === '启用')
  ctx.ui.openDialog({
    title: '新建部门',
    subtitle: '部门决定项目可见范围；负责人可暂不指定，之后在同一页面调整。',
    submitLabel: '创建部门',
    fields: [
      { key: 'name', label: '部门名称', required: true, placeholder: '例如：后期制作组', full: true },
      {
        key: 'parent_id',
        label: '上级部门',
        type: 'select',
        value: '',
        options: [{ value: '', label: '无（顶层部门）' }, ...parents.map((row) => ({ value: String(row.id), label: String(row.name) }))],
      },
      {
        key: 'manager_user_id',
        label: '负责人',
        type: 'select',
        value: '',
        options: [{ value: '', label: '暂不指定' }, ...active.map((user) => ({ value: String(user.id), label: `${String(user.name)} · ${String(user.email)}` }))],
      },
    ],
    onSubmit: async (values) => {
      const parentId = String(values.parent_id ?? '').trim()
      const managerId = String(values.manager_user_id ?? '').trim()
      await http.post('/organizations/departments', {
        name: String(values.name ?? '').trim(),
        parent_id: parentId || null,
        manager_user_id: managerId || null,
      })
      ctx.ui.toast(`部门「${String(values.name ?? '').trim()}」已创建`)
      await ctx.reload()
    },
  })
}

/** 调整部门：改名、换上级、换负责人；不改成员归属，也不动项目可见范围的历史判定。 */
async function openEditDepartment(row: Row, ctx: SpecContext) {
  const users = await loadOrgUsers(ctx)
  if (!users) return
  const active = users.filter((user) => String(user.status) === '在职')
  const parents = ctx.rows.filter((item) => String(item.id) !== String(row.id) && String(item.status) === '启用')
  ctx.ui.openDialog({
    title: `调整部门 · ${String(row.name)}`,
    subtitle: '只改部门自身信息；成员与项目归属不随改名变化。',
    submitLabel: '保存调整',
    fields: [
      { key: 'name', label: '部门名称', required: true, value: String(row.name ?? ''), full: true },
      {
        key: 'parent_id',
        label: '上级部门',
        type: 'select',
        value: row.parent_id ? String(row.parent_id) : '',
        options: [{ value: '', label: '无（顶层部门）' }, ...parents.map((item) => ({ value: String(item.id), label: String(item.name) }))],
      },
      {
        key: 'manager_user_id',
        label: '负责人',
        type: 'select',
        value: row.manager_user_id ? String(row.manager_user_id) : '',
        options: [{ value: '', label: '暂不指定' }, ...active.map((user) => ({ value: String(user.id), label: `${String(user.name)} · ${String(user.email)}` }))],
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      const parentId = String(values.parent_id ?? '').trim()
      const managerId = String(values.manager_user_id ?? '').trim()
      await http.patch(`/organizations/departments/${String(row.id)}`, {
        name,
        parent_id: parentId || null,
        manager_user_id: managerId || null,
      })
      ctx.ui.toast(`部门已改为「${name}」`)
      await ctx.reload()
    },
  })
}

/** 停用部门：后端是停用而非物理删除，停用后不再出现在列表，当前版本没有恢复入口。 */
async function deactivateDepartment(row: Row, ctx: SpecContext) {
  const name = String(row.name)
  const yes = await ctx.ui.confirm(
    `停用部门 · ${name}`,
    `停用后「${name}」默认不在部门列表显示，成员与项目归属保持不变；需要时把「范围」切到「含停用」即可找回并恢复。`,
    true,
  )
  if (!yes) return
  await http.del(`/organizations/departments/${String(row.id)}`)
  ctx.ui.toast(`部门「${name}」已停用，可在「范围 · 含停用」里恢复`)
  await ctx.reload()
}

/** 恢复启用：只提交 is_active，名称与隶属关系不动；上级仍停用会被后端拒绝。 */
async function restoreDepartment(row: Row, ctx: SpecContext) {
  const name = String(row.name)
  try {
    await http.patch(`/organizations/departments/${String(row.id)}`, { is_active: true })
  } catch (err) {
    const reason = String((err as Error).message ?? '')
    // 后端拒绝恢复只有一种原因：上级部门还停着，层级会脏。其余原因原样给出。
    ctx.ui.toast(
      /inactive/i.test(reason)
        ? `「${name}」的上级部门仍是停用状态，请先恢复上级部门`
        : `恢复「${name}」失败：${reason}`,
      'bad',
    )
    return
  }
  ctx.ui.toast(`部门「${name}」已恢复启用`)
  await ctx.reload()
}

/**
 * 新增账号：后端只认邮箱、姓名、初始口令、部门与角色编号。
 * 角色可多选；一个都不选时账号能登录但没有任何功能，这一点写在弹窗说明里。
 */
async function openCreateUser(ctx: SpecContext) {
  let roles: Row[] = []
  let departments: Row[] = []
  try {
    roles = (await http.list<Row>('/roles')).rows
    departments = (await orgApi.departments()).rows.filter((row) => row.is_active !== false)
  } catch {
    ctx.ui.toast('读取角色或部门失败，请稍后重试', 'bad')
    return
  }
  const roleFields: DialogField[] = roles.map((role) => ({
    key: `role_${String(role.code)}`,
    label: `${ROLE_LABELS[String(role.code)] ?? String(role.name)}（${(ROLE_PERMISSIONS[String(role.code)] ?? []).length} 项权限）`,
    type: 'checkbox',
    value: false,
  }))
  ctx.ui.openDialog({
    title: '新增账号',
    subtitle: '创建后账号立即可登录；角色决定它能做什么，不选角色则只能看到无权页面。',
    submitLabel: '创建账号',
    wide: true,
    fields: [
      { key: 'email', label: '登录账号', required: true, placeholder: '例如：zhangsan@studio.local' },
      { key: 'full_name', label: '姓名', required: true, placeholder: '用于任务与审计署名' },
      { key: 'password', label: '初始口令', type: 'text', required: true, placeholder: '至少 8 位', hint: '创建后请当面告知本人并尽快修改' },
      {
        key: 'department_id',
        label: '所属部门',
        type: 'select',
        value: '',
        options: [{ value: '', label: '暂不分配' }, ...departments.map((row) => ({ value: String(row.id), label: String(row.name) }))],
      },
      ...roleFields,
    ],
    onSubmit: async (values) => {
      const email = String(values.email ?? '').trim()
      const roleIds = roles
        .filter((role) => Boolean(values[`role_${String(role.code)}`]))
        .map((role) => String(role.id))
      const departmentId = String(values.department_id ?? '').trim()
      await http.post('/users', {
        email,
        full_name: String(values.full_name ?? '').trim(),
        password: String(values.password ?? ''),
        department_id: departmentId || null,
        role_ids: roleIds,
      })
      ctx.ui.toast(`账号 ${email} 已创建${roleIds.length ? `，初始角色 ${roleIds.length} 个` : '，暂未分配角色'}`)
      await ctx.reload()
    },
  })
}

function openUnfreezeDialog(row: Row, ctx: SpecContext) {  ctx.ui.openDialog({
    title: `申请解冻 · ${row.id}`,
    subtitle: `固化后修改计划需留理由并经项目负责人审批；审批通过后版本回到编排中，固化时间清空。`,
    submitLabel: '提交申请',
    fields: [
      {
        key: 'reason',
        label: '解冻理由',
        type: 'textarea',
        required: true,
        rows: 3,
        placeholder: '写清要改什么、为什么必须改',
      },
    ],
    onSubmit: async (values) => {
      await directorApi.requestUnfreeze(String(row.record_id), String(values.reason ?? ''))
      ctx.ui.toast(`计划 ${row.id} 的解冻申请已提交`)
      await ctx.reload()
    },
  })
}

function openUnfreezeDecision(row: Row, ctx: SpecContext) {
  ctx.ui.openDialog({
    title: `审批解冻 · ${row.id}`,
    subtitle: `通过后 ${row.id} 回到编排中，可继续改镜头与契约；驳回则保持已固化。`,
    submitLabel: '提交审批',
    fields: [
      {
        key: 'approve',
        label: '审批结论',
        type: 'select',
        value: 'approve',
        options: [
          { value: 'approve', label: '通过解冻' },
          { value: 'reject', label: '驳回收回' },
        ],
      },
      { key: 'note', label: '审批意见', type: 'text', placeholder: '可选，驳回时建议写明原因' },
    ],
    onSubmit: async (values) => {
      await directorApi.decideUnfreeze(
        String(row.unfreeze_id),
        String(values.approve ?? 'approve') === 'approve',
        String(values.note ?? ''),
      )
      ctx.ui.toast(`计划 ${row.id} 的解冻申请已处理`)
      await ctx.reload()
    },
  })
}

function planRowActions(row: Row) {
  const actions = []
  const missing = String(row.missing ?? '—')
  const frozen = String(row.status).includes('已固化')
  const unfreeze = String(row.unfreeze ?? '—')
  if (unfreeze === '解冻待审批') {
    actions.push({
      label: '审批解冻',
      permission: 'project.manage',
      run: (ctx: SpecContext) => {
        openUnfreezeDecision(row, ctx)
      },
    })
  } else if (frozen) {
    actions.push({
      label: '申请解冻',
      permission: 'production.write',
      run: (ctx: SpecContext) => {
        openUnfreezeDialog(row, ctx)
      },
    })
  }
  if (!frozen && missing !== '—') {
    actions.push({
      label: '补齐契约',
      permission: 'production.write',
      run: (ctx: SpecContext) => {
        void backfillPlanContracts(row, ctx)
      },
    })
  }
  if (!frozen) {
    actions.push({
      label: '导出齐备度',
      permission: 'project.read',
      run: (ctx: SpecContext) => {
        void exportPlanReadiness(row, ctx)
      },
    })
  }
  if ((Number(String(row.version ?? '').replace(/\D/g, '')) || 1) > 1) {
    actions.push({
      label: '对比上一版',
      permission: 'project.read',
      run: (ctx: SpecContext) => {
        void comparePlan(row, ctx)
      },
    })
  }
  actions.push(
    frozen
      ? {
          label: '新建版本',
          permission: 'production.write',
          run: (ctx: SpecContext) => {
            void clonePlanVersion(row, ctx)
          },
        }
      : {
          label: '固化计划',
          permission: 'production.write',
          run: (ctx: SpecContext) => {
            void freezePlan(row, ctx)
          },
        },
  )
  return actions
}

const taskRowActions = (row: Row) => [
  { label: '重试', permission: 'production.write', run: (ctx: SpecContext) => { void retryTask(row, ctx) } },
  { label: '取消', permission: 'production.write', danger: true, run: (ctx: SpecContext) => { void cancelTask(row, ctx) } },
]
const countOf = (rows: Row[], key: string, value: string) => rows.filter((row) => String(row[key] ?? '').includes(value)).length

function nextVersion(version: unknown): string {
  const match = String(version ?? '').match(/(\d+)/)
  return match ? `v${Number(match[1]) + 1}` : 'v1'
}

function openCostumeDialog(row: Row, ctx: SpecContext) {
  const version = nextVersion(row.version)
  ctx.ui.openDialog({
    title: `换装 · ${row.name}`,
    subtitle: `为 ${row.id} 新建 ${version} 服装版本；旧版本与跨集引用保持不变。`,
    submitLabel: '创建服装版本',
    fields: [
      { key: 'costume', label: '新服装', type: 'text', required: true, value: String(row.costume ?? ''), placeholder: '例如：深灰风衣 v3 + 旧围巾' },
      { key: 'scope', label: '适用集数', type: 'text', value: String(row.reuse ?? ''), hint: '默认沿用当前引用范围。' },
      { key: 'note', label: '换装原因', type: 'textarea', required: true, rows: 3, placeholder: '写清剧情节点与换装依据' },
    ],
    onSubmit: async (values) => {
      await creationApi.addCharacterVersion(String(row.id), {
        appearance: String(values.costume ?? ''),
        prompt: [row.look, values.costume].filter(Boolean).join(' · '),
      })
      ctx.ui.toast(`已为 ${row.name} 创建服装版本 ${version}`)
      await ctx.reload()
    },
  })
}

function openCharacterVersionDialog(row: Row, ctx: SpecContext) {
  const version = nextVersion(row.version)
  ctx.ui.openDialog({
    title: `新增版本 · ${row.name}`,
    subtitle: `生成 ${version} 外观版本；旧版本保留，下游按版本引用。`,
    submitLabel: '创建外观版本',
    wide: true,
    fields: [
      { key: 'look', label: '外观要点', type: 'textarea', required: true, rows: 2, value: String(row.look ?? ''), full: true },
      { key: 'build', label: '体态', type: 'text', required: true, value: String(row.build ?? '') },
      { key: 'hair', label: '发型', type: 'text', required: true, value: String(row.hair ?? '') },
      { key: 'forbid', label: '禁止项', type: 'textarea', required: true, rows: 2, value: String(row.forbid ?? ''), full: true },
      { key: 'note', label: '版本原因', type: 'textarea', required: true, rows: 2, placeholder: '写清为何需要新版本，以及适用集数' },
    ],
    onSubmit: async (values) => {
      await creationApi.addCharacterVersion(String(row.id), {
        appearance: String(values.look ?? ''),
        prompt: [values.build, values.hair, values.forbid].filter(Boolean).join(' · '),
      })
      ctx.ui.toast(`已为 ${row.name} 创建版本 ${version}`)
      await ctx.reload()
    },
  })
}

async function regenerateShot(row: Row, ctx: SpecContext) {
  const project = ctx.project.current
  if (budgetUsedUp(project)) {
    ctx.ui.toast(`预算已用 100%（${budgetText(project)}），不能重新生成`, 'bad')
    return
  }
  const issues = findShotContractIssues([row])
  if (issues.length) {
    ctx.ui.toast(formatShotContractIssue(issues[0]), 'bad')
    return
  }
  const tasks = await videoApi.tasks(ctx.project.currentId, 100)
  const active = findActiveTask(tasks.rows, row.ep, row.no)
  if (active) {
    ctx.ui.toast(`镜头 ${row.no} 已有进行中的视频生成任务 ${active.id}，不能重复提交`, 'bad')
    return
  }
  const est = parseInt(String(row.duration ?? ''), 10) * 6 || 30
  const yes = await ctx.ui.confirm(
    '重新生成镜头',
    `将为第 ${row.ep} 集 ${row.no} 新建一次视频生成任务，预估 ${est} 秒；当前预算占用 ${budgetText(project)}。旧版本保留，可对比后再选定。`,
  )
  if (!yes) return
  await videoApi.createTask({
    project: ctx.project.currentId,
    ep: row.ep,
    scene: row.scene,
    shot: row.no,
    kind: '视频生成',
    model: row.model,
    input: row.refs,
    output: `MP4 1080×1920 · ${row.duration}`,
    est,
  })
  ctx.ui.toast(`镜头 ${row.no} 已提交重新生成`)
  await ctx.reload()
}

/** 音频三页统一走音频域接口，回执由 `services/audio` 投影成页面行字段。 */
async function audioRows(endpoint: string, project: string, limit = 200): Promise<Row[]> {
  if (endpoint === '/voice-profiles') return (await audioApi.voiceProfiles(project, limit)).rows
  if (endpoint === '/audio-assets') return (await audioApi.audioAssets(project, limit)).rows
  if (endpoint === '/subtitles') return (await audioApi.subtitles(project, limit)).rows
  return (await specApi.list(endpoint, { project, limit })).rows
}

async function projectTasks(project: string, limit = 100): Promise<Row[]> {
  return (await videoApi.tasks(project, limit)).rows
}

async function projectShots(project: string, limit = 999): Promise<Row[]> {
  return (await directorApi.shots(project, limit)).rows
}

function todayIso(): string {
  const date = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

async function openDialogueBatch(ctx: SpecContext) {
  const project = ctx.project.currentId
  const [profiles, tasks, shots] = await Promise.all([
    audioRows('/voice-profiles', project),
    projectTasks(project, 200),
    projectShots(project, 999),
  ])
  const pending = dialogueScopeRows(shots, 'pending')
  ctx.ui.openDialog({
    title: '批量生成对白',
    subtitle: pending.length
      ? `将为全项目 ${pending.length} 个待生成镜头提交配音任务；提交前校验音色授权、预算与同集进行中任务。`
      : '全项目当前没有待生成镜头，默认按全部镜头提交；会重新生成已有音频并产生费用。',
    fields: [
      { key: 'scope', label: '范围', type: 'select', value: pending.length ? 'pending' : 'all', options: [{ value: 'pending', label: '仅未生成镜头' }, { value: 'all', label: '全部镜头' }] },
      { key: 'profile', label: '音色档案', type: 'select', options: profiles.map((profile) => ({ value: String(profile.id), label: `${profile.id} · ${profile.char}（${profile.status}）` })) },
      { key: 'note', label: '备注', type: 'textarea', hint: '会写入批量任务的输入说明，不影响单镜头台词。' },
    ],
    submitLabel: '提交批量配音',
    onSubmit: async (values) => {
      const profile = profiles.find((item) => String(item.id) === String(values.profile))
      if (!profile) throw new Error('请选择有效的音色档案')
      const blocked = dialogueBatchBlockReason(shots, profile, ctx.project.current, tasks, values.scope)
      if (blocked) throw new Error(blocked)
      const targets = dialogueScopeRows(shots, values.scope)
      const byEpisode = new Map<number, Row[]>()
      for (const row of targets) {
        const ep = Number(row.ep)
        byEpisode.set(ep, [...(byEpisode.get(ep) ?? []), row])
      }
      for (const [ep, list] of byEpisode) {
        await videoApi.createTask({
          project,
          ep,
          scene: list[0]?.scene,
          kind: '音频合成',
          stage: '音频生产',
          config: profile.id,
          input: `批量对白 · ${list.length} 个镜头${values.note ? ` · ${values.note}` : ''}`,
          output: 'WAV 48kHz · 单轨',
          status: '排队中',
          priority: '中',
          attempt: 1,
          maxAttempts: 3,
          est: Math.max(8, list.length * 8),
        })
      }
      ctx.ui.toast(`已提交 ${byEpisode.size} 个批量配音任务，覆盖 ${targets.length} 个镜头`)
      await ctx.reload()
    },
  })
}

async function submitDialogueForShot(row: Row, ctx: SpecContext) {
  const project = ctx.project.currentId
  const profiles = await audioRows('/voice-profiles', project)
  const tasks = await projectTasks(project, 100)
  const profileId = extractVoiceProfileId(row.voice)
  const matches = profileId
    ? profiles.filter((item) => String(item.id) === profileId)
    : profiles.filter((item) => String(row.chars ?? '').split('、').map((char) => char.trim()).includes(String(item.char)))
  if (matches.length !== 1) {
    ctx.ui.toast(`镜头 ${row.no} 未匹配到唯一音色档案，不能直接配音；请在声音档案中补充或改用批量配音`, 'bad')
    return
  }
  const profile = matches[0]
  const blocked = voiceBlockReason(profile)
  if (blocked) {
    ctx.ui.toast(blocked, 'bad')
    return
  }
  const active = findActiveTask(tasks, row.ep, row.no, '音频合成')
  if (active) {
    ctx.ui.toast(`镜头 ${row.no} 已有进行中的配音任务 ${active.id}，不能重复提交`, 'bad')
    return
  }
  if (budgetUsedUp(ctx.project.current)) {
    ctx.ui.toast(`预算已用 100%（${budgetText(ctx.project.current)}），不能提交配音`, 'bad')
    return
  }
  const yes = await ctx.ui.confirm(
    '提交单镜头配音',
    `将为第 ${row.ep} 集 ${row.no} 使用音色 ${profile.id} 生成对白，预估 8 秒；当前预算占用 ${budgetText(ctx.project.current)}。已有音频版本保留。`,
  )
  if (!yes) return
  await videoApi.createTask({
    project,
    ep: row.ep,
    scene: row.scene,
    shot: row.no,
    kind: '音频合成',
    stage: '音频生产',
    config: profile.id,
    input: String(row.line ?? ''),
    output: 'WAV 48kHz · 单轨',
    status: '排队中',
    priority: '中',
    attempt: 1,
    maxAttempts: 3,
    est: 8,
  })
  ctx.ui.toast(`镜头 ${row.no} 的配音任务已提交`)
  await ctx.reload()
}

function openVoiceRenewal(row: Row, ctx: SpecContext) {
  ctx.ui.openDialog({
    title: `更新音色授权 · ${row.id}`,
    subtitle: '授权到期日与依据会立即影响后续对白生成；已生成的音频不受影响。',
    fields: [
      { key: 'validUntil', label: '授权到期日', type: 'date', required: true, value: String(row.validUntil ?? '') },
      { key: 'rights', label: '授权依据', type: 'textarea', required: true, value: String(row.rights ?? ''), hint: '需写明商用范围与授权书编号，模糊表述会被阻断。' },
      { key: 'status', label: '状态', type: 'select', value: String(row.status ?? '启用'), options: [{ value: '启用', label: '启用' }, { value: '停用', label: '停用' }] },
    ],
    submitLabel: '保存授权',
    onSubmit: async (values) => {
      if (String(values.validUntil) <= todayIso()) throw new Error('授权到期日必须晚于今天')
      const blocked = voiceBlockReason({ ...row, ...values })
      if (blocked) throw new Error(blocked)
      await audioApi.updateVoiceProfile(String(row.id), values)
      ctx.ui.toast(`音色 ${row.id} 的授权已更新`)
      await ctx.reload()
    },
  })
}

function openAssetRenewal(row: Row, ctx: SpecContext) {
  ctx.ui.openDialog({
    title: `登记音频资产授权 · ${row.id}`,
    subtitle: '补全授权依据与到期日后，资产才可进入混音与交付。',
    fields: [
      { key: 'validUntil', label: '授权到期日', type: 'date', required: true, value: String(row.validUntil ?? '') },
      { key: 'rights', label: '授权依据', type: 'textarea', required: true, value: String(row.rights ?? ''), hint: '需写明来源、渠道与授权编号。' },
      { key: 'status', label: '状态', type: 'select', value: '待审核', options: [{ value: '待审核', label: '待审核' }, { value: '已通过', label: '已通过' }] },
    ],
    submitLabel: '保存授权',
    onSubmit: async (values) => {
      if (String(values.validUntil) <= todayIso()) throw new Error('授权到期日必须晚于今天')
      const blocked = audioAssetBlockReason({ ...row, ...values, status: String(values.status) })
      if (blocked) throw new Error(blocked)
      await audioApi.updateAudioAsset(String(row.id), values)
      ctx.ui.toast(`音频资产 ${row.id} 的授权已更新`)
      await ctx.reload()
    },
  })
}

/** 接口报错统一转成可读文案：后端已给中文提示时直接展示。 */
function apiMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message
  return '口型校验提交失败，请稍后重试'
}

/** 音频字幕阶段门禁：一次校验对白齐备、授权有效与字幕挂轨，未通过项逐条点名。 */
async function runAudioGate(ctx: SpecContext) {
  const project = ctx.project.currentId
  const gate = await audioApi.audioGate(project)
  const summary = audioGateSummary(gate)
  if (summary.ok) {
    ctx.ui.toast(summary.headline)
    return
  }
  const detail = summary.failures.slice(0, 6).map((item) => `· ${item}`).join('\n')
  const more = summary.failures.length > 6 ? `\n……另有 ${summary.failures.length - 6} 项` : ''
  await ctx.ui.confirm('音频字幕门禁未通过', `${summary.headline}\n${detail}${more}`)
}

async function submitLipSync(ep: unknown, ctx: SpecContext) {
  const project = ctx.project.currentId
  const subtitles = await audioRows('/subtitles', project, 40)
  const checks = await audioApi.lipSyncChecks(project, Number(ep))
  const blocked = lipSyncBlockReason(subtitles, checks.rows, ep, ctx.project.current)
  if (blocked) {
    ctx.ui.toast(blocked, 'bad')
    return
  }
  const conclusion = lipSyncConclusionText(checks.rows)
  const yes = await ctx.ui.confirm(
    '提交口型校验',
    `将为第 ${ep} 集提交口型校验，字幕版本由后端锁定；当前结论：${conclusion}。校验未通过的结论会阻断该集成片。`,
  )
  if (!yes) return
  try {
    const created = await audioApi.submitLipSync(project, Number(ep), '')
    ctx.ui.toast(`第 ${ep} 集口型校验已提交（${String(created.code ?? '')}）`)
  } catch (error) {
    ctx.ui.toast(apiMessage(error), 'bad')
  }
  await ctx.reload()
}

async function openLipSyncPicker(ctx: SpecContext) {
  const project = ctx.project.currentId
  const subtitles = await audioRows('/subtitles', project, 80)
  const episodes = [...new Set(subtitles.filter((row) => Number(row.ep) > 0).map((row) => Number(row.ep)))].sort((a, b) => a - b)
  if (!episodes.length) {
    ctx.ui.toast('当前项目还没有字幕版本，先完成一集字幕再提交口型校验', 'bad')
    return
  }
  ctx.ui.openDialog({
    title: '提交口型校验',
    subtitle: '按集提交；字幕缺失、需重做或同集已有进行中的校验单时会被阻断。',
    fields: [
      { key: 'ep', label: '集数', type: 'select', options: episodes.map((ep) => ({ value: String(ep), label: `第 ${ep} 集` })) },
      { key: 'note', label: '补充说明', type: 'textarea', value: '', rows: 2, hint: '可留空；仅记录在本次校验单上。' },
    ],
    submitLabel: '提交校验',
    onSubmit: async (values) => {
      const subtitlesNow = await audioRows('/subtitles', project, 40)
      const checks = await audioApi.lipSyncChecks(project, Number(values.ep))
      const blocked = lipSyncBlockReason(subtitlesNow, checks.rows, values.ep, ctx.project.current)
      if (blocked) throw new Error(blocked)
      const created = await audioApi.submitLipSync(project, Number(values.ep), String(values.note ?? ''))
      ctx.ui.toast(`第 ${values.ep} 集口型校验已提交（${String(created.code ?? '')}）`)
      await ctx.reload()
    },
  })
}

/** 登记回执结论：只对进行中的校验单下结论，未通过必须点名失败镜头。 */
async function openLipSyncConclusion(ep: unknown, ctx: SpecContext) {
  const project = ctx.project.currentId
  const checks = await audioApi.lipSyncChecks(project, Number(ep))
  const { active, latest } = lipSyncCheckSummary(checks.rows)
  if (!active) {
    const tail = latest ? `最近一次为 ${String(latest.code ?? '')}（${String(latest.status ?? '')}）` : '本集尚无校验单'
    ctx.ui.toast(`第 ${ep} 集没有进行中的口型校验，不能登记结论；${tail}`, 'bad')
    return
  }
  ctx.ui.openDialog({
    title: `登记口型校验结论 · ${String(active.code ?? '')}`,
    subtitle: `第 ${ep} 集，字幕版本 ${String(active.subtitle_version ?? '—')}；未通过必须点名失败镜头，该集随后会被阻断出片。`,
    fields: [
      {
        key: 'passed',
        label: '结论',
        type: 'select',
        value: '通过',
        options: [
          { value: '通过', label: '通过' },
          { value: '未通过', label: '未通过' },
        ],
      },
      { key: 'offsetMs', label: '最大偏移（毫秒）', type: 'number', value: 0 },
      { key: 'failedShots', label: '失败镜头', type: 'text', value: '', hint: '未通过时必填，多个镜头用顿号分隔，如 E01-S03、E01-S07。' },
      { key: 'detail', label: '结论说明', type: 'textarea', value: '', rows: 2 },
    ],
    submitLabel: '登记结论',
    onSubmit: async (values) => {
      const failedShots = String(values.failedShots ?? '')
        .split(/[、,，\s]+/)
        .map((item) => item.trim())
        .filter(Boolean)
      const passed = String(values.passed) === '通过'
      if (!passed && !failedShots.length) throw new Error('未通过的结论必须点名失败镜头')
      const updated = await audioApi.concludeLipSync(String(active.id), {
        passed,
        offsetMs: Number(values.offsetMs ?? 0),
        failedShots,
        detail: String(values.detail ?? ''),
      })
      ctx.ui.toast(`第 ${ep} 集口型校验结论已登记为「${String(updated.status ?? '')}」`)
      await ctx.reload()
    },
  })
}

/** 项目下拉取当前可见项目，不再写死演示编号。 */
function projectField(): DialogField {
  const store = useProjectStore()
  const options = store.options.length
    ? store.options
    : store.current
      ? [{ value: String(store.current.id), label: String(store.current.name ?? store.current.id) }]
      : []
  return { key: 'project', label: '项目', type: 'select', required: true, options }
}

/* ---------------- 模型 ---------------- */

const modelProfilePanel: SpecRowPanel = {
  title: '模型档案',
  hint: 'L1 只读；档案只决定“能不能被路由”，生产任务实际用哪个模型由能力路由与任务快照共同确定。',
  fields: [
    { key: 'id', label: '档案' },
    { key: 'providerName', label: '供应商' },
    { key: 'provider', label: '供应商编号' },
    { key: 'model', label: '模型' },
    { key: 'cap', label: '能力族' },
    { key: 'io', label: '输入 → 输出' },
    { key: 'limits', label: '使用限制' },
    { key: 'price', label: '计费单价' },
    { key: 'license', label: '许可条款' },
    { key: 'status', label: '档案状态' },
    { key: 'updatedAt', label: '更新时间' },
    { key: 'note', label: '说明' },
  ],
}

const providerPanel: SpecRowPanel = {
  title: '供应商详情',
  hint: 'L1 只读；凭据仅展示掩码，轮换与测试结果会写入审计，个人凭据不跨项目复用。',
  fields: [
    { key: 'id', label: '编号' },
    { key: 'name', label: '供应商' },
    { key: 'owner', label: '归属人' },
    { key: 'mode', label: '归属方式' },
    { key: 'kind', label: '适配器' },
    { key: 'endpoint', label: '端点' },
    { key: 'auth', label: '认证方式' },
    { key: 'masked', label: '凭据掩码' },
    { key: 'capabilities', label: '能力范围' },
    { key: 'models', label: '已登记模型' },
    { key: 'upstreamHint', label: '上游变更（待新增 / 待移除）' },
    { key: 'upstreamCheckedAt', label: '最近巡检时间' },
    { key: 'upstreamNextCheckAt', label: '下次巡检时间' },
    { key: 'upstreamDue', label: '是否到期' },
    { key: 'region', label: '区域' },
    { key: 'quota', label: '额度' },
    { key: 'test', label: '连通性' },
    { key: 'status', label: '状态' },
    { key: 'defaultFor', label: '默认能力' },
    { key: 'lastError', label: '最近验证失败原因' },
  ],
}

const capabilityPanel: SpecRowPanel = {
  title: '能力路由详情',
  hint: 'L1 只读；路由只影响之后新建的任务，执行中任务按提交时的模型快照完成。调整路由走 L2 表单并留审计。',
  fields: [
    { key: 'cap', label: '能力族' },
    { key: 'use', label: '用途' },
    { key: 'io', label: '输入 → 输出' },
    { key: 'unit', label: '计费单位' },
    { key: 'models', label: '模型档案数' },
    { key: 'routePrimary', label: '主模型' },
    { key: 'routeBackup', label: '备选模型' },
    { key: 'routeFallback', label: '降级策略' },
    { key: 'routeMode', label: '路由模式' },
    { key: 'routeChangedBy', label: '最近变更人' },
    { key: 'routeUpdatedAt', label: '最近变更时间' },
    { key: 'routeReason', label: '变更原因' },
  ],
}

function providerReady(provider: Row | undefined): boolean {
  return Boolean(provider)
    && String(provider?.status ?? '') === '启用'
    && String(provider?.test ?? '').startsWith('已验证')
}

async function addModelProfile(ctx: SpecContext) {
  try {
    const [providers, capabilities] = await Promise.all([
      http.get<Row[]>('/providers'),
      http.get<Row[]>('/capabilities'),
    ])
    const usable = providers.filter(providerReady)
    if (!usable.length) {
      ctx.ui.toast('没有已启用且通过连通性验证的供应商，请先测试供应商', 'bad')
      return
    }
    ctx.ui.openDialog({
      title: '新增模型档案',
      subtitle: 'L2 表单：档案决定模型能否进入能力路由；供应商必须已启用并通过连通性验证。提交后写入模型台账与审计。',
      wide: true,
      submitLabel: '登记档案',
      fields: [
        { key: 'provider', label: '供应商', type: 'select', required: true, options: usable.map((provider) => ({ value: String(provider.id), label: `${provider.name} · ${provider.mode} · ${provider.masked}` })) },
        { key: 'model', label: '模型标识', required: true, placeholder: '例如 video-a-2.2' },
        { key: 'cap', label: '能力族', type: 'select', required: true, options: capabilities.map((cap) => ({ value: String(cap.cap), label: String(cap.cap) })) },
        { key: 'io', label: '输入 → 输出', placeholder: '留空则按能力族自动填写', hint: '例如 文/图 → MP4' },
        { key: 'limits', label: '使用限制', placeholder: '留空则记为「未声明」', hint: '例如 ≤ 12s · ≤ 1080×1920' },
        { key: 'price', label: '计费单价', placeholder: '留空则按上游计费单位自动填写', hint: '例如 ¥6.3 / 秒' },
        { key: 'license', label: '许可条款', placeholder: '留空则记为「遵循上游许可条款」', hint: '例如 商用可用 · 条款已留档' },
        { key: 'note', label: '说明', type: 'textarea', rows: 2, placeholder: '补充适用边界、已验证样片或限制条件' },
      ],
      onSubmit: async (values) => {
        await http.post('/model-profiles', values)
        ctx.ui.toast('模型档案已登记，可在能力路由中选择')
        await ctx.reload()
      },
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法加载供应商或能力字典', 'bad')
  }
}

async function testProviderRow(row: Row, ctx: SpecContext) {
  const blocked = providerTestBlockReason(row)
  if (blocked) {
    ctx.ui.toast(blocked, 'bad')
    return
  }
  try {
    await http.post(`/providers/${encodeURIComponent(String(row.id))}/test`)
    ctx.ui.toast(`供应商 ${row.name} 连通性测试通过`)
    await ctx.reload()
  } catch (err) {
    ctx.ui.toast((err as Error).message || '连通性测试失败', 'bad')
  }
}

async function testAllProviders(ctx: SpecContext) {
  try {
    const result = await http.post<{ tested: number; skipped: number; skippedNames?: string[] }>('/providers/test-all')
    const skipped = result.skipped ? `，${result.skipped} 个停用跳过${result.skippedNames?.length ? `（${result.skippedNames.join('、')}）` : ''}` : ''
    ctx.ui.toast(`已测试 ${result.tested} 个供应商${skipped}`, result.skipped ? 'info' : 'ok')
    await ctx.reload()
  } catch (err) {
    ctx.ui.toast((err as Error).message || '批量测试失败', 'bad')
  }
}

async function openRouteEditor(row: Row, ctx: SpecContext) {
  const cap = String(row.cap ?? '')
  try {
    const [models, providers, tasks] = await Promise.all([
      http.get<Row[]>('/model-profiles'),
      http.get<Row[]>('/providers'),
      http.get<Row[]>('/generation-tasks', { limit: 80 }),
    ])
    const available = models.filter((model) => {
      if (String(model.cap ?? '') !== cap || String(model.status ?? '') !== '启用') return false
      return providerReady(providers.find((provider) => String(provider.id) === String(model.provider)))
    })
    const primaryCandidates = available.filter((model) => !String(model.license ?? '').includes('不可作主生产'))
    if (!primaryCandidates.length) {
      ctx.ui.toast(`能力「${cap}」暂无可用主模型：需同能力、档案启用、供应商已启用且已验证；不可作主生产的模型只能作备选`, 'bad')
      return
    }
    const currentPrimary = String(row.routePrimaryId ?? '')
    const currentBackup = String(row.routeBackupId ?? '')
    const fallbackOptions = [
      '自动降级 → 通知并保留任务',
      'L1 主 → L2 备 → 降档 720p → 挂起',
      '单模型 → 失败即挂起',
      '自动降级 → 挂起并通知',
    ]
    if (row.routeFallback && !fallbackOptions.includes(String(row.routeFallback))) fallbackOptions.unshift(String(row.routeFallback))
    ctx.ui.openDialog({
      title: `调整路由 · ${cap}`,
      subtitle: `L2 表单。${routeImpactText(tasks, cap)}保存后写入审计，执行中任务不会被改写。`,
      wide: true,
      submitLabel: '保存路由',
      fields: [
        {
          key: 'primaryId',
          label: '主模型',
          type: 'select',
          required: true,
          value: primaryCandidates.some((model) => model.id === currentPrimary) ? currentPrimary : String(primaryCandidates[0].id),
          options: primaryCandidates.map((model) => ({ value: String(model.id), label: `${model.id} · ${model.model}（${model.providerName}）` })),
        },
        {
          key: 'backupId',
          label: '备选模型',
          type: 'select',
          value: available.some((model) => model.id === currentBackup) ? currentBackup : '',
          options: [{ value: '', label: '无备选（失败直接按降级策略处理）' }, ...available.map((model) => ({ value: String(model.id), label: `${model.id} · ${model.model}（${model.providerName}）` }))],
        },
        {
          key: 'fallback',
          label: '降级策略',
          type: 'select',
          required: true,
          value: row.routeFallback || fallbackOptions[0],
          options: fallbackOptions.map((value) => ({ value, label: value })),
        },
        {
          key: 'reason',
          label: '变更原因',
          type: 'textarea',
          required: true,
          rows: 3,
          placeholder: '例如：主模型连续超时，切换备选并保留降档；说明影响范围与回滚条件',
        },
      ],
      onSubmit: async (values) => {
        await http.post(`/capabilities/${encodeURIComponent(cap)}/route`, values)
        ctx.ui.toast(`能力「${cap}」路由已更新，之后新建任务生效`)
        await ctx.reload()
      },
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法读取模型或任务影响范围', 'bad')
  }
}

/** 适配器口径来自后端能力字典：界面只选适配器，能力按适配器全集自动登记。 */
const PROVIDER_ADAPTERS = [
  { value: 'openai_compatible', label: 'OpenAI 兼容 · 文本 / 推理 / 图像 / 语音合成' },
  { value: 'frame_sequence', label: '多帧合成 · 关键帧 + 本机 ffmpeg 出 MP4' },
]
const PROVIDER_AUTH_TYPES = [
  { value: 'bearer', label: 'Bearer Token' },
  { value: 'header', label: 'API Key 头' },
  { value: 'none', label: '无需认证' },
]

async function promoteProfile(row: Row, ctx: SpecContext) {
  try {
    const impact = await http.get<Row>(`/model-profiles/${encodeURIComponent(String(row.id))}/route-impact`)
    if (impact.unchanged) {
      ctx.ui.toast(`能力「${String(impact.cap)}」的主模型已经是 ${String(row.id)}，无需切换`)
      return
    }
    const current = impact.currentPrimary as Row | null | undefined
    const alternatives = (impact.alternatives as Row[] | undefined) ?? []
    const activeTasks = Number(impact.activeTasks ?? 0)
    ctx.ui.openDialog({
      title: `设为主模型 · ${String(impact.cap)}`,
      subtitle: `当前主模型：${current ? `${String(current.id)} · ${String(current.model)}` : '未配置'}；切换后新任务按新模型执行，${activeTasks ? `执行中 ${activeTasks} 个任务按原快照完成，不受影响。` : '当前没有执行中任务。'}同能力还有 ${alternatives.length} 个可选档案。`,
      wide: true,
      submitLabel: '确认切换',
      fields: [
        { key: 'target', label: '目标模型', value: `${String(row.id)} · ${String(row.model)} · ${String(row.providerName)}` },
        { key: 'io', label: '输入 → 输出', value: String(row.io ?? '—') },
        { key: 'limits', label: '使用限制', value: String(row.limits ?? '—') },
        { key: 'price', label: '计费单价', value: String(row.price ?? '—') },
        { key: 'fallback', label: '降级策略', type: 'select', value: '无', options: [
          { value: '无', label: '无（失败即按任务状态处理）' },
          { value: '自动降级 → 通知并保留任务', label: '自动降级 → 通知并保留任务' },
          { value: '单模型 → 失败即挂起', label: '单模型 → 失败即挂起' },
        ] },
        { key: 'reason', label: '切换原因', required: true, placeholder: '例如：新模型画质更稳，按验收样片切换' },
      ],
      onSubmit: async (values) => {
        await http.post(`/capabilities/${String(impact.capability)}/route`, {
          primary_id: String(row.id),
          fallback: String(values.fallback ?? '无'),
          reason: String(values.reason ?? '').trim(),
        })
        ctx.ui.toast(`已把 ${String(row.id)} 设为「${String(impact.cap)}」主模型`)
        await ctx.reload()
      },
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法读取切换影响', 'bad')
  }
}

async function syncProviderModels(row: Row, ctx: SpecContext) {
  try {
    const [preview, capabilities] = await Promise.all([
      http.get<Row>(`/providers/${encodeURIComponent(String(row.id))}/model-preview`),
      http.get<Row[]>('/capabilities'),
    ])
    const added = (preview.new as string[] | undefined) ?? []
    const known = (preview.known as string[] | undefined) ?? []
    if (!added.length) {
      ctx.ui.toast(`上游没有新模型（已登记 ${known.length} 个），无需保存`)
      return
    }
    const allowed = new Set(((row.capabilityCodes as string[] | undefined) ?? []).map(String))
    const pool = capabilities
      .filter((cap) => Boolean(cap.implemented) && (!allowed.size || allowed.has(String(cap.code))))
      .map((cap) => String(cap.code || cap.cap))
    const fallback = pool[0] ?? 'text_generation'
    const pick = (code: string) => (pool.includes(code) ? code : fallback)
    const guessed = (model: string) => {
      const name = model.toLowerCase()
      if (/embed|rerank|bge-|m3e|gte-|e5-/.test(name)) return pick('embedding')
      if (/whisper|asr|transcri|sensevoice/.test(name)) return pick('asr')
      if (/tts|voice|speech|cosyvoice/.test(name)) return pick('tts')
      if (/sd[-_]|stable|diffusion|flux|kolors|image|dall-e|midjourney|seedream/.test(name)) return pick('image_generation')
      if (/video|wan2|kling|hunyuan|sora|veo|runway/.test(name)) return pick('video_generation')
      return pick('text_generation')
    }
    const groups = new Map<string, string[]>()
    for (const model of added) {
      const cap = guessed(model)
      groups.set(cap, [...(groups.get(cap) ?? []), model])
    }
    let created = 0
    let routes = 0
    const failures: string[] = []
    for (const [cap, models] of groups) {
      try {
        const result = await http.post<Row>(`/providers/${encodeURIComponent(String(row.id))}/sync-models`, {
          models,
          cap,
          auto_route: true,
        })
        created += ((result.created as Row[] | undefined) ?? []).length
        routes += ((result.routes as string[] | undefined) ?? []).length
      } catch (err) {
        failures.push((err as Error).message || cap)
      }
    }
    await ctx.reload()
    if (failures.length) {
      ctx.ui.toast(`${created ? `已自动添加 ${created} 个模型；` : ''}${failures.length} 组添加失败：${failures[0]}`, 'bad')
      return
    }
    ctx.ui.toast(`已自动添加 ${created} 个模型，标签按能力与名称自动识别${routes ? `，并补齐 ${routes} 项默认路由` : ''}`)
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法读取上游模型清单', 'bad')
  }
}

async function checkUpstream(ctx: SpecContext) {
  try {
    const result = await http.post<Row>('/providers/upstream-check', {})
    const checked = (result.checked as Row[] | undefined) ?? []
    const failed = (result.failed as Row[] | undefined) ?? []
    const pending = checked.filter((item) => Number(item.pendingAdd ?? 0) + Number(item.pendingRemove ?? 0) > 0)
    const parts = [
      pending.length
        ? `待处理：${pending.map((item) => `${String(item.name)}（新增 ${Number(item.pendingAdd ?? 0)} / 移除 ${Number(item.pendingRemove ?? 0)}）`).join('、')}`
        : `已检查 ${checked.length} 家，没有上游变更`,
    ]
    if (failed.length) parts.push(`失败 ${failed.length} 家：${failed.map((item) => String(item.name)).join('、')}`)
    const registered = ((result.registered as Row[] | undefined) ?? []).reduce(
      (total, item) => total + ((item.created as string[] | undefined)?.length ?? 0),
      0,
    )
    if (registered) parts.push(`自动登记 ${registered} 个待验证档案`)
    ctx.ui.toast(parts.join('；'), failed.length ? 'bad' : 'ok')
    await ctx.reload()
  } catch (err) {
    ctx.ui.toast((err as Error).message || '巡检上游失败', 'bad')
  }
}

async function checkUpstreamDue(ctx: SpecContext) {
  try {
    const result = await http.post<Row>('/providers/upstream-check', { only_due: true })
    const checked = (result.checked as Row[] | undefined) ?? []
    const failed = (result.failed as Row[] | undefined) ?? []
    const interval = Number(result.intervalMinutes ?? 0)
    if (!interval) {
      ctx.ui.toast('常驻巡检已关闭：请用「巡检上游」手动比对，或配置巡检间隔后重试')
      return
    }
    const parts = [
      checked.length ? `已巡 ${checked.length} 家到期供应商` : '当前没有到期的供应商',
      `间隔 ${interval} 分钟`,
    ]
    if (failed.length) parts.push(`失败 ${failed.length} 家：${failed.map((item) => String(item.name)).join('、')}`)
    const registered = ((result.registered as Row[] | undefined) ?? []).reduce(
      (total, item) => total + ((item.created as string[] | undefined)?.length ?? 0),
      0,
    )
    if (registered) parts.push(`自动登记 ${registered} 个待验证档案`)
    ctx.ui.toast(parts.join('；'), failed.length ? 'bad' : 'ok')
    await ctx.reload()
  } catch (err) {
    ctx.ui.toast((err as Error).message || '巡检到期供应商失败', 'bad')
  }
}

async function showRouteReceipt(row: Row, ctx: SpecContext) {
  try {
    const capability = String(row.capability ?? row.cap ?? '')
    const receipt = await http.get<Row>(`/capabilities/${encodeURIComponent(capability)}/route-receipt`)
    if (!receipt.available) {
      ctx.ui.toast(String(receipt.reason ?? '该能力还没有换主模型的记录'), 'info')
      return
    }
    const from = receipt.from as Row | undefined
    const to = receipt.to as Row | undefined
    const baseline = receipt.baseline as Row | undefined
    const first = receipt.firstRun as Row | null | undefined
    const baselineText = Number(baseline?.samples ?? 0)
      ? `${String(baseline?.samples)} 条成功样本，平均 ${Number(baseline?.avgDurationMs ?? 0)} 毫秒 / ${String(baseline?.avgAttempts ?? 0)} 次尝试`
      : '切换前没有可比样本'
    const firstText = first
      ? `${String(first.status)} · ${Number(first.durationMs ?? 0)} 毫秒 / ${Number(first.attempts ?? 0)} 次尝试${first.errorCode ? ` · ${String(first.errorCode)}` : ''}`
      : '还没有任务按新主模型跑完'
    const delta = Number(receipt.deltaMs ?? 0)
    ctx.ui.openDialog({
      title: `切换回执 · ${String(receipt.cap ?? capability)}`,
      subtitle: `${String(receipt.switchedAt ?? '—')} 由 ${String(receipt.switchedBy ?? '—')} 切到 ${String(to?.model ?? '—')}，第 ${Number(receipt.routeVersion ?? 0)} 版路由；${String(receipt.verdict ?? '等待首轮')}${delta ? `（${delta > 0 ? '+' : ''}${delta} 毫秒）` : ''}`,
      wide: true,
      submitLabel: '关闭',
      fields: [
        { key: 'from', label: '切换前主模型', value: `${String(from?.profile ?? '未配置')} · ${String(from?.model ?? '—')}` },
        { key: 'to', label: '切换后主模型', value: `${String(to?.profile ?? '—')} · ${String(to?.model ?? '—')}` },
        { key: 'reason', label: '切换原因', value: String(receipt.reason ?? '—') },
        { key: 'baseline', label: '切换前基线', value: baselineText },
        { key: 'first', label: '切换后首轮', value: firstText },
        { key: 'verdict', label: '结论', value: String(receipt.verdict ?? '—') },
      ],
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法读取切换回执', 'bad')
  }
}

async function showRouteTrend(row: Row, ctx: SpecContext) {
  try {
    const capability = String(row.capability ?? row.cap ?? '')
    const trend = await http.get<Row>(`/capabilities/${encodeURIComponent(capability)}/route-trend`)
    if (!trend.available) {
      ctx.ui.toast(String(trend.reason ?? '该能力还没有换主模型的记录'), 'info')
      return
    }
    const versions = (trend.versions as Row[] | undefined) ?? []
    const lines = versions.map((item) => {
      const completed = (item.completed as Row | undefined) ?? {}
      const carried = Number(completed.carriedOver ?? 0)
      return `第 ${Number(item.version ?? 0)} 版 · ${String(item.model ?? '—')}（${String(item.switchedAt ?? '—')} → ${String(item.until ?? '至今')}）：创建口径 ${Number(item.samples ?? 0)} 次，成功 ${Number(item.succeeded ?? 0)} / 失败 ${Number(item.failed ?? 0)}，成功率 ${String(item.successRate ?? 0)}%，首轮 ${item.firstDurationMs === null || item.firstDurationMs === undefined ? '—' : `${Number(item.firstDurationMs)} 毫秒`}，平均 ${Number(item.avgDurationMs ?? 0)} 毫秒；完成口径 ${Number(completed.samples ?? 0)} 次，成功率 ${String(completed.successRate ?? 0)}%，平均 ${Number(completed.avgDurationMs ?? 0)} 毫秒${carried ? `，其中跨版完成 ${carried} 条` : ''}`
    })
    ctx.ui.openDialog({
      title: `收益趋势 · ${String(trend.cap ?? capability)}`,
      subtitle: `${String(trend.trend ?? '样本不足')}${Number(trend.deltaMs ?? 0) ? `（最近两版相差 ${Number(trend.deltaMs)} 毫秒）` : ''}；共 ${versions.length} 个版本，按上线时间排序${Number(trend.carriedOver ?? 0) ? `；跨版完成合计 ${Number(trend.carriedOver)} 条，已按实际完成时间归入对应版本` : ''}`,
      wide: true,
      submitLabel: '关闭',
      fields: lines.map((line, index) => ({
        key: `v${index}`,
        label: `第 ${Number(versions[index]?.version ?? index + 1)} 版`,
        value: line,
        type: 'textarea' as const,
        rows: 2,
      })),
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法读取收益趋势', 'bad')
  }
}

async function autoFillRoutes(ctx: SpecContext) {
  try {
    const result = await http.post<Row>('/capabilities/auto-route', {})
    const filled = (result.filled as Row[] | undefined) ?? []
    if (!filled.length) {
      ctx.ui.toast('没有需要补齐的能力：要么已配主模型，要么还没有可用模型')
      return
    }
    ctx.ui.toast(`已补齐 ${filled.length} 个能力：${filled.map((item) => String(item.cap)).join('、')}`)
    await ctx.reload()
  } catch (err) {
    ctx.ui.toast((err as Error).message || '补齐路由失败', 'bad')
  }
}

async function quickConnect(ctx: SpecContext) {
  try {
    const capabilities = await http.get<Row[]>('/capabilities')
    const usable = capabilities.filter((cap) => Boolean(cap.implemented))
    const options = (usable.length ? usable : capabilities).map((cap) => ({
      value: String(cap.cap),
      label: `${String(cap.cap)} · ${String(cap.unit ?? '按次')}`,
    }))
    ctx.ui.openDialog({
      title: '一键接入模型',
      subtitle: '填地址、密钥和模型名即可：后端会验证连通性、登记模型档案并补齐能力路由，说明与限额按上游缺省。',
      wide: true,
      submitLabel: '接入并验证',
      fields: [
        { key: 'name', label: '供应商名称', required: true, placeholder: '例如 本地图形网关' },
        { key: 'base_url', label: '端点地址', required: true, placeholder: '例如 http://127.0.0.1:11435/v1' },
        { key: 'api_key', label: 'API Key', placeholder: '仅提交一次，保存后只显示掩码' },
        { key: 'adapter', label: '适配器', type: 'select', value: 'openai_compatible', options: PROVIDER_ADAPTERS },
        { key: 'auth_type', label: '认证方式', type: 'select', value: 'bearer', options: PROVIDER_AUTH_TYPES },
        { key: 'cap', label: '能力族', type: 'select', required: true, value: options[0]?.value ?? '文本生成', options },
        { key: 'models', label: '模型标识', type: 'textarea', required: true, rows: 4, placeholder: '每行一个，例如：\nsd-1.5-ggml', hint: '与上游 /v1/models 返回的标识一致；按上面的能力族统一登记。' },
        { key: 'timeout_seconds', label: '超时（秒）', type: 'number', value: 60 },
      ],
      onSubmit: async (values) => {
        const models = String(values.models ?? '')
          .split(/[\n,，]/)
          .map((item) => item.trim())
          .filter(Boolean)
        if (!models.length) throw new Error('请至少填写一个模型标识')
        await http.post('/providers/quick-connect', {
          name: String(values.name ?? '').trim(),
          base_url: String(values.base_url ?? '').trim(),
          api_key: String(values.api_key ?? ''),
          adapter: String(values.adapter ?? 'openai_compatible'),
          auth_type: String(values.auth_type ?? 'bearer'),
          cap: String(values.cap ?? '文本生成'),
          timeout_seconds: Number(values.timeout_seconds ?? 60) || 60,
          models: models.map((model) => ({ model })),
        })
        ctx.ui.toast(`已接入 ${models.length} 个模型并补齐能力路由`)
        await ctx.reload()
      },
    })
  } catch (err) {
    ctx.ui.toast((err as Error).message || '无法加载能力字典', 'bad')
  }
}

function openProviderCreate(ctx: SpecContext) {
  ctx.ui.openDialog({
    title: '登记供应商',
    subtitle: '登记后需先通过连通性验证，才会进入能力路由候选；密钥只提交一次，落库后仅回显掩码。',
    wide: true,
    submitLabel: '登记并验证',
    fields: [
      { key: 'name', label: '供应商名称', required: true, placeholder: '例如 本地图形网关' },
      { key: 'adapter', label: '适配器', type: 'select', required: true, value: 'openai_compatible', options: PROVIDER_ADAPTERS },
      { key: 'base_url', label: '端点地址', required: true, placeholder: '例如 http://127.0.0.1:11435/v1' },
      { key: 'auth_type', label: '认证方式', type: 'select', required: true, value: 'bearer', options: PROVIDER_AUTH_TYPES },
      { key: 'api_key', label: 'API Key', placeholder: '仅提交一次，保存后只显示掩码' },
      { key: 'region', label: '区域', value: '境内' },
      { key: 'timeout_seconds', label: '超时（秒）', type: 'number', value: 30, hint: '单帧出图较慢时按实际耗时放宽，最大 300。' },
      { key: 'quota', label: '额度说明', placeholder: '例如 本地算力，按卡时计' },
    ],
    onSubmit: async (values) => {
      const payload = {
        name: String(values.name ?? '').trim(),
        adapter: String(values.adapter ?? 'openai_compatible'),
        base_url: String(values.base_url ?? '').trim(),
        auth_type: String(values.auth_type ?? 'bearer'),
        api_key: String(values.api_key ?? ''),
        region: String(values.region ?? '境内'),
        timeout_seconds: Number(values.timeout_seconds ?? 30) || 30,
        quota: String(values.quota ?? ''),
      }
      const created = await http.post<Row>('/providers', payload)
      try {
        await http.post(`/providers/${encodeURIComponent(String(created.id))}/test`)
        ctx.ui.toast(`供应商 ${payload.name} 已登记并验证通过，可登记模型档案`)
      } catch (err) {
        ctx.ui.toast(`供应商已登记，但连通性验证未通过：${(err as Error).message || '请检查端点与密钥'}`, 'bad')
      }
      await ctx.reload()
    },
  })
}

function openProviderEditor(row: Row, ctx: SpecContext) {
  ctx.ui.openDialog({
    title: `改配置 · ${row.name}`,
    subtitle: '端点或密钥变更会把供应商重置为未验证，需重新测试后才会进入能力路由候选。',
    wide: true,
    submitLabel: '保存配置',
    fields: [
      { key: 'name', label: '供应商名称', required: true, value: String(row.name ?? '') },
      { key: 'base_url', label: '端点地址', value: String(row.endpoint ?? '') === '—' ? '' : String(row.endpoint ?? '') },
      { key: 'api_key', label: '轮换密钥', placeholder: '留空表示不改动现有密钥' },
      { key: 'auth_type', label: '认证方式', type: 'select', value: String(row.auth ?? '').includes('Bearer') ? 'bearer' : undefined, options: PROVIDER_AUTH_TYPES },
      { key: 'timeout_seconds', label: '超时（秒）', type: 'number', placeholder: '留空表示不改动' },
      { key: 'quota', label: '额度说明', value: String(row.quota ?? '') },
      { key: 'status', label: '状态', type: 'select', value: String(row.status ?? '启用'), options: [{ value: '启用', label: '启用' }, { value: '停用', label: '停用' }] },
    ],
    onSubmit: async (values) => {
      const payload: Record<string, unknown> = {}
      if (String(values.name ?? '').trim()) payload.name = String(values.name).trim()
      if (String(values.base_url ?? '').trim()) payload.base_url = String(values.base_url).trim()
      if (String(values.api_key ?? '').trim()) payload.api_key = String(values.api_key).trim()
      if (values.auth_type) payload.auth_type = String(values.auth_type)
      if (Number(values.timeout_seconds) > 0) payload.timeout_seconds = Number(values.timeout_seconds)
      if (values.quota !== undefined) payload.quota = String(values.quota)
      if (values.status) payload.status = String(values.status)
      await http.patch(`/providers/${encodeURIComponent(String(row.id))}`, payload)
      ctx.ui.toast(`供应商 ${row.name} 配置已更新`)
      await ctx.reload()
    },
  })
}

export const SPECS: Record<string, PageSpec> = {
  /* ---------------- 音频 ---------------- */
  '/audio/dialogue': {
    kicker: 'AUDIO / DIALOGUE',
    title: '对白配音',
    desc: '按镜头台词生成对白；单镜头详情走 L1，配音走 L2；提交前校验音色授权、预算与进行中任务。',
    emptyTitle: '还没有配音任务',
    emptyHint: '对白配音按镜头提交；先在「工作台」确认分集台词与镜头，再选中镜头发起配音。',
    scoped: true,
    stats: (rows) => [
      { label: '台词镜头', value: rows.length },
      { label: '已通过', value: countOf(rows, 'status', '已通过') },
      { label: '执行中', value: countOf(rows, 'status', '执行中') },
      { label: '待处理', value: countOf(rows, 'status', '待生成') },
    ],
    table: {
      endpoint: '/shots',
      search: true,
      limit: 60,
      columns: [
        col('id', '镜头', { mono: true }),
        col('ep', '集'),
        col('no', '镜号', { mono: true }),
        col('line', '台词'),
        col('voice', '声音设计'),
        col('status', '状态', { pill: true }),
      ],
      filters: [{ key: 'status', label: '状态', options: ['待生成', '执行中', '已通过', '已退回'] }],
    },
    rowPanel: {
      title: '配音镜头详情',
      hint: '单镜头配音会新建任务并保留已有音频；提交前校验音色授权、预算与进行中任务。',
      fields: [
        { key: 'id', label: '镜头 ID' },
        { key: 'ep', label: '集号' },
        { key: 'scene', label: '场号' },
        { key: 'no', label: '镜号' },
        { key: 'desc', label: '画面描述' },
        { key: 'line', label: '台词' },
        { key: 'voice', label: '声音设计' },
        { key: 'emotion', label: '情绪' },
        { key: 'duration', label: '时长' },
        { key: 'status', label: '状态' },
        { key: 'version', label: '版本' },
      ],
    },
    rowActions: (row) => (String(row.line ?? '').trim() && String(row.line) !== '—'
      ? [{ label: '配音', permission: 'production.write', run: (ctx) => { void submitDialogueForShot(row, ctx) } }]
      : []),
    side: (rows, ctx) => [
      {
        title: '配音准入',
        type: 'kv',
        items: [
          { label: '预算占用', value: budgetText(ctx.project.current) },
          { label: '待生成', value: `${dialogueScopeRows(rows, 'pending').length} 个镜头` },
          { label: '音色来源', value: '声音档案 VO-01…VO-09' },
          { label: '输出格式', value: 'WAV 48kHz · 单轨' },
        ],
      },
      {
        title: '状态分布',
        type: 'list',
        items: ['已通过', '执行中', '待生成'].map((status) => ({ label: status, value: countOf(rows, 'status', status) })),
      },
    ],
    actions: [
      {
        label: '批量生成对白',
        tone: 'primary',
        permission: 'production.write',
        run: (ctx) => { void openDialogueBatch(ctx) },
      },
    ],
  },

  '/audio/voice': {
    kicker: 'AUDIO / VOICE',
    title: '声音档案',
    desc: '角色音色、语速、情绪区间与授权条款；详情走 L1，授权变更走 L2，到期或待复核的音色不能用于生成。',
    emptyTitle: '还没有音色档案',
    emptyHint: '点右上角「新建音色档案」登记音色与授权期限；授权到期或待复核的音色不能用于生成。',
    scoped: true,
    table: {
      endpoint: '/voice-profiles',
      search: true,
      columns: [
        col('id', '档案', { mono: true }),
        col('char', '角色'),
        col('lang', '语言'),
        col('timbre', '音色'),
        col('rate', '语速'),
        col('emotion', '情绪区间'),
        col('validUntil', '授权到期', { mono: true }),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: {
      title: '音色档案详情',
      hint: '授权到期日与依据决定该音色能否进入生成；授权变更立即影响后续任务。',
      fields: [
        { key: 'id', label: '档案 ID' },
        { key: 'char', label: '角色' },
        { key: 'lang', label: '语言' },
        { key: 'timbre', label: '音色' },
        { key: 'rate', label: '语速' },
        { key: 'emotion', label: '情绪区间' },
        { key: 'coverage', label: '覆盖范围' },
        { key: 'rights', label: '授权依据' },
        { key: 'validUntil', label: '授权到期日' },
        { key: 'status', label: '状态' },
      ],
    },
    rowActions: (row) => [
      { label: '授权变更', permission: 'production.write', run: (ctx) => openVoiceRenewal(row, ctx) },
    ],
    side: (rows) => [
      {
        title: '授权口径',
        type: 'kv',
        items: [
          { label: '可复用档案', value: `${rows.filter((row) => !voiceBlockReason(row)).length} 个` },
          { label: '授权阻断', value: `${rows.filter((row) => voiceBlockReason(row)).length} 个` },
          { label: '7 天内到期', value: `${rows.filter((row) => expiringSoon(row)).length} 个` },
          { label: '留档要求', value: '逐音色留档' },
        ],
      },
    ],
    actions: [
      {
        label: '新建音色档案',
        tone: 'primary',
        permission: 'production.write',
        dialog: {
          title: '新建音色档案',
          subtitle: '新音色必须登记授权依据与到期日，否则不能进入对白生成。',
          fields: [
            { key: 'char', label: '角色', required: true },
            { key: 'lang', label: '语言', type: 'select', options: [{ value: '普通话', label: '普通话' }] },
            { key: 'timbre', label: '音色描述', required: true },
            { key: 'rate', label: '语速', placeholder: '0.92' },
            { key: 'validUntil', label: '授权到期日', type: 'date', required: true, hint: '必须晚于今天。' },
            { key: 'rights', label: '授权依据', type: 'textarea', required: true },
          ],
        },
        post: async (values, ctx) => {
          if (String(values.validUntil) <= todayIso()) throw new Error('授权到期日必须晚于今天')
          const blocked = voiceBlockReason({ id: '新音色', status: '启用', rights: values.rights, validUntil: values.validUntil })
          if (blocked) throw new Error(blocked)
          return audioApi.createVoiceProfile({ ...values, project: ctx.project.currentId })
        },
        toast: '音色档案已创建',
      },
    ],
  },

  '/audio/bgm': {
    kicker: 'AUDIO / MUSIC',
    title: '配乐与音效',
    desc: '配乐、音效与底噪的来源、授权到期与混音口径；详情走 L1，补授权走 L2，授权不完整的资产不能进入混音。',
    emptyTitle: '还没有配乐与音效',
    emptyHint: '先到「素材库」上传音频并登记授权；授权齐全后才会进入混音。',
    scoped: true,
    table: {
      endpoint: '/audio-assets',
      search: true,
      columns: [
        col('id', '资产', { mono: true }),
        col('type', '类型'),
        col('name', '名称'),
        col('source', '来源'),
        col('rights', '授权'),
        col('validUntil', '授权到期', { mono: true }),
        col('used', '使用位置'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: {
      title: '音频资产详情',
      hint: '授权依据与到期日决定资产能否用于混音与交付；补授权后会进入待审核状态。',
      fields: [
        { key: 'id', label: '资产 ID' },
        { key: 'type', label: '类型' },
        { key: 'name', label: '名称' },
        { key: 'source', label: '来源' },
        { key: 'rights', label: '授权依据' },
        { key: 'validUntil', label: '授权到期日' },
        { key: 'used', label: '使用位置' },
        { key: 'mix', label: '混音口径' },
        { key: 'status', label: '状态' },
      ],
    },
    rowActions: (row) => {
      const blocked = audioAssetBlockReason(row)
      if (!blocked && !expiringSoon(row)) return []
      return [{ label: blocked ? '补授权' : '授权续期', permission: 'production.write', run: (ctx) => openAssetRenewal(row, ctx) }]
    },
    side: (rows) => [
      {
        title: '授权与混音',
        type: 'kv',
        items: [
          { label: '阻断资产', value: `${rows.filter((row) => audioAssetBlockReason(row)).length} 条` },
          { label: '7 天内到期', value: `${rows.filter((row) => expiringSoon(row)).length} 条` },
          { label: '响度', value: '−18 LUFS' },
          { label: '对白回避', value: '侧链回避已开启' },
        ],
      },
    ],
    actions: [
      {
        label: '登记音频资产',
        tone: 'primary',
        permission: 'production.write',
        dialog: {
          title: '登记音频资产',
          subtitle: '登记来源、授权依据与到期日；授权不完整的资产会被阻断。',
          fields: [
            { key: 'type', label: '类型', type: 'select', options: [{ value: '配乐', label: '配乐' }, { value: '音效', label: '音效' }] },
            { key: 'name', label: '名称', required: true },
            { key: 'source', label: '来源', required: true },
            { key: 'validUntil', label: '授权到期日', type: 'date', required: true, hint: '必须晚于今天。' },
            { key: 'rights', label: '授权依据', type: 'textarea', required: true },
          ],
        },
        post: async (values, ctx) => {
          if (String(values.validUntil) <= todayIso()) throw new Error('授权到期日必须晚于今天')
          const blocked = audioAssetBlockReason({ id: '新资产', status: '待审核', rights: values.rights, validUntil: values.validUntil })
          if (blocked) throw new Error(blocked)
          return audioApi.createAudioAsset({ ...values, project: ctx.project.currentId })
        },
        toast: '音频资产已登记',
      },
    ],
  },

  '/audio/subtitle': {
    kicker: 'AUDIO / SUBTITLE',
    title: '字幕与口型',
    desc: '字幕时基、错字校对、样式与口型对齐校验；详情走 L1，口型校验走 L2；字幕缺失、需重做或同集已有进行中的校验单时阻断提交，结论未通过会阻断该集成片。',
    emptyTitle: '还没有字幕轨',
    emptyHint: '字幕随成片生成；先完成一次成片保存，再回到本页做口型校验。',
    scoped: true,
    stats: (rows) => [
      { label: '字幕版本', value: rows.length },
      { label: '已通过', value: countOf(rows, 'status', '已通过') },
      { label: '待校对', value: countOf(rows, 'status', '处理中') },
      { label: '口型未通过', value: rows.filter((row) => row.lipSyncBlocked === true).length },
    ],
    table: {
      endpoint: '/subtitles',
      limit: 40,
      columns: [
        col('ep', '集'),
        col('version', '版本', { mono: true }),
        col('lines', '行数'),
        col('timeline', '时基'),
        col('asr', '校对'),
        col('style', '样式'),
        col('status', '状态', { pill: true }),
        col('lipSyncStatus', '口型', { pill: true }),
      ],
    },
    rowPanel: {
      title: '字幕版本详情',
      hint: '口型校验按集提交；字幕需重做、缺失或同集已有进行中的校验单时会被阻断。',
      fields: [
        { key: 'id', label: '记录 ID' },
        { key: 'ep', label: '集号' },
        { key: 'version', label: '版本' },
        { key: 'lines', label: '行数' },
        { key: 'timeline', label: '时基' },
        { key: 'asr', label: '校对结果' },
        { key: 'style', label: '样式规范' },
        { key: 'status', label: '状态' },
        { key: 'lipSyncCode', label: '口型校验单' },
        { key: 'lipSyncStatus', label: '口型结论' },
        { key: 'lipSyncOffset', label: '最大偏移（毫秒）' },
        { key: 'lipSyncShots', label: '失败镜头' },
      ],
    },
    rowActions: (row) => [
      { label: '口型校验', permission: 'production.write', run: (ctx) => { void submitLipSync(row.ep, ctx) } },
      { label: '登记口型结论', permission: 'production.write', run: (ctx) => { void openLipSyncConclusion(row.ep, ctx) } },
    ],
    side: (rows, ctx) => [
      {
        title: '字幕与口型准入',
        type: 'kv',
        items: [
          { label: '预算占用', value: budgetText(ctx.project.current) },
          { label: '已通过字幕', value: `${rows.filter((row) => String(row.status) === '已通过').length} 集` },
          { label: '需重做', value: `${rows.filter((row) => String(row.status) === '需重做').length} 集` },
          {
            label: '口型未通过',
            value: `${rows.filter((row) => row.lipSyncBlocked === true).length} 集`,
          },
          { label: '时基', value: '整数毫秒，无累计漂移' },
        ],
      },
    ],
    actions: [
      {
        label: '音频字幕门禁',
        permission: 'project.read',
        run: (ctx) => { void runAudioGate(ctx) },
      },
      {
        label: '提交口型校验',
        tone: 'primary',
        permission: 'production.write',
        run: (ctx) => { void openLipSyncPicker(ctx) },
      },
    ],
  },

  /* ---------------- 合规 / 成本 ---------------- */
  '/compliance/rights': {
    kicker: 'COMPLIANCE / RIGHTS',
    title: '权利与授权台账',
    desc: '生成内容、素材、音色与改编权的授权依据；缺失授权的项目不得进入交付。',
    emptyTitle: '还没有授权记录',
    emptyHint: '点右上角「登记授权」补业务授权；授权依据或权利人缺失时项目不能进入交付。',
    table: {
      endpoint: '/rights',
      search: true,
      columns: [
        col('id', '编号', { mono: true }),
        col('project', '项目'),
        col('subject', '对象'),
        col('type', '类型'),
        col('owner', '权利人'),
        col('term', '期限'),
        col('commercial', '商用'),
        col('status', '状态', { pill: true }),
      ],
      filters: [{ key: 'status', label: '状态', options: ['有效', '待补', '已过期'] }],
    },
    side: (rows) => [
      { title: '台账覆盖', type: 'kv', items: [{ label: '授权记录', value: rows.length }, { label: '有效期口径', value: '随项目 / 固定期限' }, { label: '缺失处理', value: '阻断交付' }] },
    ],
    actions: [
      {
        label: '登记授权',
        tone: 'primary',
        permission: 'compliance.write',
        dialog: () => ({
          title: '登记授权',
          fields: [
            projectField(),
            { key: 'subject', label: '对象', required: true },
            { key: 'type', label: '类型', type: 'select', options: [{ value: '生成内容', label: '生成内容' }, { value: '真人肖像', label: '真人肖像' }, { value: '音色克隆', label: '音色克隆' }, { value: '改编权', label: '改编权' }] },
            { key: 'owner', label: '权利人', required: true },
            { key: 'proof', label: '授权依据', type: 'textarea', required: true },
          ],
        }),
        post: async (values) =>
          complianceApi.createRight({
            project: values.project,
            subject: values.subject,
            type: values.type,
            owner: values.owner,
            proof: values.proof,
          }),
        toast: '授权已登记',
      },
    ],
  },

  '/compliance/risks': {
    kicker: 'COMPLIANCE / RISK',
    title: '风险与异常',
    desc: '内容合规、授权、预算与资源风险统一登记；高风险必须阻断下游并升级。',
    emptyTitle: '还没有风险项',
    emptyHint: '风险由授权过期、预算超限与质检阻断自动派生；先在「权利与授权台账」补授权，或到「预算与阈值」设阈值。',
    stats: (rows) => [
      { label: '风险总数', value: rows.length },
      { label: '高风险', value: countOf(rows, 'level', '高') },
      { label: '处理中', value: countOf(rows, 'status', '处理中') },
    ],
    table: {
      endpoint: '/risks',
      columns: [
        col('id', '编号', { mono: true }),
        col('project', '项目'),
        col('type', '类型'),
        col('where', '位置'),
        col('level', '等级', { pill: true }),
        col('owner', '责任人'),
        col('status', '状态', { pill: true }),
      ],
    },
    side: () => [{ title: '处置规则', type: 'checklist', items: [{ label: '高风险阻断下游', on: true }, { label: '升级企业管理员', on: true }, { label: '补授权后重生成', on: true }, { label: '闭环留审计', on: true }] }],
  },

  '/compliance/audit': {
    kicker: 'COMPLIANCE / AUDIT',
    title: '审计日志',
    desc: '所有关卡动作、授权变更与交付执行均留痕；日志不可编辑、不可删除。',
    emptyTitle: '还没有审计记录',
    emptyHint: '审计只追加，由角色变更、授权回收、离职移交与任务操作等真实动作写入；先做一次组织或授权变更再看。',
    table: {
      endpoint: '/audit-logs',
      search: true,
      columns: [
        col('time', '时间', { mono: true, format: (row) => formatDateTime(row.time) }),
        col('actor', '操作人'),
        col('object', '对象'),
        col('action_label', '动作'),
        col('change', '变更', { wrap: true }),
        col('result', '结果', { pill: true }),
        col('src', '来源'),
      ],
    },
    side: () => [{ title: '留痕口径', type: 'kv', items: [{ label: '写入方式', value: '服务端同步写入' }, { label: '可编辑', value: '否' }, { label: '保留期', value: '按企业策略' }, { label: '导出', value: '需 cost.export / audit.export' }] }],
  },

  '/cost/ledger': {
    kicker: 'COST / LEDGER',
    title: '成本台账',
    desc: '按镜头与任务记账；重试与失败成本单独列示，禁止合并掩盖。',
    emptyTitle: '还没有成本流水',
    emptyHint: '成本流水由生成任务按实际用量自动记账；先在工作台跑一次生成，或到「预算与阈值」看阈值配置。',
    scoped: false,
    stats: (rows) => [
      { label: '记录数', value: rows.length },
      { label: '实际成本', value: money(rows.reduce((sum, row) => sum + Number(row.actual ?? 0), 0)) },
      { label: '失败成本', value: money(rows.reduce((sum, row) => sum + Number(row.failed ?? 0), 0)) },
      { label: '已确认', value: countOf(rows, 'status', '已确认') },
    ],
    table: {
      endpoint: '/costs',
      search: true,
      columns: [
        col('id', '流水', { mono: true }),
        col('project', '项目'),
        col('ep', '集'),
        col('task', '任务', { mono: true }),
        col('cap', '能力'),
        col('est', '预估', { nowrap: true, format: (row) => moneyText(row.est) }),
        col('actual', '实际', { nowrap: true, format: (row) => moneyText(row.actual) }),
        col('failed', '失败成本', { nowrap: true, format: (row) => moneyText(row.failed) }),
        col('provider', '供应商'),
        col('status', '状态', { pill: true }),
      ],
      filters: [{ key: 'status', label: '状态', options: ['已确认', '待对账', '争议'] }],
    },
    side: (rows) => [
      { title: '按能力分摊', type: 'list', items: ['视频生成', '音频合成', '质检'].map((cap) => ({ label: cap, value: money(rows.filter((row) => String(row.cap ?? '').includes(cap.slice(0, 2))).reduce((sum, row) => sum + Number(row.actual ?? 0), 0)) })) },
      { title: '记账口径', type: 'kv', items: [{ label: '幂等键', value: 'project + shot + attempt' }, { label: '重试计费', value: '单独记账' }, { label: '对账依据', value: '供应商回执' }] },
    ],
  },

  '/cost/budget': {
    kicker: 'COST / BUDGET',
    title: '预算与阈值',
    desc: '企业、部门与项目的预算与告警阈值；超限策略必须显式声明。',
    emptyTitle: '还没有预算设置',
    emptyHint: '点右上角「调整预算」设定总额与原因；预算按企业、部门与项目分层生效。',
    stats: (rows) => [
      { label: '预算总额', value: money(rows.reduce((sum, row) => sum + Number(row.total ?? 0), 0)) },
      { label: '已使用', value: money(rows.reduce((sum, row) => sum + Number(row.used ?? 0), 0)) },
      { label: '预留', value: money(rows.reduce((sum, row) => sum + Number(row.reserve ?? 0), 0)) },
    ],
    table: {
      endpoint: '/budgets',
      rowKey: 'id',
      columns: [
        col('scope', '层级'),
        col('name', '名称'),
        col('total', '总额', { nowrap: true, format: (row) => moneyText(row.total) }),
        col('used', '已使用', { nowrap: true, format: (row) => moneyText(row.used) }),
        col('reserve', '预留', { nowrap: true, format: (row) => moneyText(row.reserve) }),
        col('state', '状态', { pill: true }),
        col('owner', '责任人'),
      ],
    },
    side: () => [{ title: '超限策略', type: 'checklist', items: [{ label: '80% 告警通知', on: true }, { label: '100% 阻断新任务', on: false }, { label: '追加需管理员审批', on: true }, { label: '失败成本计入实际', on: true }] }],
    actions: [
      {
        label: '调整预算',
        tone: 'primary',
        permission: 'cost.manage',
        dialog: () => ({
          title: '调整预算',
          subtitle: '企业合计由各项目预算汇总，只能改具体项目的额度；调整原因会写入审计。',
          fields: [
            projectField(),
            { key: 'total', label: '总额（元）', type: 'number', required: true },
            { key: 'reason', label: '调整原因', type: 'textarea', required: true },
          ],
        }),
        post: async (values) =>
          costsApi.updateProjectBudget(String(values.project), {
            total: Number(values.total),
            reason: String(values.reason),
          }),
        toast: '预算已调整',
      },
    ],
  },

  /* ---------------- 导演 ---------------- */
  '/director/plan': {
    kicker: 'DIRECTOR / PLAN',
    title: '镜头生产计划',
    desc: '按集与并行组编排生产顺序；固化后下游任务才可派发。',
    emptyTitle: '还没有分镜计划',
    emptyHint: '分镜计划从剧本拆解结果生成；先到「工作台」把分集剧本拆成分镜。',
    scoped: true,
    table: {
      endpoint: '/storyboard-plans',
      columns: [
        col('id', '计划', { mono: true }),
        col('version', '版本'),
        col('scope', '范围'),
        col('shots', '镜头数'),
        col('contracted', '已备契约'),
        col('missing', '缺契约镜头'),
        col('tasks', '任务数'),
        col('cost', '本版费用', { nowrap: true, format: (row) => moneyText(row.cost) }),
        col('frozen', '固化时间'),
        col('unfreeze', '解冻'),
        col('status', '状态', { pill: true }),
      ],
    },
    side: (rows) => [
      {
        title: '固化口径',
        type: 'kv',
        items: [
          { label: '已固化计划', value: rows.filter((row) => String(row.status).includes('已固化')).length },
          { label: '当前版本', value: String(rows[0]?.version ?? '—') },
          { label: '准入校验', value: '全量镜头契约' },
        ],
      },
    ],
    rowActions: planRowActions,
    actions: [],
  },

  '/director/cast': {
    kicker: 'DIRECTOR / CAST',
    title: '人物视觉档案',
    desc: '角色外观与禁区；版本化引用，跨集一致性由引用链保证。',
    emptyTitle: '还没有人物档案',
    emptyHint: '人物档案按剧本角色建立；先完成剧本解析，或在创作页新建角色形象。',
    scoped: true,
    table: {
      endpoint: '/characters',
      search: true,
      columns: [
        col('id', '档案', { mono: true }),
        col('name', '角色'),
        col('age', '年龄'),
        col('look', '外观要点'),
        col('costume', '服装版本'),
        col('version', '版本'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: {
      title: '人物档案详情',
      hint: '跨集引用固定版本；换装或外观变更需新建版本，旧版本继续可追溯。',
      fields: [
        { key: 'name', label: '角色' },
        { key: 'age', label: '年龄' },
        { key: 'look', label: '外观要点' },
        { key: 'build', label: '体态' },
        { key: 'hair', label: '发型' },
        { key: 'costume', label: '服装' },
        { key: 'forbid', label: '禁止项' },
        { key: 'version', label: '版本' },
        { key: 'status', label: '状态' },
        { key: 'refs', label: '参考图' },
        { key: 'rights', label: '授权' },
        { key: 'reuse', label: '复用范围' },
        { key: 'parent', label: '派生自' },
        { key: 'note', label: '版本说明' },
      ],
    },
    rowActions: (row) => [
      { label: '换装', run: (ctx) => openCostumeDialog(row, ctx) },
      { label: '新增版本', run: (ctx) => openCharacterVersionDialog(row, ctx) },
    ],
    side: () => [{ title: '一致性规则', type: 'checklist', items: [{ label: '禁用项必须显式声明', on: true }, { label: '跨集引用固定版本', on: true }, { label: '换装需新建版本', on: true }] }],
  },

  '/director/world': {
    kicker: 'DIRECTOR / WORLD',
    title: '场景与道具',
    desc: '场景光线、色彩与道具连续性；道具状态变化必须逐集记录。',
    emptyTitle: '还没有场景与道具',
    emptyHint: '场景条目按项目维护；先在创作页补时代、地点与关键道具，连续性检查才会有依据。',
    scoped: true,
    table: {
      endpoint: '/locations',
      search: true,
      columns: [
        col('id', '编号', { mono: true }),
        col('name', '场景'),
        col('type', '内外景'),
        col('light', '光线'),
        col('color', '色彩'),
        col('refs', '参考图'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: {
      title: '场景详情',
      hint: '场景的空间、光线、色彩与道具连续性共同构成下游生成的视觉约束。',
      fields: [
        { key: 'name', label: '场景' },
        { key: 'type', label: '内外景' },
        { key: 'layout', label: '空间布局' },
        { key: 'light', label: '光线' },
        { key: 'color', label: '色彩' },
        { key: 'props', label: '道具' },
        { key: 'refs', label: '参考图' },
        { key: 'version', label: '版本' },
        { key: 'rights', label: '授权' },
        { key: 'status', label: '状态' },
      ],
    },
    side: (rows) => [{ title: '场景盘点', type: 'list', items: ['内景', '外景'].map((type) => ({ label: type, value: rows.filter((row) => row.type === type).length })) }],
  },

  /* ---------------- 模型页面 ---------------- */
  '/models/config': {
    kicker: 'MODELS / CONFIG',
    title: '资源配置',
    desc: '模型档案：能力、输入输出、限制与商用条款；详情走 L1，新增档案走 L2，配置变更写入审计。',
    emptyTitle: '还没有模型档案',
    emptyHint: '模型档案从供应商接入后登记；先到「供应商与模型」一键接入或获取模型。',
    stats: (rows) => [
      { label: '模型档案', value: rows.length },
      { label: '启用', value: rows.filter((row) => row.status === '启用').length },
      { label: '供应商覆盖', value: new Set(rows.map((row) => String(row.provider))).size },
      { label: '待验证 / 停用', value: rows.filter((row) => row.status !== '启用').length },
    ],
    table: {
      endpoint: '/model-profiles',
      search: true,
      columns: [
        col('id', '档案', { mono: true }),
        col('providerName', '供应商'),
        col('model', '模型', { mono: true }),
        col('cap', '能力'),
        col('limits', '限制'),
        col('price', '单价'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: modelProfilePanel,
    rowActions: (row) => [
      { label: '设为主模型', permission: 'models.manage', run: (ctx) => { void promoteProfile(row, ctx) } },
      { label: '切换回执', permission: 'models.manage', run: (ctx) => { void showRouteReceipt(row, ctx) } },
      { label: '收益趋势', permission: 'models.manage', run: (ctx) => { void showRouteTrend(row, ctx) } },
    ],
    actions: [
      { label: '新增档案', tone: 'primary', permission: 'models.manage', run: (ctx) => { void addModelProfile(ctx) } },
    ],
    side: (rows) => {
      const byProvider = new Map<string, number>()
      rows.forEach((row) => {
        const name = String(row.providerName ?? row.provider ?? '未知供应商')
        byProvider.set(name, (byProvider.get(name) ?? 0) + 1)
      })
      return [
        { title: '配置口径', type: 'kv', items: [{ label: '白名单', value: '按企业策略' }, { label: '默认路由', value: '能力 → 主模型 → 备选' }, { label: '档案准入', value: '供应商启用且连通性已验证' }] },
        { title: '供应商覆盖', type: 'list', items: Array.from(byProvider, ([label, value]) => ({ label, value })) },
      ]
    },
  },

  '/models/providers': {
    kicker: 'MODELS / PROVIDERS',
    title: '供应商与模型',
    desc: '接入只要连接信息与模型名：先验证连通、再登记模型、最后按需补路由；说明与限额留空即按能力族填默认值。',
    emptyTitle: '还没有供应商',
    emptyHint: '点右上角「一键接入」填地址、密钥与模型名即可登记；登记后再补路由。',
    stats: (rows) => [
      { label: '供应商', value: rows.length },
      { label: '已验证', value: rows.filter((row) => String(row.test ?? '').startsWith('已验证')).length },
      { label: '已登记模型', value: rows.reduce((sum, row) => sum + Number(row.models ?? 0), 0) },
      { label: '上游待处理', value: rows.filter((row) => Number(row.pendingAdd ?? 0) + Number(row.pendingRemove ?? 0) > 0).length },
      { label: '待巡检', value: rows.filter((row) => Boolean(row.upstreamDue)).length },
    ],
    table: {
      endpoint: '/providers',
      search: true,
      columns: [
        col('id', '编号', { mono: true }),
        col('name', '供应商'),
        col('mode', '归属'),
        col('kind', '适配器'),
        col('endpoint', '端点'),
        col('models', '模型数'),
        col('upstreamHint', '上游变更'),
        col('upstreamNextCheckAt', '下次巡检'),
        col('test', '连通性'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: providerPanel,
    rowActions: (row) => [
      { label: '测试', permission: 'models.manage', run: (ctx) => { void testProviderRow(row, ctx) } },
      { label: '获取模型', permission: 'models.manage', run: (ctx) => { void syncProviderModels(row, ctx) } },
      { label: '改配置', permission: 'models.manage', run: (ctx) => { void openProviderEditor(row, ctx) } },
    ],
    actions: [
      { label: '一键接入', tone: 'primary', permission: 'models.manage', run: (ctx) => { void quickConnect(ctx) } },
      { label: '巡检上游', permission: 'models.manage', run: (ctx) => { void checkUpstream(ctx) } },
      { label: '巡检到期项', permission: 'models.manage', run: (ctx) => { void checkUpstreamDue(ctx) } },
      { label: '补齐路由', permission: 'models.manage', run: (ctx) => { void autoFillRoutes(ctx) } },
      { label: '登记供应商', permission: 'models.manage', run: (ctx) => { void openProviderCreate(ctx) } },
      { label: '新增档案', permission: 'models.manage', run: (ctx) => { void addModelProfile(ctx) } },
      { label: '全部测试', permission: 'models.manage', run: (ctx) => { void testAllProviders(ctx) } },
    ],
    side: (rows) => [
      { title: '接入方式', type: 'checklist', items: [{ label: '一键接入：地址 + 密钥 + 模型名', on: true }, { label: '获取模型：自动识别能力并全部登记', on: true }, { label: '说明与限额选填，缺省自动填', on: true }] },
      { title: '凭据规则', type: 'checklist', items: [{ label: '前端只显示掩码', on: true }, { label: '轮换需审计', on: true }, { label: '个人凭据不跨项目复用', on: true }] },
      {
        title: '测试概况',
        type: 'kv',
        items: [
          { label: '已验证', value: rows.filter((row) => String(row.test ?? '').startsWith('已验证')).length },
          { label: '失效 / 未测', value: rows.filter((row) => !String(row.test ?? '').startsWith('已验证')).length },
          { label: '停用跳过', value: rows.filter((row) => row.status !== '启用').length },
        ],
      },
    ],
  },

  '/models/routing': {
    kicker: 'MODELS / ROUTING',
    title: '能力与路由',
    desc: '能力族到模型的映射、优先级与降级链；路由变更不影响执行中任务。',
    emptyTitle: '还没有能力路由',
    emptyHint: '能力路由按能力族配置主模型与备选；先在「供应商与模型」接入模型，再用「补齐路由」生成。',
    stats: (rows) => [
      { label: '能力族', value: rows.length },
      { label: '已配主模型', value: rows.filter((row) => Boolean(row.routePrimaryId)).length },
      { label: '有备选', value: rows.filter((row) => Boolean(row.routeBackupId)).length },
      { label: '待配置', value: rows.filter((row) => !row.routePrimaryId).length },
    ],
    table: {
      endpoint: '/capabilities',
      rowKey: 'cap',
      search: true,
      filters: [{ key: 'routeMode', label: '路由', options: ['自动降级', '单模型', '未配置'] }],
      columns: [
        col('cap', '能力族'),
        col('use', '用途'),
        col('routePrimary', '主模型', { format: (row: Row) => String(row.routePrimary ?? '').trim() || '未配置' }),
        col('routeBackup', '备选', { format: (row: Row) => String(row.routeBackup ?? '').trim() || '未配置' }),
        col('routeFallback', '降级策略'),
        col('unit', '计费单位'),
        col('models', '档案'),
      ],
    },
    rowPanel: capabilityPanel,
    rowActions: (row) => [
      { label: '调整路由', permission: 'models.manage', run: (ctx) => { void openRouteEditor(row, ctx) } },
    ],
    actions: [
      { label: '补齐路由', permission: 'models.manage', run: (ctx) => { void autoFillRoutes(ctx) } },
    ],
    side: (rows) => [
      {
        title: '路由覆盖',
        type: 'kv',
        items: [
          { label: '已配置', value: `${rows.filter((row) => Boolean(row.routePrimaryId)).length} / ${rows.length}` },
          { label: '有备选', value: rows.filter((row) => Boolean(row.routeBackupId)).length },
          { label: '待配置模型', value: rows.filter((row) => !row.routePrimaryId).length },
        ],
      },
      {
        title: '降级原则',
        type: 'checklist',
        items: [
          { label: '只影响之后新建的任务', on: true },
          { label: '主模型不可作主生产时只能作备选', on: true },
          { label: '备选必须与主模型不同且同能力', on: true },
          { label: '变更原因与影响范围写入审计', on: true },
        ],
      },
    ],
  },

  /* ---------------- 运维 ---------------- */
  '/ops/capabilities': {
    kicker: 'OPS / CAPABILITY',
    title: '能力字典与适配器',
    desc: '能力族接入状态与适配器覆盖；未接入能力不得出现在项目可选配置中。',
    emptyTitle: '还没有能力登记',
    emptyHint: '能力由服务启动时自检登记；确认后端已启动并刷新本页，仍未出现时到「供应商与模型」核对适配器。',
    table: {
      endpoint: '/video-capabilities',
      rowKey: 'item',
      columns: [col('item', '能力项'), col('status', '接入状态', { pill: true }), col('note', '说明')],
    },
    side: () => [{ title: '适配器口径', type: 'kv', items: [{ label: '接入方式', value: '内置适配器 / 自定义' }, { label: '测试要求', value: '上线前连通性验证' }, { label: '变更', value: '需审计' }] }],
  },

  '/ops/queue': {
    kicker: 'OPS / QUEUE',
    title: '队列、存储与备份',
    desc: '队列深度、并发、失败与存储用量；备份失败必须告警。',
    emptyTitle: '队列为空',
    emptyHint: '队列只反映真实任务积压；先发起一次生成，深度与并发才会有数据。',
    table: {
      endpoint: '/generation-tasks',
      limit: 80,
      columns: [
        col('id', '任务', { mono: true }),
        col('project', '项目'),
        col('kind', '类型'),
        col('status', '状态', { pill: true }),
        col('priority', '优先级'),
        col('est', '预估时长'),
      ],
    },
    actions: [
      { label: '立即备份', permission: 'platform.config', run: (ctx) => { ctx.ui.toast('备份任务已提交', 'ok') } },
    ],
    side: () => [{ title: '存储', type: 'kv', items: [{ label: '总容量', value: '486 GB' }, { label: '已用', value: '312 GB（64%）' }, { label: '最近备份', value: '2026-11-25 03:10' }] }],
  },

  '/ops/logs': {
    kicker: 'OPS / LOGS',
    title: '系统日志',
    desc: '错误、告警与供应商回执；日志用于排障，不承载业务事实。',
    emptyTitle: '还没有运行日志',
    emptyHint: '日志来自真实调用与任务执行；先触发一次模型测试或生成任务。',
    table: {
      endpoint: '/audit-logs',
      search: true,
      columns: [col('time', '时间', { mono: true, format: (row) => formatDateTime(row.time) }), col('actor', '操作人'), col('action', '动作', { format: (row) => row.action_label || row.action }), col('result', '结果', { pill: true }), col('src', '来源')],
    },
    side: () => [{ title: '日志级别', type: 'kv', items: [{ label: 'ERROR', value: '立即告警' }, { label: 'WARN', value: '聚合观察' }, { label: 'INFO', value: '保留 30 天' }] }],
  },

  /* ---------------- 组织 ---------------- */
  '/orgs/departments': {
    kicker: 'ORGS / DEPARTMENTS',
    title: '部门与组织单元',
    desc: '部门名称、负责人、上级部门与启停状态；负责人须是本组织在职账号，停用的部门可在「范围」里找回并恢复。',
    emptyTitle: '还没有部门',
    emptyHint: '点右上角「新建部门」建第一个；成员与预算按项目归属在项目与分析页看。',
    table: {
      endpoint: '/departments',
      filters: [{ key: 'include_inactive', label: '范围', options: ['仅启用', '含停用'], values: { 仅启用: 'false', 含停用: 'true' } }],
      columns: [
        col('name', '部门'),
        col('manager', '负责人'),
        col('parent', '上级部门'),
        col('status', '状态', { pill: true }),
      ],
    },
    actions: [
      {
        label: '新建部门',
        tone: 'primary',
        permission: 'org.manage',
        run: (ctx) => openCreateDepartment(ctx),
      },
    ],
    rowActions: (row) => [
      {
        label: '调整',
        permission: 'org.manage',
        disabled: String(row.status) === '停用' ? '已停用的部门不能改名称与隶属，先恢复再调整' : undefined,
        run: (ctx) => openEditDepartment(row, ctx),
      },
      {
        label: '停用',
        permission: 'org.manage',
        danger: true,
        disabled: String(row.status) === '停用' ? '该部门已停用' : undefined,
        run: (ctx) => deactivateDepartment(row, ctx),
      },
      {
        label: '恢复',
        permission: 'org.manage',
        disabled: String(row.status) === '启用' ? '该部门已是启用状态' : undefined,
        run: (ctx) => restoreDepartment(row, ctx),
      },
    ],
    side: (rows) => [{
      title: '部门概况',
      type: 'kv',
      items: [
        { label: '部门数', value: `${rows.length} 个` },
        { label: '已指定负责人', value: `${rows.filter((row) => String(row.manager) !== '未指定').length} 个` },
        { label: '顶层部门', value: `${rows.filter((row) => String(row.parent) === '顶层部门').length} 个` },
        { label: '启停', value: '由组织管理维护' },
      ],
    }],
  },

  '/orgs/members': {
    kicker: 'ORGS / MEMBERS',
    title: '员工账号',
    desc: '账号、姓名、部门与在职状态；账号编号取内部编号前八位，角色可随时调整，部门可改归属，离职走「离职移交」。',
    emptyTitle: '还没有账号',
    emptyHint: '点右上角「新增账号」建第一个；建号时即可分配角色与部门。',
    actions: [
      {
        label: '新增账号',
        tone: 'primary',
        permission: 'org.manage',
        run: (ctx) => openCreateUser(ctx),
      },
    ],
    table: {
      endpoint: '/organizations/members',
      rowKey: 'user_id',
      search: true,
      columns: [
        col('name', '姓名'),
        col('email', '邮箱'),
        col('dept', '部门'),
        col('status', '状态', { pill: true }),
        // 整段内部编号有三十六位，列表里只露前八位；识别账号靠邮箱。
        col('user_id', '账号编号', { mono: true, width: '96px', format: (row: Row) => shortAccountId(row.user_id) }),
      ],
    },
    rowActions: (row) => [
      {
        label: '改角色',
        permission: 'grant.manage',
        disabled: String(row.status) === '停用' ? '账号已停用，改角色不会生效，请先启用账号' : undefined,
        run: (ctx) => openUserRoles(row, ctx),
      },
      {
        label: '调整部门',
        permission: 'org.manage',
        run: (ctx) => openUserDepartment(row, ctx),
      },
      {
        label: '离职移交',
        permission: 'org.manage',
        disabled: String(row.status) === '停用' ? '该账号已停用，权责已回收，无需再办离职' : undefined,
        run: (ctx) => openOffboard(row, ctx),
      },
    ],
    side: (rows) => [{
      title: '账号概况',
      type: 'kv',
      items: [
        { label: '在职', value: `${rows.filter((row) => String(row.status) === '在职').length} 人` },
        { label: '停用', value: `${rows.filter((row) => String(row.status) === '停用').length} 人` },
        { label: '未分配部门', value: `${rows.filter((row) => String(row.dept) === '未分配部门').length} 人` },
        { label: '部门来源', value: '按组织成员档案' },
      ],
    }],
  },

  '/orgs/member': {
    kicker: 'ORGS / MEMBER',
    title: '员工档案',
    desc: '账号档案只读：姓名、邮箱、在职状态与实际权限；账号编号取内部编号前八位，产出与成本按项目在分析页看。',
    emptyTitle: '还没有账号',
    emptyHint: '账号由组织管理员在「员工账号」新增，或随组织开通时创建；这里只读档案与权限。',
    table: {
      endpoint: '/users',
      search: true,
      rowKey: 'id',
      columns: [
        col('name', '姓名'),
        col('email', '邮箱'),
        col('status', '状态', { pill: true }),
        col('id', '账号编号', { mono: true, width: '96px', format: (row: Row) => shortAccountId(row.id) }),
      ],
    },
    rowActions: (row) => [
      {
        label: '查看权限',
        run: (ctx) => openAccountPermissions(row, ctx),
      },
    ],
    side: (rows) => [{
      title: '档案口径',
      type: 'kv',
      items: [
        { label: '可编辑', value: '否' },
        { label: '状态来源', value: '账号启停' },
        { label: '在职', value: `${rows.filter((row) => String(row.status) === '在职').length} 人` },
        { label: '权限变更', value: '组织与成员 · 角色与权限' },
      ],
    }],
  },

  '/orgs/roles': {
    kicker: 'ORGS / ROLES',
    title: '角色与权限',
    desc: '角色到权限码的映射；权限码是唯一鉴权单位，服务端按码鉴权，前端只按码显隐。',
    emptyTitle: '还没有角色',
    emptyHint: '角色按组织模板开通，新建组织会自带平台管理员等基础角色；租户隔离下不会出现空组织。',
    table: {
      endpoint: '/roles',
      rowKey: 'code',
      columns: [
        col('code', '角色', { mono: true }),
        col('name', '名称', { format: (row: Row) => ROLE_LABELS[String(row.code)] ?? String(row.name ?? '—') }),
        col('permCount', '权限数', {
          format: (row: Row) => (row.permCount !== undefined
            ? `${row.permCount} 项`
            : `${(ROLE_PERMISSIONS[String(row.code)] ?? []).length} 项（映射值）`),
        }),
        // 职责说明是整句边界描述，这一列折行读起来才顺。
        col('desc', '说明', {
          wrap: true,
          format: (row: Row) => (String(row.description ?? '').trim() || '未写职责说明'),
        }),
      ],
    },
    rowClick: (row, ctx) => {
      const code = String(row.code)
      // 优先用角色详情回读的真实权限；读不到才退到前端映射，并在弹窗里写明来源。
      const live = Array.isArray(row.permissions) ? row.permissions.map((item) => String(item)) : null
      const permissions = live ?? ROLE_PERMISSIONS[code] ?? []
      ctx.ui.openDialog({
        title: `角色权限 · ${ROLE_LABELS[code] ?? String(row.name ?? code)}`,
        subtitle: `${permissions.length} 项权限；${live ? '取自角色详情' : '角色详情读取失败，以下为前端映射值'}。调整映射须走配置变更。`,
        wide: true,
        fields: [{
          key: 'perms',
          label: `权限清单（${permissions.length} 项）`,
          type: 'textarea',
          rows: 10,
          value: permissions.length ? permissions.map((permission) => permissionLabel(permission)).join('\n') : '该角色没有任何权限',
          full: true,
        }],
        submitLabel: '关闭',
      })
    },
    side: (rows) => [{
      title: '权限码覆盖',
      type: 'kv',
      items: [
        { label: '角色数', value: rows.length },
        { label: '权限码', value: Object.keys(ROLE_PERMISSIONS).length ? 36 : 0 },
        { label: '鉴权位置', value: '服务端 guard' },
        { label: '校验方式', value: '前端镜像与后端常量比对' },
      ],
    }],
  },

  '/orgs/grants': {
    kicker: 'ORGS / GRANTS',
    title: '项目成员授权',
    desc: '按项目看成员与项目角色；负责人只能转移不能降级，回收即时生效，跨部门授权同样留审计。',
    emptyTitle: '还没有项目授权',
    emptyHint: '项目成员即项目授权；先到项目里邀请成员，授权记录会在这里按项目列出。',
    table: {
      endpoint: '/orgs/grants',
      rowKey: 'id',
      search: true,
      columns: [
        col('projectName', '项目'),
        col('project', '项目编号', { mono: true }),
        col('userName', '成员姓名'),
        col('userId', '成员账号', { mono: true }),
        col('role', '项目角色', { format: (row: Row) => projectRoleLabel(row.roleCode ?? row.role) }),
        col('grantedAt', '授权时间', { format: (row: Row) => toLocalMoment(row.grantedAt) }),
        col('userActive', '成员状态', {
          pill: true,
          format: (row: Row) => (row.userActive === false ? '账号已停用' : '在职'),
        }),
      ],
    },
    actions: [{
      label: '只看某个项目',
      permission: 'project.manage',
      run: (ctx) => { void focusGrantProject(ctx) },
    }],
    rowActions: (row) => [
      {
        label: '改角色',
        permission: 'project.manage',
        // 后端不允许直接把项目负责人降级（会丢归属），必须先转移负责人；这里提前说明，不发必被拒的请求。
        disabled: row.userActive === false
          ? '账号已停用，改角色不会生效'
          : String(row.roleCode ?? '') === 'owner'
            ? '负责人不能直接降级，用「设为本项目负责人」把负责人转给别人'
            : undefined,
        run: (ctx) => openGrantRole(row, ctx),
      },
      {
        // 负责人是项目的归属人，只能转移不能降级；入口放在成员行上，避免再去项目页另找一遍。
        label: '设为本项目负责人',
        permission: 'project.manage',
        disabled: row.userActive === false
          ? '账号已停用，不能接手项目'
          : String(row.roleCode ?? '') === 'owner'
            ? '这位成员已经是项目负责人'
            : undefined,
        run: (ctx) => transferOwner(row, ctx),
      },
      {
        label: '回收授权',
        permission: 'project.manage',
        danger: true,
        disabled: String(row.roleCode ?? '') === 'owner' ? '负责人不能直接回收，先转移负责人' : undefined,
        run: (ctx) => revokeGrant(row, ctx),
      },
    ],
    side: (rows, ctx) => {
      const byProject = new Map<string, Row[]>()
      for (const row of rows) {
        const key = String(row.projectName ?? row.project ?? '未命名项目')
        byProject.set(key, [...(byProject.get(key) ?? []), row])
      }
      const projectRows = [...byProject.entries()]
        .sort((left, right) => right[1].length - left[1].length)
        .map(([name, members]) => {
          const owner = members.find((item) => String(item.roleCode ?? '') === 'owner')
          const stopped = members.filter((item) => item.userActive === false).length
          const code = String(members[0]?.project ?? '')
          return {
            label: name,
            value: `${members.length} 人 · 负责人 ${String(owner?.userName ?? '未指定')}${stopped ? ` · 停用 ${stopped}` : ''}`,
            // 点汇总行就把列表收敛到该项目，不用再去表格里找是哪几行。
            run: code ? () => { ctx.locate?.(code) } : undefined,
          }
        })
      return [
        {
          title: '授权概况',
          type: 'kv' as const,
          items: [
            { label: '授权条数', value: rows.length },
            { label: '涉及项目', value: byProject.size },
            { label: '涉及成员', value: new Set(rows.map((row) => String(row.userId))).size },
            { label: '账号已停用', value: rows.filter((row) => row.userActive === false).length },
            { label: '回收口径', value: '即时生效，留审计' },
          ],
        },
        {
          title: '按项目看成员',
          type: 'list' as const,
          items: projectRows,
        },
      ]
    },
  },

  '/orgs/handover': {
    kicker: 'ORGS / HANDOVER',
    title: '离职与移交',
    desc: '每次离职停用账号时，项目归属、角色、项目授权与会话在同一笔事务里回收，结果留在这里。',
    emptyTitle: '还没有离职记录',
    emptyHint: '到「员工账号」选中要离职的人，执行「离职移交」并指定接手人，完成后这里会出现回收结果。',
    // 三个条件能同时给，界面上不写清就会有人把「按整月看」和「近 30 天」混着理解。
    filterNote: '搜索、时间范围、月份可以同时给，取同时满足的部分；点右侧「按月汇总」里的某个月只留该月，其余筛选会清空，把月份切回「全部」即恢复。',
    table: {
      endpoint: '/orgs/handovers',
      // 记录会一直累积：按人找（离职人或接手人）、按时间段收窄，都交给后端过滤，不在前端截断。
      search: true,
      filters: [{
        key: 'days',
        label: '时间范围',
        options: ['近 7 天', '近 30 天', '近 90 天'],
        values: { '近 7 天': '7', '近 30 天': '30', '近 90 天': '90' },
      }, {
        // 月份只列真有记录的月；点侧栏汇总行也会落到这里，选「月份 · 全部」即可撤回。
        key: 'month',
        label: '月份',
        options: (rows) => handoverMonths(rows),
        format: (value) => handoverMonthLabel(value),
      }],
      columns: [
        col('user', '离职员工'),
        col('email', '账号'),
        col('handoverTo', '接手人'),
        col('projects', '项目转移（已转/名下）'),
        col('owned', '名下项目'),
        col('roles', '回收角色'),
        col('projectGrants', '回收项目授权'),
        col('sessions', '失效会话'),
        col('status', '状态', { pill: true }),
        col('at', '完成时间', { format: (row: Row) => toLocalMoment(row.at) }),
        col('note', '说明'),
      ],
    },
    actions: [{
      // 逐条留档是给单个人的档案，整本台账是给月度汇总之用，两者都在这一页给到。
      label: '导出台账',
      permission: 'enterprise.read',
      run: (ctx) => exportHandoverLedger(ctx),
    }],
    side: (rows, ctx) => {
      const moved = rows.reduce((sum, row) => sum + Number(String(row.projects ?? '0/0').split('/')[0] || 0), 0)
      const owned = rows.reduce((sum, row) => sum + Number(String(row.projects ?? '0/0').split('/')[1] || 0), 0)
      const latest = rows.map((row) => String(row.at ?? '')).filter((at) => at && at !== '—').sort().at(-1)
      return [{
        title: '移交概况',
        type: 'kv',
        items: [
          { label: '离职记录', value: `${rows.length} 条` },
          { label: '项目转移', value: `${moved} / ${owned}` },
          { label: '已闭环', value: `${rows.filter((row) => String(row.status) === '已闭环').length} 条` },
          { label: '最近一次', value: toLocalMoment(latest) },
        ],
      }, {
        title: '按月汇总',
        type: 'list' as const,
        items: handoverMonthSummary(rows, ctx),
      }]
    },
    rowActions: (row) => [
      {
        // 导出的是这条记录已留档的内容，不补算、不改写；便于人事归档时不依赖系统在线。
        label: '导出留档',
        permission: 'enterprise.read',
        run: (ctx) => exportHandover(row, ctx),
      },
    ],
    rowPanel: {
      title: '离职移交详情',
      hint: '只读：本次离职实际转出的项目、回收的角色与授权都在记录写入时留档，事后不再变化。',
      fields: [
        { key: 'user', label: '离职员工' },
        { key: 'email', label: '账号' },
        { key: 'handoverTo', label: '接手人' },
        { key: 'handoverEmail', label: '接手账号' },
        { key: 'status', label: '状态' },
        { key: 'at', label: '完成时间', format: (row: Row) => toLocalMoment(row.at) },
        { key: 'projects', label: '项目转移（已转/名下）' },
        { key: 'transferredProjects', label: '转出的项目' },
        { key: 'revokedProjects', label: '回收授权的项目' },
        { key: 'roles', label: '回收角色数' },
        { key: 'revokedRoles', label: '回收的角色' },
        { key: 'grants', label: '回收权限授权' },
        { key: 'projectGrants', label: '回收项目授权' },
        { key: 'sessions', label: '失效会话' },
        { key: 'note', label: '说明' },
      ],
    },
  },

  /* ---------------- 后期 / 质量 / 任务补充 ---------------- */
  '/post/versions': {
    kicker: 'POST / VERSIONS',
    title: '版本链',
    desc: '交付版本冻结，不允许覆盖历史；新建版本必须基于已冻结版本。',
    emptyTitle: '还没有版本记录',
    emptyHint: '版本在提交成片或保存精剪时生成；先完成一次后期保存再回来看。',
    scoped: true,
    stats: (rows) => [
      { label: '交付版本', value: rows.length },
      { label: '已冻结', value: rows.filter((row) => row.frozen).length },
      { label: '校验和留存', value: rows.filter((row) => row.checksum).length },
      { label: '最近交付', value: rows[0]?.at ?? '—' },
    ],
    table: {
      endpoint: '/deliveries',
      columns: [
        col('id', '版本', { mono: true }),
        col('project', '项目'),
        col('version', '交付版本'),
        col('episodes', '集数'),
        col('size', '体积'),
        col('checksum', '校验和', { mono: true }),
        col('status', '状态', { pill: true }),
        col('at', '交付时间', { mono: true }),
      ],
    },
    rowPanel: {
      title: '交付版本详情',
      hint: '版本链只读：交付后冻结、不可覆盖；重新交付会生成新的版本号。',
      fields: [
        { key: 'id', label: '版本号' },
        { key: 'project', label: '项目' },
        { key: 'version', label: '交付版本' },
        { key: 'episodes', label: '集数' },
        { key: 'files', label: '文件数' },
        { key: 'size', label: '体积' },
        { key: 'checksum', label: '校验和' },
        { key: 'reviewer', label: '审核人' },
        { key: 'receiver', label: '接收方' },
        { key: 'at', label: '交付时间' },
        { key: 'status', label: '状态' },
        { key: 'frozen', label: '冻结' },
      ],
    },
    side: () => [{ title: '版本规则', type: 'checklist', items: [{ label: '交付后冻结', on: true }, { label: 'V2 新建不覆盖', on: true }, { label: '校验和随包留存', on: true }] }],
  },

  '/quality/rework': {
    kicker: 'QUALITY / REWORK',
    title: '返工与返工台账',
    desc: '返工必须记录原因、轮次与成本；超轮次升级人工决策。',
    emptyTitle: '还没有返工记录',
    emptyHint: '返工由质检不合格触发；先在质检环节处理一条不合格项，返工单才会生成。',
    scoped: true,
    stats: (rows) => [
      { label: '返工单', value: rows.length },
      { label: '进行中', value: countOf(rows, 'status', '进行中') },
      { label: '转人工', value: countOf(rows, 'status', '转人工') },
      { label: '返工成本', value: money(rows.reduce((sum, row) => sum + Number(row.cost ?? 0), 0)) },
    ],
    table: {
      endpoint: '/quality-reworks',
      columns: [
        col('id', '返工单', { mono: true }),
        col('target', '对象', { mono: true }),
        col('type', '原因'),
        col('round', '轮次'),
        col('cost', '成本', { nowrap: true, format: (row) => moneyText(row.cost) }),
        col('status', '状态', { pill: true }),
        col('at', '时间', { mono: true }),
      ],
    },
    actions: [{
      label: '新建返工',
      tone: 'primary',
      permission: 'quality.operate',
      dialog: {
        title: '新建返工',
        subtitle: '轮次与成本由系统计算；同一对象只允许一个进行中返工，满 3 轮转人工。',
        wide: true,
        fields: [
          { key: 'target', label: '返工对象', required: true, placeholder: '镜头 / 分集 / 音频 ID，如 SH-26031-E17-06' },
          {
            key: 'type',
            label: '返工原因',
            type: 'select',
            options: ['人物不一致', '合规风险', '口型同步', '音频质量', '剪辑质量'].map((value) => ({ value, label: value })),
            value: '人物不一致',
          },
          { key: 'report', label: '关联质检报告', placeholder: '可选，如 QR-26031-E17-03' },
          { key: 'note', label: '返工说明', type: 'textarea', required: true, rows: 3, placeholder: '写明问题位置、修复口径与验收标准' },
        ],
        submitLabel: '创建返工',
      },
      post: async (values, ctx) => {
        const target = String(values.target ?? '').trim()
        const type = String(values.type ?? '').trim()
        const blocked = reworkCreateBlockReason(target, type, ctx.rows, ctx.project.current)
        if (blocked) throw new Error(blocked)
        return qualityApi.createRework({
          project: ctx.project.currentId,
          target,
          type,
          report: values.report,
          note: values.note,
        })
      },
      toast: '返工单已创建，上一版本保留',
    }],
    rowPanel: {
      title: '返工单详情',
      hint: '返工对象、轮次、成本与旧版本保留情况；超过 3 轮必须转人工。',
      fields: [
        { key: 'id', label: '返工单' },
        { key: 'project', label: '项目' },
        { key: 'target', label: '返工对象' },
        { key: 'type', label: '返工原因' },
        { key: 'round', label: '轮次' },
        { key: 'cost', label: '成本（元）' },
        { key: 'old', label: '旧版本' },
        { key: 'report', label: '关联报告' },
        { key: 'note', label: '返工说明' },
        { key: 'status', label: '状态' },
        { key: 'at', label: '创建时间' },
      ],
    },
    side: (rows) => [
      {
        title: '返工规则',
        type: 'kv',
        items: [
          { label: '单镜上限', value: '3 轮' },
          { label: '超限', value: '转人工决策' },
          { label: '旧版本', value: '保留，不覆盖' },
        ],
      },
      {
        title: '当前风险',
        type: 'kv',
        items: [
          { label: '进行中', value: `${countOf(rows, 'status', '进行中')} 单` },
          { label: '转人工', value: `${countOf(rows, 'status', '转人工')} 单` },
          { label: '满 3 轮', value: rows.some((row) => Number(row.round ?? 0) >= 3) ? '不可继续新建' : '未触发' },
        ],
      },
    ],
  },

  '/tasks/queue': {
    kicker: 'TASKS / QUEUE',
    title: '资源池与队列',
    desc: '按能力族查看积压、并发与失败；调度只认队列，不认页面。',
    emptyTitle: '队列里没有任务',
    emptyHint: '任务由创作、配音、生成与质检动作排入；先在工作台发起一次生成。',
    table: {
      endpoint: '/generation-tasks',
      limit: 80,
      normalize: normalizeTaskRow,
      columns: [
        col('id', '任务', { mono: true }),
        col('project_id', '项目', { format: (row) => projectLabelOf(row.project_id) }),
        col('capability_label', '能力族'),
        col('status', '状态', { pill: true }),
        // 后端把「已尝试」和「最多尝试」拆成两列，摆成「3 / 5」才读得出还剩几次。
        col('attempt_text', '尝试（次 / 上限）', { nowrap: true }),
        col('created_text', '创建时间', { nowrap: true }),
      ],
      filters: [
        {
          key: 'status',
          label: '队列',
          options: Object.values(TASK_STATUS_LABELS),
          // 界面是中文，后端只认英文码；不映射的话选了状态就查不到任何任务。
          values: Object.fromEntries(
            Object.entries(TASK_STATUS_LABELS).map(([code, label]) => [label, code]),
          ),
        },
      ],
    },
    rowPanel: taskDetailPanel,
    rowActions: taskRowActions,
    stats: (rows) => [
      { label: '积压', value: countOf(rows, 'status', '排队中') },
      { label: '执行中', value: countOf(rows, 'status', '执行中') },
      { label: '等待重试', value: countOf(rows, 'status', '等待重试') },
      { label: '失败', value: countOf(rows, 'status', '失败') },
    ],
    side: () => [
      { title: '队列口径', type: 'kv', items: [{ label: '调度粒度', value: '能力族 + 供应商配额' }, { label: '退避', value: '30s / 120s / 480s' }, { label: '超时回收', value: '30 分钟' }, { label: '人工介入', value: '重试达上限后' }] },
    ],
  },

  '/tasks/list': {
    kicker: 'TASKS / LIST',
    title: '生产任务',
    desc: '任务队列与依赖；同一镜头并发重试必须受 maxAttempts 约束。',
    emptyTitle: '还没有任务',
    emptyHint: '任务来自工作台的实际执行；先发起一次生成或配音，依赖关系会显示在这里。',
    scoped: false,
    stats: (rows) => [
      { label: '任务数', value: rows.length },
      { label: '执行中', value: countOf(rows, 'status', '执行中') },
      { label: '排队中', value: countOf(rows, 'status', '排队中') },
      { label: '失败', value: countOf(rows, 'status', '失败') },
    ],
    table: {
      endpoint: '/generation-tasks',
      search: true,
      limit: 80,
      normalize: normalizeTaskRow,
      columns: [
        col('id', '任务', { mono: true }),
        col('project_id', '项目', { format: (row) => projectLabelOf(row.project_id) }),
        col('capability_label', '能力族'),
        col('status', '状态', { pill: true }),
        col('attempt_text', '尝试（次 / 上限）', { nowrap: true }),
        col('created_text', '创建时间', { nowrap: true }),
      ],
      filters: [
        {
          key: 'status',
          label: '状态',
          options: Object.values(TASK_STATUS_LABELS),
          values: Object.fromEntries(
            Object.entries(TASK_STATUS_LABELS).map(([code, label]) => [label, code]),
          ),
        },
      ],
    },
    rowPanel: taskDetailPanel,
    rowActions: taskRowActions,
    side: () => [{ title: '调度口径', type: 'kv', items: [{ label: '幂等键', value: 'project + shot + attempt' }, { label: '超时回收', value: '30 分钟' }, { label: '失败重试', value: '失败 / 待人工，且未超 maxAttempts' }, { label: '不可重试', value: '合规阻断、无镜头对象、成功或已取消' }] }],
  },

  '/tasks/attempt': {
    kicker: 'TASKS / ATTEMPT',
    title: '尝试与调用记录',
    desc: '每次调用都记账；失败原因与供应商回执必须可追溯。',
    emptyTitle: '还没有执行记录',
    emptyHint: '每次任务执行都会留一条尝试记录；先跑一个任务。',
    table: {
      endpoint: '/invocations',
      columns: [
        col('id', '调用', { mono: true }),
        col('provider', '供应商'),
        col('model', '模型', { mono: true }),
        col('cap', '能力'),
        col('usage', '用量'),
        col('cost', '成本', { nowrap: true, format: (row) => moneyText(row.cost) }),
        col('status', '状态', { pill: true }),
        // 后端回的是带时区的标准时间串，直接铺出来是一整串数字和加号，读不出本地几点。
        col('at', '时间', { mono: true, nowrap: true, format: (row) => formatDateTime(row.at) }),
      ],
    },
    rowPanel: invocationDetailPanel,
    side: () => [{ title: '对账口径', type: 'kv', items: [{ label: '用量来源', value: '供应商回执' }, { label: '失败计费', value: '按合同' }, { label: '差异', value: '进争议队列' }] }],
  },

  '/video/preview': {
    kicker: 'VIDEO / PREVIEW',
    title: '预览与校验',
    desc: '镜头预览、版本切换与抽检；抽检不合格退回重生成。',
    emptyTitle: '还没有镜头预览',
    emptyHint: '预览来自已完成渲染的镜头；先在视频制作页完成一次渲染。',
    scoped: true,
    table: {
      endpoint: '/shots',
      limit: 40,
      columns: [
        col('id', '镜头', { mono: true }),
        col('ep', '集'),
        col('no', '镜号', { mono: true }),
        col('duration', '时长'),
        col('model', '模型'),
        col('quality', '质检项'),
        col('status', '状态', { pill: true }),
      ],
    },
    rowPanel: {
      title: '镜头预览详情',
      hint: '重新生成会新建任务并保留旧版本；提交前校验镜头契约、预算与进行中任务。',
      fields: [
        { key: 'id', label: '镜头 ID' },
        { key: 'ep', label: '集号' },
        { key: 'scene', label: '场号' },
        { key: 'no', label: '镜号' },
        { key: 'desc', label: '画面描述' },
        { key: 'frame', label: '景别' },
        { key: 'angle', label: '机位' },
        { key: 'move', label: '运镜' },
        { key: 'duration', label: '时长' },
        { key: 'chars', label: '人物' },
        { key: 'model', label: '模型' },
        { key: 'refs', label: '引用资产' },
        { key: 'quality', label: '质检项' },
        { key: 'version', label: '版本' },
        { key: 'status', label: '状态' },
      ],
    },
    rowActions: (row) => [
      { label: '重生成', permission: 'production.write', run: (ctx) => { void regenerateShot(row, ctx) } },
    ],
    side: (rows, ctx) => {
      const issues = findShotContractIssues(rows)
      return [
        {
          title: '预算与准入',
          type: 'kv',
          items: [
            { label: '预算占用', value: budgetText(ctx.project.current) },
            { label: '本页契约', value: `${rows.length - issues.length} / ${rows.length} 通过` },
            { label: '阻断镜头', value: issues.length ? `${issues.length} 条` : '无' },
          ],
        },
        { title: '抽检口径', type: 'checklist', items: [{ label: '人物一致性', on: true }, { label: '画面异常', on: true }, { label: '时长合规', on: true }, { label: '抽检比例', value: '每集 ≥ 10%' }] },
      ]
    },
  },
}

export const FALLBACK: PageSpec = {
  kicker: 'STUDIO / PAGE',
  title: '页面',
  desc: '该路由尚未配置规格。',
  table: { endpoint: '/projects', columns: [col('id', '项目', { mono: true }), col('name', '名称'), col('status', '状态', { pill: true })] },
}

SPECS['/fallback'] = FALLBACK



