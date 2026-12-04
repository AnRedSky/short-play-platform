<template>
  <section class="page">
    <PageHeader kicker="POST / DELIVERY" title="交付包" desc="交付执行：清单齐备、终审通过、校验和留存后冻结版本；交付后不可回退。">
      <HeadActions>
        <button class="btn" @click="$router.push('/post/review')">最终审核</button>
        <button class="btn" @click="audit">一致性巡检</button>
        <button class="btn" :disabled="!auditRows.length" :title="auditRows.length ? '按本次巡检结果导出差异明细' : '先点「一致性巡检」；巡检没有差异时没有可导出的明细'" @click="exportAudit">导出差异清单</button>
        <button class="btn danger" v-if="projectStore.current?.status === '已完成'" :disabled="!session.can('delivery.execute')" :title="session.can('delivery.execute') ? undefined : permissionHint('delivery.execute')" @click="deliver">生成并交付</button>
      </HeadActions>
    </PageHeader>

    <StatCards :items="[
      { label: '交付记录', value: deliveries.length },
      { label: '清单就绪', value: checklist.filter(i => i.status === '已就绪').length + ' / ' + checklist.length },
      { label: '当前状态', value: projectStore.current?.status ?? '—' },
      { label: '冻结版本', value: deliveries.filter(d => d.frozen).length },
    ]" />

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.5fr) minmax(320px, 1fr); margin-top: 18px; align-items: start">
      <div style="display: grid; gap: 14px">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">交付清单</h3>
            <div class="head-inline">
              <span class="card-sub">{{ readyCount }} / {{ checklist.length }} 项已就绪</span>
              <button v-if="checklist.length" class="link-btn" @click="showAllChecklist = !showAllChecklist">
                {{ showAllChecklist ? '收起明细' : '查看明细' }}
              </button>
            </div>
          </div>
          <p v-if="checklistReady && !showAllChecklist" class="checklist-note">
            {{ pendingNote }}
          </p>
          <DataTable
            v-if="showAllChecklist || !checklistReady"
            :columns="checkColumns"
            :rows="checklist"
            row-key="item"
            empty-title="交付清单还没有生成"
            empty-hint="清单随项目推进到交付阶段生成；先完成成片渲染与终审通过。"
            :error="loadError"
            @retry="load"
          />
        </div>

        <div class="card">
          <div class="card-head">
            <h3 class="card-title">追溯索引</h3>
            <div class="head-inline">
              <span class="card-sub">{{ traceSummaryText(trace) }}</span>
            </div>
          </div>
          <p v-if="!trace.length" class="checklist-note">还没有成片，出片后这里会逐集列出成片追溯到剧本、计划、时间线与报告的完整链。</p>
          <div v-for="row in trace" :key="`trace-${row.episode}`" class="trace-row">
            <details>
              <summary>
                <b>{{ traceHeadline(row) }}</b>
                <span v-if="row.archived" class="trace-tag">{{ row.archived.file }} · {{ row.archived.source }}</span>
              </summary>
              <ul class="trace-steps">
                <li v-for="step in row.steps" :key="`${row.episode}-${step.step}`" :class="{ broken: !step.ok, drifted: step.drifted }">
                  <i>{{ step.ok ? '✓' : '✕' }}</i>
                  <span>{{ traceStepText(step) }}</span>
                </li>
              </ul>
            </details>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3 class="card-title">交付记录</h3></div>
          <DataTable
            :columns="deliveryColumns"
            :rows="deliveries"
            row-key="id"
            clickable
            empty-title="还没有交付记录"
            empty-hint="交付清单全部就绪、项目状态为「已完成」后，右上角「生成并交付」才会放行；交付后不可回退。"
            @row-click="open"
            :error="loadError"
            @retry="load"
          />
        </div>
      </div>

      <aside class="spec-side">
        <div v-if="auditRows.length" class="card">
          <div class="card-head"><h3 class="card-title">巡检差异</h3></div>
          <ul class="checklist">
            <li v-for="row in auditRows" :key="`${row.code}-${row.episode}`">
              <b>{{ row.episode ? `第 ${row.episode} 集` : '整项目' }}</b>
              <span>{{ row.level }} · {{ row.text }}</span>
            </li>
          </ul>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">交付前置</h3></div>
          <div class="checklist">
            <div class="ck"><i :class="{ on: finalReviewed }">{{ finalReviewed ? '✓' : '' }}</i><span>终审通过</span></div>
            <div class="ck"><i :class="{ on: checklistReady }">{{ checklistReady ? '✓' : '' }}</i><span>必需清单齐备</span></div>
            <div class="ck"><i :class="{ on: !consistencyReason }">{{ consistencyReason ? '' : '✓' }}</i><span>成片与时间线、终审一致</span></div>
            <div class="ck"><i class="on">✓</i><span>校验和计算并留存</span></div>
            <div class="ck"><i class="on">✓</i><span>交付后冻结，不覆盖历史</span></div>
          </div>
          <div v-if="!finalReviewed" class="notice warn" style="margin-top: 10px">当前状态为「{{ projectStore.current?.status }}」，需终审通过后才能交付。</div>
          <div v-if="consistencyReason" class="notice warn" style="margin-top: 10px">
            {{ consistencyReason }}，处理后才能生成交付包。
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">交付规格</h3></div>
          <dl class="kv-lite">
            <dt>画幅</dt><dd>{{ projectStore.current?.ratio }}</dd>
            <dt>时长</dt><dd>{{ projectStore.current?.duration }}</dd>
            <dt>语言</dt><dd>{{ projectStore.current?.language }}</dd>
            <dt>字幕</dt><dd>简体中文 · 内嵌 + 外挂</dd>
            <dt>命名</dt><dd>{{ projectStore.current?.id }}_EPxx_V1.mp4</dd>
          </dl>
        </div>
      </aside>
    </div>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeDelivery ? `交付包 ${activeDelivery.id}` : '交付包详情'"
      :subtitle="activeDelivery?.status || '未找到该交付包'"
      @close="panel.close"
    >
      <div v-if="activeDelivery" style="display: grid; gap: 12px">
        <div class="act-bar">
          <button class="btn primary" :disabled="!session.can('delivery.read')" :title="session.can('delivery.read') ? undefined : permissionHint('delivery.read')" @click="download(activeDelivery)">下载交付包</button>
        </div>
        <dl class="kv-lite">
          <dt>交付包</dt><dd>{{ activeDelivery.id }}</dd>
          <dt>项目</dt><dd>{{ activeDelivery.project }}</dd>
          <dt>版本</dt><dd>{{ activeDelivery.version }}</dd>
          <dt>集数</dt><dd>{{ activeDelivery.episodes }} 集</dd>
          <!-- 解压后比这里显示的多一个文件，是被压进包里的清单，得先说清，否则会被当成丢件。 -->
          <dt>文件</dt><dd>{{ activeDelivery.files }} 个交付文件，另附包内清单 manifest.json</dd>
          <dt>体积</dt><dd>{{ activeDelivery.size }}</dd>
          <dt>校验和</dt><dd>{{ activeDelivery.checksum }}（按整包计算，解压前核对）</dd>
          <dt>接收方</dt><dd>{{ activeDelivery.receiver }}</dd>
          <dt>审核人</dt><dd>{{ activeDelivery.reviewer }}</dd>
          <dt>交付时间</dt><dd>{{ activeDelivery.at }}</dd>
          <dt>状态</dt><dd>{{ activeDelivery.status }}</dd>
          <dt>冻结</dt><dd>{{ activeDelivery.frozen ? '已冻结，不可覆盖' : '未冻结' }}</dd>
        </dl>
        <div class="notice info">交付包生成后冻结，包内文件与校验和不再改动；同一项目只冻结一个交付包，重复交付会被拦下，需要新的对外版本请另立项重走审核与交付。</div>
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">包内追溯链</h3>
            <div class="head-inline">
              <button class="link-btn" @click="loadPackageTrace(activeDelivery.id)">按包展开</button>
            </div>
          </div>
          <p v-if="!packageTrace.length" class="checklist-note">点「按包展开」可按冻结清单回放这一包的追溯链，包内每集都能展开到剧本与报告。</p>
          <p v-else class="checklist-note">{{ traceSummaryText(packageTrace) }}</p>
          <div v-for="row in packageTrace" :key="`pkg-trace-${row.episode}`" class="trace-row">
            <details>
              <summary>
                <b>{{ traceHeadline(row) }}</b>
                <span v-if="row.archived" class="trace-tag">{{ row.archived.file }} · {{ row.archived.source }}</span>
              </summary>
              <ul class="trace-steps">
                <li v-for="step in row.steps" :key="`pkg-${row.episode}-${step.step}`" :class="{ broken: !step.ok, drifted: step.drifted }">
                  <i>{{ step.ok ? '✓' : '✕' }}</i>
                  <span>{{ traceStepText(step) }}</span>
                </li>
              </ul>
            </details>
          </div>
        </div>
      </div>
      <p v-else class="muted">记录不存在：链接中的交付包可能已删除。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { permissionHint } from '../../../config/permissions'
