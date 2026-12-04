<template>
  <section class="page">
    <PageHeader kicker="QUALITY / REPORTS" title="质量报告" desc="质检是独立检测能力，不由生成模型自评；阻断项未清零不得进入终审。">
      <HeadActions>
        <button class="btn" @click="$router.push('/quality/rework')">返工台账</button>
        <button class="btn primary" :disabled="!canOperate || Boolean(stageBlock)" :title="runTitle" @click="runCheck">执行质检</button>
      </HeadActions>
    </PageHeader>

    <!-- 缺权限时按钮留着但灰着，这里说明缺什么、谁能给、去哪儿给。 -->
    <p v-if="deniedHint" class="perm-note" role="note">{{ deniedHint }}</p>
    <!-- 阶段不对时同样先说清楚，并给出唯一能改阶段的那个页面。 -->
    <div v-if="stageBlock" class="perm-note perm-note-action" role="note">
      <span>{{ stageBlock }}</span>
      <button class="btn small" @click="$router.push('/projects/lifecycle')">打开生命周期与状态机</button>
    </div>

    <StatCards :items="[
      { label: '报告', value: reports.length },
      { label: '通过', value: reports.filter(row => row.result === 'PASS').length },
      { label: '待复核', value: reports.filter(row => row.result === 'REVIEW_REQUIRED').length },
      { label: '阻断', value: reports.filter(row => row.result === 'FAIL').length },
    ]" />

    <div class="card" style="margin: 14px 0">
      <div class="card-head">
        <h3 class="card-title">整剧质检</h3>
        <span class="pill" :class="seriesTone">{{ seriesResultLabel(series?.result) }}</span>
      </div>
      <p class="card-sub">{{ seriesCoverageText(series) }} · {{ missingEpisodesText(series) }}</p>
      <template v-if="series">
        <p class="muted" style="margin: 6px 0">{{ series.conclusion }}</p>
        <div v-if="seriesHints.length" class="notice" :class="seriesTone === 'bad' ? 'warn' : ''">
          <span v-for="hint in seriesHints" :key="hint" style="display: block">{{ hint }}</span>
        </div>
        <div class="spec-grid" style="grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 10px">
          <div>
            <div class="card-sub" style="margin-bottom: 6px">规则命中（按集去重）</div>
            <div v-for="rule in seriesRules" :key="rule.rule" class="list-row">
              <span class="k">{{ rule.rule }} · {{ rule.dimension }}</span>
              <span class="v">{{ ruleLine(rule) }}</span>
            </div>
            <EmptyState v-if="!seriesRules.length" title="暂无规则命中" desc="逐集结论未发现需要处理的问题项。" compact />
          </div>
          <div>
            <div class="card-sub" style="margin-bottom: 6px">同角色跨集问题</div>
            <div v-for="row in seriesCharacters" :key="row.character" class="list-row">
              <span class="k">{{ row.character }} <StatusPill :status="String(row.level)" /></span>
              <span class="v">{{ characterLine(row) }}</span>
            </div>
            <EmptyState v-if="!seriesCharacters.length" title="无跨集角色问题" desc="角色基线未偏离，角色维度质检也没有跨集命中。" compact />
            <div v-if="seriesConsistency.length" class="card-sub" style="margin: 10px 0 6px">交付一致性差异</div>
            <div v-for="row in seriesConsistency" :key="`${row.code}-${row.episode}-${row.text}`" class="list-row">
              <span class="k">{{ row.code }}</span>
              <span class="v">{{ consistencyLine(row) }}</span>
            </div>
          </div>
        </div>
        <div v-if="pendingReviewNote" class="perm-note perm-note-action" role="note" style="margin-top: 10px">
          <span>{{ pendingReviewNote }}</span>
          <button
            class="btn small"
            :disabled="!canReview"
            :title="canReview ? undefined : permissionHint('final.review')"
            @click="$router.push('/post/review')"
          >打开最终成片审核</button>
        </div>
      </template>
      <EmptyState v-else title="尚未生成整剧报告" desc="在左侧选择项目并按集跑过质检后，这里会汇总逐集结论与跨集问题。" compact />
    </div>

    <div class="toolbar act-bar" style="margin: 14px 0">
      <select v-model="level" class="filter">
        <option value="">全部级别</option>
        <option v-for="item in levels" :key="item" :value="item">{{ item }}</option>
      </select>
      <span class="filter-count">{{ visible.length }} 份报告</span>
    </div>

    <div class="spec-grid" style="grid-template-columns: minmax(0, 1.5fr) minmax(320px, 1fr); align-items: start">
      <div class="card">
        <div class="card-head"><h3 class="card-title">报告</h3><span class="card-sub">点击行查看报告详情与问题项</span></div>
        <DataTable :columns="columns" :rows="visible" row-key="id" clickable @row-click="open"
            :filtered="Boolean(level)"
            empty-title="还没有质检报告"
            empty-hint="在「分集成片」对某一集提交质检后，结论、阻断项与规则快照会汇总到这里。"
            :error="loadError"
            @retry="load"
          />
      </div>

      <aside class="spec-side">
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">问题项</h3>
            <span class="pill warn">{{ focusIssues.length }}</span>
          </div>
          <p class="card-sub" style="margin-bottom: 8px">{{ focusReport?.id || '未选择报告' }} · 高风险 {{ focusHigh.length }} 项</p>
          <div v-for="issue in focusIssues" :key="issue.report + issue.dim + issue.where" class="list-row">
            <span class="k">{{ issue.dim }} · {{ issue.where }}</span>
            <span class="v"><StatusPill :status="issueRiskLabel(issue)" /> {{ issueStatus(issue) }}</span>
            <p class="muted" style="grid-column: 1 / -1; margin: 4px 0 0">{{ issue.action }}</p>
          </div>
          <EmptyState v-if="!focusIssues.length" title="本报告无问题项" desc="全部阻断项检查通过，可进入终审。" compact />
        </div>
        <div class="card">
          <div class="card-head"><h3 class="card-title">检测层级</h3></div>
          <div v-for="row in levelRows" :key="row.level" class="list-row">
            <span class="k">{{ row.level }}</span>
            <span class="v">{{ row.object }}</span>
          </div>
        </div>
      </aside>
    </div>

    <!-- 规则库条目多、每条有参数与建议，挤在 320px 侧栏里只能逐字折行；
         移到报表下方整行铺开，按卡片网格扫描，版本与调整入口保持在原位。 -->
    <section class="card rules-card">
      <div class="card-head">
        <div>
          <h3 class="card-title">质量规则</h3>
          <p class="card-sub">{{ rules.length }} 条启用 · 调整即生成新版本，历史报告仍按原版本复现</p>
        </div>
      </div>

      <div v-if="rules.length" class="rule-grid">
        <article v-for="rule in rules" :key="rule.code" class="rule-item">
          <header class="rule-head">
            <span class="rule-code">{{ rule.code }}</span>
            <StatusPill :status="ruleSeverityLabel(rule)" />
          </header>
          <p class="rule-meta">{{ rule.dimension }} · {{ ruleVersionText(rule) }}</p>
          <p class="rule-line">{{ ruleScopeText(rule) }} · 建议：{{ rule.action }}</p>
          <footer class="rule-actions">
            <button class="btn small" @click="openRuleVersions(rule)">版本历史</button>
            <button class="btn small" :disabled="!session.can('quality.operate')" :title="session.can('quality.operate') ? undefined : permissionHint('quality.operate')" @click="openRuleEditor(rule)">调整规则</button>
          </footer>
        </article>
      </div>
      <EmptyState v-else title="规则库为空" desc="质检规则由平台内置目录初始化，可按层级调整。" compact />

      <div v-if="historyRuleCode" class="rule-history">
        <div class="card-head">
          <h3 class="card-title">{{ historyRuleCode }} 版本</h3>
          <button class="btn small" @click="closeRuleVersions">收起</button>
        </div>
        <div v-for="item in ruleHistory" :key="item.version" class="list-row">
          <span class="k">第 {{ item.version }} 版 · {{ item.at ? String(item.at).slice(0, 16) : '—' }}</span>
          <span class="v">{{ ruleSeverityLabel(item) }}</span>
          <p>
            改动：{{ (item.changedFields || []).join('、') || '—' }}；说明：{{ item.note || '—' }}
          </p>
        </div>
        <EmptyState v-if="!ruleHistory.length" title="暂无版本记录" desc="规则自首版起未调整过。" compact />
      </div>
    </section>

    <AppDrawer
      :open="panel.isOpen.value"
      :title="activeReport ? `${activeReport.id} · ${activeReport.object}` : '质检报告详情'"
      :subtitle="activeReport ? `${activeReport.level} · ${cleanReportText(activeReport.version)}` : '未找到该报告'"
      @close="panel.close"
    >
      <div v-if="activeReport" style="display: grid; gap: 12px">
        <dl class="kv-lite">
          <dt>报告</dt><dd>{{ activeReport.id }}</dd>
          <dt>检测对象</dt><dd>{{ activeReport.object }}</dd>
          <dt>检测层级</dt><dd>{{ activeReport.level }}</dd>
          <dt>版本</dt><dd>{{ cleanReportText(activeReport.version) }}</dd>
          <dt>结论</dt><dd><StatusPill :status="activeReport.result" /></dd>
          <dt>检查项</dt><dd>{{ activeReport.items }}</dd>
          <dt>问题统计</dt><dd>问题 {{ activeReport.issues }} / 待复核 {{ activeReport.review }} / 阻断 {{ activeReport.fail }}</dd>
          <dt>检测能力</dt><dd>{{ activeReport.engine }}</dd>
          <dt>规则集</dt><dd>第 {{ activeReport.rulesetVersion ?? 1 }} 版 · {{ activeReport.ruleCount ?? activeReport.items ?? 0 }} 条规则（生成时快照）</dd>
          <dt>执行时间</dt><dd>{{ activeReport.at }}</dd>
          <dt v-if="activeReport.acceptedBy">确认人</dt><dd v-if="activeReport.acceptedBy">{{ activeReport.acceptedBy }}</dd>
          <dt v-if="activeReport.acceptedAt">确认时间</dt><dd v-if="activeReport.acceptedAt">{{ activeReport.acceptedAt }}</dd>
          <dt>说明</dt><dd>{{ cleanReportText(activeReport.note) || '—' }}</dd>
        </dl>

        <div class="card" style="box-shadow: none; border: 1px solid var(--line)">
          <div class="card-head">
            <h3 class="card-title">规则快照</h3>
            <span class="card-sub">按生成时的版本复现，不受后续调整影响</span>
          </div>
          <div v-for="rule in activeReport.rules || []" :key="rule.code" class="list-row">
            <span class="k">{{ rule.code }} · {{ rule.dimension }}</span>
            <span class="v">{{ ruleSeverityLabel(rule) }} · 第 {{ rule.version }} 版</span>
            <p class="muted" style="grid-column: 1 / -1; margin: 4px 0 0">
              {{ rule.scope && rule.scope.length ? `另生效于 ${rule.scope.join('、')}` : `仅${rule.level}` }}
              <template v-if="rule.params && Object.keys(rule.params).length">
                · 参数：{{ Object.entries(rule.params).map(([key, value]) => `${key}=${value}`).join('、') }}
              </template>
            </p>
          </div>
          <EmptyState v-if="!(activeReport.rules || []).length" title="无规则快照" desc="该报告由早期版本生成，未留存规则明细。" compact />
        </div>

        <div class="card" style="box-shadow: none; border: 1px solid var(--line)">
          <div class="card-head">
            <h3 class="card-title">问题项</h3>
            <span class="pill" :class="activeHigh.length ? 'bad' : 'ok'">高风险 {{ activeHigh.length }}</span>
          </div>
          <div v-for="issue in activeIssues" :key="issue.report + issue.dim + issue.where" class="list-row">
            <span class="k">{{ issue.dim }} · {{ issue.where }}</span>
            <span class="v"><StatusPill :status="issueRiskLabel(issue)" /> {{ issueStatus(issue) }}</span>
            <p class="muted" style="grid-column: 1 / -1; margin: 4px 0 0">建议：{{ issue.action }}；自动处理：{{ issue.auto === '是' ? '是' : '否' }}</p>
          </div>
          <EmptyState v-if="!activeIssues.length" title="无问题项" desc="质检未记录阻断或待复核项。" compact />
        </div>

        <div v-if="activeReport.result !== 'PASS'" class="notice" :class="activePassBlock ? 'warn' : ''">
          {{ activePassBlock || '高风险项已清零，可填写确认说明后人工通过。' }}
        </div>
        <div v-else class="notice ok">该报告已通过，高风险项与阻断项均已闭环。</div>

        <div style="display: flex; gap: 8px; flex-wrap: wrap">
          <button
            v-if="session.can('quality.operate') && activeReport.result !== 'PASS'"
            class="btn primary"
            @click="accept(activeReport)"
          >确认通过</button>
          <button class="btn" @click="$router.push('/quality/rework')">去返工台账</button>
        </div>
      </div>
      <p v-else class="muted">报告不存在：链接中的报告可能已被删除。</p>
    </AppDrawer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { qualityApi } from '../../services/quality'
