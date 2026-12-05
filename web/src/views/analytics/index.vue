<template>
  <section class="page">
    <PageHeader :kicker="scope === 'me' ? 'ANALYTICS / ME' : 'ANALYTICS / ENTERPRISE'" :title="scope === 'me' ? '我的产能' : '企业产能与成本'" :desc="scopeDesc">
      <HeadActions>
        <button class="btn" :class="{ primary: scope === 'enterprise' }" @click="go('enterprise')">企业视角</button>
        <button class="btn" :class="{ primary: scope === 'me' }" @click="go('me')">个人视角</button>
      </HeadActions>
    </PageHeader>

    <div class="grid grid-4">
      <!-- 接口断了不能整块当作「没有指标」：四个数字凭空消失，看着像这家公司没有在制项目。 -->
      <template v-if="loadError">
        <div class="card stat-card">
          <small>指标没取到</small>
          <b>{{ loadError }}</b>
          <button class="link-btn" @click="load">重新加载</button>
        </div>
      </template>
      <template v-else>
        <div v-for="(value, key) in kpis" :key="key" class="card stat-card">
          <small>{{ key }}</small>
          <b>{{ value }}</b>
        </div>
      </template>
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
            empty-title="还没有可统计的项目"
            empty-hint="在项目列表新建第一部片子后，这里会按项目汇总产能、成本与质量；已有项目却为空时先清空页面上方的筛选。"
          />
      </div>
      <aside class="spec-side">
        <div class="card">
          <div class="card-head"><h3 class="card-title">阶段分布</h3></div>
          <p v-if="loadError" class="muted">阶段分布没取到，看上面的失败原因重新加载。</p>
          <template v-else-if="!byStage.length">
            <EmptyState compact title="还没有项目" desc="新建第一部片子后，各阶段占多少会显示在这里。" />
          </template>
          <template v-else>
            <div v-for="row in byStage" :key="row.stage" class="bar-row">
              <span>{{ row.stage }}</span>
              <div class="bar" style="flex: 1"><i :style="{ width: row.ratio }"></i></div>
              <b>{{ row.count }}</b>
            </div>
          </template>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">任务构成</h3></div>
          <p v-if="loadError" class="muted">任务构成没取到，看上面的失败原因重新加载。</p>
          <template v-else-if="!taskMix.length">
            <EmptyState compact title="还没有生成任务" desc="在创作台发起生成、渲染或配音后，会按任务类型汇总到这里。" />
          </template>
          <template v-else>
            <div v-for="row in taskMix" :key="row.kind" class="list-row">
              <span class="k">{{ row.kind }}</span>
              <span class="v">{{ row.count }} 次 · 失败 {{ row.failed }}</span>
            </div>
          </template>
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
            empty-title="还没有计费流水"
            empty-hint="生成任务按实际用量自动记账；先在创作台跑一次生成或配音，这里会按能力族汇总金额。"
          />
      <p v-if="statementHints.length" class="muted" style="margin-top: 8px">
        {{ statementHints.join('；') }}
      </p>
    </div>

    <!-- 台账自检：单位口径修复前写入的行会把几百词元记成上千元，这里把对不上的行摆出来，不自动改数。 -->
    <div class="card" style="margin-top: 18px">
      <div class="card-head">
        <h3 class="card-title">台账自检</h3>
        <span class="card-sub">{{ ledgerSummary }}</span>
        <button
          v-if="ledgerMismatched"
          class="btn"
          :disabled="!session.can('cost.manage') || repairing"
          :title="session.can('cost.manage') ? '按单价折算的复算值回填历史行，原始金额进审计' : permissionHint('cost.manage')"
          @click="repairLedger"
        >
          {{ repairing ? '正在回填…' : '按复算回填' }}
        </button>
      </div>
      <p class="table-note" role="note">{{ ledgerNote }}</p>
      <DataTable
        v-if="ledgerRows.length"
        :columns="ledgerColumns"
        :rows="ledgerRows"
        row-key="id"
        wide
        :error="ledgerError"
        @retry="loadLedgerCheck"
        empty-title="没有需要核对的行"
        empty-hint="台账每一行的金额都与按单位折算的复算结果一致。"
      />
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
import EmptyState from '../../components/ui/EmptyState.vue'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const ui = useUiStore()

const scope = computed(() => (String(route.path).endsWith('/me') ? 'me' : 'enterprise'))
/** 两个视角的数字本来就该不一样；不写清差别，切过来会以为项目少了。 */
const scopeDesc = computed(() =>
  scope.value === 'me'
    ? '只统计归你负责的项目与产出；比企业视角少，是因为别人负责的项目不在这个口径里。'
    : '全部项目的聚合口径；成本按实际产生的计费流水汇总，没有流水就是零。',
)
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