import { describeError } from '../../../api/errors'
import { postApi } from '../../../services/post'
import { useRoutePanel } from '../../../composables/useRoutePanel'
import { consistencyBlockReason, deliveryBlockReason, finalReviewed as reviewPassed } from '../../../composables/postGate'
import { traceHeadline, traceStepText, traceSummaryText } from '../../../composables/deliveryTrace'
import { useSessionStore } from '../../../stores/session'
import { useProjectStore } from '../../../stores/project'
import { checklistNote } from '../../../composables/deliveryChecklist'
import { useUiStore } from '../../../stores/ui'
import type { Row } from '../../../services/types.ts'
import PageHeader from '../../../components/ui/PageHeader.vue'
import HeadActions from '../../../components/ui/HeadActions.vue'
import StatCards from '../../../components/ui/StatCards.vue'
import DataTable, { type Column } from '../../../components/ui/DataTable.vue'
import AppDrawer from '../../../components/ui/AppDrawer.vue'

const session = useSessionStore()
const projectStore = useProjectStore()
const ui = useUiStore()

const deliveries = ref<Row[]>([])
/** 交付包与清单读取失败的说明：空白表与读取失败在界面上必须能分辨。 */
const loadError = ref('')
const checklist = ref<Row[]>([])
const consistency = ref<Row[]>([])
const auditRows = ref<Row[]>([])
const trace = ref<Row[]>([])
const packageTrace = ref<Row[]>([])
const showAllChecklist = ref(false)
const panel = useRoutePanel('post-delivery')
const activeDelivery = computed(() => deliveries.value.find((row) => String(row.id) === panel.activeId.value) ?? null)

