<template>
  <section class="canvas">
    <header class="canvas-head">
      <div>
        <h2 class="canvas-title">{{ title }}</h2>
        <p class="canvas-sub">{{ subtitle }}</p>
      </div>
      <div class="canvas-meta">
        <span class="pill">{{ dialogueRows.length }} 条对白</span>
        <span class="pill">{{ profiles.length }} 个音色档案</span>
      </div>
    </header>

    <!-- 对白配音 -->
    <div v-if="step === 'dialogue'" class="voice-body">
      <div class="dialogue-list">
        <article v-for="row in dialogueRows" :key="row.id" class="dialogue">
          <header>
            <b>{{ row.speaker || '旁白' }}</b>
            <span class="pill">{{ row.ref }}</span>
            <span class="dialogue-cost">{{ synthStatusText(row) }}</span>
          </header>
          <p class="dialogue-text">{{ row.text }}</p>
          <p class="dialogue-meta">{{ auditionHint(row) }}</p>
          <footer>
            <button
              type="button"
              class="voice-btn"
              :disabled="!canAudition(row) || busy"
              :title="auditionHint(row)"
              @click="emit('audition', row)"
            >
              试听
            </button>
            <button
              type="button"
              class="voice-btn"
              :disabled="!canResynthesize(row) || busy"
              :title="auditionHint(row)"
              @click="emit('resynth', row)"
            >
              重配
            </button>
          </footer>
        </article>
        <p v-if="!dialogueRows.length" class="empty">
          本集暂无对白：先到「故事创作 · 分集剧本」补齐台词并保存版本，对白会随剧本同步过来。
        </p>
      </div>

      <aside class="voice-side">
        <h3>音色档案</h3>
        <button v-for="profile in profileRows" :key="profile.id" type="button" class="profile-card">
          <b>{{ profile.char }} · {{ profile.timbre }}</b>
          <small>{{ profile.lang }} · {{ profile.rate }} · {{ profile.emotion }}</small>
          <span class="pill" :class="statusTone(profile.status)">{{ profile.status }}</span>
        </button>
        <p v-if="!profileRows.length" class="empty">
          本集还没有音色档案：先在「音色档案」步骤按角色建一档，对白才能按角色配音。
        </p>
      </aside>
    </div>

    <!-- 音色档案 -->
    <div v-else-if="step === 'timbre'" class="timbre-grid">
      <article v-for="profile in profileRows" :key="profile.id" class="timbre-card">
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
      <p v-if="!profileRows.length" class="empty">尚未建立音色档案。</p>
    </div>

    <!-- 配乐与字幕 -->
    <div v-else class="mix-board">
      <section class="mix-col">
        <h3 class="board-title">
          配乐与音效 <small>{{ audio.length }} 条</small>
          <span class="board-actions">
            <button
              type="button"
              class="voice-btn"
              :disabled="busy"
              @click="emit('generate', '配乐', genPrompt.trim())"
            >
              生成配乐
            </button>
            <button
              type="button"
              class="voice-btn"
              :disabled="busy"
              @click="emit('generate', '音效', genPrompt.trim())"
            >
              生成音效
            </button>
          </span>
        </h3>
        <input
          v-model="genPrompt"
          class="mix-input"
          maxlength="200"
          placeholder="描述这一段配乐或音效的用途与氛围，例如「雨夜邮局，弦乐铺底」"
        />
        <p class="mix-line">{{ audioLimitsLine() }}</p>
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
        <h3 class="board-title">
          字幕校对
          <small v-if="subtitleTrack">{{ subtitleTrack.version }} · {{ subtitleTrack.line_count }} 句</small>
        </h3>
        <p v-if="subtitleTrack" class="mix-line">{{ subtitleNotice(subtitleTrack) }}</p>
        <div v-if="subtitleTrack?.stale" class="diff-bar">
          <button type="button" class="voice-btn" :disabled="busy" @click="emit('diff', subtitleTrack.track_id)">
            查看与台词的差异
          </button>
          <button
            type="button"
            class="voice-btn is-primary"
            :disabled="busy"
            @click="emit('regenerate', subtitleTrack.track_id)"
          >
            一键重生成
          </button>
        </div>
        <article v-if="diff" class="line-row is-diff">
          <header>
            <b>差异</b>
            <span class="mix-line">{{ diffSummaryText(diff) }}</span>
          </header>
          <ul class="diff-list">
            <li
              v-for="item in (diff.items ?? []) as Row[]"
              :key="`${item.kind}-${item.block_number}-${item.line_number}`"
              :class="`is-${diffTone(item.kind)}`"
            >
              <span class="tag">{{ item.kind }}</span>
              <span class="mix-line">{{ item.speaker || '旁白' }}</span>
              <span class="diff-text">{{ item.old_text || '—' }} → {{ item.new_text || '—' }}</span>
            </li>
          </ul>
        </article>
        <article
          v-for="line in subtitleTrack?.lines ?? []"
          :key="line.line_number"
          class="line-row"
        >
          <header>
            <b>{{ line.line_number }}</b>
            <span class="mix-line">{{ line.speaker || '旁白' }}</span>
            <span v-if="line.text_changed" class="tag">已改字</span>
            <span v-if="line.revision > 1" class="tag">第 {{ line.revision }} 次改动</span>
          </header>
          <textarea
            class="line-input"
            :value="(drafts[line.line_number] ?? line.text)"
            :disabled="busy"
            rows="2"
            @input="setDraft(line.line_number, ($event.target as HTMLTextAreaElement).value)"
          />
          <div class="line-time">
            <span>出处：{{ line.source_text || '—' }}</span>
            <span>{{ line.start_ms }} → {{ line.end_ms }} 毫秒</span>
          </div>
          <footer>
            <button
              type="button"
              class="voice-btn"
              :disabled="busy || !canSaveLine(line, draftOf(line))"
              @click="emit('save-line', { line, draft: draftOf(line) })"
            >
              保存本句
            </button>
          </footer>
        </article>
        <footer v-if="subtitleTrack" class="board-foot">
          <button type="button" class="voice-btn" :disabled="busy" @click="emit('snapshot', subtitleTrack.track_id)">
            另存新版本
          </button>
        </footer>
        <p v-if="!subtitleTrack" class="empty">
          逐句字幕在这里校对：先补齐对白并完成配音，系统会按台词落一版字幕草稿。
        </p>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 配音与音效画布：对白试听与重配、音色档案、配乐与字幕校对三个步骤。 */
