<template>
  <section class="page">
    <PageHeader kicker="PROJECTS / LIFECYCLE" title="生命周期与状态机" desc="15 个状态的进入条件与出口动作；当前项目高亮，可执行动作由服务端返回。">
      <HeadActions><button class="btn" @click="$router.push('/workspace/create')">进入创作工作台</button></HeadActions>
    </PageHeader>

    <StatCards :items="kpis" />

    <div class="card" style="margin-bottom: 16px">
      <div class="card-head">
        <div>
          <h3 class="card-title">当前项目</h3>
          <p class="card-sub">{{ current?.name }} · {{ current?.status }}</p>
        </div>
        <div class="act-bar">
          <button v-for="action in allowed" :key="action.key" class="btn" :class="{ primary: action.tone === 'primary' && !isDanger(action.key), danger: isDanger(action.key) }" :title="actionImpact(action)" @click="run(action)">{{ action.label }}</button>
        </div>
      </div>
      <StageRail :stages="stages" />
      <p class="card-sub" style="margin-top: 8px">成片进度 {{ progress.done }} / {{ progress.total }} 集（{{ progress.percent }}%）；最近输出 {{ recentOutputs.length }} 条。</p>
      <p v-if="current?.terminal" class="notice warn" style="margin-top: 8px">
        项目已处于「{{ current?.status }}」，终态不可恢复：不再提供任何推进或恢复动作，需要继续只能新立项。
      </p>
      <p v-else-if="suspended" class="notice" style="margin-top: 8px">
        当前为「{{ current?.status }}」，仅保留恢复动作；恢复后回到「{{ resumeTarget }}」。
      </p>
    </div>

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.6fr) minmax(300px, 1fr)">
      <div class="card">
        <div class="card-head"><h3 class="card-title">状态定义（15）</h3><span class="card-sub">状态是唯一事实，文案不参与判定</span></div>
        <DataTable
        :columns="columns"
        :rows="states"
        row-key="name"
        clickable
        :error="loadError"
        @retry="load"
        @row-click="pick"
      >
          <template #actions="{ row }">
            <span v-if="row.name === current?.status" class="pill accent">当前</span>
            <button v-else class="link-btn" @click="preview(row)">查看出口</button>
          </template>
        </DataTable>
      </div>

      <aside class="spec-side">
        <div class="card">
          <div class="card-head"><h3 class="card-title">{{ selectedState?.name || current?.status }} · 出口</h3></div>
          <div class="checklist">
            <div v-for="action in actionsOf(selectedState?.name || current?.status)" :key="action.key" class="ck">
              <i class="on">→</i><span>{{ action.label }} → {{ action.next === '__prev__' ? `恢复至「${resumeTarget}」` : action.next }}<em class="muted"> · {{ permissionLabel(action.permission) }}</em></span>
            </div>
            <EmptyState v-if="!actionsOf(selectedState?.name || current?.status).length" :title="terminalState ? '终态不可恢复' : '该状态无人工出口'" :desc="terminalState ? '归档与终止没有反向动作，也不允许被其他动作拉回流程。' : '该状态由系统自动迁移，页面不提供推进动作。'" compact
            :error="loadError"
            @retry="load"
          />
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">阶段与关口</h3></div>
          <div v-for="stage in pipeline" :key="stage.key" class="list-row">
            <span class="k">{{ stage.name }}</span>
            <span class="v">{{ stage.gate }}</span>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { describeError } from '../../../api/errors'
import { projectApi } from '../../../services/projects'
import { useProjectStore } from '../../../stores/project'
import { useUiStore } from '../../../stores/ui'
import type { GateAction, StageRow } from '../../../services/types'
import { actionImpact, isDangerAction as isDanger, permissionLabel, useGateActionRunner } from '../../../composables/useGateActionRunner'
import type { Row } from '../../../services/types'
import PageHeader from '../../../components/ui/PageHeader.vue'
import HeadActions from '../../../components/ui/HeadActions.vue'
import EmptyState from '../../../components/ui/EmptyState.vue'
import StageRail from '../../../components/ui/StageRail.vue'
import StatCards from '../../../components/ui/StatCards.vue'
import DataTable, { type Column } from '../../../components/ui/DataTable.vue'

