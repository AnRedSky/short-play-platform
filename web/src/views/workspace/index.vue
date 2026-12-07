<template>
  <section class="page">
    <PageHeader
      title="工作台"
      desc="先看项目状态，再处理待办与运行任务；项目行可直接进入创作工作台。"
    >
      <HeadActions>
        <button class="btn" @click="inbox.openInbox()">
          待办与通知
          <span v-if="inbox.unread" class="count-badge">{{ inbox.unread }}</span>
        </button>
        <button class="btn primary" :disabled="!session.can('project.create')" :title="session.can('project.create') ? undefined : permissionHint('project.create')" @click="createOpen = true">新建项目</button>
      </HeadActions>
    </PageHeader>

    <StatCards :items="metrics" />

    <div class="ws-grid">
      <div class="card ws-projects">
        <div class="card-head">
          <div>
            <h3 class="card-title">{{ trashMode ? '回收站' : '项目' }}</h3>
            <p class="card-sub">
              {{ trashMode ? '已删除的项目默认不可见；可恢复，也可彻底删除。系统不会自动清理。' : '按关联关系、状态与部门筛选；点击行查看详情，右侧动作直接进入创作工作台。' }}
            </p>
          </div>
          <div class="head-tools">
            <span v-if="!trashMode" class="filter-count">{{ visible.length }} / {{ projects.length }} 个</span>
            <span v-else class="filter-count">{{ trashRows.length }} 个</span>
            <button class="btn ghost" type="button" @click="toggleTrash">
              {{ trashMode ? '返回项目列表' : '回收站' }}
            </button>
          </div>
        </div>

        <template v-if="!trashMode">
        <div class="tabs ws-tabs">
          <button v-for="tab in relationTabs" :key="tab.key" class="tab" :class="{ active: query.relation === tab.key }" @click="query.relation = tab.key">
            {{ tab.label }}<span class="count-badge">{{ tab.count }}</span>
          </button>
        </div>

        <div class="toolbar">
          <input v-model="search" class="search" placeholder="搜索项目名 / 编号 / 题材" />
          <select v-model="query.status" class="filter">
            <option value="">状态 · 全部</option>
            <option v-for="item in statuses" :key="item" :value="item">{{ item }}</option>
          </select>
          <select v-model="query.genre" class="filter">
            <option value="">题材 · 全部</option>
            <option v-for="item in genres" :key="item" :value="item">{{ item }}</option>
          </select>
          <select v-model="query.dept" class="filter">
            <option value="">部门 · 全部</option>
            <option v-for="item in depts" :key="item" :value="item">{{ item }}</option>
          </select>
        </div>
        <div class="project-meta-line">
          <span class="meta-text" :title="`${profileSummary}${coverageSummary ? ' · ' + coverageSummary : ''}`">
            {{ profileSummary }}<template v-if="coverageSummary"> · {{ coverageSummary }}</template>
          </span>
        </div>

        <!-- 「集数」这一列是两个数字并排，不写清哪边是哪个，容易被读成「已完成 / 待完成」。
             口径说明默认收起，避免压在表格上方抢走注意力，需要时展开即可。 -->
        <details class="table-note">
          <summary>集数与口径说明</summary>
          <p>
            集数按「已成片集数 / 计划集数」显示：草稿项目只填了计划集数、还没建分集时会显示 0 / 3，
            这不是缺数据，是这一部还没开始做。点进项目看分集进度更直接。
          </p>
        </details>

        <DataTable
        :columns="columns"
        :rows="visible"
        row-key="id"
        :loading="loading"
        :error="loadError"
        :empty-title="emptyTitle"
        :empty-hint="emptyHint"
        clickable
        @row-click="openRow"
        @retry="load"
      />
        </template>

        <DataTable
          v-else
          :columns="trashColumns"
          :rows="trashRows"
          row-key="id"
          :loading="trashLoading"
          :error="trashError"
          empty-title="回收站是空的"
          empty-hint="移入回收站的项目会出现在这里，可恢复或彻底删除。"
          @retry="loadTrash"
        >
          <template #actions="{ row }">
            <div class="row-actions">
              <button class="btn ghost" type="button" :disabled="trashBusy === row.recordId" @click="restoreRow(row)">
                恢复
              </button>
              <button class="btn ghost text-bad" type="button" :disabled="trashBusy === row.recordId" @click="askPurge(row)">
                彻底删除
              </button>
            </div>
          </template>
        </DataTable>
      </div>

      <aside class="ws-side">
        <div class="card ws-modules">
          <div class="card-head">
            <h3 class="card-title">工作台模块</h3>
            <span class="card-sub">四个核心入口</span>
          </div>
          <div class="module-list">
            <button v-for="module in modules" :key="module.title" class="module-item" @click="module.action">
              <span class="module-ico"><AppIcon :name="module.icon" :size="18" /></span>
              <span class="module-text">
                <b>{{ module.title }}</b>
                <small>{{ module.desc }}</small>
              </span>
              <AppIcon name="arrow" :size="15" class="module-arrow" />
            </button>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">当前项目进度</h3>
            <button class="btn ghost" @click="openCreate">进入</button>
          </div>
          <div v-if="project.current" style="display: grid; gap: 8px">
            <div class="card-sub">{{ project.current.name }} · {{ project.current.status }}</div>
            <StageRail :stages="home.pipeline || []" />
          </div>
          <EmptyState v-else title="尚未选择项目" desc="在左侧列表选择项目后查看进度。" compact />
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">运行中的任务</h3>
            <button class="btn ghost" @click="go('tasks/list')">任务台</button>
          </div>
          <p v-if="autoRunning" class="auto-refresh" role="status">
            有任务在跑，本卡片每 {{ autoIntervalSeconds }} 秒自动更新
          </p>
          <EmptyState v-if="!taskGroups.length" title="暂无运行任务" desc="从创意或视频页发起生成任务后，这里会跟踪执行状态。" compact />
          <div v-for="group in taskGroups" :key="group.key" class="list-row">
            <span class="k">{{ group.kind }} · {{ group.project }}</span>
            <span class="v">{{ group.count }} 个 · 预计 {{ group.est }} 秒 <StatusPill :status="group.status" /></span>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">最近动作</h3>
            <button class="btn ghost" @click="showAudits = !showAudits">{{ showAudits ? '收起' : '展开' }}</button>
          </div>
          <p v-if="!showAudits" class="card-sub">默认收起；展开后查看最近操作留痕。</p>
          <div v-else>
            <div v-for="audit in home.audits || []" :key="(audit.time || audit.at) + audit.action" class="list-row">
              <span class="k">{{ formatDateTime(audit.time || audit.at) }}</span>
              <span class="v" :title="`动作编号：${audit.action}`">{{ audit.action_label || '未收录的操作' }}</span>
            </div>
          </div>
        </div>
      </aside>
    </div>

    <AppDrawer
      :open="isOpen"
      :title="selected?.name || '项目详情'"
      :subtitle="selected ? `${selected.id} · ${selected.status}` : '正在读取项目…'"
      @close="closeDetail"
    >
      <div v-if="selected">
        <div class="act-bar">
          <button class="btn primary" @click="openCreate(selected.id)">进入创作工作台</button>
          <button class="btn" @click="go('projects/lifecycle', selected.id)">项目生命周期</button>
          <button class="btn" @click="goStudio('manage')">剧本版本</button>
          <button
            class="btn"
            type="button"
            :disabled="!session.can('project.manage')"
            :title="session.can('project.manage') ? '改基础信息' : permissionHint('project.manage')"
            @click="openSettings(selected)"
          >
            项目设置
          </button>
          <button
            class="btn text-bad"
            type="button"
            :disabled="!canDeleteSelected"
            :title="deleteHint"
            @click="askDelete(selected)"
          >
            移入回收站
          </button>
        </div>
        <dl class="kv-lite">
          <dt>题材</dt><dd>{{ selected.genre }}</dd>
          <dt>受众</dt><dd>{{ selected.audience }}</dd>
          <dt>集数与时长</dt><dd>{{ selected.episodes }} 集 · {{ selected.duration }}</dd>
          <dt>画幅</dt><dd>{{ selected.ratio }}</dd>
          <dt>负责人</dt><dd>{{ selected.owner || '未指定' }} / {{ selected.dept || '未归属部门' }}</dd>
          <dt>归属部门</dt>
          <dd class="dept-cell">
            <template v-if="deptEditing">
              <select v-model="deptDraft" class="filter" aria-label="选择新的归属部门">
                <option value="">不归属部门</option>
                <option v-if="deptCurrentInactive" :value="selected.deptId" disabled>
                  {{ selected.dept || '当前部门' }}（已停用）
                </option>
                <option v-for="dept in departments" :key="dept.id" :value="dept.id">{{ dept.name }}</option>
              </select>
              <button class="btn primary" :disabled="deptSaving" @click="saveDept">
                {{ deptSaving ? '保存中…' : '保存归属部门' }}
              </button>
              <button class="btn" :disabled="deptSaving" @click="deptEditing = false">取消</button>
            </template>
            <template v-else>
              <span>{{ selected.dept || '未归属部门' }}</span>
              <button
                class="btn ghost"
                :disabled="!session.can('project.manage')"
                :title="session.can('project.manage') ? '改归属部门' : permissionHint('project.manage')"
                @click="startDeptEdit"
              >
                改归属部门
              </button>
            </template>
            <small v-if="deptEditing && deptCurrentInactive" class="field-hint">
              当前部门已停用，请改到在职部门或先不归属部门。
            </small>
            <small v-if="deptError" class="field-error">{{ deptError }}</small>
          </dd>
          <dt>脚本基准</dt><dd>{{ selected.scriptVersion || '—' }}</dd>
          <dt>时间线</dt><dd>{{ selected.timelineVersion || '—' }}</dd>
          <dt>预算</dt><dd>¥{{ money(selected.actual) }} / ¥{{ money(selected.budget) }}（{{ selected.budgetState }}）</dd>
          <dt>约束</dt><dd>{{ selected.constraints }}</dd>
        </dl>
        <div class="card">
          <div class="card-head"><h3 class="card-title">成员</h3></div>
          <div v-for="member in selected.members || []" :key="member.userId" class="list-row">
            <span class="k">{{ member.userId }}</span><span class="v">{{ member.role }}</span>
          </div>
        </div>
      </div>
    </AppDrawer>

    <ProjectFormDialog
      :open="createOpen"
      @close="createOpen = false"
    />
    <ProjectFormDialog
      :open="settingsOpen"
      :project="pendingSettings"
      @close="settingsOpen = false"
      @saved="onSettingsSaved"
    />
    <ProjectDeleteDialog
      :open="deleteOpen"
      :project="pendingDelete"
      @close="deleteOpen = false"
      @deleted="onDeleted"
      @lifecycle="goLifecycle(pendingDelete)"
    />
    <ProjectPurgeDialog
      :open="purgeOpen"
      :project="pendingPurge"
      @close="purgeOpen = false"
      @purged="onPurged"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { workspaceApi } from '../../services/workspace'
