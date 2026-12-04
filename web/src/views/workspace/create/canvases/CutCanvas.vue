<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ stageHint }}</p>
      </div>
      <div class="canvas-meta">
        <span v-if="timeline" class="pill accent">{{ timeline.version }}</span>
        <span v-if="timeline" class="pill" :class="statusTone(timeline.status)">{{ timeline.status }}</span>
        <span v-if="timeline" class="pill" title="时间线冻结时记录的时长，与本页按片段重算的合计可能不同">{{ timeline.duration }}</span>
      </div>
    </header>

    <div class="cut-summary">
      <div><em>轨道</em>{{ timeline?.tracks ?? '—' }}</div>
      <div><em>片段</em>{{ clips.length }}</div>
      <div><em>时基</em>{{ timebaseLabel }}</div>
      <div><em>待重建</em>{{ dirtyCount(timeline) }}</div>
    </div>

    <!-- 片段顺序 -->
    <div v-if="step === 'clips'" class="cut-main">
      <div class="cut-toolbar">
        <span>按镜头顺序铺排，改动镜头时长会让时间线标记为待重建</span>
        <span class="cut-total">按当前片段重算 {{ totalSeconds }} 秒</span>
      </div>
      <ol class="clip-list">
        <li v-for="(clip, index) in clips" :key="clip.id" :class="{ 'is-selected': clip.id === selectedId }">
          <span class="clip-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="clip-in">{{ timecode(clip.start) }}</span>
          <span class="clip-range">{{ timecode(clip.start) }} → {{ timecode(clip.end) }}</span>
          <b>{{ clip.label }}</b>
          <span class="clip-scene">{{ shotScene(clip.shot) ? `第 ${shotScene(clip.shot)} 场` : '场次未标注' }}</span>
          <span class="clip-desc">{{ clip.shot.desc || clip.shot.line }}</span>
          <span class="clip-dur">{{ clip.duration }} 秒</span>
        </li>
      </ol>
      <p v-if="!clips.length" class="empty">
        本集还没有可编排的镜头。时间线已冻结的时长不受影响，镜头补齐后按片段重算。
      </p>

      <!-- 精剪：变速、转场、调色 -->
      <section class="finecut-board">
        <header class="finecut-head">
          <h3>精剪 · 变速 / 转场 / 调色</h3>
          <span class="finecut-total">{{ finecutSummary(finecutDraft) }}</span>
        </header>
        <p v-if="!finecutDraft.length" class="empty">
          视频轨还没有绑定素材的片段，先在镜头清单选定产物再调精剪。
        </p>
        <template v-else>
          <ol class="finecut-list">
            <li v-for="(item, index) in finecutDraft" :key="item.asset">
              <span class="fc-index">{{ String(index + 1).padStart(2, '0') }}</span>
              <b class="fc-name">{{ item.label || item.asset }}</b>
              <label class="fc-field">
                变速
                <select v-model.number="item.speed">
                  <option v-for="rate in FINECUT_SPEED_CHOICES" :key="rate" :value="rate">
                    {{ rate }} 倍
                  </option>
                </select>
              </label>
              <label class="fc-field">
                转场
                <select v-model="item.transition.type" :disabled="index === 0">
                  <option v-for="entry in FINECUT_TRANSITIONS" :key="entry.code" :value="entry.code">
                    {{ entry.name }}
                  </option>
                </select>
              </label>
              <label class="fc-field">
                时长
                <input
                  v-model.number="item.transition.durationMs"
                  type="number"
                  :min="FINECUT_TRANSITION_MIN_MS"
                  :max="FINECUT_TRANSITION_MAX_MS"
                  step="50"
                  :disabled="index === 0 || item.transition.type === 'none'"
                />
                <span class="fc-unit">毫秒</span>
              </label>
              <span class="fc-color">
                <label class="fc-field">
                  亮度
                  <input
                    v-model.number="item.color.brightness"
                    type="number"
                    :min="FINECUT_COLOR_MIN"
                    :max="FINECUT_COLOR_MAX"
                    step="5"
                  />
                </label>
                <label class="fc-field">
                  对比
                  <input
                    v-model.number="item.color.contrast"
                    type="number"
                    :min="FINECUT_COLOR_MIN"
                    :max="FINECUT_COLOR_MAX"
                    step="5"
                  />
                </label>
                <label class="fc-field">
                  饱和
                  <input
                    v-model.number="item.color.saturation"
                    type="number"
                    :min="FINECUT_COLOR_MIN"
                    :max="FINECUT_COLOR_MAX"
                    step="5"
                  />
                </label>
                <label class="fc-field">
                  色温
                  <input
                    v-model.number="item.color.temperature"
                    type="number"
                    :min="FINECUT_COLOR_MIN"
                    :max="FINECUT_COLOR_MAX"
                    step="5"
                  />
                </label>
              </span>
              <span class="fc-dur">{{ (effectiveMs(item.sourceDurationMs, item.speed) / 1000).toFixed(1) }} 秒</span>
            </li>
          </ol>
          <div class="finecut-sync" :class="`is-${finecutSync.tone}`">
            <b>{{ finecutSync.label }}</b>
            <span v-if="finecutSync.note">{{ finecutSync.note }}</span>
          </div>
          <p class="finecut-hint">
            变速与转场会改动成片节奏；保存时音频轨与字幕轨会按新时间轴一并重排。
            <template v-if="finecut && finecut.editable === false">
              当前版本已冻结，改精剪需先出新版本。
            </template>
          </p>
          <div class="track-actions">
            <button
              type="button"
              class="cut-action primary"
              :disabled="!finecutEditable || busy"
              @click="saveFinecut"
            >
              保存精剪
            </button>
            <button type="button" class="cut-action" :disabled="busy" @click="resetFinecutDraft">
              撤销改动
            </button>
          </div>
        </template>
      </section>
    </div>

    <!-- 轨道与混音 -->
    <div v-else-if="step === 'tracks'" class="track-board">
      <div class="track-head">
        <span>轨道</span><span>内容</span><span>数量</span><span>状态</span>
      </div>
      <article v-for="track in trackRows" :key="track.key" class="track-row">
        <span class="track-name">{{ track.label }}</span>
        <span class="track-src">{{ track.source }}</span>
        <span class="mono">{{ track.count }}</span>
        <span class="pill" :class="statusTone(track.status)">{{ track.status }}</span>
      </article>
      <p class="track-note">{{ mixSummary(stage?.audio as Row) }}。判定与出片混音同源：缺源或授权无效的片段会在这里被点名。</p>
      <p v-if="blockers.length" class="track-note warn">冻结前需处理：{{ freezeHint(timeline, blockers) }}</p>
      <div class="track-actions">
        <button type="button" class="cut-action primary" :disabled="!canRebuild(timeline) || busy" @click="emit('rebuild')">重建时间线</button>
        <button type="button" class="cut-action" :disabled="busy" @click="emit('mix')">对齐混音</button>
        <button type="button" class="cut-action" :disabled="!canFreeze(timeline, blockers) || busy" :title="freezeHint(timeline, blockers)" @click="emit('freeze')">冻结时间线</button>
      </div>
    </div>

    <!-- 字幕与质检 -->
    <div v-else-if="step === 'subtitle'" class="qc-board">
      <article class="qc-card">
        <h3>字幕</h3>
        <dl>
          <div><dt>版本</dt><dd>{{ subtitle?.version || '未生成' }}</dd></div>
          <div><dt>行数</dt><dd>{{ subtitle?.lines ?? '—' }}</dd></div>
          <div><dt>时间轴</dt><dd>{{ subtitle?.timeline || '—' }}</dd></div>
          <div><dt>识别</dt><dd>{{ subtitle?.asr || '—' }}</dd></div>
          <div><dt>样式</dt><dd>{{ subtitle?.style || '—' }}</dd></div>
          <div><dt>状态</dt><dd>{{ subtitle?.status || '—' }}</dd></div>
        </dl>
      </article>
      <article class="qc-card">
        <h3>质检</h3>
        <dl>
          <div><dt>项目质检</dt><dd>{{ qcLabel }}</dd></div>
          <div><dt>字幕校验</dt><dd>{{ subtitle ? '已挂时间轴' : '缺失' }}</dd></div>
          <div><dt>混音</dt><dd>{{ timeline?.status || '—' }}</dd></div>
          <div><dt>交付门禁</dt><dd>{{ deliveryReady ? '已满足' : '未满足' }}</dd></div>
          <div><dt>待重建</dt><dd>{{ timeline?.stale ?? 0 }} 处</dd></div>
        </dl>
      </article>
    </div>

    <!-- 输出交付 -->
    <div v-else class="output-board">
      <article class="output-card">
        <h3>输出规格</h3>
        <dl>
          <div><dt>画幅</dt><dd>九比十六 · 一千零八十乘一千九百二十</dd></div>
          <div><dt>时长</dt><dd>{{ timeline?.duration || `${totalSeconds} 秒` }}</dd></div>
          <div><dt>时基</dt><dd>{{ timebaseLabel }}</dd></div>
          <div><dt>字幕</dt><dd>{{ subtitle?.version || '未挂载' }}</dd></div>
          <div><dt>音轨</dt><dd>对白 + 音乐 + 音效</dd></div>
          <div><dt>命名</dt><dd>项目编号-集号-版本</dd></div>
          <div><dt>规格</dt><dd>{{ variantsText }}</dd></div>
        </dl>
      </article>
      <article class="output-card">
        <h3>交付门禁</h3>
        <ul class="gate-list">
          <li :class="deliveryReady ? 'is-ok' : 'is-warn'">质检结论：{{ qcLabel }}</li>
          <li :class="timeline?.stale ? 'is-warn' : 'is-ok'">时间线重建：{{ timeline?.stale ? `${timeline.stale} 处待补` : '已对齐' }}</li>
          <li :class="subtitle ? 'is-ok' : 'is-warn'">字幕版本：{{ subtitle?.version || '缺失' }}</li>
        </ul>
        <div class="track-actions">
          <button type="button" class="cut-action primary" :disabled="!canFreeze(timeline, blockers) || busy" :title="freezeHint(timeline, blockers)" @click="emit('freeze')">冻结时间线</button>
          <button type="button" class="cut-action" :disabled="!canRebuild(timeline) || busy" @click="emit('rebuild')">重建时间线</button>
        </div>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 剪辑与合成画布：片段顺序、轨道与混音、字幕与质检、输出交付四个步骤。 */
