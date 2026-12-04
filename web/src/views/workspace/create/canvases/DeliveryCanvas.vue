<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitleText }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill" :class="{ warn: durationMismatch }" :title="durationTitle">
          {{ shots.length }} 镜 · {{ durationText }}
        </span>
        <span class="pill" :class="deliveryReady ? 'ok' : 'warn'" :title="readyTitle">
          {{ deliveryReady ? '可交付' : '待校验' }}
        </span>
      </div>
    </header>

    <!-- 整集预览 -->
    <div v-if="step === 'preview'" class="preview-board">
      <figure class="player">
        <div class="player-stage">
          <p class="player-line">{{ selected?.line || selected?.desc || '本集尚未选出镜头' }}</p>
          <span class="player-tag">{{ selected ? `${shotLabel(selected)} · ${selected.frame || '镜头'}` : '预览' }}</span>
        </div>
        <figcaption>
          <span>{{ project?.name || '当前项目' }} · 第 {{ ep }} 集</span>
          <span class="mono">{{ timecode(totalSeconds) }}</span>
        </figcaption>
      </figure>

      <aside class="preview-side">
        <h3>连续镜头</h3>
        <button
          v-for="shot in shots"
          :key="shot.id"
          type="button"
          class="strip"
          :class="{ 'is-selected': shot.id === selectedId }"
          @click="emit('select', String(shot.id))"
        >
          <span class="strip-frame">{{ shot.frame }}</span>
          <span class="strip-meta"><b>{{ shot.no }}</b><small>{{ shot.duration }}</small></span>
        </button>
      </aside>
    </div>

    <!-- 导出队列 -->
    <div v-else-if="step === 'export'" class="export-board">
      <article class="export-row is-current">
        <header>
          <b>第 {{ ep }} 集</b>
          <span class="pill accent">当前集</span>
          <span class="pill" :class="statusTone(timeline?.status)">{{ timeline?.status || '未建时间线' }}</span>
          <span class="pill" :class="output ? 'ok' : 'warn'">{{ output ? '已成片' : '未成片' }}</span>
        </header>
        <dl>
          <div><dt>版本</dt><dd>{{ timeline?.version || '—' }}</dd></div>
          <div><dt>时长</dt><dd>{{ output?.duration || timeline?.duration || `${totalSeconds} 秒` }}</dd></div>
          <div><dt>字幕</dt><dd>{{ subtitle?.version || '未挂载' }}</dd></div>
          <div><dt>成片记录</dt><dd>{{ output?.id || '尚未生成' }}</dd></div>
          <div><dt>来源</dt><dd>{{ outputSourceLabel(output) }}</dd></div>
          <div><dt>独立质检</dt><dd>{{ qcLabel }}</dd></div>
        </dl>
        <p v-if="output" class="export-note">
          最近一次成片：{{ output.at || '时间未记录' }} · 状态 {{ output.status || '—' }}
          <span v-if="output.checksum" class="mono"> · 校验 {{ String(output.checksum).slice(0, 12) }}</span>
        </p>
        <p v-if="exportNotice" class="export-alert">{{ exportNotice }}</p>
        <footer>
          <button
            type="button"
            class="deliver-btn"
            :disabled="exporting || blocked"
            :title="blockTitle || '按当前时间线渲染本集成片'"
            @click="emit('export')"
          >
            {{ exporting ? '正在导出…' : '导出本集' }}
          </button>
          <button
            type="button"
            class="ghost-btn"
            :disabled="exporting || !exportCount"
            :title="exportCount ? '提交全部尚无成片的计划集' : '所有计划集都已有成片，暂无待导出'"
            @click="emit('batch-export')"
          >
            批量导出待出集（{{ exportCount }} 集）
          </button>
          <button type="button" class="ghost-btn" :disabled="exporting" @click="pickManual">
            上传人工成片
          </button>
          <input ref="manualInput" type="file" accept="video/*" class="manual-input" @change="onManualPicked" />
        </footer>
        <p v-if="blocked" class="export-alert">导出本集暂不可用：{{ blockText }}</p>
        <p v-if="!exportCount" class="export-note">
          全部计划集都已有成片，批量导出无需排队；要重出某一集用「导出本集」，会生成新版本且不覆盖旧文件。
        </p>
      </article>

      <div class="queue-head">队列规则</div>
      <ul class="queue-rules">
        <li>导出前会先查剧本与时间线是否对得上、片段素材是否还在、音频源是否可用、本集有没有字幕版本；缺哪条就拦住并写明原因。</li>
        <li>输出按集号与版本命名，重复导出生成新版本，不覆盖旧文件。</li>
        <li>交付包保留剧本、分镜、时间线、字幕与质检记录，便于回溯。</li>
      </ul>
    </div>

    <!-- 校验清单 -->
    <div v-else class="check-board">
      <ul class="check-list">
        <li v-for="item in checks" :key="item.label" :class="`is-${item.state}`">
          <span class="check-mark">{{ markText(item.state) }}</span>
          <span class="check-label">{{ item.label }}</span>
          <span class="check-value">{{ item.value }}</span>
        </li>
      </ul>
      <p class="check-note">
        标「阻断」的项缺着会被拦下，进不了导出队列；标「提示」的项不影响本次导出，但缺着会影响成片完整度或后续回查。
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 预览与导出画布：整集预览、导出队列、校验清单三个步骤。 */
import { computed, ref } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { statusTone, timecode, type ShotClip } from '../helpers'
import { shotLabel } from '../../../../composables/shotLabel'
import { manualQcPassed, manualQcText, outputSourceLabel } from '../domain/delivery-export'