import { projectApi } from '../../services/projects'
import { useRoutePanel } from '../../composables/useRoutePanel'
import { useTableQuery } from '../../composables/useTableQuery'
import { coverageText, profileOptions, profileSummaryText } from '../../composables/projectProfile'
import { useSessionStore } from '../../stores/session'
import { useProjectStore } from '../../stores/project'
import { useInboxStore } from '../../stores/inbox'
import { permissionHint } from '../../config/permissions'
import { describeError } from '../../api/errors'
import { useAutoRefresh } from '../../composables/useAutoRefresh'
import { formatDateTime } from '../../composables/formatDateTime'
import type { Row } from '../../services/types.ts'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import StatCards from '../../components/ui/StatCards.vue'
import DataTable, { type Column } from '../../components/ui/DataTable.vue'
import EmptyState from '../../components/ui/EmptyState.vue'
import StageRail from '../../components/ui/StageRail.vue'
import StatusPill from '../../components/ui/StatusPill.vue'
import AppDrawer from '../../components/ui/AppDrawer.vue'
import AppIcon from '../../components/ds/AppIcon.vue'
import type { IconName } from '../../components/ds/icons'
import ProjectFormDialog from './components/ProjectFormDialog.vue'
import ProjectDeleteDialog from './components/ProjectDeleteDialog.vue'
import ProjectPurgeDialog from './components/ProjectPurgeDialog.vue'
import { useUiStore } from '../../stores/ui'

