<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill">{{ dialogues.length }} 条对白</span>
        <span class="pill">{{ profiles.length }} 个音色档案</span>
      </div>
    </header>

    <!-- 对白配音 -->
    <div v-if="step === 'dialogue'" class="voice-body">
      <div class="dialogue-list">
        <article v-for="row in dialogues" :key="row.id" class="dialogue">
          <header>
            <b>{{ row.char }}</b>
            <span class="pill" :class="statusTone(row.status)">{{ row.status }}</span>
            <span class="dialogue-cost">¥{{ row.cost }}</span>
          </header>
          <p class="dialogue-text">{{ row.text }}</p>
          <p class="dialogue-meta">{{ metaOf(row) }}</p>
          <footer>
            <button type="button" class="voice-btn" @click="emit('demo', `${row.id} · 试听 ${row.char}`)">试听</button>
            <button type="button" class="voice-btn" @click="emit('demo', `${row.id} · 重配音`)">重配</button>
          </footer>
        </article>
        <p v-if="!dialogues.length" class="empty">本集暂无对白，先在剧本里补齐台词。</p>
      </div>

      <aside class="voice-side">
        <h3>音色档案</h3>
        <button v-for="profile in profiles" :key="profile.id" type="button" class="profile-card">
          <b>{{ profile.char }} · {{ profile.timbre }}</b>
          <small>{{ profile.lang }} · {{ profile.rate }} · {{ profile.emotion }}</small>
          <span class="pill" :class="statusTone(profile.status)">{{ profile.status }}</span>
        </button>
        <p v-if="!profiles.length" class="empty">尚未建立音色档案。</p>
      </aside>
    </div>

    <!-- 音色档案 -->
    <div v-else-if="step === 'timbre'" class="timbre-grid">
      <article v-for="profile in profiles" :key="profile.id" class="timbre-card">
        <header>
          <b>{{ profile.char }}</b>
          <span class="pill" :class="statusTone(profile.status)">{{ profile.status }}</span>
        </header>
        <p class="timbre-name">{{ profile.timbre }}</p>
        <dl>
          <div><dt>语言</dt><dd>{{ profile.lang }}</dd></div>
          <div><dt>语速</dt><dd>{{ profile.rate }}</dd></div>
          <div><dt>情绪</dt><dd>{{ profile.emotion }}</dd></div>
          <div><dt>覆盖</dt><dd>{{ profile.coverage }}</dd></div>
          <div><dt>授权</dt><dd>{{ profile.rights }}</dd></div>
          <div><dt>有效期</dt><dd>{{ profile.validUntil }}</dd></div>
        </dl>
      </article>
      <p v-if="!profiles.length" class="empty">尚未建立音色档案。</p>
    </div>

    <!-- 配乐与字幕 -->
    <div v-else class="mix-board">
      <section class="mix-col">
        <h3 class="board-title">配乐与音效 <small>{{ audio.length }} 条</small></h3>
        <article v-for="row in audio" :key="row.id" class="mix-row">
          <header><b>{{ row.name }}</b><span class="tag">{{ row.type }}</span></header>
          <p class="mix-line">来源：{{ row.source }}</p>
          <p class="mix-line">授权：{{ row.rights }}</p>
          <footer>
            <span class="tag">{{ row.used }}</span>
            <span class="pill" :class="statusTone(row.status)">{{ row.status }}</span>
          </footer>
        </article>
        <p v-if="!audio.length" class="empty">本集还没有配乐或音效。</p>
      </section>

      <section class="mix-col">
        <h3 class="board-title">字幕版本 <small>{{ subtitles.length }} 个</small></h3>
        <article v-for="row in subtitles" :key="row.id" class="mix-row">
          <header><b>{{ row.version }}</b><span class="pill" :class="statusTone(row.status)">{{ row.status }}</span></header>
          <p class="mix-line">集数：第 {{ row.ep }} 集 · {{ row.lines }} 行</p>
          <p class="mix-line">时间轴：{{ row.timeline }}</p>
          <p class="mix-line">识别：{{ row.asr }}</p>
          <footer><span class="tag">{{ row.style }}</span></footer>
        </article>
        <p v-if="!subtitles.length" class="empty">本集还没有字幕版本。</p>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 配音与音效画布：对白配音、音色档案、配乐与字幕三个步骤。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { statusTone } from '../helpers'