import { computed, reactive, ref } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { audioLimitsLine } from '../../../../composables/audioGeneration'
import { statusTone } from '../helpers'
import {
  auditionHint,
  canAudition,
  canResynthesize,
  canSaveLine,
  diffSummaryText,
  diffTone,
  subtitleNotice,
  synthStatusText,
} from '../domain/voice-actions'

const props = defineProps<{
  dialogues: Row[]
  profiles: Row[]
  audio: Row[]
  subtitles: Row[]
  step: string
  stage?: Row
  diff?: Row | null
  busy?: boolean
}>()
const emit = defineEmits<{
  (event: 'audition', row: Row): void
  (event: 'resynth', row: Row): void
  (event: 'save-line', payload: { line: Row; draft: Row }): void
  (event: 'snapshot', trackId: string): void
  (event: 'diff', trackId: string): void
  (event: 'regenerate', trackId: string): void
  (event: 'generate', kind: '配乐' | '音效', prompt: string): void
}>()

/** 配乐与音效的生成描述：由用户写，空描述不下发（后端也会按校验拒绝）。 */
const genPrompt = ref('')

const title = computed(() => ({
  dialogue: '配音与音效 · 对白配音',
  timbre: '配音与音效 · 音色档案',
  mix: '配音与音效 · 配乐与字幕',
}[props.step] ?? '配音与音效'))

const subtitle = computed(() => ({
  dialogue: '对白逐句试听与重配，产物回写音频台账后再进混音。',
  timbre: '音色锁定语言、语速与授权有效期，换音色需重配整集对白。',
  mix: '配乐、音效与字幕各留版本；字幕逐句校对，改字不改出处。',
}[props.step] ?? ''))

const profileRows = computed<Row[]>(() => props.profiles)

/** 阶段聚合里的对白行：字段在这里一次映射成页面口径，模板只做展示与动作。 */
const dialogueRows = computed<Row[]>(() =>
  ((props.stage?.dialogues ?? []) as Record<string, unknown>[]).map((item) => {
    const profile = (item.voice_profile ?? null) as Record<string, unknown> | null
    const task = (item.latest_task ?? null) as Record<string, unknown> | null
    return {
      id: String(item.ref ?? ''),
      ref: String(item.ref ?? ''),
      speaker: String(item.speaker ?? ''),
      text: String(item.text ?? ''),
      profile: profile
        ? {
            code: String(profile.code ?? ''),
            timbre: String(profile.timbre ?? ''),
            language: String(profile.language ?? ''),
            blocked: Boolean(profile.rights_blocked),
          }
        : null,
      auditionAssetId: item.audition_asset_id ? String(item.audition_asset_id) : '',
      task: task
        ? {
            id: String(task.id ?? ''),
            status: String(task.status ?? ''),
            error: String(task.error_message ?? ''),
          }
        : null,
    }
  }),
)

