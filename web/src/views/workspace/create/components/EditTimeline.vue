<template>
  <section class="edit-timeline" :class="{ 'is-collapsed': collapsed }" aria-label="底部时间线">
    <div class="tl-bar">
      <button type="button" class="tl-toggle" :aria-expanded="!collapsed" :aria-label="collapsed ? '展开时间线' : '收起时间线'" @click="emit('toggle')">
        <AppIcon :name="collapsed ? 'expand' : 'collapse'" :size="16" />
      </button>
      <button type="button" class="tl-play" :aria-label="playing ? '暂停' : '播放'" @click="togglePlay">
        <AppIcon :name="playing ? 'pause' : 'play'" :size="15" />
      </button>
      <span class="tl-time"><b>{{ timecode(playhead) }}</b> / {{ timecode(total) }}</span>
      <span class="tl-ep">第 {{ ep }} 集{{ timeline ? ` · ${timeline.version}` : '' }}</span>

      <span class="tl-zoom">
        <small>缩放</small>
        <input v-model.number="pps" type="range" min="4" max="28" step="2" aria-label="时间线缩放" />
        <em>{{ pps }} px/秒</em>
      </span>

      <button type="button" class="tl-action" :disabled="busy" @click="emit('render')">渲染</button>
    </div>

    <div v-show="!collapsed" class="tl-scroll" ref="scrollRef" @click="seekByClick">
      <div class="tl-canvas" :style="{ width: `${laneWidth}px` }">
        <div class="tl-ruler">
          <span v-for="tick in ticks" :key="tick" class="tl-tick" :style="{ left: `${tick * pps}px` }">{{ timecode(tick) }}</span>
        </div>

        <div v-for="track in tracks" :key="track.key" class="tl-track">
          <span class="tl-label">{{ track.label }}</span>
          <div class="tl-lane">
            <button
              v-for="item in track.items"
              :key="item.key"
              type="button"
              class="tl-clip"
              :class="[`tone-${track.tone}`, { 'is-selected': item.selected }]"
              :style="{ left: `${item.start * pps}px`, width: `${Math.max(16, item.duration * pps)}px` }"
              :title="item.title"
              @click.stop="pick(item)"
            >
              <span>{{ item.label }}</span>
            </button>
          </div>
        </div>

        <div class="tl-playhead" :style="{ left: `${playhead * pps}px` }">
          <span class="tl-head-time">{{ timecode(playhead) }}</span>
        </div>
      </div>
    </div>
    <div v-if="!collapsed && audio.length" class="tl-audio">
      <span class="tl-audio-title">音频试听</span>
      <AudioPreview
        v-for="row in audio"
        :key="String(row.id ?? row.name)"
        :asset-id="String(row.recordId ?? '')"
        :name="String(row.name ?? '')"
      />
    </div>
  </section>
</template>

<script setup lang="ts">
/** 底部时间线：视频/对白/音乐/字幕四条轨道，含缩放、播放头与点击定位。 */
import { computed, onBeforeUnmount, ref } from 'vue'
import type { Row } from '../../../../services/types.ts'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import AudioPreview from '../../../../components/ds/AudioPreview.vue'
import { buildShotClips, layOutAudio, timecode, type ShotClip } from '../helpers'

const props = defineProps<{
  shots: Row[]
  dialogues: Row[]
  audio: Row[]
  subtitles: Row[]
  ep: number
  timeline?: Row
  selectedId: string
  collapsed: boolean
  /** 出片进行中置忙，避免同一集重复提交渲染。 */
  busy?: boolean
}>()

const emit = defineEmits<{
  (event: 'select', id: string): void
  (event: 'toggle'): void
  (event: 'render'): void
}>()

const pps = ref(10)
const playhead = ref(0)
const playing = ref(false)
const scrollRef = ref<HTMLElement | null>(null)
let raf = 0
let last = 0

const clips = computed<ShotClip[]>(() => buildShotClips(props.shots))
const total = computed(() => clips.value.at(-1)?.end ?? 0)
const laneWidth = computed(() => Math.max(560, Math.round(total.value * pps.value) + 32))

