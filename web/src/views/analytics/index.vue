<template>
  <section class="page">
    <PageHeader :kicker="scope === 'me' ? 'ANALYTICS / ME' : 'ANALYTICS / ENTERPRISE'" :title="scope === 'me' ? '我的产能' : '企业产能与成本'" desc="只展示聚合指标与来源说明；明细表默认脱敏。">
      <HeadActions>
        <button class="btn" :class="{ primary: scope === 'enterprise' }" @click="go('enterprise')">企业视角</button>
        <button class="btn" :class="{ primary: scope === 'me' }" @click="go('me')">个人视角</button>
      </HeadActions>
    </PageHeader>

    <div class="grid grid-4">
      <div v-for="(value, key) in kpis" :key="key" class="card stat-card">
        <small>{{ key }}</small>
        <b>{{ value }}</b>
      </div>
    </div>

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.5fr) minmax(300px, 1fr); margin-top: 18px">
      <div class="card">
        <div class="card-head"><h3 class="card-title">项目产能</h3><span class="card-sub">按项目聚合 · 含成本</span></div>
        <!-- 「集数」与「完成」并排，不写清前者是计划数，会被读成「有 1 集却没做完」。 -->
        <p class="table-note" role="note">
          集数按项目立项时填的计划集数计，成片是已做到交付的集数；两个数字不相等，说明这一部还在制作中，
          计划有、成片还没到。要看实际建了几集，点进项目的分集页更准。
        </p>
        <DataTable :columns="projectColumns" :rows="byProject" row-key="project" wide
            :error="loadError"
            @retry="load"
          />
      </div>
      <aside class="spec-side">
        <div class="card">
          <div class="card-head"><h3 class="card-title">阶段分布</h3></div>
          <div v-for="row in byStage" :key="row.stage" class="bar-row">
            <span>{{ row.stage }}</span>
            <div class="bar" style="flex: 1"><i :style="{ width: row.ratio }"></i></div>
            <b>{{ row.count }}</b>
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">任务构成</h3></div>
          <div v-for="row in taskMix" :key="row.kind" class="list-row">
            <span class="k">{{ row.kind }}</span>
            <span class="v">{{ row.count }} 次 · 失败 {{ row.failed }}</span>
          </div>
        </div>
      </aside>
    </div>

    <div class="card" style="margin-top: 18px">
      <div class="card-head">
        <h3 class="card-title">账单口径</h3>
        <span class="card-sub">{{ statementText }}</span>
        <button class="btn" :disabled="!session.can('cost.read')" :title="session.can('cost.read') ? undefined : permissionHint('cost.read')" @click="exportStatement">导出账单</button>
      </div>
      <DataTable :columns="statementColumns" :rows="statementRows" row-key="capability" wide
            :error="statementError"
            @retry="loadStatement"
          />
      <p v-if="statementHints.length" class="muted" style="margin-top: 8px">
        {{ statementHints.join('；') }}
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { permissionHint } from '../../config/permissions'
import { describeError } from '../../api/errors'
import { formatDateTime } from '../../composables/formatDateTime'
import { useRoute, useRouter } from 'vue-router'
import { analyticsApi } from '../../services/analytics'
import { costsApi } from '../../services/costs'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import type { Row } from '../../services/types.ts'
import {
  statementHintsOf,
  statementSummary,
  toStatementRows,
} from '../../composables/costStatement'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import DataTable, { type Column } from '../../components/ui/DataTable.vue'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const ui = useUiStore()

const scope = computed(() => (String(route.path).endsWith('/me') ? 'me' : 'enterprise'))
const payload = ref<Row>({})
/** 产能与账单两张表各记各的失败：一个接口断了不该让另一张表也显示成没有数据。 */
const loadError = ref('')
const statementError = ref('')

const kpis = computed<Record<string, string>>(() => {
  const raw = payload.value.kpis || {}
  const map: Record<string, string> = {}
  const labels: Record<string, string> = { projects: '在制项目', episodes: '成片集数', onTime: '准时率', cost: '成本合计', reuse: '资产复用率' }
  Object.entries(raw).forEach(([key, value]) => {
    const label = labels[key] || key
    map[label] = typeof value === 'number' && key === 'cost' ? `¥${value.toLocaleString('zh-CN')}` : String(value)
  })
  return map
})

const projectColumns: Column[] = [
  { key: 'project_name', label: '项目名称' },
  { key: 'project', label: '项目编号' },
  { key: 'episodes', label: '计划集数' },
  { key: 'done', label: '成片' },
  { key: 'stage', label: '阶段', pill: true },
  { key: 'cost', label: '成本', format: (row) => `¥${Number(row.cost || 0).toLocaleString('zh-CN')}` },
  // 没有质检报告时后端回破折号，直接摆出来像缺数据；写明「未质检」才是实情。
  { key: 'quality', label: '质量', format: (row) => (String(row.quality ?? '').trim() === '—' || !row.quality ? '未质检' : String(row.quality)) },
]

const byProject = computed<Row[]>(() => payload.value.by_project || [])
const byStage = computed<Row[]>(() => payload.value.by_stage || [])
const taskMix = computed<Row[]>(() => payload.value.task_mix || [])

/** 账单口径：企业视角看全量，个人视角只看自己可见项目，与后端可见范围一致。 */
const statement = ref<Row>({})
const statementRows = computed<Row[]>(() => toStatementRows(statement.value.groups as Row[]))
const statementText = computed(() => statementSummary(statement.value))
const statementHints = computed(() => statementHintsOf(statement.value))
const statementColumns: Column[] = [
  { key: 'name', label: '能力' },
  { key: 'unit', label: '计费单位' },
  { key: 'entries', label: '笔数' },
  { key: 'quantity', label: '数量' },
  { key: 'amount', label: '金额' },
  { key: 'failed', label: '失败金额' },
  { key: 'reconciliation', label: '对账' },
  { key: 'unitNote', label: '口径' },
]

async function loadStatement() {
  if (!session.can('cost.read')) return
  statementError.value = ''
  try {
    statement.value = await costsApi.statement()
  } catch (cause) {
    // 此前失败会静默清空账单，界面看起来像「这个月没有花费」。
    statement.value = {}
    statementError.value = describeError(cause)
  }
}

/** 导出账单：口径与页面同一份，导出后不回写任何数据。 */
async function exportStatement() {
  try {
    const blob = await costsApi.exportStatement()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    // 文件名与页面上其它导出一致：中文名加当天日期，落到对账人手里能直接认出来。
    link.download = `成本账单-${formatDateTime(new Date()).slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
    ui.toast('账单已导出', 'ok')
  } catch (error) {
    ui.toast(error instanceof Error ? error.message : '账单导出失败', 'bad')
  }
}

function go(target: 'enterprise' | 'me') {
  router.push(`/analytics/${target}`)
}

async function load() {
  loadError.value = ''
  try {
    payload.value = await analyticsApi.get(scope.value)
  } catch (cause) {
    loadError.value = describeError(cause)
  }
  await loadStatement()
}

watch(scope, load)
onMounted(load)
</script>