const session = useSessionStore()
const project = useProjectStore()
const inbox = useInboxStore()
const ui = useUiStore()
const router = useRouter()
// 未挂部门的项目在列表、筛选与抽屉里都写同一句话，避免一处空白一处破折号。
const UNASSIGNED_DEPARTMENT = '未归属部门'
const home = ref<Row>({})
const projects = ref<Row[]>([])
const loading = ref(false)
/** 列表读取失败的说明：与「没有项目」是两回事，不能都显示成空表。 */
const loadError = ref('')
const createOpen = ref(false)
const settingsOpen = ref(false)
const pendingSettings = ref<Row | null>(null)
/** 回收站与项目列表共用一张卡，切换时只换数据源，不新开页面。 */
const trashMode = ref(false)
const trashRows = ref<Row[]>([])
const trashLoading = ref(false)
const trashError = ref('')
const trashBusy = ref('')
const deleteOpen = ref(false)
const pendingDelete = ref<Row | null>(null)
const purgeOpen = ref(false)
const pendingPurge = ref<Row | null>(null)
const showAudits = ref(false)
const { activeId, isOpen, open: openPanel, close: closePanel } = useRoutePanel('project')
const selected = computed(() => projects.value.find((row) => String(row.id) === activeId.value) ?? null)

const activeProjects = computed(() => projects.value.filter((row) => !['已交付', '已归档', '已终止', '草稿'].includes(String(row.status))))