import { useRoutePanel } from '../../composables/useRoutePanel'
import {
  highRiskIssues,
  issueStatus,
  parseRuleParams,
  qualityRunBlockReason,
  qualityStageBlockReason,
  reportPassBlockReason,
  ruleParamsText,
  ruleScopeText,
  ruleSeverityLabel,
  ruleUpdateBlockReason,
  ruleVersionText,
} from '../../composables/qualityGate'
import {
  characterLine,
  consistencyLine,
  missingEpisodesText,
  ruleLine,
  seriesActionHint,
  seriesCoverageText,
  seriesResultLabel,
  seriesResultTone,
  topRules,
} from '../../composables/seriesQuality'
import { useSessionStore } from '../../stores/session'
import { useProjectStore } from '../../stores/project'
import { useUiStore } from '../../stores/ui'
import { permissionHint } from '../../config/permissions'
import { describeError } from '../../api/errors'
import type { Row } from '../../services/types.ts'
import PageHeader from '../../components/ui/PageHeader.vue'
import HeadActions from '../../components/ui/HeadActions.vue'
import StatCards from '../../components/ui/StatCards.vue'
import DataTable, { type Column } from '../../components/ui/DataTable.vue'
import EmptyState from '../../components/ui/EmptyState.vue'
import StatusPill from '../../components/ui/StatusPill.vue'
import AppDrawer from '../../components/ui/AppDrawer.vue'

