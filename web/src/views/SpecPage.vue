<template>
  <section class="page">
    <PageHeader :kicker="spec.kicker" :title="title" :desc="spec.desc">
      <HeadActions>
        <button
          v-for="action in actions"
          :key="action.label"
          class="btn"
          :class="{ primary: action.tone === 'primary', danger: action.danger }"
          :disabled="Boolean(busy) || actionDenied(action) || Boolean(action.disabled)"
          :title="actionBlockedReason(action)"
          @click="run(action)"
        >
          {{ busy === action.label ? '处理中…' : action.label }}
        </button>
        <button class="btn" @click="reload">刷新</button>
      </HeadActions>
    </PageHeader>

    <!-- 无权限不是「按钮消失」：留下的按钮灰着，并且就在下面说清缺什么、谁能给、去哪儿给。 -->
    <p v-if="deniedHint" class="perm-note" role="note">{{ deniedHint }}</p>

    <div v-if="groupInfo && groupInfo.group.tabs.length > 1" class="tabs">
      <RouterLink
        v-for="tab in groupInfo.group.tabs"
        :key="tab.path"
        :to="tab.path"
        class="tab"
        :class="{ active: tab.path === route.path }"
      >
        {{ tab.label }}
      </RouterLink>
    </div>

    <div class="toolbar act-bar" style="margin-bottom: 14px">
      <input v-if="spec.table.search" v-model="search" class="search" placeholder="搜索…" />
      <select v-for="filter in spec.table.filters || []" :key="filter.key" v-model="filterValues[filter.key]" class="filter">
        <option value="">{{ filter.label }} · 全部</option>
        <option v-for="option in filterOptions(filter)" :key="option" :value="option">
          {{ filter.format ? filter.format(option) : option }}
        </option>
      </select>
      <span class="filter-count">{{ rows.length }} / {{ total }} 条</span>
      <span class="grow"></span>
      <span v-if="error" class="pill bad">加载失败 · {{ error }}</span>
    </div>

    <!-- 多个筛选之间的取舍（并存还是互斥）写在这里，别让人靠试出来。 -->
    <p v-if="spec.filterNote" class="filter-note" role="note">{{ spec.filterNote }}</p>

    <StatCards v-if="stats.length" :items="stats" />

    <div class="spec-grid split-wide" :style="{ marginTop: stats.length ? '18px' : '0' }">
      <div class="spec-main">
        <DataTable
          :columns="spec.table.columns"
          :rows="rows"
          :row-key="spec.table.rowKey || 'id'"
          :loading="loading"
          :clickable="!!spec.rowPanel || !!spec.rowClick"
          wide
          :empty-title="spec.emptyTitle"
          :empty-hint="spec.emptyHint"
          :filtered="hasActiveFilter"
          :error="error"
          @retry="reload"
          @row-click="openRow"
        >
          <template v-if="spec.rowActions || rowPanel || audioTable" #actions="{ row }">
            <button v-if="rowPanel" type="button" class="link-btn" @click="openRow(row)">详情</button>
            <AudioPreview
              v-if="audioTable && row.recordId"
              :asset-id="String(row.recordId)"
              :name="String(row.name ?? '')"
          />
            <button
              v-for="action in rowActions(row)"
              :key="action.label"
              class="link-btn"
              :class="{ danger: action.danger }"
              :disabled="Boolean(busy) || actionDenied(action) || Boolean(action.disabled)"
              :title="actionBlockedReason(action)"
              @click="run(action)"
            >
              {{ busy === action.label ? '处理中…' : action.label }}
            </button>
          </template>
        </DataTable>
      </div>
      <aside class="spec-side">
        <div v-for="panel in panels" :key="panel.title" class="card">
          <div class="card-head">
            <h3 class="card-title">{{ panel.title }}</h3>
          </div>
          <dl v-if="panel.type === 'kv'" class="kv-lite">
            <template v-for="item in panel.items" :key="item.label">
              <dt>{{ item.label }}</dt>
              <dd>{{ item.value }}</dd>
            </template>
          </dl>
          <div v-else-if="panel.type === 'checklist'" class="checklist">
            <div v-for="item in panel.items" :key="item.label" class="ck">
              <i :class="{ on: item.on }">{{ item.on ? '✓' : '' }}</i>
              <span>{{ item.label }}<em v-if="item.value" class="muted"> · {{ item.value }}</em></span>
            </div>
          </div>
          <div v-else class="ctx-list">
            <component
              :is="item.run ? 'button' : 'div'"
              v-for="item in panel.items"
              :key="item.label"
              class="list-row"
              :class="{ 'list-row-action': item.run }"
              :type="item.run ? 'button' : undefined"
              @click="item.run ? item.run() : undefined"
            >
              <span class="k">{{ item.label }}</span>
              <span class="v">{{ item.value }}</span>
            </component>
          </div>
        </div>
      </aside>
    </div>

    <AppDrawer
      v-if="rowPanel"
      :open="panelOpen"
      :title="rowPanel.title"
      :subtitle="activeRow ? String(activeRow[rowKey] ?? '') : '未找到该记录'"
      @close="panel.close"
    >
      <p v-if="rowPanel.hint" class="muted">{{ rowPanel.hint }}</p>
      <dl v-if="activeRow" class="kv-lite">
        <template v-for="field in rowPanel.fields" :key="field.key">
          <dt>{{ field.label }}</dt>
          <dd>{{ field.format ? field.format(activeRow) : displayField(activeRow, field.key) }}</dd>
        </template>
      </dl>
      <p v-else class="muted">记录不存在：链接中的记录可能已删除，或当前筛选下不可见。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { specApi } from '../services/spec'
