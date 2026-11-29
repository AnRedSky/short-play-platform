<template>
  <Teleport to="body">
    <div v-if="open" class="ce-mask" @click.self="emit('close')">
      <section class="ce-panel" role="dialog" aria-modal="true" :aria-label="panelTitle">
        <header class="ce-head">
          <div>
            <h3>{{ panelTitle }}</h3>
            <p>{{ panelHint }}</p>
          </div>
          <button type="button" class="ce-close" aria-label="关闭编辑面板" @click="emit('close')">×</button>
        </header>

        <div class="ce-source">
          <span class="ce-source-badge" :class="{ 'is-ai': source === 'ai' }">{{ source === 'ai' ? '智能草稿' : '手动编辑' }}</span>
          <small>{{ source === 'ai' ? '已按当前项目上下文生成，可继续修改后应用' : '修改只作用于当前项目，应用后立即刷新本页内容' }}</small>
        </div>

        <div v-if="step === 'cast'" class="ce-picker">
          <label for="ce-cast">编辑人物</label>
          <select id="ce-cast" v-model="targetId" @change="resetDraft">
            <option v-for="person in characters" :key="person.id" :value="String(person.id)">{{ person.name }} · {{ person.id }}</option>
          </select>
        </div>

        <div v-if="step === 'plot'" class="ce-picker">
          <label for="ce-scene">编辑场次</label>
          <select id="ce-scene" v-model="targetId" @change="resetDraft">
            <option v-for="scene in scenes" :key="scene.no" :value="String(scene.no)">第 {{ scene.no }} 场 · {{ scene.slug }}</option>
          </select>
        </div>

        <div class="ce-fields">
          <label v-for="field in fields" :key="field.key" class="ce-field">
            <span>{{ field.label }}<em v-if="field.hint">{{ field.hint }}</em></span>
            <textarea v-model="draft[field.key]" :rows="field.rows ?? 3" :placeholder="field.placeholder" @input="source = 'manual'" />
          </label>
        </div>

        <p v-if="step === 'idea' && source === 'ai'" class="ce-note">应用后会写入一条创作简报，并调用项目创意接口生成三套方向，选中方案后进入故事方案。</p>

        <footer class="ce-foot">
          <button type="button" class="ce-btn" :disabled="generating" @click="generateDraft">
            {{ generating ? '正在生成…' : '智能生成' }}
          </button>
          <div>
            <button type="button" class="ce-btn" @click="emit('close')">取消</button>
            <button type="button" class="ce-btn is-primary" :disabled="!canApply" @click="apply">应用修改</button>
          </div>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Row } from '../../../../mock/db'

interface FieldDef {
  key: string
  label: string
  hint?: string
  rows?: number
  placeholder?: string
}

interface ContentPayload {
  scope: string
  id?: string
  source: 'manual' | 'ai'
  values: Record<string, string>
}

const props = defineProps<{
  open: boolean
  mode: 'manual' | 'ai'
  step: string
  project?: Row
  briefs: Row[]
  chosenPlan?: Row
  characters: Row[]
  scenes: Array<{ no: string; slug: string; keyAction: string; ending: string; chars: string[] }>
  activeEpisode?: Row
  ep: number
  content: Record<string, Record<string, string>>
  storyMainline: string
  storyEnding: string
  startCastId?: string
}>()

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'apply', payload: ContentPayload): void
}>()

const source = ref<'manual' | 'ai'>('manual')
const generating = ref(false)
const targetId = ref('')
const draft = ref<Record<string, string>>({})
const attempt = ref(1)

const titles: Record<string, string> = {
  idea: '编辑故事构思',
  story: '编辑故事方案',
  cast: '编辑人物档案',
  plot: '编辑剧情设计',
  episode: '编辑本集规划',
}