const session = useSessionStore()
/** 本页操作都归质检权限：缺了就把话说在前面，而不是让人逐个悬停去猜。 */
const deniedHint = computed(() => (session.can('quality.operate') ? '' : permissionHint('quality.operate')))
const canOperate = computed(() => session.can('quality.operate'))
const projectStore = useProjectStore()
const ui = useUiStore()

/** 阶段门禁：报告只能写进「质量检测中」的项目，按钮灰掉的同时说明原因与去处。 */
const stageBlock = computed(() => qualityStageBlockReason(projectStore.current))
const runTitle = computed(() => stageBlock.value || (canOperate.value ? undefined : permissionHint('quality.operate')))

const reports = ref<Row[]>([])
/** 报告列表读取失败的说明：空白表与读取失败在界面上必须能分辨。 */
const loadError = ref('')
const series = ref<Row | null>(null)
const allIssues = ref<Row[]>([])
const levelRows = ref<Row[]>([])
const rules = ref<Row[]>([])
const ruleHistory = ref<Row[]>([])
const historyRuleCode = ref('')
const level = ref('')
const selectedId = ref('')
const panel = useRoutePanel('quality-report')

function cleanReportText(value: unknown): string {
  return String(value ?? '')
    .replace(/\bEP(\d+)\b/gi, '第 $1 集')
    .replace(/REVIEW_REQUIRED/g, '待复核')
    .replace(/\bPASS\b/g, '通过')
    .replace(/\bFAIL\b/g, '未通过')
}