const subtitleTrack = computed<Row | null>(() => (props.stage?.subtitle as Row) ?? null)

const drafts = reactive<Record<number, string>>({})

function setDraft(lineNumber: number, text: string) {
  drafts[lineNumber] = text
}

function draftOf(line: Row) {
  return {
    text: drafts[line.line_number as number] ?? String(line.text ?? ''),
    startMs: Number(line.start_ms ?? 0),
    endMs: Number(line.end_ms ?? 0),
  }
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
.dialogue-cost { margin-left: auto; font-size: 11px; color: var(--ds-text-muted); }
.dialogue-text { margin: 0; font-size: 13px; line-height: 1.7; color: var(--ds-text-primary); }
.dialogue-meta { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.dialogue footer { display: flex; gap: 6px; }
.voice-btn { padding: 3px 8px; font-size: 11px; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.voice-btn:hover:not(:disabled) { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.voice-btn:disabled { cursor: not-allowed; opacity: 0.45; }
.voice-side { display: flex; flex-direction: column; gap: 6px; overflow: auto; padding-right: 4px; }
.voice-side h3 { margin: 0 0 2px; font-size: 12.5px; font-weight: 640; color: var(--ds-text-secondary); }
.profile-card { display: grid; gap: 4px; padding: 8px 10px; text-align: left; cursor: pointer; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.profile-card:hover { border-color: var(--ds-border-strong); }
.profile-card b { font-size: 12px; color: var(--ds-text-primary); }
.profile-card small { font-size: 10.5px; color: var(--ds-text-muted); }
.profile-card .pill { justify-self: start; }
.timbre-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: var(--space-2); overflow: auto; align-content: start; padding-right: 4px; }
.timbre-card { display: grid; gap: 8px; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.timbre-card header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.timbre-card header b { font-size: 13px; color: var(--ds-text-primary); }
.timbre-name { margin: 0; font-size: 12px; color: var(--ds-interactive); }
.timbre-card dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 10px; margin: 0; }
.timbre-card dl div { display: grid; gap: 1px; }
.timbre-card dt { font-size: 10px; color: var(--ds-text-muted); }
.timbre-card dd { margin: 0; font-size: 11.5px; color: var(--ds-text-secondary); overflow-wrap: anywhere; }
.mix-board { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); overflow: auto; min-height: 0; }
.mix-col { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.board-title { display: flex; align-items: baseline; gap: 6px; margin: 0; font-size: 13px; font-weight: 640; color: var(--ds-text-secondary); }
.board-title small { font-size: 10.5px; color: var(--ds-text-muted); }
.board-actions { margin-left: auto; display: inline-flex; gap: 6px; }
.mix-input { width: 100%; padding: 5px 8px; font-size: 11.5px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.mix-input:focus { outline: none; border-color: var(--ds-interactive); }
.mix-row { display: grid; gap: 4px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.mix-row header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mix-row header b { font-size: 12px; color: var(--ds-text-primary); }
.mix-line { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.mix-row footer { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.line-row { display: grid; gap: 6px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.line-row header { display: flex; align-items: center; gap: 8px; }
.line-row header b { font-size: 11px; color: var(--ds-text-primary); }
.line-input { width: 100%; padding: 6px 8px; font: inherit; font-size: 12px; line-height: 1.6; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); resize: vertical; }
.line-time { display: flex; justify-content: space-between; gap: 8px; font-size: 10.5px; color: var(--ds-text-muted); }
.board-foot { display: flex; justify-content: flex-end; }
.diff-bar { display: flex; gap: 6px; flex-wrap: wrap; }
.voice-btn.is-primary { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.line-row.is-diff { border-color: var(--ds-warn); }
.diff-list { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; max-height: 220px; overflow: auto; }
.diff-list li { display: flex; align-items: baseline; gap: 6px; padding: 4px 6px; background: var(--ds-surface-2); border-left: 2px solid var(--ds-border); border-radius: var(--radius-s); }
.diff-list li.is-added { border-left-color: var(--ds-ok); }
.diff-list li.is-removed { border-left-color: var(--ds-danger); }
.diff-list li.is-changed { border-left-color: var(--ds-warn); }
.diff-text { font-size: 11px; line-height: 1.5; color: var(--ds-text-secondary); overflow-wrap: anywhere; }
.empty { margin: var(--space-2) 0; font-size: 12px; color: var(--ds-text-muted); }

@media (max-width: 1000px) {
  .voice-body { grid-template-columns: minmax(0, 1fr); }
  .voice-side { max-height: 170px; }
  .mix-board { grid-template-columns: minmax(0, 1fr); }
}
</style>