import { computed, ref, watch } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { statusTone, timecode, type ShotClip } from '../helpers'
import { shotScene } from '../../../../composables/shotLabel'
import { variantsHint } from '../../../../composables/outputVariants'
import {
  FINECUT_COLOR_MAX,
  FINECUT_COLOR_MIN,
  FINECUT_TRANSITION_MAX_MS,
  FINECUT_TRANSITION_MIN_MS,
  FINECUT_TRANSITIONS,
  type FinecutItemDraft,
  effectiveMs,
  finecutSummary,
  itemFromCard,
  syncFromCard,
  syncLabel,
  syncTone,
  toSavePayload,
} from '../../../../composables/finecut'
import {
  canFreeze,
  canRebuild,
  dirtyCount,
  freezeHint,
  mixSummary,
  trackRows as buildTrackRows,
} from '../domain/cut-actions'

const props = defineProps<{
  timeline?: Row
  clips: ShotClip[]
  subtitle?: Row
  quality?: string
  deliveryReady?: boolean
  step: string
  selectedId: string
  dialogueCount: number
  audioCount: number
  subtitleCount: number
  stage?: Row
  busy?: boolean
  /** 最新成片的多规格档位：主片、横竖适配与预览，未出片时为空。 */
  variants?: Row[]
  /** 精剪卡：逐段变速、转场与调色，以及按效果时长重排后的时间轴。 */
  finecut?: Row
}>()
const emit = defineEmits<{
  (event: 'rebuild'): void
  (event: 'freeze'): void
  (event: 'mix'): void
  (event: 'save-finecut', items: Row[]): void
}>()