const metrics = computed(() => [
  { label: '在制项目', value: activeProjects.value.length, hint: `共 ${projects.value.length} 个项目` },
  { label: '运行任务', value: runningTasks.value, hint: '排队与执行中' },
  { label: '待处理', value: inbox.unread, hint: inbox.unread ? '从通知弹窗逐条处理' : '暂无阻塞待办' },
  { label: '预算占用', value: `¥${totalCost.value.toLocaleString('zh-CN')}`, hint: '全部项目实际发生' },
])

const { search, filters: query, visible } = useTableQuery(projects, {
  search: (row) => `${row.name}${row.id}${row.genre}`,
  filter: (row, filters) => {
    if (filters.status && row.status !== filters.status) return false
    if (filters.genre && String(row.genre ?? '') !== filters.genre) return false
    if (filters.dept && String(row.dept || UNASSIGNED_DEPARTMENT) !== filters.dept) return false
    if (filters.relation === 'own') return row.ownerId === session.identity?.userId
    if (filters.relation === 'join') return row.ownerId !== session.identity?.userId && related(row)
    if (filters.relation === 'review') return String(row.status).includes('待') && related(row)
    return true
  },
})
query.relation = 'all'
query.status = ''
query.genre = ''

/** 「关联关系」默认就是全部，不能把它当筛选条件；其余条件有值才算收窄。 */
const onlyNarrowed = computed(
  () => Boolean(search.value) || Boolean(query.status) || Boolean(query.genre) || Boolean(query.dept),
)
const emptyTitle = computed(() => (onlyNarrowed.value ? '没有符合当前条件的项目' : '还没有项目'))
const emptyHint = computed(() =>
  onlyNarrowed.value
    ? '清空搜索词与状态、题材、部门筛选后再看。'
    : '点「新建项目」创建第一个项目：填标题与集数后自动进入剧本阶段，之后按五区工作台逐步推进。',
)
query.dept = ''

const columns: Column[] = [
  { key: 'name', label: '项目', width: '184px' },
  { key: 'status', label: '状态', pill: true, width: '94px', nowrap: true },
  { key: 'phase', label: '阶段', width: '100px', nowrap: true },
  { key: 'dept', label: '部门', width: '120px', nowrap: true, format: (row) => String(row.dept || UNASSIGNED_DEPARTMENT) },
  { key: 'done', label: '集数', width: '52px', nowrap: true, format: (row) => `${row.done ?? 0} / ${row.episodes ?? 0}` },
  { key: 'quality', label: '质量', pill: true, width: '58px', nowrap: true },
  { key: 'updated', label: '最近更新', width: '112px', nowrap: true, format: (row) => formatDateTime(row.updated) },
]