const projectStore = useProjectStore()
const route = useRoute()
const ui = useUiStore()
/** 概览与工作流读取失败的说明：空白阶段表与读取失败在界面上必须能分辨。 */
const loadError = ref('')
const states = ref<Row[]>([])
const pipeline = ref<Row[]>([])
const stages = ref<StageRow[]>([])
const allowed = ref<GateAction[]>([])
const selectedState = ref<Row | null>(null)
// 概览卡消费摘要聚合的指标与进度，工作流聚合负责阶段与可执行动作。
const kpis = ref<{ label: string; value: string }[]>([])
const progress = ref({ done: 0, total: 0, percent: 0 })
const recentOutputs = ref<Row[]>([])

const current = computed(() => projectStore.current)
// 暂停与异常只保留恢复动作；终态一律没有出口，页面口径与后端状态机一致。
const suspended = computed(() => ['已暂停', '异常中'].includes(String(current.value?.status ?? '')))
const resumeTarget = computed(() => String(current.value?.resumeTarget || '暂停前状态'))
const terminalState = computed(() => {
  const name = String(selectedState.value?.name || current.value?.status || '')
  return ['已归档', '已终止'].includes(name)
})

const columns: Column[] = [
  { key: 'name', label: '状态' },
  // 含义、进入条件与出口都是整句话，这一页让它们折行；不折会拉成三条极长的横条。
  { key: 'mean', label: '含义', wrap: true },
  { key: 'enter', label: '进入条件', wrap: true },
  { key: 'end', label: '出口', wrap: true },
]

function actionsOf(name?: string) {
  // 出口动作由后端状态下发（动作键、文案、权限与目标态），页面不再本地留一份状态机。
  const row = states.value.find((item) => String(item.name) === String(name ?? ''))
  return (row?.next ?? []) as GateAction[]
}

function pick(row: Row) {
  selectedState.value = row
}

function preview(row: Row) {
  selectedState.value = row
  ui.toast(`「${row.name}」出口 ${actionsOf(String(row.name)).length} 个`, 'info')
}

const { run } = useGateActionRunner({
  projectId: () => projectStore.currentId,
  status: () => current.value?.status,
  reload: load,
})

async function load() {
  loadError.value = ''
  // 直接刷新本页时外壳可能还没取到项目列表，当前项目编号还是空的；
  // 先补一次列表，避免发出一个项目段为空的请求（那只会换回 422）。
  await projectStore.ensureReady()
  // 从剧本工作台跳过来时地址里带着项目：以地址为准，不能沿用上一次选中的项目。
  const fromQuery = String(route.query.project ?? '')
  if (fromQuery && fromQuery !== projectStore.currentId) projectStore.select(fromQuery)
  if (!projectStore.currentId) {
    loadError.value = '还没有选定项目：请先在项目列表里选择一个项目，再回到这一页'
    return
  }
  // 概览与工作流各取一次：前者给指标与进度，后者给阶段链、状态定义与可执行动作。
  let summary: Row
  let workflow: Row
  try {
    ;[summary, workflow] = await Promise.all([
      projectApi.summary(projectStore.currentId),
      projectApi.workflow(projectStore.currentId),
    ])
  } catch (cause) {
    // 读取失败要说出来：空阶段链会被读成「这个项目还没有进入任何阶段」。
    loadError.value = describeError(cause)
    return
  }
  kpis.value = (summary.kpis ?? []) as { label: string; value: string }[]
  progress.value = (summary.progress ?? { done: 0, total: 0, percent: 0 }) as {
    done: number
    total: number
    percent: number
  }
  recentOutputs.value = ((summary.recent as Row | undefined)?.outputs ?? []) as Row[]
  pipeline.value = (workflow.stages ?? []) as Row[]
  states.value = (workflow.states ?? []) as Row[]
  stages.value = (workflow.stages ?? []) as StageRow[]
  allowed.value = (workflow.allowed_actions ?? []) as GateAction[]
  selectedState.value = states.value.find((row) => row.name === workflow.project?.status) ?? null
}

onMounted(load)
</script>