const panelTitle = computed(() => titles[props.step] ?? '编辑内容')
const panelHint = computed(() => {
  if (props.step === 'idea') return '写下创作起点与核心概念，作为创意方向与故事方案的共同依据。'
  if (props.step === 'story') return '把背景、主线、冲突与结局写成可直接指导分集的标准方案。'
  if (props.step === 'cast') return '修改人物外观、服装、禁忌与动机，后续分镜和生成共用同一口径。'
  if (props.step === 'plot') return '修改当前集某一场的关键动作、转折与收尾，场次顺序不变。'
  return '修改本集标题、目标与结尾钩子；不影响其他集。'
})

const fields = computed<FieldDef[]>(() => {
  if (props.step === 'idea') {
    return [
      { key: 'premise', label: '一句话创意', rows: 4, placeholder: '用一到两句话写清人物、处境与核心悬念。' },
      { key: 'selling', label: '核心卖点', rows: 3, placeholder: '观众为什么要点开、看完并讨论。' },
      { key: 'theme', label: '主题', rows: 2, placeholder: '这个故事最终想说明什么。' },
      { key: 'hook', label: '开场钩子', rows: 3, placeholder: '前三秒给观众看到或听到什么。' },
    ]
  }
  if (props.step === 'story') {
    return [
      { key: 'background', label: '世界观与背景', rows: 3, placeholder: '地域、时代、家庭或行业规则。' },
      { key: 'mainline', label: '故事主线', rows: 3, placeholder: '主角目标、阻力、升级与阶段结果。' },
      { key: 'conflict', label: '核心矛盾', rows: 2, placeholder: '谁与谁为了什么正面冲突。' },
      { key: 'ending', label: '结局方向', rows: 3, placeholder: '最后如何收束并回扣开场钩子。' },
    ]
  }
  if (props.step === 'cast') {
    return [
      { key: 'name', label: '姓名', rows: 1 },
      { key: 'age', label: '年龄', rows: 1 },
      { key: 'look', label: '外观与气质', rows: 3, placeholder: '脸型、身形、标志性细节。' },
      { key: 'costume', label: '服装与造型', rows: 2 },
      { key: 'forbid', label: '一致性禁忌', rows: 2, placeholder: '不能出现的发型、配色或配饰。' },
      { key: 'motivation', label: '动机与关系', rows: 3, placeholder: '他想要什么、害怕什么、与谁对立。' },
    ]
  }
  if (props.step === 'plot') {
    return [
      { key: 'keyAction', label: '本场关键动作', rows: 3, placeholder: '人物在这一场做了什么、改变了什么。' },
      { key: 'turn', label: '转折或悬念', rows: 3, placeholder: '信息反转、关系变化或未解释的动作。' },
      { key: 'ending', label: '本场收尾', rows: 3, placeholder: '最后一句台词或最后一个画面。' },
    ]
  }
  return [
    { key: 'title', label: '本集标题', rows: 1 },
    { key: 'goal', label: '本集目标', rows: 3, placeholder: '这一集推进哪条线、完成哪个阶段结果。' },
    { key: 'hook', label: '结尾钩子', rows: 3, placeholder: '下一集必须接着看的理由。' },
    { key: 'status', label: '状态', rows: 1 },
  ]
})

function baseValue(key: string): string {
  if (props.step === 'idea') {
    if (key === 'premise') return props.content['idea']?.premise ?? String(props.briefs[0]?.note ?? '')
    if (key === 'selling') return props.content['idea']?.selling ?? String(props.chosenPlan?.selling ?? '')
    if (key === 'theme') return props.content['idea']?.theme ?? String(props.chosenPlan?.theme ?? '')
    if (key === 'hook') return props.content['idea']?.hook ?? String(props.chosenPlan?.hook ?? '')
  }
  if (props.step === 'story') {
    if (key === 'background') return props.content.story?.background ?? String(props.briefs[0]?.note ?? '')
    if (key === 'mainline') return props.content.story?.mainline ?? props.storyMainline
    if (key === 'conflict') return props.content.story?.conflict ?? String(props.chosenPlan?.risk ?? '')
    if (key === 'ending') return props.content.story?.ending ?? props.storyEnding
  }
  if (props.step === 'cast') {
    const person = props.characters.find((item) => String(item.id) === targetId.value)
    return props.content[`cast.${targetId.value}`]?.[key] ?? String(person?.[key] ?? '')
  }
  if (props.step === 'plot') {
    const scene = props.scenes.find((item) => String(item.no) === targetId.value)
    return props.content[`plot.${targetId.value}`]?.[key] ?? String(scene?.[key as 'keyAction' | 'ending'] ?? '')
  }
  if (props.step === 'episode') {
    return props.content[`episode.${props.ep}`]?.[key] ?? String(props.activeEpisode?.[key] ?? '')
  }
  return ''
}