const trashColumns: Column[] = [
  { key: 'name', label: '项目', width: '200px' },
  { key: 'status', label: '原状态', pill: true, width: '96px', nowrap: true },
  { key: 'deletedAt', label: '删除时间', width: '132px', nowrap: true, format: (row) => formatDateTime(row.deletedAt) },
  { key: 'deletedBy', label: '删除人', width: '96px', nowrap: true },
  { key: 'remainingDays', label: '建议处理', width: '96px', nowrap: true, format: (row) => Number(row.remainingDays ?? 0) > 0 ? `${Number(row.remainingDays)} 天内` : '已到期' },
  { key: 'deleteReason', label: '删除原因', wrap: true },
]

/** 删除入口只对草稿与已终止开放；其余状态把原因写清楚，不让按钮静默失效。 */
const canDeleteSelected = computed(
  () =>
    session.can('project.manage') &&
    Boolean(selected.value) &&
    ['草稿', '已终止'].includes(String(selected.value?.status ?? '')),
)
const deleteHint = computed(() => {
  if (!session.can('project.manage')) return permissionHint('project.manage')
  if (!selected.value) return '先选择项目'
  if (!['草稿', '已终止'].includes(String(selected.value.status))) {
    return '只有草稿或已终止项目可以移入回收站；在制项目请先在生命周期终止'
  }
  return '移入回收站，可恢复'
})

const runningTasks = computed(() => Number((home.value.metrics || []).find((item: Row) => item.label === '运行任务')?.value ?? 0))
const taskGroups = computed(() => {
  const groups = new Map<string, { key: string; kind: string; project: string; count: number; est: number; status: string }>()
  for (const task of (home.value.tasks as Row[] | undefined) ?? []) {
    const kind = String(task.kind ?? '生成任务')
    const project = String(task.project ?? '未关联项目')
    const key = `${kind}|${project}`
    const current = groups.get(key) ?? { key, kind, project, count: 0, est: 0, status: String(task.status ?? '排队中') }
    current.count += 1
    current.est += Number(task.est ?? 0)
    groups.set(key, current)
  }
  return [...groups.values()]
})
const totalCost = computed(() => projects.value.reduce((sum, row) => sum + Number(row.actual || 0), 0))

/**
 * 有任务在跑时首页每十五秒自动更新：生成任务动辄几分钟，不刷新会一直停在旧计数上。
 * 空闲时每分钟兜底一次，别的页面发起的任务也能在这里出现。
 */
const {
  fast: autoRunning,
  intervalSeconds: autoIntervalSeconds,
} = useAutoRefresh(load, {
  shouldRun: () => runningTasks.value > 0,
  intervalMs: 15000,
  idleIntervalMs: 60000,
})
const statuses = computed(() => [...new Set(projects.value.map((row) => String(row.status)))].filter(Boolean))
const depts = computed(() => [
  ...new Set(projects.value.map((row) => String(row.dept || UNASSIGNED_DEPARTMENT))),
])

/** 归属部门可在详情抽屉里改；候选取在职部门，保存后整页重读，列表筛选与概览同口径。 */
const departments = ref<{ id: string; name: string }[]>([])
const deptEditing = ref(false)
const deptSaving = ref(false)
const deptDraft = ref('')
const deptError = ref('')
let deptsLoaded = false

/** 项目挂着一个已停用的部门时，下拉要能显示它，否则会读成「未归属」并被误改。 */
const deptCurrentInactive = computed(() => {
  const row = selected.value
  if (!row?.deptId) return false
  return !departments.value.some((dept) => dept.id === String(row.deptId))
})

async function loadDepartments() {
  if (deptsLoaded) return
  deptError.value = ''
  try {
    const result = await projectApi.departments()
    departments.value = result.rows
      .filter((row) => row.is_active !== false)
      .map((row) => ({ id: String(row.id), name: String(row.name ?? '') }))
      .filter((row) => row.name)
    deptsLoaded = true
  } catch (cause) {
    deptError.value = `部门候选读取失败：${describeError(cause)}`
  }
}

