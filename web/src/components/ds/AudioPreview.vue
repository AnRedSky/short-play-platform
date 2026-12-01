<script setup lang="ts">
/** 单条音频试听：取签名地址后播放，进度与失败提示由逻辑层统一给出口径。 */
import { computed, onBeforeUnmount, ref } from 'vue'
import { canPreview, clampRatio, describePlaybackError, formatClock } from '../../composables/audioPlayback'
import { audioPlaybackApi } from '../../services/audio'

const props = defineProps<{ assetId: string; name?: string }>()

const audio = ref<HTMLAudioElement | null>(null)
const playing = ref(false)
const loading = ref(false)
const current = ref(0)
const total = ref(0)
const error = ref('')

const playable = computed(() => canPreview(props.assetId))
const ratio = computed(() => clampRatio(current.value, total.value))
const clock = computed(() => `${formatClock(current.value)} / ${formatClock(total.value)}`)

function onTimeUpdate() {
  const el = audio.value
  if (!el) return
  current.value = el.currentTime
  if (Number.isFinite(el.duration)) total.value = el.duration
}

function onError() {
  const el = audio.value
  playing.value = false
  error.value = describePlaybackError(el?.error?.code ?? null)
}

async function toggle() {
  if (!playable.value) {
    error.value = '该条目还没有真实音频文件，请先补传或重新合成'
    return
  }
  error.value = ''
  if (playing.value) {
    audio.value?.pause()
    playing.value = false
    return
  }
  loading.value = true
  try {
    if (!audio.value) {
      const signed = await audioPlaybackApi.signedUrl(props.assetId)
      const el = new Audio(signed.url)
      el.addEventListener('timeupdate', onTimeUpdate)
      el.addEventListener('error', onError)
      el.addEventListener('ended', () => {
        playing.value = false
        current.value = 0
      })
      audio.value = el
    }
    await audio.value.play()
    playing.value = true
  } catch {
    error.value = describePlaybackError(null)
  } finally {
    loading.value = false
  }
}

onBeforeUnmount(() => {
  audio.value?.pause()
  audio.value = null
})
</script>

<template>
  <div class="audio-preview">
    <button type="button" class="play" :disabled="loading" @click="toggle">
      {{ playing ? '暂停' : loading ? '加载中' : '试听' }}
    </button>
    <div class="bar" :aria-label="name || '音频试听'">
      <i :style="{ width: `${Math.round(ratio * 100)}%` }" />
    </div>
    <span class="clock">{{ clock }}</span>
    <p v-if="error" class="err">{{ error }}</p>
  </div>
</template>

<style scoped>
.audio-preview { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.play { padding: 4px 12px; border-radius: 6px; border: 1px solid var(--line, #2a2f3a); background: transparent; color: inherit; cursor: pointer; }
.bar { flex: 1; min-width: 80px; height: 4px; border-radius: 2px; background: var(--line, #2a2f3a); overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--accent, #4f7cff); transition: width 0.2s linear; }
.clock { font-variant-numeric: tabular-nums; opacity: 0.7; }
.err { flex-basis: 100%; margin: 0; color: #e5484d; font-size: 12px; }
</style>