const columns: Column[] = [
  { key: 'id', label: '报告', mono: true, nowrap: true, width: '116px' },
  {
    key: 'object',
    label: '检测对象',
    nowrap: true,
    format: (row) => String(row.object ?? '—').replace('集成片', '集'),
  },
  { key: 'result', label: '结论', pill: true, width: '70px' },
  {
    key: 'issues',
    label: '问题',
    width: '92px',
    nowrap: true,
    format: (row) => `${row.issues ?? 0} 项 · 阻断 ${row.fail ?? 0}`,
  },
  {
    key: 'at',
    label: '时间',
    mono: true,
    nowrap: true,
    width: '106px',
    format: (row) => String(row.at ?? '—').slice(0, 16),
  },
]

/**
 * 级别选项用业务定义的四级（来自级别接口），而不是只列已有报告的级别。
 * 只列已有级别时，「这一级到底跑没跑质检」在界面上问不出来；列全四级才选得到空结果。
 * 级别接口失败时退回按已有报告归集，至少不把筛选变空。
 */
const levels = computed(() => {
  const defined = levelRows.value.map((row) => String(row.level)).filter(Boolean)
  if (defined.length) return defined
  return [...new Set(reports.value.map((row) => String(row.level)))]
})
const visible = computed(() => reports.value.filter((row) => !level.value || row.level === level.value))
const activeReport = computed(() => reports.value.find((row) => String(row.id) === panel.activeId.value) ?? null)
const activeIssues = computed(() => allIssues.value.filter((row) => row.report === panel.activeId.value))
const activeHigh = computed(() => highRiskIssues(activeIssues.value))
const activePassBlock = computed(() => (
  activeReport.value ? reportPassBlockReason(activeReport.value, activeIssues.value) : ''
))
const focusId = computed(() => panel.activeId.value || selectedId.value || String(reports.value[0]?.id ?? ''))
const focusReport = computed(() => reports.value.find((row) => String(row.id) === focusId.value) ?? null)
const focusIssues = computed(() => allIssues.value.filter((row) => row.report === focusId.value))
const focusHigh = computed(() => highRiskIssues(focusIssues.value))
const seriesTone = computed(() => seriesResultTone(series.value?.result))
const seriesHints = computed(() => {
  const hints = Array.isArray(series.value?.hints) ? (series.value?.hints as string[]) : []
  const action = seriesActionHint(series.value)
  return action ? [...hints, action] : hints
})
const seriesRules = computed(() => topRules(series.value, 4))
const seriesCharacters = computed(() => {
  const rows = Array.isArray(series.value?.characters) ? (series.value?.characters as Row[]) : []
  return rows.slice(0, 4)
})
const seriesConsistency = computed(() => {
  const rows = Array.isArray(series.value?.consistency) ? (series.value?.consistency as Row[]) : []
  return rows.slice(0, 4)
})
/** 待终审不是质量问题，但整剧结论得等它：给一个能真的走到的去处，而不是只留一句话。 */
const pendingReviewCount = computed(() => {
  const totals = (series.value?.totals ?? {}) as Record<string, number>
  return totals.consistencyPending ?? 0
})
const pendingReviewNote = computed(() =>
  pendingReviewCount.value
    ? `有 ${pendingReviewCount.value} 集还没有通过终审，整剧结论要等终审通过后才成立；终审在「最终成片审核」里逐集做。`
    : '',
)
const canReview = computed(() => session.can('final.review'))