async function startDeptEdit() {
  deptError.value = ''
  await loadDepartments()
  deptDraft.value = String(selected.value?.deptId ?? '')
  deptEditing.value = true
}

async function saveDept() {
  const row = selected.value
  if (!row || deptSaving.value) return
  if (String(deptDraft.value) === String(row.deptId ?? '')) {
    deptError.value = '归属部门没有变化，改选后再保存'
    return
  }
  deptSaving.value = true
  deptError.value = ''
  try {
    await projectApi.update(String(row.id), { departmentId: deptDraft.value })
    deptEditing.value = false
    await load()
  } catch (cause) {
    deptError.value = `保存失败：${describeError(cause)}`
  } finally {
    deptSaving.value = false
  }
}

function closeDetail() {
  deptEditing.value = false
  deptDraft.value = ''
  deptError.value = ''
  closePanel()
}

const genres = computed(() => profileOptions(projects.value, 'genre'))
const profileGenre = ref<Row[]>([])
const profileCoverage = ref<Row>({})
// 画像分布由服务端按可见范围统计，页面只读结论；未标注单列，便于识别待回填项目。
const profileSummary = computed(() => profileSummaryText(profileGenre.value[0] as Row | undefined))
const coverageSummary = computed(() => coverageText(profileCoverage.value))

const modules: Array<{ title: string; desc: string; icon: IconName; action: () => void }> = [
  { title: '创作工作台', desc: '五区制作台：剧本到剪辑', icon: 'workbench', action: () => openCreate() },
  { title: '项目生命周期', desc: '阶段、状态与交付门禁', icon: 'target', action: () => go('projects/lifecycle') },
  { title: '项目文件管理', desc: '交付包、版本与项目文件', icon: 'deliver', action: () => go('post/delivery') },
  { title: '创作任务管理', desc: '生产任务、重试与排队', icon: 'history', action: () => go('tasks/list') },
]

const relationTabs = computed(() => [
  { key: 'all', label: '全部', count: projects.value.length },
  { key: 'own', label: '我负责', count: projects.value.filter((row) => row.ownerId === session.identity?.userId).length },
  { key: 'join', label: '我参与', count: projects.value.filter((row) => row.ownerId !== session.identity?.userId && related(row)).length },
  { key: 'review', label: '待我审核', count: projects.value.filter((row) => String(row.status).includes('待') && related(row)).length },
])

function related(row: Row) {
  const me = session.identity?.userId
  return row.ownerId === me || (row.members || []).some((member: Row) => member.userId === me)
}

function money(value: unknown) {
  return Number(value || 0).toLocaleString('zh-CN')
}

function go(path: string, id?: unknown) {
  if (id) project.select(String(id))
  router.push(`/${path}`)
}

function goStudio(module: string) {
  router.push({ path: '/workspace/create', query: { project: project.currentId, stage: 'script', step: module === 'manage' ? 'deliver' : module } })
}

/** 创作工作台按当前项目进入；分集参数由工作台自己决定。 */
function openCreate(id?: unknown) {
  if (id) project.select(String(id))
  router.push({ path: '/workspace/create', query: { project: project.currentId } })
}

function openRow(row: Row) {
  openPanel(String(row.id))
}

async function toggleTrash() {
  trashMode.value = !trashMode.value
  if (trashMode.value) await loadTrash()
}

async function loadTrash() {
  trashLoading.value = true
  trashError.value = ''
  try {
    const result = await projectApi.trash()
    trashRows.value = result.rows
  } catch (cause) {
    trashError.value = describeError(cause)
  } finally {
    trashLoading.value = false
  }
}

function askDelete(row: Row | null) {
  if (!row) return
  pendingDelete.value = row
  deleteOpen.value = true
}

function openSettings(row: Row | null) {
  if (!row) return
  pendingSettings.value = row
  settingsOpen.value = true
}

async function onSettingsSaved() {
  settingsOpen.value = false
  pendingSettings.value = null
  await load()
}

function askPurge(row: Row) {
  pendingPurge.value = row
  purgeOpen.value = true
}

