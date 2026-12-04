<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill">{{ tasks.length }} 个任务</span>
        <span class="pill" :class="failed ? 'danger' : 'ok'" title="按最近 100 条任务统计，更早的任务请到任务规格页查看">
          {{ failed }} 个待重提 · {{ accepted }} 个已完成
        </span>
        <button
          v-if="step === 'queue'"
          type="button"
          class="task-action"
          :disabled="busy"
          @click="emit('pilot')"
        >试跑小样</button>
        <button
          v-if="step === 'queue'"
          type="button"
          class="task-action"
          :disabled="busy"
          @click="emit('exportPackage')"
        >导出批次包</button>
        <button
          v-if="step === 'queue'"
          type="button"
          class="task-action"
          :disabled="busy"
          @click="emit('batch')"
        >一键提交本集</button>
      </div>
    </header>

    <!-- 小样试跑结论：跑过几镜、成没成、能不能转正式 -->
    <div v-if="step === 'queue'" class="pilot-panel" :class="`tone-${pilotView.tone}`">
      <div class="pilot-head">
        <b>{{ pilotView.text }}</b>
        <small v-if="pilotView.totals">{{ pilotView.totals }}</small>
      </div>
      <div v-for="row in pilotView.rows" :key="row.shot" class="pilot-row">
        <span class="pilot-shot">{{ row.shot }}</span>
        <span class="pilot-state" :class="`tone-${row.tone}`">{{ row.status }}</span>
        <span class="pilot-msg">{{ row.text }}</span>
      </div>
    </div>

    <!-- 批量提交结论：逐镜给结果，失败项可单独重提 -->
    <div v-if="step === 'queue' && batchView" class="batch-panel">
      <div class="batch-head">
        <b>{{ batchView.summary }}</b>
        <small>并发上限 {{ batchView.limit }} · 已用在途 {{ batchView.used }}</small>
      </div>
      <p class="batch-hint">{{ batchHint }}</p>
      <div v-for="item in batchView.failures" :key="item.shotId" class="batch-row">
        <span class="batch-shot">第 {{ item.shotNumber }} 镜</span>
        <span class="batch-msg">{{ item.message }}</span>
        <button
          type="button"
          class="task-action"
          :disabled="busy"
          @click="emit('batchRetry', item.shotId)"
        >单独重提</button>
      </div>
    </div>

    <!-- 任务队列 -->
    <div v-if="step === 'queue'" class="video-body">
      <div class="video-list">
        <article v-for="task in tasks" :key="task.id" class="task-row">
          <button type="button" class="task-head" @click="focusTask(task)">
            <span class="task-id">{{ task.id }}</span>
            <span class="task-shot">{{ taskLabel(task) }}</span>
            <span class="pill" :class="statusTone(task.status)">{{ task.status }}</span>
          </button>
          <div class="task-grid">
            <span><em>模型</em>{{ task.model }}</span>
            <span><em>输出</em>{{ task.output }}</span>
            <span><em>尝试</em>{{ task.attempt }} / {{ task.maxAttempts }}</span>
            <span><em>耗时</em>{{ task.actual ? `${task.actual} 分` : task.est ? `${task.est} 分预估` : '未记录' }}</span>
          </div>
          <p v-if="failOf(task)" class="task-fail">失败原因：{{ failOf(task) }}</p>
          <p v-else class="task-input">输入：{{ task.input }}</p>
          <footer>
            <span class="tag">{{ task.stage }}</span>
            <span class="tag">{{ task.qc }}</span>
            <button
              v-if="canPause(task.status)"
              type="button"
              class="task-action"
              :disabled="busy"
              @click="emit('pause', String(task.taskId ?? task.id))"
            >暂停</button>
            <button
              v-else
              type="button"
              class="task-action"
              :disabled="busy || !canRetry(task.status)"
              @click="emit('retry', String(task.taskId ?? task.id))"
            >重试</button>
          </footer>
        </article>
        <p v-if="!tasks.length" class="empty">
          {{
            tasksError
              ? `任务台账读取失败：${tasksError}。刷新页面可重试，期间不要据此判断本集没有提交过生成任务。`
              : shots.length
                ? `本集 ${shots.length} 个镜头还没有提交过生成任务，可在下方候选版本逐镜提交，或用顶部一键提交本集。`
                : '本集暂无生成任务，先在分镜阶段固化镜头计划。'
          }}
        </p>
      </div>

      <aside class="video-side">
        <h3>候选版本</h3>
        <div v-for="row in stageShots" :key="row.shot_id" class="candidate-group">
          <header>
            <b>第 {{ row.shot_number }} 镜</b>
            <small>{{ (row.candidates || []).length }} 个候选</small>
          </header>
          <p v-if="row.latest_task && row.latest_task.status === 'failed'" class="task-fail">
            失败原因：{{ row.latest_task.error_message || '后端未给出原因' }}
          </p>
          <p v-else class="candidate-state">最近任务：{{ latestTaskText(row) }}</p>
          <button
            v-for="cand in row.candidates || []"
            :key="cand.task_id"
            type="button"
            class="candidate"
            :class="{ 'is-selected': cand.selected }"
            :disabled="busy || !canPickCandidate(cand)"
            @click="emit('pick', String(row.shot_id), String(cand.task_id))"
          >
            <span class="candidate-frame">{{ cand.model || '候选' }}</span>
            <span class="candidate-meta">
              <b>{{ cand.id }}</b>
              <small>{{ cand.selectable ? '可选' : cand.status }}</small>
            </span>
          </button>
          <button
            type="button"
            class="task-action"
            :disabled="busy"
            @click="emit('submit', String(row.shot_id))"
          >提交生成</button>
        </div>
        <p v-if="!stageShots.length" class="empty">尚未生成候选版本。</p>
      </aside>
    </div>

    <!-- 候选版本 -->
    <div v-else-if="step === 'takes'" class="takes-grid">
      <button
        v-for="shot in shots"
        :key="shot.id"
        type="button"
        class="take-card"
        :class="{ 'is-selected': shot.id === selectedId }"
        @click="emit('select', String(shot.id))"
      >
        <span class="take-frame">
          <i>{{ shot.frame }}</i>
          <em>{{ shot.no }}</em>
        </span>
        <span class="take-info">
          <b>{{ shotLabel(shot) }}</b>
          <small>{{ shot.model }}</small>
        </span>
        <span class="pill" :class="statusTone(shot.status)">{{ shot.status }}</span>
        <span class="take-meta">{{ metaOf(shot) }} · {{ shot.duration }}</span>
      </button>
      <p v-if="!shots.length" class="empty">本集还没有镜头。</p>
    </div>

    <!-- 失败与重试 -->
    <div v-else class="retry-list">
      <div class="retry-head">
        <span>{{ failed }} 个待重提 · 可在重试上限内重新提交</span>
        <span class="retry-hint">同一镜头保留历史候选，重试不覆盖已通过版本</span>
      </div>
      <article v-for="task in failedTasks" :key="task.id" class="retry-row">
        <header>
          <span class="task-id">{{ task.id }}</span>
          <span class="task-shot">{{ taskLabel(task) }}</span>
          <span class="pill danger">{{ task.status }}</span>
          <span class="retry-count">已用 {{ task.attempt }} / {{ task.maxAttempts }} 次</span>
        </header>
        <p class="task-fail">{{ failOf(task) || '未记录失败原因' }}</p>
        <footer>
          <span class="tag">{{ task.model }}</span>
          <span class="tag">{{ task.qc }}</span>
          <button
            type="button"
            class="task-action"
            :disabled="busy"
            @click="emit('retry', String(task.taskId ?? task.id))"
          >重新提交</button>
        </footer>
      </article>
      <p v-if="!failedTasks.length" class="empty">
        {{
          tasksError
            ? `任务台账读取失败：${tasksError}。这里无法判断本集有没有失败任务，刷新页面可重试。`
            : tasks.length
              ? '当前没有失败任务，全部在队列内正常推进。'
              : '本集还没有提交过生成任务，所以没有可重提的失败项；先到任务队列按镜头提交。'
        }}
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 视频生成画布：任务队列、候选版本、失败与重试三个步骤，任务行点击联动镜头。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { batchFailureHint, toBatchView } from '../../../../composables/videoBatch'
import { toPilotView } from '../../../../composables/videoPilot'
import { statusTone } from '../helpers'
import { shotLabel } from '../../../../composables/shotLabel'
import { canPause, canPickCandidate, canRetry, latestTaskText } from '../domain/video-actions'

