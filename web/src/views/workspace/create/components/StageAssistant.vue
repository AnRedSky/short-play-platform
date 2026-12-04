<template>
  <aside class="stage-assistant" aria-label="AI 助手">
    <header class="sa-head">
      <div>
        <span class="sa-kicker">智能创作助手</span>
        <b class="sa-title">{{ assistantName }}</b>
        <small>结果先进候选，采用前不改正文</small>
      </div>
      <span class="sa-status"><i aria-hidden="true" />已连接</span>
    </header>

    <div class="sa-context">
      <span>{{ stage.label }}</span>
      <span>第 {{ ep }} 集</span>
      <span>{{ selection || currentStep?.label || '未选中对象' }}</span>
    </div>

    <template v-if="scriptStage">
      <div class="sa-modes" role="tablist" aria-label="助手模式">
        <button
          v-for="item in ASSISTANT_MODES"
          :key="item.key"
          type="button"
          role="tab"
          :aria-selected="mode === item.key"
          :class="{ 'is-on': mode === item.key }"
          :title="item.note"
          @click="switchMode(item.key)"
        >
          {{ item.label }}
        </button>
      </div>

      <div class="sa-chips">
        <span v-for="chip in chips" :key="chip">{{ chip }}</span>
      </div>

      <div class="sa-scene">
        <label>
          <span>当前场次</span>
          <select v-model="sceneId">
            <option value="">不指定场次</option>
            <option v-for="row in epScenes" :key="row.id" :value="row.id">第 {{ row.no }} 场 · {{ row.location || '地点待定' }}</option>
          </select>
        </label>
        <small>{{ modeNote }}</small>
      </div>
    </template>

    <div ref="scrollRef" class="sa-scroll">
      <article class="sa-msg is-ai">
        <span class="sa-avatar">AI</span>
        <p>{{ greeting }}</p>
      </article>

      <div v-if="!scriptStage" class="sa-suggest">
        <span>可以让我做</span>
        <button v-for="item in suggestions" :key="item" type="button" @click="ask(item)">{{ item }}</button>
      </div>

      <article v-if="result" class="sa-result">
        <header>
          <b>{{ result.title }}</b>
          <span>{{ result.mode === 'analyze' ? '分析' : result.mode === 'generate' ? '生成' : '修改' }}</span>
        </header>
        <p>{{ result.lead }}</p>
        <small>{{ result.contextNote }}</small>

        <ul v-if="result.findings.length" class="sa-findings">
          <li v-for="(row, index) in result.findings" :key="index" :class="`is-${row.level === '严重' ? 'bad' : row.level === '一般' ? 'warn' : 'hint'}`">
            <span>{{ row.level }}</span>
            <b>{{ row.label }}</b>
            <small>{{ row.detail }}</small>
          </li>
        </ul>

        <ol v-if="result.steps.length" class="sa-steps">
          <li v-for="step in result.steps" :key="step">{{ step }}</li>
        </ol>

        <section v-if="candidate" class="sa-candidate">
          <header>
            <b>{{ candidate.title }}</b>
            <small>{{ candidate.summary }}</small>
          </header>
          <div class="sa-diff">
            <div><span>改前</span><p>{{ candidate.before || '（无）' }}</p></div>
            <div><span>改后</span><p>{{ candidate.after }}</p></div>
          </div>
          <label v-if="editing" class="sa-edit">
            <span>编辑后采用</span>
            <textarea v-model="edited" rows="4" />
          </label>
          <p class="sa-candidate-note">{{ candidate.note }}</p>
          <div class="sa-candidate-actions">
            <button type="button" class="is-primary" @click="editing ? adoptEdited() : adopt()">采用</button>
            <button type="button" @click="editing = !editing">{{ editing ? '退出编辑' : '编辑后采用' }}</button>
            <button type="button" @click="regenerate">重新生成</button>
            <button type="button" @click="keep">保留为候选</button>
            <button type="button" class="is-quiet" @click="discard">放弃</button>
          </div>
        </section>
      </article>

      <article v-for="(message, index) in messages" :key="index" class="sa-msg" :class="message.role === 'user' ? 'is-user' : 'is-ai'">
        <span class="sa-avatar">{{ message.role === 'user' ? '你' : 'AI' }}</span>
        <p>{{ message.text }}</p>
      </article>
    </div>

    <details v-if="scriptStage" class="sa-prompt">
      <summary>本次读到的上下文</summary>
      <pre>{{ prompt }}</pre>
    </details>

    <form class="sa-compose" @submit.prevent="send">
      <textarea v-model="draft" rows="2" :placeholder="placeholder" @keydown.enter.exact.prevent="send" />
      <div class="sa-compose-foot">
        <small>{{ scriptStage ? `${modeLabel}模式 · 结果进候选` : '回车发送 · 换行请按组合键' }}</small>
        <button type="submit" :disabled="!draft.trim()">发送</button>
      </div>
    </form>
  </aside>