const FINECUT_SPEED_CHOICES = [0.5, 0.75, 1, 1.25, 1.5, 2]

/** 页面草稿：从后端精剪卡还原，本地改动只在点保存时提交。 */
const finecutDraft = ref<FinecutItemDraft[]>([])
const finecutEditable = computed(() => props.finecut?.editable !== false)
const finecutSync = computed(() => {
  const sync = syncFromCard(props.finecut as { sync?: unknown } | undefined)
  return { ...sync, tone: syncTone(sync), label: syncLabel(sync) }
})

watch(
  () => props.finecut,
  (card) => {
    finecutDraft.value = ((card?.items ?? []) as Row[]).map((entry) => itemFromCard(entry))
  },
  { immediate: true, deep: true },
)

function saveFinecut() {
  emit('save-finecut', toSavePayload(finecutDraft.value) as Row[])
}

function resetFinecutDraft() {
  finecutDraft.value = ((props.finecut?.items ?? []) as Row[]).map((entry) => itemFromCard(entry))
}

const blockers = computed<Row[]>(() => ((props.stage?.blockers ?? []) as Row[]))

const qcLabel = computed(() => props.quality || '未检测')
const variantsText = computed(() => variantsHint((props.variants ?? []) as Row[]))
const totalSeconds = computed(() => props.clips.at(-1)?.end ?? 0)
const timebaseLabel = computed(() => String(props.timeline?.timebase ?? '—').replace(/\s*时[码基]$/, ''))