const props = defineProps<{
  step: string
  project?: Row
  ep: number
  shots: Row[]
  clips: ShotClip[]
  timeline?: Row
  subtitle?: Row
  quality?: string
  deliveryReady?: boolean
  selectedId: string
  exportCount: number
  dialogueCount: number
  /** 当前集最新一条成片记录；未导出过则没有。 */
  output?: Row
  /** 后端出片前置缺口：有它就不能重新渲染，原样摆出来而不是页面另判一套。 */
  blockers?: Row[]
  exporting?: boolean
  /** 最近一次导出的结果或失败原因，直接来自后端回执。 */
  exportNotice?: string
}>()
const emit = defineEmits<{
  (event: 'select', id: string): void
  (event: 'export'): void
  (event: 'batch-export'): void
  (event: 'upload-manual', file: File): void
}>()

const manualInput = ref<HTMLInputElement | null>(null)
/** 人工成片入口：选完文件立即交回页面，校验与提示统一由页面按后端回执给出。 */
function pickManual() {
  manualInput.value?.click()
}

function onManualPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) emit('upload-manual', file)
}

const totalSeconds = computed(() => props.clips.at(-1)?.end ?? 0)
const selected = computed(() => props.shots.find((shot) => String(shot.id) === props.selectedId))

/** 时间线冻结时长（秒）；成片时长以它为准，镜头片段累加值只作对照。 */
const timelineSeconds = computed(() => {
  const raw = String(props.timeline?.duration ?? '')
  const parsed = Number.parseFloat(raw.replace(/[^\d.]/g, ''))
  return Number.isFinite(parsed) ? parsed : 0
})
/** 页头时长统一走时间线冻结值，没有时间线时才退回片段累加。 */
const durationText = computed(() =>
  timelineSeconds.value > 0 ? `${timelineSeconds.value} 秒` : `${totalSeconds.value} 秒`,
)
/** 冻结时长与片段累加不一致时打个标记，避免两个数字并排出现却没人解释。 */
const durationMismatch = computed(
  () => timelineSeconds.value > 0 && Math.abs(timelineSeconds.value - totalSeconds.value) >= 0.5,
)
const durationTitle = computed(() =>
  timelineSeconds.value > 0
    ? `时间线冻结 ${timelineSeconds.value} 秒；按当前片段累加 ${totalSeconds.value} 秒。导出成片以时间线冻结时长为准。`
    : `按当前片段累加 ${totalSeconds.value} 秒，尚无冻结时间线。`,
)
/** 人工上传的成片必须单独质检通过，系统渲染的走整剧质检，不在这一项重复判定。 */
const qcLabel = computed(() => manualQcText(props.output))
const qcPassed = computed(() => manualQcPassed(props.output))

const title = computed(() => ({
  preview: '预览与导出 · 整集预览',
  export: '预览与导出 · 导出队列',
  checks: '预览与导出 · 校验清单',
}[props.step] ?? '预览与导出'))

const subtitleText = computed(() => ({
  preview: '按九比十六连播当前集，逐镜检查台词、景别与时长。',
  export: '导出前确认版本、时长、字幕与输出规格，避免带病交付。',
  checks: '画幅、时长、字幕、质检与命名逐项核对；标「阻断」的缺口会拦住导出。',
}[props.step] ?? ''))

