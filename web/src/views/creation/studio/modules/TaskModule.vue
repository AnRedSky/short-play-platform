<template>
  <div class="ss-board">
    <div class="ss-grid-4 tm-kpis">
      <div class="ss-kpi">
        <small>整体进度</small>
        <b>{{ store.overall }}<em>%</em></b>
        <span>{{ store.currentStage.label }} {{ store.currentStage.percent }}%</span>
      </div>
      <div class="ss-kpi">
        <small>分集剧本</small>
        <b>{{ written }}<em>/{{ store.doc.work.episodeCount }} 集</em></b>
        <span>{{ store.doc.scenes.length }} 场 · {{ totalLines }} 句对白</span>
      </div>
      <div class="ss-kpi">
        <small>审核通过</small>
        <b>{{ passedReviews }}<em>集</em></b>
        <span>{{ store.series ? `全剧 ${store.series.status}` : '全剧未审' }}</span>
      </div>
      <div class="ss-kpi">
        <small>待完成</small>
        <b>{{ store.pending.length }}<em>项</em></b>
        <span>高危 {{ highRisk }} 项 · 前置门禁 {{ passedGate }}/4</span>
      </div>
    </div>

    <section class="ss-card is-focus tm-next">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />智能推荐的下一步</div>
          <p class="ss-card-sub">按「已有内容不重复录入」推导，三条建议按影响面排序；你也可以跳过，直接选左侧任意模块。</p>
        </div>
        <AppButton size="sm" variant="secondary" icon="spark" @click="store.aiOpen = true">让助手解释</AppButton>
      </div>
      <div class="ss-list">
        <div v-for="action in store.nextSteps" :key="action.id" class="tm-action">
          <span class="tm-action-percent">{{ action.percent }}%</span>
          <div class="tm-action-main">
            <b>{{ action.title }}</b>
            <small>{{ action.reason }}</small>
          </div>
          <button type="button" class="ss-mini-btn is-primary" @click="store.applyNextStep(action.module, action.id)">
            {{ action.action }}
          </button>
        </div>
      </div>
    </section>

    <div class="tm-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />待完成事项</div>
            <p class="ss-card-sub">缺口来自内容本身：审核意见、状态冲突、缺场次与未审集数。</p>
          </div>
          <span class="ss-tag">{{ store.pending.length }} 项</span>
        </div>
        <div v-if="store.pending.length" class="ss-list">
          <div v-for="item in store.pending" :key="item.id" class="ss-list-row tm-pending">
            <span class="ss-pill" :class="item.level === '高' ? 'is-bad' : item.level === '中' ? 'is-warn' : 'is-mute'">
{{ item.level }}</span>
            <b>{{ item.title }}<small>{{ item.note }}</small></b>
            <button type="button" class="ss-mini-btn" @click="store.selectModule(item.module)">去处理</button>
          </div>
        </div>
        <p v-else class="ss-empty">没有待完成事项，可发起全剧审核或直接定稿。</p>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />创作任务清单</div>
            <p class="ss-card-sub">九个阶段就是任务本身，完成度由内容推导，不靠手动勾选。</p>
          </div>
        <span class="ss-tag">{{ completedStages }}/9 完成</span>
        </div>
        <div class="tm-stage-list">
          <button
            v-for="stage in store.stages"
            :key="stage.key"
            type="button"
            class="tm-stage"
            :class="{ 'is-done': stage.percent >= 100 }"
            @click="store.selectModule(stage.module)"
          >
            <span class="tm-stage-dot" aria-hidden="true" />
            <span class="tm-stage-name">{{ stage.label }}</span>
            <span class="tm-stage-bar"><i :style="{ width: `${stage.percent}%` }" /></span>
            <span class="ss-mono">{{ stage.percent }}%</span>
          </button>
        </div>
      </section>
    </div>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />六种创作启动入口</div>
          <p class="ss-card-sub">当前从「{{ store.doc.work.entryLabel }}」进入；切换入口只改变推荐起点，已有内容全部保留。</p>
        </div>
        <button type="button" class="ss-link" @click="store.drawers.entry = true">查看启动分析 →</button>
      </div>
      <div class="tm-entries">
        <button
          v-for="entry in ENTRIES"
          :key="entry.key"
          type="button"
          class="tm-entry"
          :class="{ 'is-on': store.doc.work.entry === entry.key }"
          @click="store.drawers.entry = true"
        >
          <AppIcon :name="entry.icon" :size="14" />
          <b>{{ entry.label }}</b>
          <small>{{ entry.badge }}</small>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 创作任务：工作台首页，任务清单、整体进度、待完成与推荐下一步。 */
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { ENTRIES } from '../../../../domain/creation/types'

const store = useCreationStudioStore()

const written = computed(() => store.doc.episodes.filter((ep) => store.doc.scenes.some((scene) => scene.ep === ep.no)).length)
const totalLines = computed(() => store.doc.scenes.reduce((sum, scene) => sum + scene.lines.length, 0))
const passedReviews = computed(() => store.doc.reviews.filter((item) => item.scope === 'episode' && item.status === '通过').length)
const highRisk = computed(() => store.pending.filter((item) => item.level === '高').length)
const passedGate = computed(() => store.gate.items.filter((item) => item.passed && item.key !== 'version').length)
const completedStages = computed(() => store.stages.filter((stage) => stage.percent >= 100).length)
</script>

<style scoped>
.tm-kpis { gap: 8px; }
.tm-next { border-color: var(--ds-interactive-line); }
.tm-action {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid var(--ds-border);
}
.tm-action:last-child { border-bottom: 0; }
.tm-action-percent { font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); width: 32px; }
.tm-action-main { flex: 1; display: grid; gap: 2px; min-width: 0; }
.tm-action-main b { font-size: 12px; font-weight: 600; color: var(--ds-text-primary); }
.tm-action-main small { font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.tm-split { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px; align-items: start; }
.tm-pending { align-items: flex-start; flex-wrap: wrap; }
.tm-pending b { display: grid; gap: 2px; }
.tm-pending b small { font-size: 9.5px; font-weight: 400; color: var(--ds-text-disabled); }
.tm-stage-list { display: grid; gap: 2px; }
.tm-stage {
  display: grid;
  grid-template-columns: 10px 74px minmax(0, 1fr) 32px;
  align-items: center;
  gap: 6px;
  padding: 4px 0;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
}
.tm-stage-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--ds-text-disabled); }
.tm-stage.is-done .tm-stage-dot { background: var(--ds-ok); }
.tm-stage-name { font-size: 10.5px; color: var(--ds-text-muted); }
.tm-stage-bar { height: 3px; border-radius: 2px; background: var(--ds-surface-3); overflow: hidden; }
.tm-stage-bar i { display: block; height: 100%; background: var(--ds-interactive); }
.tm-stage .ss-mono { font-size: 9.5px; color: var(--ds-text-disabled); text-align: right; }
.tm-entries { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.tm-entry {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: center;
  gap: 1px 4px;
  padding: 7px 8px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  text-align: left;
  cursor: pointer;
  color: var(--ds-text-muted);
}
.tm-entry b { font-size: 10.5px; font-weight: 580; color: var(--ds-text-secondary); }
.tm-entry small { grid-column: 2; font-size: 9px; color: var(--ds-text-disabled); }
.tm-entry.is-on { border-color: var(--ds-interactive-line); color: var(--ds-interactive); }
.tm-entry.is-on b { color: var(--ds-interactive); }
@media (max-width: 1360px) {
  .tm-split { grid-template-columns: minmax(0, 1fr); }
}
</style>
