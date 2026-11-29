<template>
  <aside class="stage-assistant" aria-label="AI 助手">
    <header class="sa-head">
      <div>
        <span class="sa-kicker">智能创作助手</span>
        <b class="sa-title">{{ assistantName }}</b>
        <small>只给建议，改动仍需你确认</small>
      </div>
      <span class="sa-status"><i aria-hidden="true" />已连接</span>
    </header>

    <div class="sa-context">
      <span>{{ stage.label }}</span>
      <span>第 {{ ep }} 集</span>
      <span>{{ selection || currentStep?.label || '未选中对象' }}</span>
    </div>

    <div class="sa-scroll">
      <article class="sa-msg is-ai">
        <span class="sa-avatar">AI</span>
        <p>{{ greeting }}</p>
      </article>

      <div class="sa-suggest">
        <span>可以让我做</span>
        <button v-for="item in suggestions" :key="item" type="button" @click="ask(item)">{{ item }}</button>
      </div>

      <article v-for="(message, index) in messages" :key="index" class="sa-msg" :class="message.role === 'user' ? 'is-user' : 'is-ai'">
        <span class="sa-avatar">{{ message.role === 'user' ? '你' : 'AI' }}</span>
        <p>{{ message.text }}</p>
      </article>
    </div>

    <form class="sa-compose" @submit.prevent="send">
      <textarea v-model="draft" rows="2" :placeholder="`向${assistantName}描述你的要求…`" @keydown.enter.exact.prevent="send" />
      <div class="sa-compose-foot">
        <small>回车发送 · 换行请按组合键</small>
        <button type="submit" :disabled="!draft.trim()">发送</button>
      </div>
    </form>
  </aside>
</template>

<script setup lang="ts">
/** 项目工作区右侧 AI 助手：按当前阶段给出建议与演示对话，不直接改正文。 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { Row } from '../../../../mock/db'
import type { StageDef } from '../helpers'

const props = defineProps<{
  stage: StageDef
  step: string
  project?: Row
  ep: number
  selection: string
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
const greeting = computed(
  () =>
    `我已读入《${props.project?.name || '当前项目'}》第 ${props.ep} 集的${props.stage.label}数据。当前在「${currentStep.value?.label || props.stage.steps[0]?.label}」，可以让我检查、补全或给出改写建议。`,
)

const draft = ref('')
const messages = ref<Array<{ role: 'user' | 'ai'; text: string }>>([])
let replyTimer: number | undefined

watch(
  () => [props.stage.key, props.ep],
  () => {
    messages.value = []
    if (replyTimer) window.clearTimeout(replyTimer)
    replyTimer = undefined
  },
)

onBeforeUnmount(() => {
  if (replyTimer) window.clearTimeout(replyTimer)
})

function ask(text: string) {
  draft.value = text
  send()
}

function send() {
  const text = draft.value.trim()
  if (!text) return
  messages.value.push({ role: 'user', text })
  draft.value = ''
  const reply = `已记录「${text}」。演示环境未接入模型，我先把它作为待办挂在${props.stage.label}，涉及内容的修改仍需在中央区域确认。`
  if (replyTimer) window.clearTimeout(replyTimer)
  replyTimer = window.setTimeout(() => {
    messages.value.push({ role: 'ai', text: reply })
  }, 500)
}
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
.sa-kicker { font-size: 9.5px; letter-spacing: .14em; color: var(--ds-text-disabled); }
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
.sa-scroll { flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column; gap: 10px; padding: 10px 12px; }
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
.sa-suggest > span { font-size: 10px; color: var(--ds-text-disabled); }
.sa-suggest button {
  padding: 6px 8px; text-align: left; cursor: pointer;
  font-size: 11px; color: var(--ds-text-muted);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 5px;
}
.sa-suggest button:hover { color: var(--ds-text-primary); border-color: var(--ds-interactive-line); }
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
.sa-compose-foot small { font-size: 9.5px; color: var(--ds-text-disabled); }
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
</style>