/** 视频任务只带场号与镜头号；缺场号时退回镜头号，避免把 undefined 拼进任务行。 */
function taskLabel(task: Row): string {
  return shotLabel({ scene: task.scene, no: task.shot || task.no }, '任务未关联镜头')
}

const props = defineProps<{
  tasks: Row[]
  shots: Row[]
  selectedId: string
  step: string
  /** 视频阶段聚合回执：逐镜候选、最近任务与失败原因。 */
  stage?: Row
  /** 最近一次按集批量提交的结论；没有提交过时为空。 */
  batch?: Row | null
  /** 小样试跑结论：逐镜状态与能否转正式。 */
  pilot?: Row | null
  /** 有动作在途时禁用重复点击。 */
  busy?: boolean
  /** 任务台账读取失败的原因；用来把“没有任务”与“读不到任务”分开。 */
  tasksError?: string
}>()
const emit = defineEmits<{
  (event: 'select', id: string): void
  (event: 'submit', shotId: string): void
  (event: 'pause', taskId: string): void
  (event: 'retry', taskId: string): void
  (event: 'pick', shotId: string, taskId: string): void
  (event: 'batch'): void
  (event: 'batchRetry', shotId: string): void
  (event: 'pilot'): void
  (event: 'exportPackage'): void
}>()