</template>

<script setup lang="ts">
/** 右侧 AI 助手：剧本阶段区分生成、修改、分析三模式，结果先入候选，采用需用户确认。 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import type { Row } from '../../../../services/types.ts'
import type { StageDef } from '../helpers'
import type { ContentStore } from '../model'
import { readScriptDoc, type ScriptScene } from '../domain/episode-script'
import {
  ASSISTANT_MODES,
  buildAssistantContext,
  contextChips,
  contextPrompt,
  runAssistant,
  type AssistantCandidate,
  type AssistantFinding,
  type AssistantMode,
  type AssistantResult,
} from '../domain/assistant'
import { continuityChecks } from '../domain/continuity'

const props = defineProps<{
  stage: StageDef
  step: string
  project?: Row
  ep: number
  selection: string
  content?: ContentStore
  episodes?: Row[]
  characters?: Row[]
  propertyRows?: Row[]
  totalEpisodes?: number
}>()

const emit = defineEmits<{
  (event: 'apply', payload: { candidate: AssistantCandidate; after: string }): void
  (event: 'keep', candidate: AssistantCandidate): void
}>()

const assistantNames: Record<string, string> = {
  script: 'AI 编剧助手',
  assets: 'AI 视觉助手',
  storyboard: 'AI 分镜助手',
  video: 'AI 生成助手',
  voice: 'AI 配音助手',
  cut: 'AI 剪辑助手',
  delivery: 'AI 交付助手',
}

const suggestionsByStage: Record<string, string[]> = {
  script: ['检查本集场次完整性', '把开场改成雨夜', '标出前后集状态冲突'],
  assets: ['检查角色服装连续性', '补齐场景参考图', '按剧情列出缺失道具'],
  storyboard: ['按场次复核景别', '补全缺少运镜的镜头', '检查镜头契约完整性'],
  video: ['汇总失败镜头原因', '按成本排出重试顺序', '检查模型与参考一致性'],
  voice: ['标出缺失对白的镜头', '检查音色授权状态', '按情绪给出配音建议'],
  cut: ['检查时间线是否待重建', '找出未对齐的字幕', '汇总质检阻断项'],
  delivery: ['检查交付门禁', '列出未导出集', '复核画幅与时长规格'],
}

const assistantName = computed(() => assistantNames[props.stage.key] ?? 'AI 助手')
const currentStep = computed(() => props.stage.steps.find((item) => item.key === props.step))
const suggestions = computed(() => suggestionsByStage[props.stage.key] ?? [])
const selection = computed(() => props.selection)
const scriptStage = computed(() => props.stage.key === 'script')
const contentStore = computed<ContentStore>(() => props.content ?? {})

const mode = ref<AssistantMode>('generate')
const modeLabel = computed(() => ASSISTANT_MODES.find((item) => item.key === mode.value)?.label ?? '生成')
const modeNote = computed(() => ASSISTANT_MODES.find((item) => item.key === mode.value)?.note ?? '')
const sceneId = ref('')
const result = ref<AssistantResult | null>(null)
const candidate = ref<AssistantCandidate | null>(null)
const editing = ref(false)
const edited = ref('')
const draft = ref('')
const messages = ref<Array<{ role: 'user' | 'ai'; text: string }>>([])
const scrollRef = ref<HTMLElement | null>(null)

const epScenes = computed<ScriptScene[]>(() => readScriptDoc(contentStore.value, props.ep).scenes)
const allScenes = computed(() =>
  Array.from({ length: Math.max(1, props.totalEpisodes ?? props.ep) }, (_, index) => index + 1).flatMap((ep) =>
    readScriptDoc(contentStore.value, ep).scenes.map((scene) => ({ ep, scene })),
  ),
)
const outline = computed(() =>
  (props.episodes ?? []).map((row) => ({
    no: Number(row.no),
    title: String(row.title ?? ''),
    goal: String(row.goal ?? row.outcome ?? ''),
    hook: String(row.hook ?? ''),
  })),
)
const castRows = computed(() =>
  (props.characters ?? []).map((row) => {
    const patch = contentStore.value[`cast.${String(row.id)}`] ?? {}
    return {
      name: String(row.name ?? ''),
      identity: String(patch.identity ?? row.role ?? ''),
      costume: String(patch.costume ?? row.costume ?? ''),
    }
  }),
)

const context = computed(() =>
  buildAssistantContext({
    content: contentStore.value,
    project: props.project as { name?: string } | undefined,
    ep: props.ep,
    episodes: outline.value,
    scenes: epScenes.value,
    sceneId: sceneId.value,
    characters: castRows.value,
  }),
)
const chips = computed(() => contextChips(context.value))
const prompt = computed(() => contextPrompt(context.value))
const placeholder = computed(() => {
  if (!scriptStage.value) return `向${assistantName.value}描述你的要求…`
  if (mode.value === 'generate') return '例如：补一个雨夜场，让顾沉先开口…'
  if (mode.value === 'revise') return '例如：把本场收紧，增加一次正面冲突…'
  return '例如：检查本场人物状态与前后集是否接得上…'
})

const greeting = computed(() => {
  if (!scriptStage.value) {
    return `我已读入《${props.project?.name || '当前项目'}》第 ${props.ep} 集的${props.stage.label}数据。当前在「${currentStep.value?.label || props.stage.steps[0]?.label}」，可以让我检查、补全或给出改写建议。`
  }
  return `我已读入《${props.project?.name || '当前项目'}》第 ${props.ep} 集：${chips.value.join(' · ')}。选好模式与场次，结果会先放在候选里。`
})

watch(
  () => [props.stage.key, props.ep],
  () => {
    messages.value = []
    result.value = null
    candidate.value = null
    editing.value = false
    sceneId.value = ''
    if (replyTimer) window.clearTimeout(replyTimer)
    replyTimer = undefined
  },
)

onBeforeUnmount(() => {
  if (replyTimer) window.clearTimeout(replyTimer)
})

function switchMode(next: AssistantMode) {
  mode.value = next
  result.value = null
  candidate.value = null
  editing.value = false
}

function ask(text: string) {
  draft.value = text
  send()
}

function findingsFor(): AssistantFinding[] {
  const issues = continuityChecks({
    content: contentStore.value,
    characters: props.characters ?? [],
    props: props.propertyRows ?? [],
    scenes: allScenes.value,
    tracks: [],
  }).filter((row) => row.ep === props.ep)
  const gaps: AssistantFinding[] = epScenes.value
    .filter((scene) => !scene.blocks.length)
    .map((scene) => ({ level: '一般' as const, label: `第 ${scene.no} 场没有内容块`, detail: '场次只有目标，没有动作或对白，无法核对人物状态。' }))
  return [
    ...issues.map((row) => ({ level: row.level, label: row.title, detail: `${row.check} · ${row.detail}` })),
    ...gaps,
  ].slice(0, 10)
}

function run(instruction: string) {
  const next = runAssistant({
    mode: mode.value,
    instruction,
    context: context.value,
    findings: mode.value === 'analyze' ? findingsFor() : [],
  })
  result.value = next
  candidate.value = next.candidate
  editing.value = false
  edited.value = next.candidate?.after ?? ''
  scrollToEnd()
}

function send() {
  const text = draft.value.trim()
  if (!text) return
  messages.value.push({ role: 'user', text })
  draft.value = ''
  if (!scriptStage.value) {
    if (replyTimer) window.clearTimeout(replyTimer)
    replyTimer = window.setTimeout(() => {
      messages.value.push({
        role: 'ai',
        text: `已记录「${text}」。当前未接入模型，我先把它作为待办挂在${props.stage.label}，涉及内容的修改仍需在中央区域确认。`,
      })
      scrollToEnd()
    }, 400)
    return
  }
  run(text)
  messages.value.push({ role: 'ai', text: result.value?.lead ?? '已生成候选。' })
}

function adopt() {
  if (!candidate.value) return
  emit('apply', { candidate: candidate.value, after: candidate.value.after })
  messages.value.push({ role: 'ai', text: `已采用「${candidate.value.title}」，正文按候选写入，可在中央区域继续编辑。` })
  candidate.value = null
  editing.value = false
}

function adoptEdited() {
  if (!candidate.value) return
  const after = edited.value.trim()
  if (!after) return
  emit('apply', { candidate: candidate.value, after })
  messages.value.push({ role: 'ai', text: `已按编辑后的内容采用「${candidate.value.title}」。` })
  candidate.value = null
  editing.value = false
}

function regenerate() {
  const last = messages.value.filter((row) => row.role === 'user').at(-1)?.text ?? ''
  run(last ? `${last}（换一版）` : '换一版')
}

function keep() {
  if (!candidate.value) return
  emit('keep', candidate.value)
  messages.value.push({ role: 'ai', text: `「${candidate.value.title}」已保留为候选，未改正文。` })
}

function discard() {
  candidate.value = null
  editing.value = false
  messages.value.push({ role: 'ai', text: '候选已放弃，正文保持不变。' })
}

function scrollToEnd() {
  void nextTick(() => {
    if (scrollRef.value) scrollRef.value.scrollTop = scrollRef.value.scrollHeight
  })
}

let replyTimer: number | undefined
</script>

<style scoped>
.stage-assistant {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--ds-surface-1);
  border-left: 1px solid var(--ds-border);
}
.sa-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px 9px;
  border-bottom: 1px solid var(--ds-border);
}
.sa-head > div { display: grid; gap: 2px; }
.sa-kicker { font-size: 9.5px; letter-spacing: .14em; color: var(--ds-text-muted); }
.sa-title { font-size: 13px; font-weight: 650; color: var(--ds-text-primary); }
.sa-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.sa-status { display: flex; align-items: center; gap: 4px; flex: none; font-size: 10px; color: var(--ds-success); }
.sa-status i { width: 5px; height: 5px; border-radius: 50%; background: var(--ds-success); }
.sa-context {
  display: flex; flex-wrap: wrap; gap: 4px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--ds-border);
}
.sa-context span {
  padding: 2px 6px;
  font-size: 10px;
  color: var(--ds-text-muted);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 4px;
}
.sa-modes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; padding: 8px 12px 0; }
.sa-modes button { height: 26px; font-size: 11px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.sa-modes button.is-on { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); font-weight: 600; }
.sa-chips { display: flex; flex-wrap: wrap; gap: 4px; padding: 7px 12px 0; }
.sa-chips span { padding: 1px 6px; font-size: 9.5px; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px dashed var(--ds-border); border-radius: 999px; }
.sa-scene { display: grid; gap: 3px; padding: 7px 12px 9px; border-bottom: 1px solid var(--ds-border); }
.sa-scene label { display: grid; gap: 2px; }
.sa-scene label span { font-size: 9.5px; color: var(--ds-text-muted); }
.sa-scene select { height: 25px; padding: 0 6px; font-family: inherit; font-size: 10.5px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.sa-scene small { font-size: 9.5px; color: var(--ds-text-muted); }
.sa-scroll { flex: 1; min-height: 0; overflow: auto; overflow-x: hidden; display: flex; flex-direction: column; gap: 10px; padding: 10px 12px; }
.sa-msg { display: flex; align-items: flex-start; gap: 7px; }
.sa-msg.is-user { flex-direction: row-reverse; }
.sa-avatar {
  display: grid; place-items: center; flex: none;
  width: 22px; height: 22px; border-radius: 50%;
  font-size: 10px; color: var(--ds-interactive);
  background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line);
}
.sa-msg.is-user .sa-avatar { color: var(--ds-text-primary); background: var(--ds-surface-3); border-color: var(--ds-border); }
.sa-msg p {
  margin: 0; padding: 8px 9px;
  font-size: 11.5px; line-height: 1.65; color: var(--ds-text-secondary);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 6px;
}
.sa-msg.is-user p { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sa-suggest { display: grid; gap: 5px; padding: 2px 0 0 29px; }
.sa-suggest > span { font-size: 10px; color: var(--ds-text-muted); }
.sa-suggest button {
  padding: 6px 8px; text-align: left; cursor: pointer;
  font-size: 11px; color: var(--ds-text-muted);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 5px;
}
.sa-suggest button:hover { color: var(--ds-text-primary); border-color: var(--ds-interactive-line); }
.sa-result { display: grid; gap: 6px; min-width: 0; padding: 9px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 7px; }
.sa-result > header { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; }
.sa-result > header b { font-size: 11.5px; color: var(--ds-text-primary); }
.sa-result > header span { padding: 1px 6px; font-size: 9px; color: var(--ds-interactive); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sa-result > p { margin: 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-secondary); }
.sa-result > small { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sa-findings, .sa-steps { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; list-style: none; }
.sa-findings li { display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 1px 6px; padding: 4px 6px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left-width: 2px; border-radius: 4px; }
.sa-findings li.is-bad { border-left-color: var(--ds-danger); }
.sa-findings li.is-warn { border-left-color: var(--ds-warning); }
.sa-findings li.is-hint { border-left-color: var(--ds-border); }
.sa-findings li span { font-size: 8.5px; color: var(--ds-text-muted); }
.sa-findings li b { font-size: 10px; color: var(--ds-text-primary); }
.sa-findings li small { grid-column: 2; font-size: 9px; line-height: 1.5; color: var(--ds-text-muted); }
.sa-steps { padding-left: 14px; list-style: decimal; }
.sa-steps li { font-size: 9.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sa-candidate { display: grid; gap: 6px; min-width: 0; padding: 8px; background: var(--ds-surface-1); border: 1px solid var(--ds-interactive-line); border-radius: 6px; }
.sa-candidate > header { display: grid; gap: 1px; }
.sa-candidate > header b { font-size: 10.5px; color: var(--ds-text-primary); }
.sa-candidate > header small { font-size: 9px; color: var(--ds-text-muted); }
.sa-diff { display: grid; gap: 4px; }
.sa-diff div { padding: 4px 6px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px; }
.sa-diff span { font-size: 8.5px; color: var(--ds-text-muted); }
.sa-diff p { margin: 1px 0 0; overflow-wrap: anywhere; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.sa-edit { display: grid; gap: 2px; }
.sa-edit span { font-size: 9px; color: var(--ds-text-muted); }
.sa-edit textarea { width: 100%; padding: 5px 6px; font: inherit; font-size: 10px; line-height: 1.55; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; resize: vertical; }
.sa-candidate-note { margin: 0; font-size: 9px; color: var(--ds-text-muted); }
.sa-candidate-actions { display: flex; flex-wrap: wrap; gap: 4px; }
.sa-candidate-actions button { flex: 0 1 auto; max-width: 100%; height: 23px; padding: 0 8px; font-size: 9.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px; }
.sa-candidate-actions button.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; }
.sa-candidate-actions button.is-quiet { color: var(--ds-text-muted); }
.sa-prompt { padding: 6px 12px; border-top: 1px solid var(--ds-border); }
.sa-prompt summary { font-size: 9.5px; color: var(--ds-text-muted); cursor: pointer; }
.sa-prompt pre { max-height: 120px; margin: 5px 0 0; overflow: auto; font-family: inherit; font-size: 9.5px; line-height: 1.6; color: var(--ds-text-secondary); white-space: pre-wrap; }
.sa-compose {
  display: grid; gap: 5px;
  padding: 9px 10px 10px;
  border-top: 1px solid var(--ds-border);
}
.sa-compose textarea {
  width: 100%; resize: none; min-height: 54px;
  padding: 7px 8px;
  font: inherit; font-size: 11.5px; line-height: 1.55;
  color: var(--ds-text-primary);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 6px;
}
.sa-compose textarea:focus { outline: none; border-color: var(--ds-interactive); }
.sa-compose-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sa-compose-foot small { font-size: 9.5px; color: var(--ds-text-muted); }
.sa-compose-foot button {
  padding: 4px 12px; cursor: pointer;
  font-size: 11.5px; color: var(--ds-text-primary);
  background: var(--ds-interactive);
  border: 0; border-radius: 5px;
}
.sa-compose-foot button:disabled { cursor: default; opacity: .45; }

@media (max-width: 1100px) {
  .stage-assistant { display: none; }
}

/* 可读性下限：助手面板承担「读建议、看差异、改一句」三件事，
   8.5–10px 的说明字在 320px 栏里既费眼也容易被跳过，统一抬到 11px 以上。 */