const tracks = computed(() => [
  {
    key: 'video',
    label: '视频轨',
    tone: 'accent',
    items: clips.value.map((clip) => ({
      key: clip.id,
      label: `${clip.label}`,
      title: `${clip.label} ${timecode(clip.start)} → ${timecode(clip.end)}`,
      start: clip.start,
      duration: clip.duration,
      id: clip.id,
      selected: clip.id === props.selectedId,
    })),
  },
  {
    key: 'dialogue',
    label: '对白轨',
    tone: 'ok',
    items: layOutAudio(props.dialogues, total.value, 3).map((row, index) => ({
      key: `dl-${row.id ?? index}`,
      label: String(row.char ?? '对白'),
      title: String(row.text ?? ''),
      start: row.start,
      duration: row.duration,
      id: '',
      selected: false,
    })),
  },
  {
    key: 'music',
    label: '音乐轨',
    tone: 'info',
    items: layOutAudio(props.audio, total.value, 4).map((row, index) => ({
      key: `au-${row.id ?? index}`,
      label: String(row.name ?? '配乐'),
      title: `${row.type ?? ''} ${row.mix ?? ''}`,
      start: row.start,
      duration: row.duration,
      id: '',
      selected: false,
    })),
  },
  {
    key: 'subtitle',
    label: '字幕轨',
    tone: 'muted',
    items: layOutAudio(props.subtitles, total.value, 4).map((row, index) => ({
      key: `sub-${row.version ?? index}`,
      label: String(row.version ?? '字幕'),
      title: `${row.lines ?? 0} 行 · ${row.status ?? ''}`,
      start: row.start,
      duration: row.duration,
      id: '',
      selected: false,
    })),
  },
])

const ticks = computed(() => {
  const step = pps.value >= 20 ? 2 : pps.value >= 10 ? 5 : 10
  const list: number[] = []
  for (let t = 0; t <= total.value; t += step) list.push(t)
  return list
})

function pick(item: { id: string; start: number }) {
  playhead.value = item.start
  if (item.id) emit('select', item.id)
}

function seekByClick(event: MouseEvent) {
  const target = event.currentTarget as HTMLElement
  const lane = (target.querySelector('.tl-lane') as HTMLElement | null) ?? target
  const x = event.clientX - lane.getBoundingClientRect().left
  playhead.value = Math.min(total.value, Math.max(0, x / pps.value))
}

function tickFrame(now: number) {
  if (!playing.value) return
  if (!last) last = now
  const delta = (now - last) / 1000
  last = now
  playhead.value += delta
  if (playhead.value >= total.value) {
    playhead.value = total.value
    playing.value = false
    return
  }
  raf = requestAnimationFrame(tickFrame)
}

function togglePlay() {
  if (!total.value) return
  if (playing.value) {
    playing.value = false
    cancelAnimationFrame(raf)
    return
  }
  if (playhead.value >= total.value) playhead.value = 0
  playing.value = true
  last = 0
  raf = requestAnimationFrame(tickFrame)
}

onBeforeUnmount(() => cancelAnimationFrame(raf))
</script>