const checkColumns: Column[] = [
  { key: 'item', label: '交付物' },
  { key: 'required', label: '必需', width: '56px', format: (row) => (row.required ? '是' : '否') },
  { key: 'status', label: '状态', pill: true, width: '96px' },
]

const deliveryColumns: Column[] = [
  { key: 'id', label: '交付包', mono: true, nowrap: true, width: '116px' },
  { key: 'version', label: '版本', width: '64px', nowrap: true },
  { key: 'episodes', label: '集数', width: '56px', nowrap: true },
  { key: 'status', label: '状态', pill: true, width: '96px' },
  { key: 'receiver', label: '接收方', width: '96px', nowrap: true },
  { key: 'at', label: '交付时间', mono: true, nowrap: true },
]

const readyCount = computed(() => checklist.value.filter((item) => item.status === '已就绪').length)
const checklistReady = computed(() => checklist.value.every((item) => item.status === '已就绪' || !item.required))
/**
 * 终审通过只看项目是否已经过终审环节：交付之后状态会变成「已交付」，
 * 若仍按「已完成」判断，交付页会在交付成功那一刻改口说「需终审通过后才能交付」。
 */
const finalReviewed = computed(() => reviewPassed(projectStore.current))
/**
 * 折叠态的一句话说明：必需项齐备不等于每一项都齐备。
 * 一律说「全部就绪」会在只剩封面、说明这类非必需项时自我矛盾（表头明明写着 7 / 10）。
 */
const pendingNote = computed(() =>
  checklistNote(checklist.value, { delivered: deliveries.value.length > 0 }).text,
)
/** 交付前一致性差异：后端逐集比对成片、时间线与终审快照，页面直接给第一条差异。 */
const consistencyReason = computed(() => consistencyBlockReason(consistency.value))