const batchView = computed(() => toBatchView(props.batch))
const batchHint = computed(() => batchFailureHint(batchView.value))
const pilotView = computed(() => toPilotView(props.pilot))

/** 聚合回执里的逐镜行；没有回执时退回按镜头清单展示。 */
const stageShots = computed<Row[]>(() => ((props.stage?.shots ?? []) as Row[]).slice(0, 6))

/** 需要重提的任务＝失败或已取消；成功任务重发会白烧一次额度，不计入。 */
const failedTasks = computed(() => props.tasks.filter((task) => canRetry(task.status)))
const failed = computed(() => failedTasks.value.length)
const accepted = computed(() => props.tasks.filter((task) => /成功|已完成/.test(String(task.status))).length)

const title = computed(() => ({
  queue: '视频生成 · 任务队列',
  takes: '视频生成 · 候选版本',
  retry: '视频生成 · 失败与重试',
}[props.step] ?? '视频生成'))

const subtitle = computed(() => ({
  queue: '按镜头查看生成尝试、耗时与失败原因；模型与参考来自角色/场景锁定版本。',
  takes: '每个镜头保留多个候选，选中版本才进入剪辑；未通过的不参与合成。',
  retry: '失败任务保留原因与尝试次数，重试受上限约束，不覆盖已通过的候选。',
}[props.step] ?? ''))

function failOf(task: Row) {
  const text = String(task.failReason ?? '').trim()
  return text && text !== '—' ? text : ''
}

function metaOf(shot: Row) {
  const status = String(shot.status ?? '').trim()
  const version = String(shot.version ?? '').trim()
  const parts = [status === '—' ? '' : status]
  if (/^v\d/i.test(version)) parts.push(version)
  return parts.filter(Boolean).join(' · ')
}