async function loadSeries() {
  const project = projectStore.currentId
  if (!project) {
    series.value = null
    return
  }
  try {
    series.value = await qualityApi.seriesReport(project)
  } catch {
    // 整剧报告是聚合视图，读不到时不影响页面主流程（报告列表与问题项仍可用）。
    series.value = null
  }
}

function issueRiskLabel(issue: Row): string {
  const risk = String(issue.level ?? '')
  return risk ? `${risk}风险` : '风险'
}

async function load() {
  loadError.value = ''
  try {
    const [reportRows, issueRows, levelList, ruleList] = await Promise.all([
      qualityApi.reports(),
      qualityApi.issues(),
      qualityApi.levels(),
      qualityApi.rules(),
      loadSeries(),
    ])
    reports.value = reportRows.rows
    allIssues.value = issueRows.rows
    levelRows.value = levelList.rows
    rules.value = ruleList.rows
    if (!reports.value.some((row) => String(row.id) === selectedId.value)) {
      selectedId.value = String(reports.value[0]?.id ?? '')
    }
  } catch (cause) {
    // 读取失败要说出来：留空会被读成「这段时间没有质检报告」。
    loadError.value = describeError(cause)
  }
}

async function openRuleVersions(rule: Row) {
  const code = String(rule.code ?? '')
  historyRuleCode.value = code
  ruleHistory.value = []
  try {
    const history = await qualityApi.ruleVersions(code)
    ruleHistory.value = history.rows
  } catch (error) {
    ui.toast(`版本历史读取失败：${String((error as Error).message || '未知原因')}`, 'bad')
    historyRuleCode.value = ''
  }
}