function resetDraft() {
  if (props.step === 'cast' && !targetId.value) targetId.value = props.startCastId || String(props.characters[0]?.id ?? '')
  if (props.step === 'plot' && !targetId.value) targetId.value = String(props.scenes[0]?.no ?? '')
  const next: Record<string, string> = {}
  for (const field of fields.value) next[field.key] = baseValue(field.key)
  draft.value = next
  source.value = props.mode
}

/** 生成可编辑的智能草稿；内容全部来自当前项目上下文，便于演示完整链路。 */
function generateDraft() {
  generating.value = true
  attempt.value += 1
  const name = String(props.project?.name ?? '本项目').replace(/[《》]/g, '')
  const genre = String(props.project?.genre ?? '都市情感')
  const world = String(props.briefs[0]?.note ?? '').slice(0, 26)
  const cast = props.characters.slice(0, 3).map((item) => String(item.name ?? '')).filter(Boolean).join('、') || '主角与对手'
  const scene = props.scenes[0]
  const lastEpisode = String(props.activeEpisode?.title ?? `第 ${props.ep} 集`)

  if (props.step === 'idea') {
    draft.value = {
      premise: `${name}：一个被旧信牵着走的人，在${genre}的日常里发现，最亲近的人一直在替另一个人保存秘密。`,
      selling: `用「一封信、两次错认、三个视角」串起悬念，每集只揭开一层，结尾让观众重新理解开场。`,
      theme: `真相不是用来惩罚谁，而是让人决定接下来还愿意相信谁。`,
      hook: `开场三秒只有雨声和一只被退回的信封，收信人的名字被水晕开。`,
    }
  } else if (props.step === 'story') {
    draft.value = {
      background: `${world || `南方多雨的旧城，${genre}的普通社区`}；旧楼、信箱与反复出现的雨夜构成统一影像基调。`,
      mainline: `主角在${name}的旧信事件里被迫与${cast}重新建立关系：先追查信件来源，再面对被隐瞒的亲情，最后在公开场合做出选择。`,
      conflict: `主角要真相，对手要维持现有秩序；每一次靠近真相都会伤害一个仍想保护的人。`,
      ending: `第 ${lastEpisode} 收束：信件被当众读完，主角没有选择报复，而是把未寄出的那一页留给下一个雨夜。`,
    }
  } else if (props.step === 'cast') {
    const person = props.characters.find((item) => String(item.id) === targetId.value)
    draft.value = {
      name: String(person?.name ?? '主角'),
      age: String(person?.age ?? 29),
      look: `${person?.name ?? '主角'}：瘦高，眼神克制，右手常有一道旧疤；说话前会先停半秒。`,
      costume: `深灰长风衣、旧皮质挎包；雨天加一把黑色折伞，颜色不抢画面。`,
      forbid: `不得出现明亮饱和外套、夸张首饰或与年龄不符的少年感发型。`,
      motivation: `想弄清信件真相，又害怕真相会拆散唯一还在身边的人；与对手既合作又互相试探。`,
    }
  } else if (props.step === 'plot') {
    draft.value = {
      keyAction: `${scene?.slug ?? '本场'}：主角带着旧信找到当事人，对方先否认，后在细节上露出破绽；${cast}在场但各自隐瞒。`,
      turn: `当事人无意说出只有写信人才知道的称呼，主角第一次确认信件并非伪造。`,
      ending: `门在主角身后关上，镜头停在桌上另一封未拆的信。`,
    }
  } else {
    draft.value = {
      title: lastEpisode,
      goal: `第 ${props.ep} 集推进信件来源与人物关系，完成一次信息反转，让主角从追查者变成被追查的人。`,
      hook: `结尾让观众看到写信人的手，但不露脸；下一集必须回答“他为什么现在才寄”。`,
      status: '待生产',
    }
  }
  source.value = 'ai'
  generating.value = false
}