type CheckState = 'ok' | 'block' | 'hint'
/** 标记文案三档：通过、会拦住导出的缺口、只影响成片完整度的缺口。 */
function markText(state: CheckState): string {
  return state === 'ok' ? '通过' : state === 'block' ? '阻断' : '提示'
}

/** 后端缺口码到中文名的对照：码只用于匹配，界面上只出现业务说法。 */
const BLOCKER_LABELS: Record<string, string> = {
  SOURCE_CHANGED: '剧本或分镜已变更',
  CLIP_STALE: '片段素材失效',
  AUDIO_SOURCE_MISSING: '音频源缺失',
  SUBTITLE_REQUIRED: '字幕版本',
}
/** 出片前置缺口：有这条就不能重新渲染本集，导出按钮随即禁用并给原因。 */
const backendBlockers = computed(() =>
  (props.blockers ?? []).map((row) => ({
    label: BLOCKER_LABELS[String(row.code ?? '')] ?? String(row.code ?? '出片前置'),
    state: 'block' as CheckState,
    value: String(row.message ?? '未给出原因'),
  })),
)
const blocked = computed(() => backendBlockers.value.length > 0)
/** 一句可读的阻断原因：每条缺口写「名称（后端原话）」。 */
const blockText = computed(() =>
  backendBlockers.value.map((row) => `${row.label}（${row.value}）`).join('；'),
)
const blockTitle = computed(() => (blocked.value ? `当前不能重新渲染本集：${blockText.value}` : ''))
/** 可交付与可重出是两件事：已有合格成片算可交付，重新渲染仍要看主流前置。 */
const readyTitle = computed(() => {
  if (!props.deliveryReady) return '本集还没有通过质检的成片。'
  const code = props.output?.id ? `成片 ${String(props.output.id)}` : '本集成片'
  return blocked.value
    ? `${code} 可交付；要重出这一集，先补齐出片前置：${blockText.value}。`
    : `${code} 可交付，也可以按当前时间线重出新版本。`
})

/**
 * 校验清单分成两段：后端出片前置（真会拦住渲染）与成片完整度（不影响导出，影响交付质量）。
 *
 * 此前 11 项共用一个“待处理”标记并宣称全部通过才可导出，但导出门禁只看时间线与字幕，
 * 零镜头、零时长同时亮着也能导出，页面承诺与实际行为不一致。
 */