<style scoped>
.edit-timeline {
  display: flex; flex-direction: column; flex: none; height: 208px; min-height: 0;
  background: var(--ds-sidebar); border-top: 1px solid var(--ds-border);
  box-shadow: 0 -8px 24px -18px rgba(0, 0, 0, 0.7);
}
.edit-timeline.is-collapsed { height: 44px; }
.tl-bar {
  display: flex; align-items: center; gap: 8px; padding: 6px 10px; min-height: 44px;
  border-bottom: 1px solid var(--ds-border); flex-wrap: wrap;
}
.tl-toggle, .tl-play {
  display: grid; place-items: center; width: 26px; height: 26px; flex: none; cursor: pointer;
  color: var(--ds-text-secondary); background: var(--ds-surface-2);
  border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.tl-toggle:hover, .tl-play:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.tl-play { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; }
.tl-play:hover { background: var(--ds-interactive-hover); color: var(--ds-on-interactive); }
.tl-time { font-family: var(--mono); font-size: 11.5px; color: var(--ds-text-muted); }
.tl-time b { color: var(--ds-text-primary); }
.tl-ep { font-size: 11px; color: var(--ds-text-muted); }
.tl-zoom { display: flex; align-items: center; gap: 6px; margin-left: auto; font-size: 10.5px; color: var(--ds-text-muted); }
.tl-zoom input { width: 96px; height: 24px; accent-color: var(--ds-interactive); }
.tl-zoom em { font-style: normal; font-family: var(--mono); color: var(--ds-text-muted); }
.tl-action {
  padding: 3px 9px; font-size: 11.5px; cursor: pointer;
  color: var(--ds-text-secondary); background: var(--ds-surface-2);
  border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.tl-action:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.tl-scroll { flex: 1; min-height: 0; overflow: auto; padding: 4px 0 8px; }
.tl-canvas { position: relative; padding: 0 8px 0 0; }
.tl-ruler { position: relative; height: 18px; margin-left: 76px; }
.tl-tick {
  position: absolute; top: 0; padding-left: 4px;
  font-family: var(--mono); font-size: 10px; color: var(--ds-text-muted);
  border-left: 1px solid var(--ds-border); height: 18px; line-height: 18px;
}
.tl-track { display: flex; align-items: stretch; height: 30px; margin-bottom: 2px; }
.tl-label {
  width: 76px; flex: none; display: flex; align-items: center; padding-left: 8px;
  font-size: 10.5px; color: var(--ds-text-muted); background: var(--ds-sidebar);
  position: sticky; left: 0; z-index: 2; border-right: 1px solid var(--ds-border);
}
.tl-lane {
  position: relative; flex: 1; height: 30px; border-radius: 3px;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); overflow: hidden;
}
.tl-clip {
  position: absolute; top: 4px; height: 22px; padding: 0 6px; cursor: pointer;
  display: flex; align-items: center; overflow: hidden;
  font-size: 10.5px; color: var(--ds-text-primary); text-align: left;
  border-radius: 3px; border: 1px solid transparent; white-space: nowrap;
}
.tl-clip span { overflow: hidden; text-overflow: ellipsis; }
.tl-clip.tone-accent { background: linear-gradient(180deg, #3a2716, #2a1c10); border-color: var(--ds-interactive-line); color: #f4c48d; }
.tl-clip.tone-ok { background: #10241c; border-color: #1d4a38; color: #7fd4b0; }
.tl-clip.tone-info { background: #131d2b; border-color: #23374f; color: #a9c6f2; }
.tl-clip.tone-muted { background: var(--ds-surface-3); border-color: var(--ds-border); color: var(--ds-text-secondary); }
.tl-clip:hover { filter: brightness(1.15); }
.tl-clip.is-selected { outline: 2px solid var(--ds-interactive); outline-offset: -1px; }
.tl-playhead {
  position: absolute; top: 18px; bottom: 0; left: 0; width: 0; pointer-events: none;
  border-left: 1px solid var(--ds-interactive);
  margin-left: 76px;
}
.tl-head-time {
  position: absolute; top: -2px; left: 2px; padding: 0 4px;
  font-family: var(--mono); font-size: 9.5px; color: var(--ds-on-interactive);
  background: var(--ds-interactive); border-radius: 3px; white-space: nowrap;
}

@media (max-width: 720px) {
  .edit-timeline { height: 168px; }
  .edit-timeline.is-collapsed { height: 44px; }
  .tl-ep, .tl-zoom em { display: none; }
  .tl-zoom { margin-left: 0; }
}

@media (prefers-reduced-motion: reduce) {
  .tl-clip { transition: none; }
}
.tl-audio { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 8px 12px; border-top: 1px solid var(--line, #2a2f3a); }
.tl-audio-title { font-size: 12px; opacity: 0.7; }
</style>
