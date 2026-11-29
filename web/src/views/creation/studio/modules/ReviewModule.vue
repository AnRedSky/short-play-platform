<template>
  <div class="ss-board">
    <div class="ss-grid-4 rv-kpis">
      <div class="ss-kpi">
        <small>全剧综合</small>
        <b>{{ series?.score ?? avgScore }}<em>分</em></b>
        <span>{{ series ? `全剧审核 ${series.status}` : '按单集记录平均' }}</span>
      </div>
      <div class="ss-kpi">
        <small>单集通过</small>
        <b>{{ passed }}<em>/{{ store.doc.work.episodeCount }}</em></b>
        <span>{{ store.doc.reviews.filter((item) => item.scope === 'episode').length }} 集已审</span>
      </div>
      <div class="ss-kpi">
        <small>待修改</small>
        <b>{{ fixing }}<em>集</em></b>
        <span>{{ issueCount }} 项意见待处理</span>
      </div>
      <div class="ss-kpi">
        <small>高危阻断</small>
        <b>{{ highIssues }}<em>项</em></b>
        <span>高危未清不可定稿</span>
      </div>
    </div>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />全剧八维</div>
          <p class="ss-card-sub">{{ series ? `全剧审核 ${series.at} 完成，${series.issues.length} 项意见` : '尚无全剧审核记录，以下为单集记录的平均分布' }}</p>
        </div>
        <div class="ss-row">
          <AppButton size="sm" variant="primary" icon="review" @click="runSeries">发起全剧审核</AppButton>
          <AppButton size="sm" variant="secondary" icon="review" @click="runSingle">审第 {{ store.episodeNo }} 集</AppButton>
        </div>
      </div>
      <div class="rv-dims">
        <div v-for="dim in dims" :key="dim.key" class="rv-dim">
          <div class="rv-dim-head">
            <span>{{ dim.label }}</span>
            <b :class="{ 'is-warn-text': dim.score < 75 }">{{ dim.score }}</b>
          </div>
          <div class="ss-bar is-thin" aria-hidden="true">
            <i :style="{ width: `${dim.score}%` }" :class="{ 'is-warn': dim.score < 75 }" />
          </div>
          <small>{{ dim.note }}</small>
        </div>
      </div>
    </section>

    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />意见清单</div>
            <p class="ss-card-sub">只列需要动作的意见；可按集跳转修改。</p>
          </div>
          <span class="ss-tag">{{ issueCount }} 项</span>
        </div>
        <div v-if="issues.length" class="rv-issues">
          <article v-for="issue in issues" :key="issue.key" class="rv-issue">
            <div class="rv-issue-top">
              <span class="ss-pill" :class="issue.level === '高' ? 'is-bad' : 'is-warn'">{{ issue.level }}</span>
              <b>{{ issue.dim }}</b>
              <span class="ss-faint">{{ issue.where }}</span>
            </div>
            <p>{{ issue.desc }}</p>
            <div class="rv-issue-foot">
              <span>建议：{{ issue.fix }}</span>
              <button type="button" class="ss-mini-btn" @click="goFix(issue)">去修改</button>
            </div>
          </article>
        </div>
        <p v-else class="ss-empty">没有待处理意见，可发起全剧审核确认结构。</p>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />单集审核记录</div>
            <p class="ss-card-sub">16 集逐集记录；点击任意一集可直接重审。</p>
          </div>
        </div>
        <div class="rv-grid">
          <button
            v-for="episode in store.doc.episodes"
            :key="episode.no"
            type="button"
            class="rv-cell"
            :class="cellClass(episode.no)"
            @click="openEpisode(episode.no)"
          >
            <span class="rv-cell-no">{{ String(episode.no).padStart(2, '0') }}</span>
            <span class="rv-cell-score">{{ store.episodeReview(episode.no)?.score ?? '—' }}</span>
            <span class="rv-cell-status">{{ store.episodeReview(episode.no)?.status ?? '未审' }}</span>
          </button>
        </div>
        <p class="ss-faint">单集通过只代表这一集成立；全剧审核还会检查跨集动机与状态延续。</p>
      </section>
    </div>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />审核模式说明</div>
          <p class="ss-card-sub">单集审核与全剧审核是同一套八维口径，差别只在检查范围。</p>
        </div>
      </div>
      <div class="rv-modes">
        <div class="rv-mode">
          <b>单集审核</b>
          <p>只看本集逻辑、动机、状态、结构、对白、节奏与钩子；适合每写完一集就跑一次，问题不过夜。</p>
        </div>
        <div class="rv-mode">
          <b>全剧审核</b>
          <p>额外检查跨集连贯、人物弧线、反转铺垫与钩子分布；全剧通过才进入定稿门禁。</p>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 剧本审核：八维评分、单集 / 全剧模式、意见清单与逐集记录。 */
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { ReviewIssue } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()

interface FlatIssue extends ReviewIssue {
  key: string
  ep?: number
}