function closeRuleVersions() {
  historyRuleCode.value = ''
  ruleHistory.value = []
}

function openRuleEditor(rule: Row) {
  const code = String(rule.code ?? '')
  const scopeOptions = ['', '资产级', '镜头级', '单集级', '整剧级'].map((value) => ({
    value,
    label: value ? `另生效于${value}` : '仅本层级',
  }))
  ui.openDialog({
    title: `调整规则 ${code}`,
    subtitle: `${rule.dimension} · 第 ${rule.version} 版；保存后生成新版本，历史报告仍按原版本复现`,
    wide: true,
    fields: [
      {
        key: 'severity',
        label: '严重级别',
        type: 'select',
        options: [
          { value: 'blocker', label: '阻断级（未清零不得交付）' },
          { value: 'warning', label: '警示级（可人工确认放行）' },
        ],
        value: String(rule.severity ?? 'warning'),
      },
      {
        key: 'scope',
        label: '生效范围',
        type: 'select',
        options: scopeOptions,
        value: Array.isArray(rule.scope) && rule.scope.length ? String(rule.scope[0]) : '',
      },
      {
        key: 'params',
        label: '参数',
        type: 'textarea',
        rows: 4,
        value: ruleParamsText(rule),
        placeholder: '每行一条，键=值；数字与 true/false 会按类型保存',
      },
      {
        key: 'note',
        label: '调整原因',
        type: 'textarea',
        rows: 3,
        required: true,
        placeholder: '说明调整依据，版本记录会留存该说明',
      },
    ],
    submitLabel: '保存并生成新版本',
    onSubmit: async (values) => {
      const blocked = ruleUpdateBlockReason(rule, String(values.note ?? ''))
      if (blocked) throw new Error(blocked)
      await qualityApi.updateRule(code, {
        severity: String(values.severity ?? rule.severity ?? ''),
        scope: values.scope ? [String(values.scope)] : [],
        params: parseRuleParams(String(values.params ?? '')),
        note: values.note,
      })
      ui.toast(`规则 ${code} 已生成新版本`)
      await load()
      if (historyRuleCode.value === code) await openRuleVersions(rule)
    },
  })
}

function open(row: Row) {
  selectedId.value = String(row.id ?? '')
  panel.open(selectedId.value)
}