const checks = computed<{ label: string; state: CheckState; value: string }[]>(() => [
  ...backendBlockers.value,
  {
    label: '画幅与分辨率',
    state: 'hint',
    value: '九比十六 · 一千零八十乘一千九百二十（系统固定规格）',
  },
  {
    label: '集时长',
    state: totalSeconds.value > 0 ? 'ok' : 'hint',
    value: totalSeconds.value > 0 ? `${totalSeconds.value} 秒` : '0 秒，按片段累加为 0',
  },
  {
    label: '镜头完整性',
    state: props.shots.length > 0 ? 'ok' : 'hint',
    value: props.shots.length > 0 ? `${props.shots.length} 镜` : '0 镜',
  },
  {
    label: '对白覆盖',
    state: props.dialogueCount > 0 ? 'ok' : 'hint',
    value: props.dialogueCount > 0 ? `${props.dialogueCount} 条` : '0 条，成片将无对白',
  },
  {
    label: '时间线重建',
    state: Number(props.timeline?.stale) ? 'hint' : 'ok',
    value: Number(props.timeline?.stale) ? `${props.timeline?.stale} 处待补` : '已对齐',
  },
  {
    label: '质检结论',
    state: props.deliveryReady ? 'ok' : 'hint',
    value: props.quality || '未检测',
  },
  {
    label: '成片记录',
    state: props.output ? 'ok' : 'hint',
    value: props.output?.id ? String(props.output.id) : '尚未导出',
  },
  { label: '成片来源', state: props.output ? 'ok' : 'hint', value: outputSourceLabel(props.output) },
  {
    label: '人工成片独立质检',
    state: qcPassed.value ? 'ok' : 'block',
    value: qcLabel.value,
  },
  {
    label: '导出队列',
    state: props.exportCount ? 'hint' : 'ok',
    value: props.exportCount ? `${props.exportCount} 集待导出` : '无待导出',
  },
])
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; gap: var(--space-1); flex-wrap: wrap; }
.preview-board { display: grid; grid-template-columns: minmax(0, 1fr) 200px; gap: var(--space-2); min-height: 0; flex: 1; }
.player { display: flex; flex-direction: column; gap: 8px; margin: 0; min-height: 0; overflow: hidden; }
.player-stage {
  flex: none; height: min(52vh, 520px); width: auto;
  aspect-ratio: 9 / 16; margin-inline: auto;
  display: flex; flex-direction: column; justify-content: flex-end; gap: 8px; padding: 16px;
  border-radius: var(--radius-m); border: 1px solid var(--ds-border);
  background: linear-gradient(160deg, #1a2029, #0d1016);
}
.player-line { margin: 0; font-size: 15px; line-height: 1.7; color: var(--ds-text-primary); }
.player-tag { font-family: var(--mono); font-size: 10.5px; color: var(--ds-interactive); }
.player figcaption { display: flex; justify-content: space-between; font-size: 11px; color: var(--ds-text-muted); }
.preview-side { display: flex; flex-direction: column; gap: 6px; overflow: auto; padding-right: 4px; }
.preview-side h3 { margin: 0 0 2px; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.strip { display: flex; align-items: center; gap: 8px; padding: 5px; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); text-align: left; }
.strip.is-selected { border-color: var(--ds-interactive); }
.strip-frame { display: grid; place-items: center; width: 46px; height: 26px; flex: none; border-radius: 3px; background: linear-gradient(145deg, #1a2029, #101319); font-size: 10.5px; color: var(--ds-text-muted); }
.strip-meta { display: flex; align-items: baseline; gap: 6px; }
.strip-meta b { font-family: var(--mono); font-size: 11px; color: var(--ds-text-primary); }
.strip-meta small { font-size: 10px; color: var(--ds-text-muted); }
.export-board { display: flex; flex-direction: column; gap: 10px; overflow: auto; min-height: 0; }
.export-row { display: grid; gap: 10px; padding: 14px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.export-row.is-current { border-color: var(--ds-interactive-line); }
.export-row header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.export-row header b { font-size: 14px; color: var(--ds-text-primary); }
.export-row dl { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 0; }
.export-row dl div { display: grid; gap: 2px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.export-row dt { font-size: 10px; color: var(--ds-text-muted); }
.export-row dd { margin: 0; font-size: 11.5px; color: var(--ds-text-secondary); }
.export-row footer { display: flex; gap: 8px; flex-wrap: wrap; }
.deliver-btn { padding: 7px 14px; font-size: 12px; font-weight: 600; cursor: pointer; color: var(--ds-on-interactive); background: var(--ds-interactive); border: 0; border-radius: var(--radius-s); }
.deliver-btn:hover { background: var(--ds-interactive-hover); }
.ghost-btn { padding: 7px 14px; font-size: 12px; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ghost-btn:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.queue-head { font-size: 12px; color: var(--ds-text-secondary); }
.queue-rules { list-style: none; display: grid; gap: 6px; margin: 0; padding: 0; font-size: 11.5px; color: var(--ds-text-muted); }
.queue-rules li { padding: 8px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.check-board { display: flex; flex-direction: column; gap: 10px; min-height: 0; overflow: auto; }
.check-list { list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0; padding: 0; }
.check-list li { display: grid; grid-template-columns: 58px minmax(0, 1fr) auto; gap: 8px; align-items: center; padding: 9px 11px; font-size: 11.5px; border: 1px solid var(--ds-border); border-radius: var(--radius-s); background: var(--ds-surface-1); }
.check-list li.is-ok { border-color: var(--ds-interactive-line); }
.check-list li.is-block { border-color: var(--ds-warn); }
.check-list li.is-hint { border-color: var(--ds-border-strong); }
.check-mark { font-size: 10px; color: var(--ds-interactive); }
.check-list li.is-block .check-mark { color: var(--ds-warn); font-weight: 600; }
.check-list li.is-hint .check-mark { color: var(--ds-text-muted); }
.check-label { color: var(--ds-text-primary); }
.check-value { color: var(--ds-text-muted); text-align: right; }
.check-note { margin: 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.export-note { margin: 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.export-alert { margin: 0; padding: 8px 10px; font-size: 11.5px; line-height: 1.6; color: var(--ds-warn); background: var(--ds-surface-2); border: 1px solid var(--ds-warn); border-radius: var(--radius-s); }
.deliver-btn:disabled, .ghost-btn:disabled { cursor: not-allowed; opacity: 0.55; }
.manual-input { display: none; }
.mono { font-family: var(--mono); }

@media (max-width: 1000px) {
  .preview-board { grid-template-columns: minmax(0, 1fr); }
  .preview-side { max-height: 160px; }
  .export-row dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .check-list { grid-template-columns: minmax(0, 1fr); }
}
</style>