const trackRows = computed<Row[]>(() =>
  buildTrackRows(props.stage?.audio as Row | undefined, props.timeline?.status ?? '—', props.clips.length),
)

const title = computed(() => ({
  clips: '剪辑与合成 · 片段顺序',
  tracks: '剪辑与合成 · 轨道与混音',
  subtitle: '剪辑与合成 · 字幕与质检',
  output: '剪辑与合成 · 输出交付',
}[props.step] ?? '剪辑与合成'))

const stageHint = computed(() => ({
  clips: '片段顺序由分镜表推得；改动镜头时长会让时间线标记为待重建。',
  tracks: '四条轨道的对齐情况一眼可见，缺音频或字幕会标为待补。',
  subtitle: '字幕、混音与质检项逐条核对，任何一项不通过都不能进入交付。',
  output: '确认画幅、时长、时基与命名后导出剪辑版，进入终审与交付包。',
}[props.step] ?? ''))
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; gap: var(--space-1); flex-wrap: wrap; }
.cut-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.cut-summary div { display: grid; gap: 2px; min-width: 0; font-size: 12.5px; color: var(--ds-text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cut-summary em { font-style: normal; font-size: 11px; color: var(--ds-text-muted); }
.cut-main { display: flex; flex-direction: column; gap: 8px; min-height: 0; flex: 1; }
.cut-toolbar { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; font-size: 11px; color: var(--ds-text-muted); }
.cut-total { color: var(--ds-text-muted); }
.clip-list { list-style: none; margin: 0; padding: 0 4px 0 0; display: flex; flex-direction: column; gap: 4px; overflow: auto; }
.clip-list li { display: flex; align-items: center; gap: 8px; padding: 6px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); font-size: 11.5px; color: var(--ds-text-muted); }
.clip-list li.is-selected { border-color: var(--ds-interactive-line); background: var(--ds-surface-2); }
.clip-index { font-family: var(--mono); color: var(--ds-text-muted); }
.clip-in, .clip-range { font-family: var(--mono); color: var(--ds-text-secondary); }
.clip-range { color: var(--ds-text-muted); }
.clip-list b { font-family: var(--mono); font-size: 11.5px; color: var(--ds-interactive); }
.clip-scene { color: var(--ds-text-muted); }
.clip-desc { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ds-text-secondary); }
.clip-dur { font-family: var(--mono); color: var(--ds-text-muted); }
.track-board, .qc-board, .output-board { display: flex; flex-direction: column; gap: 8px; min-height: 0; overflow: auto; }
.track-head, .track-row { display: grid; grid-template-columns: 90px minmax(0, 1fr) 56px 72px; gap: 8px; align-items: center; padding: 8px 10px; font-size: 11.5px; }
.track-head { color: var(--ds-text-muted); font-size: 10.5px; border-bottom: 1px solid var(--ds-border); }
.track-row { color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.track-name { color: var(--ds-text-primary); }
.track-src { color: var(--ds-text-muted); }
.track-note.warn { color: var(--ds-warning-text, var(--ds-text-secondary)); }
.track-note { margin: 2px 0 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.track-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 2px; }
.cut-action { padding: 6px 10px; font-size: 12px; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.cut-action:hover:not(:disabled) { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.cut-action:disabled { cursor: not-allowed; opacity: 0.45; }
.cut-action.primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; font-weight: 600; }
.cut-action.primary:hover { background: var(--ds-interactive-hover); }
.qc-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-content: start; }
.qc-card, .output-card { display: grid; gap: 10px; align-content: start; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.qc-card h3, .output-card h3 { margin: 0; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.qc-card dl, .output-card dl { display: grid; grid-template-columns: 72px minmax(0, 1fr); gap: 6px 8px; margin: 0; font-size: 11.5px; }
.qc-card dt, .output-card dt { color: var(--ds-text-muted); }
.qc-card dd, .output-card dd { margin: 0; color: var(--ds-text-secondary); line-height: 1.5; }
.output-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-content: start; }
.gate-list { list-style: none; display: grid; gap: 6px; margin: 0; padding: 0; font-size: 11.5px; }
.gate-list li { padding: 6px 8px; border-radius: var(--radius-s); border: 1px solid var(--ds-border); color: var(--ds-text-muted); }
.gate-list li.is-ok { border-color: var(--ds-interactive-line); color: var(--ds-text-secondary); }
.gate-list li.is-warn { border-color: var(--ds-warn); color: var(--ds-warn); }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }
.mono { font-family: var(--mono); }

.finecut-board { display: flex; flex-direction: column; gap: 6px; margin-top: 6px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.finecut-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.finecut-head h3 { margin: 0; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.finecut-total { font-size: 11px; color: var(--ds-text-muted); }
.finecut-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; max-height: 260px; overflow: auto; }
.finecut-list li { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 6px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); font-size: 11.5px; color: var(--ds-text-muted); }
.fc-index { font-family: var(--mono); color: var(--ds-text-muted); }
.fc-name { font-family: var(--mono); color: var(--ds-interactive); font-weight: 600; }
.fc-field { display: inline-flex; align-items: center; gap: 4px; color: var(--ds-text-muted); white-space: nowrap; }
.fc-field select, .fc-field input { padding: 3px 4px; width: 64px; font-size: 11px; color: var(--ds-text-primary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.fc-field input:disabled, .fc-field select:disabled { opacity: 0.45; }
.fc-unit { color: var(--ds-text-muted); font-size: 10.5px; }
.fc-color { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.fc-dur { margin-left: auto; font-family: var(--mono); color: var(--ds-text-muted); }
.finecut-hint { margin: 2px 0 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.finecut-sync { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; padding: 6px 8px; font-size: 11.5px; border: 1px solid var(--ds-border); border-radius: var(--radius-s); color: var(--ds-text-muted); }
.finecut-sync b { font-weight: 600; color: var(--ds-text-secondary); }
.finecut-sync.is-ok { border-color: var(--ds-interactive-line); }
.finecut-sync.is-ok b { color: var(--ds-interactive); }
.finecut-sync.is-warn { border-color: var(--ds-warn); }
.finecut-sync.is-warn b { color: var(--ds-warn); }
.finecut-sync span { color: var(--ds-text-muted); }

@media (max-width: 900px) {
  .qc-board, .output-board { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 720px) {
  .cut-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .clip-list li { flex-wrap: wrap; }
  .track-head { display: none; }
  .track-row { grid-template-columns: 72px minmax(0, 1fr) 56px; }
}
</style>