function focusTask(task: Row) {
  const hit = props.shots.find((shot) => String(shot.no) === String(task.shot))
  if (hit) emit('select', String(hit.id))
}
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; gap: var(--space-1); flex-wrap: wrap; }
.video-body { display: grid; grid-template-columns: minmax(0, 1fr) 208px; gap: var(--space-2); min-height: 0; flex: 1; }
.video-list { display: flex; flex-direction: column; gap: 8px; overflow: auto; padding-right: 4px; }
.task-row { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.task-head { display: flex; align-items: center; gap: 8px; padding: 0; border: 0; background: none; cursor: pointer; color: var(--ds-text-muted); text-align: left; }
.task-id { font-family: var(--mono); font-size: 11.5px; color: var(--ds-text-muted); }
.task-shot { font-family: var(--mono); font-size: 12px; color: var(--ds-text-primary); }
.task-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(148px, 1fr)); gap: 4px 12px; font-size: 11.5px; color: var(--ds-text-secondary); }
.task-grid em { font-style: normal; margin-right: 6px; color: var(--ds-text-muted); }
.task-fail { margin: 0; font-size: 12px; color: var(--ds-danger); }
.task-input { margin: 0; font-size: 11.5px; color: var(--ds-text-muted); }
.task-row footer, .retry-row footer { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.task-action { margin-left: auto; padding: 4px 8px; font-size: 11.5px; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.task-action:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.video-side { display: flex; flex-direction: column; gap: 6px; overflow: auto; padding-right: 4px; }
.video-side h3 { margin: 0 0 2px; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.candidate { display: flex; align-items: center; gap: 8px; padding: 6px; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); text-align: left; color: var(--ds-text-muted); }
.candidate:hover { border-color: var(--ds-border-strong); }
.candidate.is-selected { border-color: var(--ds-interactive); }
.candidate-frame { display: grid; place-items: center; width: 52px; height: 30px; flex: none; border-radius: 4px; background: linear-gradient(145deg, #1a2029, #101319); font-size: 11px; color: var(--ds-text-muted); }
.candidate-meta { display: grid; gap: 1px; min-width: 0; }
.candidate-meta b { font-family: var(--mono); font-size: 11.5px; color: var(--ds-text-primary); }
.candidate-meta small { font-size: 10.5px; color: var(--ds-text-muted); }
.candidate-group { display: grid; gap: 5px; padding: 7px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.candidate-group header { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; font-size: 11.5px; color: var(--ds-text-secondary); }
.candidate-group header small { font-size: 10px; color: var(--ds-text-muted); }
.candidate-state { margin: 0; font-size: 11px; color: var(--ds-text-muted); }
.task-action:disabled, .candidate:disabled { cursor: not-allowed; opacity: 0.5; }
.takes-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.take-card { display: grid; gap: 6px; padding: 10px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.take-card.is-selected { border-color: var(--ds-interactive); background: var(--ds-surface-2); }
.take-frame { display: flex; flex-direction: column; justify-content: space-between; aspect-ratio: 16 / 9; padding: 8px; border-radius: var(--radius-s); background: linear-gradient(145deg, #1a2029, #101319); border: 1px solid var(--ds-border); }
.take-frame i { font-style: normal; font-size: 11px; color: var(--ds-text-muted); }
.take-frame em { font-style: normal; font-family: var(--mono); font-size: 11px; color: var(--ds-interactive); }
.take-info { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.take-info b { font-family: var(--mono); font-size: 12px; color: var(--ds-text-primary); }
.take-info small { font-size: 10.5px; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.take-meta { font-size: 11px; color: var(--ds-text-muted); }
.retry-list { display: flex; flex-direction: column; gap: 8px; overflow: auto; min-height: 0; }
.retry-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.retry-hint { font-size: 10.5px; color: var(--ds-text-muted); }
.retry-row { display: grid; gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-danger-soft); border-radius: var(--radius-m); }
.retry-row header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.retry-count { margin-left: auto; font-size: 10.5px; color: var(--ds-text-muted); }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }
.batch-panel { display: grid; gap: 6px; padding: 10px 12px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.batch-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.batch-head b { font-weight: 620; color: var(--ds-text-primary); }
.batch-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.batch-hint { margin: 0; font-size: 11.5px; color: var(--ds-text-muted); }
.batch-row { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--ds-text-secondary); }
.batch-shot { flex: none; font-family: var(--mono); color: var(--ds-text-muted); }
.batch-msg { flex: 1; color: var(--ds-danger); overflow-wrap: anywhere; }
/* 小样试跑：左侧一道色条区分结论（可转正式、还在跑、有失败、没跑过） */
.pilot-panel { display: grid; gap: 6px; padding: 10px 12px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-left: 3px solid var(--ds-border-strong); border-radius: var(--radius-m); }
.pilot-panel.tone-ok { border-left-color: var(--ds-success); }
.pilot-panel.tone-warn { border-left-color: var(--ds-warning); }
.pilot-panel.tone-bad { border-left-color: var(--ds-danger); }
.pilot-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.pilot-head b { font-weight: 620; color: var(--ds-text-primary); }
.pilot-head small { flex: none; font-size: 10.5px; color: var(--ds-text-muted); }
.pilot-row { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--ds-text-secondary); }
.pilot-shot { flex: none; font-family: var(--mono); color: var(--ds-text-muted); }
.pilot-state { flex: none; }
.pilot-state.tone-ok { color: var(--ds-success); }
.pilot-state.tone-warn { color: var(--ds-warning); }
.pilot-state.tone-bad { color: var(--ds-danger); }
.pilot-msg { flex: 1; overflow-wrap: anywhere; }

@media (max-width: 1000px) {
  .video-body { grid-template-columns: minmax(0, 1fr); }
  .video-side { max-height: 180px; }
}
</style>