const props = defineProps<{ dialogues: Row[]; profiles: Row[]; audio: Row[]; subtitles: Row[]; step: string }>()
const emit = defineEmits<{ (event: 'demo', label: string): void }>()

const title = computed(() => ({
  dialogue: '配音与音效 · 对白配音',
  timbre: '配音与音效 · 音色档案',
  mix: '配音与音效 · 配乐与字幕',
}[props.step] ?? '配音与音效'))

const subtitle = computed(() => ({
  dialogue: '对白按镜头挂到时间线，情绪与停顿由文本与音色共同决定。',
  timbre: '音色锁定语言、语速与授权有效期，换音色需重配整集对白。',
  mix: '配乐、音效与字幕各留版本，字幕识别结果与时间轴一起交付。',
}[props.step] ?? ''))

function metaOf(row: Row) {
  const real = (value: unknown) => {
    const text = String(value ?? '').trim()
    return text && text !== '—' ? text : ''
  }
  return [real(row.voice), real(row.emotion), real(row.audio), real(row.asr) ? `ASR ${row.asr}` : '']
    .filter(Boolean)
    .join(' · ')
}
</script>

<style scoped>
.canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.canvas-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.canvas-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.canvas-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.canvas-meta { display: flex; gap: var(--space-1); flex-wrap: wrap; }
.voice-body { display: grid; grid-template-columns: minmax(0, 1fr) 244px; gap: var(--space-2); min-height: 0; flex: 1; }
.dialogue-list { display: flex; flex-direction: column; gap: 8px; overflow: auto; padding-right: 4px; }
.dialogue { display: flex; flex-direction: column; gap: 6px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.dialogue header { display: flex; align-items: center; gap: 8px; }
.dialogue header b { font-size: 12.5px; color: var(--ds-text-primary); }
.dialogue-cost { margin-left: auto; font-family: var(--mono); font-size: 11px; color: var(--ds-text-disabled); }
.dialogue-text { margin: 0; font-size: 13px; line-height: 1.7; color: var(--ds-text-primary); }
.dialogue-meta { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.dialogue footer { display: flex; gap: 6px; opacity: 0; transition: opacity var(--motion-fast) var(--ease-out); }
.dialogue:hover footer, .dialogue:focus-within footer { opacity: 1; }
.voice-btn { padding: 3px 8px; font-size: 11px; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.voice-btn:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.voice-side { display: flex; flex-direction: column; gap: 6px; overflow: auto; padding-right: 4px; }
.voice-side h3 { margin: 0 0 2px; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.profile-card { display: grid; gap: 4px; padding: 8px 10px; text-align: left; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.profile-card:hover { border-color: var(--ds-border-strong); }
.profile-card b { font-size: 12px; color: var(--ds-text-primary); }
.profile-card small { font-size: 10.5px; color: var(--ds-text-disabled); }
.profile-card .pill { justify-self: start; }
.timbre-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.timbre-card { display: grid; gap: 8px; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.timbre-card header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.timbre-card header b { font-size: 13px; color: var(--ds-text-primary); }
.timbre-name { margin: 0; font-size: 12px; color: var(--ds-interactive); }
.timbre-card dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 10px; margin: 0; }
.timbre-card dl div { display: grid; gap: 1px; }
.timbre-card dt { font-size: 10px; color: var(--ds-text-disabled); }
.timbre-card dd { margin: 0; font-size: 11.5px; color: var(--ds-text-secondary); overflow-wrap: anywhere; }
.mix-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); overflow: auto; min-height: 0; }
.mix-col { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.board-title { display: flex; align-items: baseline; gap: 6px; margin: 0; font-size: 13px; font-weight: 640; color: var(--ds-text-secondary); }
.board-title small { font-size: 10.5px; color: var(--ds-text-disabled); }
.mix-row { display: grid; gap: 4px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.mix-row header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mix-row header b { font-size: 12px; color: var(--ds-text-primary); }
.mix-line { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.mix-row footer { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }

@media (max-width: 1000px) {
  .voice-body { grid-template-columns: minmax(0, 1fr); }
  .voice-side { max-height: 170px; }
  .mix-board { grid-template-columns: minmax(0, 1fr); }
}
</style>