const series = computed(() => store.series)
const passed = computed(() => store.doc.reviews.filter((item) => item.scope === 'episode' && item.status === '通过').length)
const fixing = computed(() => store.doc.reviews.filter((item) => item.scope === 'episode' && item.status === '待修改').length)
const issueCount = computed(() => store.doc.reviews.reduce((sum, item) => sum + item.issues.length, 0))
const highIssues = computed(() =>
  store.doc.reviews.reduce((sum, item) => sum + item.issues.filter((issue) => issue.level === '高').length, 0),
)
const avgScore = computed(() => {
  const list = store.doc.reviews.filter((item) => item.scope === 'episode')
  if (!list.length) return 0
  return Math.round(list.reduce((sum, item) => sum + item.score, 0) / list.length)
})

const dims = computed(() => {
  if (series.value) return series.value.dims
  const base = store.doc.reviews.find((item) => item.scope === 'episode')?.dims ?? []
  return base.map((dim) => {
    const list = store.doc.reviews.filter((item) => item.scope === 'episode').map((item) => item.dims.find((row) => row.key === dim.key)?.score ?? dim.score)
    const score = Math.round(list.reduce((sum, item) => sum + item, 0) / Math.max(1, list.length))
    return { ...dim, score, note: `${list.length} 集平均` }
  })
})

const issues = computed<FlatIssue[]>(() => {
  const list: FlatIssue[] = []
  for (const review of store.doc.reviews) {
    for (const issue of review.issues) {
      list.push({ ...issue, key: `${review.id}-${issue.id}`, ep: review.ep })
    }
  }
  return list.sort((a, b) => (a.level === '高' ? -1 : 1) - (b.level === '高' ? -1 : 1))
})

function runSeries() {
  store.reviewScope = 'series'
  const result = store.runReview('series')
  ui.toast(`全剧审核完成，综合 ${result.score} 分，${result.status}`, result.status === '通过' ? 'ok' : 'bad')
}

function runSingle() {
  store.reviewEpisode = store.episodeNo
  store.reviewScope = 'episode'
  const result = store.runReview('episode')
  ui.toast(`第 ${result.ep} 集审核完成，${result.status}`, result.status === '通过' ? 'ok' : 'bad')
}

function openEpisode(no: number) {
  store.reviewEpisode = no
  store.episodeNo = no
  store.reviewScope = 'episode'
  store.drawers.review = true
}

function cellClass(no: number) {
  const review = store.episodeReview(no)
  return {
    'is-pass': review?.status === '通过',
    'is-fix': review?.status === '待修改',
    'is-none': !review,
  }
}

function goFix(issue: FlatIssue) {
  if (issue.dim.includes('状态')) store.selectModule('state')
  else {
    if (issue.ep) store.selectEpisode(issue.ep)
    store.selectModule('script')
  }
}
</script>

<style scoped>
.rv-kpis { gap: 8px; }
.rv-dims { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 16px; }
.rv-dim { display: grid; gap: 3px; }
.rv-dim-head { display: flex; align-items: center; justify-content: space-between; font-size: 10.5px; color: var(--ds-text-secondary); }
.rv-dim-head b { font-family: var(--mono); font-size: 11px; }
.rv-dim small { font-size: 9px; color: var(--ds-text-disabled); }
.rv-issues { display: grid; gap: 7px; }
.rv-issue {
  display: grid;
  gap: 4px;
  padding: 8px 9px;
  border: 1px solid var(--ds-border);
  border-left: 2px solid var(--ds-warn);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.rv-issue-top { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.rv-issue-top b { font-size: 10.5px; color: var(--ds-text-primary); }
.rv-issue p { font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.rv-issue-foot { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.rv-issue-foot span { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-disabled); }
.rv-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; }
.rv-cell {
  display: grid;
  gap: 1px;
  padding: 5px 6px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  text-align: left;
  cursor: pointer;
}
.rv-cell:hover { border-color: var(--ds-interactive-line); }
.rv-cell.is-pass { border-color: rgba(94, 214, 164, 0.3); }
.rv-cell.is-fix { border-color: rgba(255, 143, 143, 0.36); }
.rv-cell-no { font-family: var(--mono); font-size: 9px; color: var(--ds-text-disabled); }
.rv-cell-score { font-family: var(--mono); font-size: 13px; color: var(--ds-text-primary); }
.rv-cell-status { font-size: 9px; color: var(--ds-text-muted); }
.rv-cell.is-pass .rv-cell-status { color: var(--ds-ok); }
.rv-cell.is-fix .rv-cell-status { color: var(--ds-danger); }
.rv-modes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.rv-mode { padding: 8px 9px; border: 1px solid var(--ds-border); border-radius: var(--radius-s); background: var(--ds-surface-2); }
.rv-mode b { font-size: 11px; color: var(--ds-text-secondary); }
.rv-mode p { margin-top: 3px; font-size: 10px; line-height: 1.6; color: var(--ds-text-muted); }
@media (max-width: 1360px) {
  .rv-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .rv-modes { grid-template-columns: minmax(0, 1fr); }
}
</style>