.sa-kicker { font-size: 10px; }
.sa-title { font-size: 14px; }
.sa-head small { font-size: 11.5px; line-height: 1.6; }
.sa-status { font-size: 11px; }
.sa-context span { font-size: 10.5px; }
.sa-modes button { height: 28px; font-size: 12px; }
.sa-chips span { font-size: 10.5px; }
.sa-scene label span { font-size: 10.5px; }
.sa-scene select { height: 28px; font-size: 11.5px; }
.sa-scene small { font-size: 10.5px; }
.sa-msg p { font-size: 12.5px; }
.sa-suggest > span { font-size: 10.5px; }
.sa-suggest button { font-size: 11.5px; }
.sa-result > header b { font-size: 12.5px; }
.sa-result > p { font-size: 12px; }
.sa-result > small { font-size: 11px; }
.sa-findings li span { font-size: 10px; }
.sa-findings li b { font-size: 11px; }
.sa-findings li small { font-size: 10.5px; }
.sa-steps li { font-size: 11px; }
.sa-candidate > header b { font-size: 11.5px; }
.sa-candidate > header small { font-size: 10.5px; }
.sa-diff span { font-size: 10px; }
.sa-diff p { font-size: 11.5px; }
.sa-edit span { font-size: 10.5px; }
.sa-edit textarea { font-size: 11.5px; }
.sa-candidate-note { font-size: 10.5px; }
.sa-candidate-actions button { height: 26px; font-size: 11px; }
.sa-prompt summary { font-size: 10.5px; }
.sa-prompt pre { font-size: 11px; }
.sa-compose textarea { font-size: 12.5px; }
.sa-compose-foot small { font-size: 10.5px; }
.sa-compose-foot button { height: 30px; padding: 0 14px; font-size: 12px; }

</style>