async function load() {
  loadError.value = ''
  try {
    const [deliveryRows, checkRows, consistencyRows, traceRows] = await Promise.all([
      postApi.deliveries(projectStore.currentId),
      postApi.deliveryChecklist(projectStore.currentId),
      postApi.deliveryConsistency(projectStore.currentId),
      postApi.deliveryTrace(projectStore.currentId),
    ])
    deliveries.value = deliveryRows.rows
    checklist.value = checkRows.rows
    consistency.value = consistencyRows.rows
    trace.value = traceRows.rows
  } catch (cause) {
    // 读取失败要说出来：空清单会被读成「这个项目没有任何交付物」。
    loadError.value = describeError(cause)
  }
}

/** 按已冻结的包回放追溯链：看的是这一包当时冻结的那一版，而不是当前最新成片。 */
async function loadPackageTrace(deliveryId: string) {
  const rows = await postApi.packageTrace(String(deliveryId))
  packageTrace.value = rows.rows
  if (!rows.rows.length) ui.toast('这个交付包内没有成片，追溯链为空', 'bad')
}

function open(row: Row) {
  packageTrace.value = []
  panel.open(String(row.id ?? ''))
}

/** 跨对象一致性巡检：按项目跑一轮，差异条数直接进提示，明细列在侧栏。 */
async function audit() {
  const projectRef = projectStore.currentId
  if (!projectRef) {
    ui.toast('尚未选中项目，无法巡检', 'bad')
    return
  }
  const rows = await postApi.runConsistencyAudit(projectRef)
  auditRows.value = rows
  ui.toast(
    rows.length ? `巡检发现 ${rows.length} 处差异，按明细处理后重新巡检` : '巡检通过，未发现不一致',
    rows.length ? 'bad' : 'ok',
  )
}

/** 差异清单导出：文件名带项目编号，避免多次巡检互相覆盖。 */
async function exportAudit() {
  const projectRef = projectStore.currentId
  if (!projectRef) return
  const blob = await postApi.exportConsistencyAudit(projectRef)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `一致性差异清单-${projectStore.current?.id ?? '项目'}.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  ui.toast('差异清单已开始下载')
}

/** 交付接收方目前固定为企业内容库：确认框里要点名，别让人不知道这一包交给谁。 */
const DELIVERY_RECEIVER = '企业内容库'

async function deliver() {
  const blocked = deliveryBlockReason(projectStore.current, checklist.value, consistency.value)
  if (blocked) {
    ui.toast(blocked, 'bad')
    return
  }
  const yes = await ui.confirm(
    '生成并交付',
    `将为《${projectStore.current?.name}》生成 ${projectStore.current?.episodes} 集交付包，交给「${DELIVERY_RECEIVER}」并冻结版本 V1。交付后不可回退。`,
    true,
  )
  if (!yes) return
  await postApi.createDelivery({ project: projectStore.currentId, episodes: projectStore.current?.episodes, receiver: DELIVERY_RECEIVER })
  ui.toast('交付包已生成并冻结')
  await projectStore.load()
  await load()
}

async function download(row: Row) {
  const id = String(row.id ?? '')
  if (!id) {
    ui.toast('交付包编号缺失，无法下载', 'bad')
    return
  }
  const blob = await postApi.downloadDelivery(id)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${id}.zip`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  ui.toast(`交付包 ${id} 已开始下载`)
}

watch(() => projectStore.currentId, () => {
  if (panel.isOpen.value) panel.close()
  load()
})
onMounted(load)
</script>

<style scoped>
.head-inline {
  display: flex;
  align-items: center;
  gap: 12px;
}

.checklist-note {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.trace-row {
  border-top: 1px solid var(--line);
  padding-top: 8px;
  margin-top: 8px;
  font-size: 12px;
}

.trace-row summary {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  list-style: none;
}

.trace-tag {
  color: var(--muted);
  font-family: var(--mono, monospace);
  font-size: 11px;
}

.trace-steps {
  list-style: none;
  margin: 8px 0 0;
  padding: 0 0 0 4px;
  display: grid;
  gap: 6px;
}

.trace-steps li {
  display: flex;
  gap: 6px;
  color: var(--muted);
  line-height: 1.55;
}

.trace-steps li i {
  font-style: normal;
  color: var(--ok, #3aa675);
}

.trace-steps li.broken i {
  color: var(--bad, #d9534f);
}

.trace-steps li.drifted span {
  color: var(--warn, #d59b32);
}
</style>
