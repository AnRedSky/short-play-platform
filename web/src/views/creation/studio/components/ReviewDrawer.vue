<template>
  <AppDrawer
    :open="store.drawers.review"
    title="剧本审核"
    subtitle="八个维度自动检查；审核只出意见，不直接改稿；单集与全剧各留一条记录。"
    @close="store.drawers.review = false"
  >
    <div class="ss-review-scope">
      <button type="button" :class="{ 'is-on': store.reviewScope === 'episode' }" @click="setScope('episode')">
        单集审核
      </button>
      <button type="button" :class="{ 'is-on': store.reviewScope === 'series' }" @click="setScope('series')">
        全剧审核
      </button>
    </div>

    <div v-if="store.reviewScope === 'episode'" class="ss-review-eps">
      <button
        v-for="episode in store.doc.episodes"
        :key="episode.no"
        type="button"
        class="ss-review-ep"
        :class="{ 'is-on': store.reviewEpisode === episode.no, 'is-pass': store.episodeReview(episode.no)?.status === '通过', 'is-fix': store.episodeReview(episode.no)?.status === '待修改' }"
        :title="`第 ${episode.no} 集 ${episode.title}`"
        @click="store.reviewEpisode = episode.no"
      >
        {{ episode.no }}
      </button>
    </div>

    <div class="ss-review-run">
      <span>
        {{ store.reviewScope === 'episode' ? `检查第 ${store.reviewEpisode} 集：逻辑、动机、连贯、状态、结构、对白、节奏、钩子` : '检查全剧 16 集的结构、动机、状态与钩子分布' }}
      </span>
      <AppButton size="sm" variant="primary" icon="review" @click="run">开始检查</AppButton>
    </div>

    <div v-if="record" class="ss-review-result">
      <div class="ss-review-score">
        <strong>{{ record.score }}</strong>
        <span>
          <b :class="record.status === '通过' ? 'is-ok-text' : 'is-warn-text'">{{ record.status }}</b>
          <small>{{ record.scope === 'series' ? '全剧' : `第 ${record.ep} 集` }} · {{ record.at }} · {{ record.issues.length }} 项意见</small>
        </span>
      </div>

      <div class="ss-dim-list">
        <div v-for="dim in record.dims" :key="dim.key" class="ss-dim-row">
          <div class="ss-dim-head">
            <span>{{ dim.label }}</span>
            <b :class="{ 'is-warn-text': dim.score < 75 }">{{ dim.score }}</b>
          </div>
          <div class="ss-bar is-thin" aria-hidden="true">
            <i :style="{ width: `${dim.score}%` }" :class="{ 'is-warn': dim.score < 75 }" />
          </div>
          <small>{{ dim.note }}</small>
        </div>
      </div>

      <div v-if="record.issues.length" class="ss-issue-list">
        <div class="ss-section-title">修改意见</div>
        <article v-for="issue in record.issues" :key="issue.id" class="ss-issue">
          <div class="ss-issue-head">
            <span class="ss-pill" :class="issue.level === '高' ? 'is-bad' : 'is-warn'">{{ issue.level }}</span>
            <b>{{ issue.dim }}</b>
            <span class="ss-faint">{{ issue.where }}</span>
          </div>
          <p>{{ issue.desc }}</p>
          <p class="ss-fix">建议：{{ issue.fix }}</p>
          <button type="button" class="ss-mini-btn" @click="goFix(issue.dim)">去修改</button>
        </article>
      </div>
      <p v-else class="ss-empty">八维检查未发现阻塞问题，可以进入下一步。</p>

      <button
        v-if="record.status === '通过' && record.scope === 'episode'"
        type="button"
        class="ss-link"
        @click="nextEpisodeReview"
      >
        审核下一集 →
      </button>
      <button v-if="record.scope === 'series' && record.status === '通过'" type="button" class="ss-link" @click="goFinalize">
        全剧通过，去定稿交付 →
      </button>
    </div>
    <p v-else class="ss-empty">本{{ store.reviewScope === 'series' ? '全剧' : '集' }}还没有审核记录，点「开始检查」生成第一条。</p>

    <p class="ss-drawer-tip">
      高危问题会阻断定稿；中低危问题只提示。审核通过后仍需你确认内容，系统不会自动改写台词。
    </p>
  </AppDrawer>
</template>

<script setup lang="ts">
/** 审核抽屉：单集 / 全剧切换、八维评分、意见清单与定稿跳转。 */
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import AppDrawer from '../../../../components/ui/AppDrawer.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()

const record = computed(() =>
  store.reviewScope === 'series' ? store.series : store.episodeReview(store.reviewEpisode),
)

function setScope(scope: 'episode' | 'series') {
  if (scope === 'series') store.reviewScope = 'series'
  else {
    store.reviewScope = 'episode'
    store.reviewEpisode = store.episodeNo
  }
}

function run() {
  const result = store.runReview(store.reviewScope)
  ui.toast(
    `${result.scope === 'series' ? '全剧' : `第 ${result.ep} 集`}审核完成，综合 ${result.score} 分，${result.status}`,
    result.status === '通过' ? 'ok' : 'bad',
  )
}

function goFix(dim: string) {
  if (dim.includes('状态')) {
    store.selectModule('state')
  } else {
    store.selectEpisode(store.reviewEpisode)
    store.selectModule('script')
  }
  store.drawers.review = false
}

function nextEpisodeReview() {
  const next = store.reviewEpisode + 1
  if (next > store.doc.work.episodeCount) {
    setScope('series')
    return
  }
  store.reviewEpisode = next
}

function goFinalize() {
  store.drawers.review = false
  store.drawers.finalize = true
}
</script>