const canApply = computed(() => String(draft.value[fields.value[0]?.key ?? ''] ?? '').trim().length > 0)

function apply() {
  const values = Object.fromEntries(
    Object.entries(draft.value).filter(([, value]) => String(value ?? '').trim().length > 0),
  )
  emit('apply', {
    scope: props.step,
    id: props.step === 'cast' || props.step === 'plot' ? targetId.value : props.step === 'episode' ? String(props.ep) : undefined,
    source: source.value,
    values,
  })
}

watch(
  () => props.open,
  (open) => {
    if (!open) return
    attempt.value = 1
    targetId.value = props.step === 'cast' ? props.startCastId || String(props.characters[0]?.id ?? '') : String(props.scenes[0]?.no ?? '')
    resetDraft()
    if (props.mode === 'ai') generateDraft()
  },
  { immediate: true },
)
</script>

<style scoped>
.ce-mask { position: fixed; inset: 0; z-index: 60; display: flex; justify-content: flex-end; background: rgba(10, 12, 16, 0.5); backdrop-filter: blur(2px); }
.ce-panel { display: flex; flex-direction: column; width: min(460px, 100vw); height: 100%; background: var(--ds-surface-1); border-left: 1px solid var(--ds-border-strong); box-shadow: var(--shadow-3); }
.ce-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 18px 18px 12px; border-bottom: 1px solid var(--ds-border); }
.ce-head h3 { margin: 0 0 3px; font-size: 16px; color: var(--ds-text-primary); }
.ce-head p { margin: 0; font-size: 11px; line-height: 1.6; color: var(--ds-text-muted); }
.ce-close { flex: none; width: 28px; height: 28px; font-size: 18px; color: var(--ds-text-muted); cursor: pointer; background: none; border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-close:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.ce-source { display: flex; align-items: center; gap: 8px; padding: 10px 18px; background: var(--ds-surface-2); border-bottom: 1px solid var(--ds-border); }
.ce-source-badge { padding: 2px 7px; font-size: 10px; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 999px; }
.ce-source-badge.is-ai { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.ce-source small { font-size: 10px; line-height: 1.5; color: var(--ds-text-disabled); }
.ce-picker { display: grid; gap: 5px; padding: 12px 18px 0; }
.ce-picker label { font-size: 11px; color: var(--ds-text-muted); }
.ce-picker select { height: 34px; padding: 0 9px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-fields { display: grid; gap: 12px; padding: 14px 18px; overflow: auto; }
.ce-field { display: grid; gap: 5px; }
.ce-field span { display: flex; align-items: baseline; gap: 6px; font-size: 11.5px; color: var(--ds-text-secondary); }
.ce-field em { font-size: 9.5px; font-style: normal; color: var(--ds-text-disabled); }
.ce-field textarea { width: 100%; padding: 8px 9px; font: inherit; font-size: 12px; line-height: 1.7; color: var(--ds-text-primary); resize: vertical; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-field textarea:focus { outline: none; border-color: var(--ds-interactive-line); }
.ce-note { margin: 0 18px 12px; padding: 8px 10px; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.ce-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 12px 18px; border-top: 1px solid var(--ds-border); }
.ce-foot > div { display: flex; gap: 8px; }
.ce-btn { height: 34px; padding: 0 14px; font-size: 12px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-btn:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.ce-btn.is-primary { color: #fff; background: var(--ds-interactive); border-color: var(--ds-interactive); }
.ce-btn:disabled { cursor: not-allowed; opacity: 0.55; }
@media (max-width: 860px) {
  .ce-panel { width: 100vw; }
}
</style>