/** 台账自检：与账单同一份可见范围，只读比对；取不到时说清原因，不假装一致。 */
const ledger = ref<Row>({})
const ledgerError = ref('')
const ledgerRows = computed<Row[]>(() => (ledger.value.samples as Row[]) || [])
const ledgerChecked = computed(() => Number(ledger.value.checked ?? 0))
const ledgerMismatched = computed(() => Number(ledger.value.mismatched ?? 0))
const ledgerSummary = computed(() => {
  if (ledgerError.value) return '自检没取到'
  if (!ledgerChecked.value) return '台账里还没有计费流水'
  if (!ledgerMismatched.value) return `${ledgerChecked.value} 行口径一致`
  return `${ledgerChecked.value} 行中 ${ledgerMismatched.value} 行待核对`
})
const ledgerNote = computed(() => {
  if (ledgerError.value) return `自检没取到：${ledgerError.value}`
  if (!ledgerChecked.value) return '跑过一次生成后，这里会按单位折算逐行复算，把与账面对不上的行列出来。'
  if (!ledgerMismatched.value) {
    return '每一行的金额都与「单价 × 数量 ÷ 单位折算」的复算结果一致，账单可以直接对外。'
  }
  const booked = Number(ledger.value.booked || 0).toFixed(2)
  const expected = Number(ledger.value.expected || 0).toFixed(2)
  const gap = Number(ledger.value.gap || 0).toFixed(2)
  return `账面合计 ¥${booked}，按当前单价复算应为 ¥${expected}，差 ¥${gap}。多为单位口径修复前写入，系统不自动改数，请逐行核对后处置；下表只列前 ${ledgerRows.value.length} 行。`
})
const ledgerColumns: Column[] = [
  { key: 'id', label: '流水号' },
  { key: 'project', label: '项目' },
  { key: 'capability_text', label: '能力' },
  { key: 'quantity', label: '数量' },
  { key: 'unit', label: '单位' },
  { key: 'unit_price', label: '单价' },
  { key: 'booked', label: '账面金额', format: (row) => `¥${Number(row.booked || 0).toFixed(2)}` },
  { key: 'expected', label: '复算金额', format: (row) => `¥${Number(row.expected || 0).toFixed(2)}` },
  { key: 'gap', label: '差额', format: (row) => `¥${Number(row.gap || 0).toFixed(2)}` },
  { key: 'at', label: '记账时间' },
]

async function loadLedgerCheck() {
  if (!session.can('cost.read')) return
  ledgerError.value = ''
  try {
    ledger.value = await costsApi.ledgerCheck()
  } catch (cause) {
    ledger.value = {}
    ledgerError.value = describeError(cause)
  }
}

/** 回填历史行：先预演拿到准确影响面，再让用户确认；确认后才写库并写审计。 */
const repairing = ref(false)
async function repairLedger() {
  if (repairing.value) return
  repairing.value = true
  try {
    const preview = await costsApi.ledgerRepair(true)
    const rows = Number(preview.repaired || 0)
    if (!rows) {
      ui.toast('没有需要回填的行，台账已与当前口径一致', 'info')
      await loadLedgerCheck()
      return
    }
    const booked = Number(preview.booked || 0).toFixed(2)
    const expected = Number(preview.expected || 0).toFixed(2)
    const projectCount = new Set((preview.changes as Row[]).map((row) => row.project)).size
    const ok = await ui.confirm(
      '按复算回填台账',
      `将把 ${rows} 行金额改为按单价折算的复算值，合计从 ¥${booked} 变为 ¥${expected}，并重算 ${projectCount} 个项目的累计成本。原始金额写入审计记录，之后可追溯；口径正确的行不会改动。`,
      true,
    )
    if (!ok) return
    const result = await costsApi.ledgerRepair(false)
    const skipped = Number(result.skipped || 0)
    ui.toast(
      `已回填 ${Number(result.repaired || 0)} 行台账${skipped ? `，${skipped} 行因单价为零未动` : ''}`,
      skipped ? 'info' : 'ok',
    )
    await load()
  } catch (error) {
    ui.toast(error instanceof Error ? error.message : '回填没有成功，台账未改动', 'bad')
  } finally {
    repairing.value = false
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
  await loadLedgerCheck()
}

watch(scope, load)
onMounted(load)
</script>