function accept(report: Row) {
  const blocked = reportPassBlockReason(report, allIssues.value.filter((row) => row.report === report.id))
  if (blocked) {
    ui.toast(blocked, 'bad')
    return
  }
  ui.openDialog({
    title: '确认报告通过',
    subtitle: `${report.id} · ${report.object}`,
    fields: [
      {
        key: 'note',
        label: '确认说明',
        type: 'textarea',
        required: true,
        rows: 3,
        placeholder: '说明已核对的问题项、放行依据与后续观察点',
      },
    ],
    submitLabel: '确认通过',
    onSubmit: async (values) => {
      const current = reports.value.find((row) => row.id === report.id)
      const reason = reportPassBlockReason(current, allIssues.value.filter((row) => row.report === report.id))
      if (reason) throw new Error(reason)
      await qualityApi.acceptReport(String(report.id), { note: values.note })
      ui.toast('报告已确认通过')
      await load()
    },
  })
}

function runCheck() {
  const project = projectStore.current
  const blocked = qualityStageBlockReason(project) || qualityRunBlockReason(project)
  if (blocked) {
    ui.toast(blocked, 'bad')
    return
  }
  const nextEp = Number(project?.done ?? 0) + 1
  ui.openDialog({
    title: '执行质检',
    subtitle: `${project?.id} · ${project?.name}；质检独立于生成模型，阻断项会退回后期。`,
    wide: true,
    fields: [
      { key: 'level', label: '检测层级', type: 'select', options: ['镜头级', '单集级', '整剧级', '资产级'].map((value) => ({ value, label: value })), value: '单集级' },
      { key: 'object', label: '检测对象', required: true, value: `${project?.id} / 第 ${nextEp} 集成片` },
      { key: 'version', label: '版本', required: true, value: `EP${nextEp} v1` },
      { key: 'note', label: '执行说明', type: 'textarea', rows: 3, placeholder: '可选：说明抽检范围或重点复核项' },
    ],
    submitLabel: '执行质检',
    onSubmit: async (values) => {
      const reason = qualityStageBlockReason(projectStore.current) || qualityRunBlockReason(projectStore.current)
      if (reason) throw new Error(reason)
      await qualityApi.run({
        project: projectStore.currentId,
        level: values.level,
        object: values.object,
        version: values.version,
        note: values.note,
      })
      ui.toast('质检已执行，报告已写入')
      await load()
    },
  })
}

watch(() => projectStore.currentId, () => {
  if (panel.isOpen.value) panel.close()
  load()
})

onMounted(load)
</script>

<style scoped>
/* 侧栏内的条目是「标题 + 结论 + 说明」三段式，
   原来的 flex 行会把说明挤成一条 20px 宽的竖排，这里改为两列网格并让说明独占整行。 */
.list-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: baseline;
  gap: 2px 12px;
}

.list-row .k {
  min-width: 0;
  color: var(--ds-text-secondary);
  line-height: 1.6;
}

.list-row .v {
  justify-self: end;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  text-align: right;
  white-space: normal;
}

.list-row > p {
  grid-column: 1 / -1;
  margin: 2px 0 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--ds-text-muted);
}

.rules-card {
  margin-top: var(--space-3);
}

.rule-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: var(--space-2);
}

.rule-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  transition: border-color var(--motion-fast) var(--ease-out);
}

.rule-item:hover {
  border-color: var(--ds-border-strong);
}

.rule-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-1);
}

.rule-code {
  font-size: 13px;
  font-weight: 620;
  color: var(--ds-text-primary);
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rule-meta {
  margin: 0;
  font-family: var(--mono);
  font-size: 10.5px;
  color: var(--ds-text-muted);
  letter-spacing: 0.02em;
}

.rule-line {
  margin: 0;
  flex: 1;
  font-size: 11.5px;
  line-height: 1.65;
  color: var(--ds-text-muted);
}

.rule-actions {
  display: flex;
  gap: 6px;
  padding-top: 6px;
  border-top: 1px dashed var(--ds-border);
}

.rule-history {
  margin-top: var(--space-3);
  padding-top: var(--space-2);
  border-top: 1px solid var(--ds-border);
}
</style>