import type { Row } from '../services/types.ts'
import { useSessionStore } from '../stores/session'
import { useProjectStore } from '../stores/project'
import { useUiStore } from '../stores/ui'
import PageHeader from '../components/ui/PageHeader.vue'
import HeadActions from '../components/ui/HeadActions.vue'
import StatCards from '../components/ui/StatCards.vue'
import DataTable from '../components/ui/DataTable.vue'
import AudioPreview from '../components/ds/AudioPreview.vue'
import AppDrawer from '../components/ui/AppDrawer.vue'
import { useRoutePanel } from '../composables/useRoutePanel'
import { useActionGuard } from '../composables/useActionGuard'
import { SPECS, type PageAction } from './specs'
import { describeError } from '../api/errors'
import { permissionHint } from '../config/permissions'

/** 音频资产表带混音说明列：只有这张表给试听入口，其他规格页不受影响。 */
const audioTable = computed(() => spec.value.table.columns.some((column) => column.key === 'mix'))
import { groupFor } from './spec-groups'

const route = useRoute()
const session = useSessionStore()
const project = useProjectStore()
const ui = useUiStore()

const spec = computed(() => SPECS[route.path] ?? SPECS['/fallback'])
const groupInfo = computed(() => groupFor(route.path))
const title = computed(() => spec.value.title)
const rows = ref<Row[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const search = ref('')
const filterValues = reactive<Record<string, string>>({})
const panel = useRoutePanel('spec-row')
const panelOpen = panel.isOpen
const { busy, run: guarded } = useActionGuard()
const rowPanel = computed(() => spec.value.rowPanel)
const rowKey = computed(() => spec.value.table.rowKey || 'id')
const activeRow = computed(() => {
  if (!panel.activeId.value) return null
  return rows.value.find((row) => String(row[rowKey.value] ?? '') === panel.activeId.value) ?? null
})

function openRow(row: Row) {
  if (rowPanel.value) {
    panel.open(String(row[rowKey.value] ?? ''))
    return
  }
  spec.value.rowClick?.(row, ctx)
}

/** 行内动作保留全部：无权限的不隐藏，改成禁用并说明缺哪个权限、谁能给。 */
function rowActions(row: Row) {
  return spec.value.rowActions?.(row) ?? []
}

function actionDenied(action: PageAction) {
  return Boolean(action.permission) && !session.can(action.permission)
}

/** 禁用原因按优先级取：业务上不能做的先说，其次才是缺权限。 */
function actionBlockedReason(action: PageAction) {
  if (action.disabled) return action.disabled
  return actionDenied(action) ? permissionHint(action.permission) : undefined
}

function displayField(row: Row, key: string) {
  if (key === 'chosen') return row.chosen ? '已选' : '未选'
  const value = row[key]
  if (typeof value === 'boolean') return value ? '是' : '否'
  return value === undefined || value === null || value === '' ? '—' : String(value)
}

const ctx = {
  get rows() { return rows.value },
  project,
  reload,
  ui,
  session,
  locate: (rowId: string) => {
    for (const key of Object.keys(filterValues)) delete filterValues[key]
    search.value = rowId
  },
  /** 侧栏汇总行点击用：把某一项筛选设成给定值，其余筛选清掉，界面上能看见也能撤回。 */
  filter: (key: string, value: string) => {
    for (const other of Object.keys(filterValues)) if (other !== key) delete filterValues[other]
    filterValues[key] = value
  },
}

/** 筛选项可以随已有数据变化（例如台账的月份只列实际有记录的月份）。 */
function filterOptions(filter: { options: string[] | ((rows: Row[]) => string[]) }) {
  return typeof filter.options === 'function' ? filter.options(rows.value) : filter.options
}

/** 头部动作也全部保留：缺权限的禁用并写明缺什么、找谁要。 */
const actions = computed(() => spec.value.actions ?? [])
/** 本页缺的权限，汇总成一句话放在动作行下面，避免每个按钮各说一遍。 */
const deniedHint = computed(() => {
  const missing = new Set<string>()
  for (const action of actions.value) {
    if (!action.permission || session.can(action.permission)) continue
    for (const code of Array.isArray(action.permission) ? action.permission : [action.permission]) missing.add(code)
  }
  return missing.size ? permissionHint([...missing]) : ''
})
const stats = computed(() => spec.value.stats?.(rows.value, ctx) ?? [])
/** 搜索框或任一筛选有值时，空表要说「当前条件下没有」，不能叫人去新建。 */
const hasActiveFilter = computed(
  () => Boolean(search.value) || Object.values(filterValues).some((value) => Boolean(value)),
)
const panels = computed(() => spec.value.side?.(rows.value, ctx) ?? [])

async function reload() {
  loading.value = true
  error.value = ''
  try {
    const params: Record<string, unknown> = { ...(spec.value.table.params ?? {}), limit: spec.value.table.limit ?? 200 }
    if (spec.value.scoped && project.currentId) params.project = project.currentId
    if (search.value) params.q = search.value
    for (const [key, value] of Object.entries(filterValues)) {
      if (!value) continue
      // 界面上的中文选项与后端参数值不是一回事（例如「含停用」要传 include_inactive=true），
      // 由规格里的 values 映射，不在页面里拼条件。
      const filter = (spec.value.table.filters ?? []).find((item) => item.key === key)
      const map = typeof filter?.values === 'function' ? filter.values(rows.value) : filter?.values
      params[key] = map?.[value] ?? value
    }
    const result = await specApi.list(spec.value.table.endpoint, params)
    // 有的域接口回的是库里原样（英文状态码、拆开的两列计数），由规格声明怎么转成
    // 页面口径，页面不各自散落映射。
    const normalize = spec.value.table.normalize
    rows.value = normalize ? result.rows.map((row) => normalize(row)) : result.rows
    total.value = result.total
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

function run(action: PageAction) {
  // 按钮在飞时是禁用的，这里再兜一层：连点、键盘连按都只会进来一次。
  if (busy.value) return
  // 业务上不可做的动作（如已停用账号再办离职）不该发请求，点了只说明原因。
  if (action.disabled) {
    ui.toast(action.disabled, 'info')
    return
  }
  if (action.run) {
    // 动作自己可能弹窗或直接提交；返回 Promise 时统一接管失败提示与忙碌位。
    // 忙碌判定必须在调用动作之前：动作一旦开始就已在提交，晚一步判会放进来第二次。
    let result: unknown
    try {
      result = action.run(ctx)
    } catch (error) {
      showError(error)
      return
    }
    if (result instanceof Promise) {
      void guarded(action.label, () => result as Promise<unknown>, { after: reload })
    }
    return
  }
  if (action.confirm) {
    void guarded(action.label, async () => {
      const yes = await ui.confirm(action.confirm!.title, action.confirm!.message, action.confirm!.danger)
      if (!yes) return
      await action.post?.({}, ctx)
      ui.toast(action.toast || '操作完成', 'ok')
      await reload()
    })
    return
  }
  if (action.dialog) {
    const dialog = typeof action.dialog === 'function' ? action.dialog(ctx) : action.dialog
    ui.openDialog({
      ...dialog,
      onSubmit: async (values: Record<string, unknown>) => {
        // 弹窗内部已有提交中禁用与失败回显，这里只补成功提示与回读。
        await action.post?.(values, ctx)
        ui.toast(action.toast || '已提交', 'ok')
        await reload()
      },
    })
  }
}

function showError(error: unknown) {
  ui.toast(describeError(error), 'bad')
}

let timer: number | undefined
watch([search, () => ({ ...filterValues })], () => {
  window.clearTimeout(timer)
  timer = window.setTimeout(reload, 260)
}, { deep: true })

watch(() => route.path, () => {
  search.value = ''
  for (const key of Object.keys(filterValues)) delete filterValues[key]
  if (panel.isOpen.value) panel.close()
  reload()
})

watch(() => project.currentId, () => {
  search.value = ''
  for (const key of Object.keys(filterValues)) delete filterValues[key]
  if (panel.isOpen.value) panel.close()
  reload()
})

onMounted(reload)
defineExpose({ reload })
</script>