async function onDeleted() {
  const row = pendingDelete.value
  deleteOpen.value = false
  pendingDelete.value = null
  if (row) {
    const id = String(row.id)
    project.forget(id)
    projects.value = projects.value.filter((item) => String(item.id) !== id)
    if (activeId.value === id) closePanel()
  }
  ui.toast('项目已移入回收站')
  await Promise.all([load(), trashMode.value ? loadTrash() : Promise.resolve()])
}

async function restoreRow(row: Row) {
  if (trashBusy.value) return
  trashBusy.value = String(row.recordId || '')
  try {
    await projectApi.restore(String(row.recordId))
    ui.toast(`已恢复「${row.name}」`)
    await Promise.all([loadTrash(), load()])
  } catch (cause) {
    ui.toast(describeError(cause), 'bad')
  } finally {
    trashBusy.value = ''
  }
}

async function onPurged() {
  const row = pendingPurge.value
  purgeOpen.value = false
  pendingPurge.value = null
  if (row) ui.toast(`已彻底删除「${row.name}」`)
  await loadTrash()
}

function goLifecycle(row: Row | null) {
  if (!row) return
  deleteOpen.value = false
  go('projects/lifecycle', row.recordId || row.id)
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [summary, list, stats, coverage] = await Promise.all([
      workspaceApi.home(),
      projectApi.list(),
      projectApi.profileStats('genre'),
      projectApi.profileCoverage(),
    ])
    home.value = summary
    projects.value = list.rows
    profileGenre.value = stats
    profileCoverage.value = coverage
  } catch (cause) {
    // 失败要说出来：留空会被读成「一个项目都没有」。
    loadError.value = describeError(cause)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.ws-grid { display: grid; grid-template-columns: minmax(0, 2.2fr) minmax(320px, 1fr); gap: 16px; margin-top: 16px; align-items: start; }
.ws-projects { display: grid; gap: 12px; min-width: 0; }
.ws-tabs { margin-bottom: 0; }
.ws-side { display: grid; gap: 14px; }
.module-list { display: grid; gap: 6px; }
.module-item { display: flex; align-items: center; gap: 10px; padding: 9px 10px; border: 1px solid var(--line); border-radius: var(--r-ctl, 8px); background: var(--surface-2); color: var(--muted); text-align: left; cursor: pointer; transition: border-color .15s ease, color .15s ease, background .15s ease; }
.module-item:hover { border-color: var(--line-strong); background: var(--surface-3); color: var(--ink); }
.module-ico { display: grid; place-items: center; width: 30px; height: 30px; flex: none; border-radius: 8px; background: var(--accent-soft, var(--surface-3)); color: var(--accent-ink, var(--accent)); }
.module-text { flex: 1; min-width: 0; display: grid; gap: 2px; }
.module-item b { font-size: 12.5px; font-weight: 640; color: var(--ink); }
.module-item small { font-size: 11px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.module-arrow { flex: none; color: var(--faint); opacity: .5; transition: opacity .15s ease, transform .15s ease; }
.module-item:hover .module-arrow { opacity: 1; transform: translateX(2px); }
.project-meta-line { display: flex; align-items: center; min-width: 0; font-size: 12px; color: var(--muted); }
.meta-text { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.table-note { margin: 0; font-size: 11.5px; line-height: 1.7; color: var(--faint); }
.table-note summary { width: fit-content; cursor: pointer; list-style: none; padding: 2px 0; color: var(--muted); }
.table-note summary::-webkit-details-marker { display: none; }
.table-note summary::before { content: "? "; font-weight: 700; color: var(--faint); }
.table-note summary:hover { color: var(--ink-2); }
.table-note p { margin: 6px 0 2px; max-width: 96ch; color: var(--muted); }
.dept-cell { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.dept-cell .filter { min-width: 160px; }
.dept-cell .field-error { flex-basis: 100%; color: var(--danger, #ff6b6b); font-size: 12px; }
.head-tools { display: flex; align-items: center; gap: 8px; }
.row-actions { display: flex; justify-content: flex-end; gap: 4px; white-space: nowrap; }
@media (max-width: 1280px) {
  .ws-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
