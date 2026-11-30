<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill">{{ tasks.length }} 个任务</span>
        <span class="pill" :class="failed ? 'danger' : 'ok'">{{ failed }} 个失败 · {{ accepted }} 个已通过</span>
      </div>
    </header>

    <!-- 任务队列 -->
    <div v-if="step === 'queue'" class="video-body">
      <div class="video-list">
        <article v-for="task in tasks" :key="task.id" class="task-row">
          <button type="button" class="task-head" @click="focusTask(task)">
            <span class="task-id">{{ task.id }}</span>
            <span class="task-shot">{{ task.scene }}-{{ task.shot }}</span>
            <span class="pill" :class="statusTone(task.status)">{{ task.status }}</span>
          </button>
          <div class="task-grid">
            <span><em>模型</em>{{ task.model }}</span>
            <span><em>输出</em>{{ task.output }}</span>
            <span><em>尝试</em>{{ task.attempt }} / {{ task.maxAttempts }}</span>
            <span><em>耗时</em>{{ task.actual ? `${task.actual} 分` : `${task.est} 分预估` }}</span>
          </div>
          <p v-if="failOf(task)" class="task-fail">失败原因：{{ failOf(task) }}</p>
          <p v-else class="task-input">输入：{{ task.input }}</p>
          <footer>
            <span class="tag">{{ task.stage }}</span>
            <span class="tag">{{ task.qc }}</span>
            <button type="button" class="task-action" @click="emit('demo', `${task.id} · 重试生成`)">重试</button>
          </footer>
        </article>
        <p v-if="!tasks.length" class="empty">本集暂无生成任务，先在分镜阶段固化镜头计划。</p>
      </div>

      <aside class="video-side">
        <h3>候选版本</h3>
        <button
          v-for="shot in activeShots"
          :key="shot.id"
          type="button"
          class="candidate"
          :class="{ 'is-selected': shot.id === selectedId }"
          @click="emit('select', String(shot.id))"
        >
          <span class="candidate-frame">{{ shot.frame }}</span>
          <span class="candidate-meta">
            <b>{{ shot.no }}</b>
            <small>{{ metaOf(shot) }}</small>
          </span>
        </button>
        <p v-if="!activeShots.length" class="empty">尚未生成候选版本。</p>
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
          <b>{{ shot.scene }}-{{ shot.no }}</b>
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
        <span>{{ failed }} 个失败 · 可在重试上限内重新提交</span>
        <span class="retry-hint">同一镜头保留历史候选，重试不覆盖已通过版本</span>
      </div>
      <article v-for="task in failedTasks" :key="task.id" class="retry-row">
        <header>
          <span class="task-id">{{ task.id }}</span>
          <span class="task-shot">{{ task.scene }}-{{ task.shot }}</span>
          <span class="pill danger">{{ task.status }}</span>
          <span class="retry-count">已用 {{ task.attempt }} / {{ task.maxAttempts }} 次</span>
        </header>
        <p class="task-fail">{{ failOf(task) || '未记录失败原因' }}</p>
        <footer>
          <span class="tag">{{ task.model }}</span>
          <span class="tag">{{ task.qc }}</span>
          <button type="button" class="task-action" @click="emit('demo', `${task.id} · 重试生成`)">重新提交</button>
        </footer>
      </article>
      <p v-if="!failedTasks.length" class="empty">当前没有失败任务，全部在队列内正常推进。</p>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 视频生成画布：任务队列、候选版本、失败与重试三个步骤，任务行点击联动镜头。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { statusTone } from '../helpers'

const props = defineProps<{ tasks: Row[]; shots: Row[]; selectedId: string; step: string }>()
const emit = defineEmits<{ (event: 'select', id: string): void; (event: 'demo', label: string): void }>()

const failed = computed(() => props.tasks.filter((task) => /失败|异常/.test(String(task.status))).length)
const accepted = computed(() => props.tasks.filter((task) => /已通过|已完成/.test(String(task.status))).length)
const activeShots = computed(() => props.shots.filter((shot) => /执行中|待生成|待检/.test(String(shot.status))))
const failedTasks = computed(() => props.tasks.filter((task) => /失败|异常/.test(String(task.status))))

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
.task-id { font-family: var(--mono); font-size: 11.5px; color: var(--ds-text-disabled); }
.task-shot { font-family: var(--mono); font-size: 12px; color: var(--ds-text-primary); }
.task-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(148px, 1fr)); gap: 4px 12px; font-size: 11.5px; color: var(--ds-text-secondary); }
.task-grid em { font-style: normal; margin-right: 6px; color: var(--ds-text-disabled); }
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
.candidate-meta small { font-size: 10.5px; color: var(--ds-text-disabled); }
.takes-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.take-card { display: grid; gap: 6px; padding: 10px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.take-card.is-selected { border-color: var(--ds-interactive); background: var(--ds-surface-2); }
.take-frame { display: flex; flex-direction: column; justify-content: space-between; aspect-ratio: 16 / 9; padding: 8px; border-radius: var(--radius-s); background: linear-gradient(145deg, #1a2029, #101319); border: 1px solid var(--ds-border); }
.take-frame i { font-style: normal; font-size: 11px; color: var(--ds-text-muted); }
.take-frame em { font-style: normal; font-family: var(--mono); font-size: 11px; color: var(--ds-interactive); }
.take-info { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.take-info b { font-family: var(--mono); font-size: 12px; color: var(--ds-text-primary); }
.take-info small { font-size: 10.5px; color: var(--ds-text-disabled); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.take-meta { font-size: 11px; color: var(--ds-text-muted); }
.retry-list { display: flex; flex-direction: column; gap: 8px; overflow: auto; min-height: 0; }
.retry-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.retry-hint { font-size: 10.5px; color: var(--ds-text-disabled); }
.retry-row { display: grid; gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-danger-soft); border-radius: var(--radius-m); }
.retry-row header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.retry-count { margin-left: auto; font-size: 10.5px; color: var(--ds-text-disabled); }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }

@media (max-width: 1000px) {
  .video-body { grid-template-columns: minmax(0, 1fr); }
  .video-side { max-height: 180px; }
}
</style>
