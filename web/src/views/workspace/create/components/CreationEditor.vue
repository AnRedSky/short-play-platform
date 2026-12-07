<template>
  <Teleport to="body">
    <div v-if="open" class="ce-mask" @click.self="emit('close')">
      <section ref="panelRef" class="ce-panel" role="dialog" aria-modal="true" :aria-label="panelTitle" tabindex="-1">
        <header class="ce-head">
          <div>
            <h3>{{ panelTitle }}</h3>
            <p>{{ panelHint }}</p>
          </div>
          <button type="button" class="ce-close" aria-label="关闭编辑面板" @click="emit('close')">×</button>
        </header>

        <div class="ce-source">
          <span class="ce-source-badge" :class="{ 'is-ai': source === 'ai' }">{{ source === 'ai' ? (step === 'episode' ? '模板骨架' : '模板草稿') : '手动编辑' }}</span>
          <small v-if="step === 'episode'">{{ source === 'ai' ? '本地模板按故事阶段铺开，不调用模型；需要真实集纲请用右栏「生成分集大纲」' : '修改只作用于当前项目，应用后立即刷新本页内容' }}</small>
          <small v-else>{{ source === 'ai' ? '已按当前项目上下文生成，可继续修改后应用' : '修改只作用于当前项目，应用后立即刷新本页内容' }}</small>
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

        <div v-if="step === 'story' && source === 'ai'" class="ce-strategy" role="group" aria-label="模板起草方式">
          <button type="button" :class="{ 'is-on': !rewrite }" :aria-pressed="!rewrite" @click="setRewrite(false)">只补空白</button>
          <button type="button" :class="{ 'is-on': rewrite }" :aria-pressed="rewrite" @click="setRewrite(true)">重写七项</button>
          <small>{{ rewrite ? '会覆盖七项故事字段，应用前还需确认一次。' : '只补空字段，已有内容不动。' }}</small>
        </div>

        <div class="ce-fields">
          <label v-for="field in fields" :key="field.key" class="ce-field">
            <span>{{ field.label }}<em v-if="field.hint">{{ field.hint }}</em></span>
            <textarea v-model="draft[field.key]" :data-key="field.key" :rows="field.rows ?? 3" :placeholder="field.placeholder" @input="source = 'manual'; draftNote = ''" />
          </label>
        </div>

        <p v-if="draftNote" class="ce-note">{{ draftNote }}</p>

        <p v-if="step === 'idea' && source === 'ai'" class="ce-note">应用后会写入创作简报并生成三套方向，需回到创作首页手动确认一套，再生成故事方案。</p>

        <footer class="ce-foot">
          <button type="button" class="ce-btn" :disabled="generating" @click="generateDraft" title="按当前项目信息与已有内容拼一份草稿，不调用模型">
            {{ generating ? '正在起草…' : step === 'episode' ? '按模板补全' : step === 'story' ? (rewrite ? '按模板重写七项' : '按模板补齐') : '按模板起草' }}
          </button>
          <div>
            <button type="button" class="ce-btn" @click="emit('close')">取消</button>
            <button type="button" class="ce-btn is-primary" :disabled="!canApply" @click="apply">{{ applyLabel }}</button>
          </div>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { Row } from '../../../../services/types.ts'
import { draftStoryPanel, fillEmptyFields } from '../domain/story-draft'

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
  /** 全剧最后一集的集号文案，故事结局草稿按它收束。 */
  lastEpisodeTitle?: string
  ep: number
  content: Record<string, Record<string, string>>
  startCastId?: string
  /** 从具体字段进来时，打开后把焦点放到该字段，不用再自己找。 */
  focusKey?: string
}>()

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'apply', payload: ContentPayload): void
}>()

const source = ref<'manual' | 'ai'>('manual')
const panelRef = ref<HTMLElement | null>(null)

// 编辑面板打开时焦点进入面板、Tab 不外溢、Esc 关闭并归还焦点到打开它的按钮。
useModalFocus({
  open: computed(() => props.open),
  panel: panelRef,
  onClose: () => emit('close'),
  initial: 'textarea',
})
const generating = ref(false)
const targetId = ref('')
const draft = ref<Record<string, string>>({})
const attempt = ref(1)
/** 模板草稿只补空白字段，这里说明补了几项、原有内容不动。 */
const draftNote = ref('')
/** 故事方案允许从“只补空白”切换为“重写七项”，重写必须再点一次确认。 */
const rewrite = ref(false)
const rewriteConfirm = ref(false)

const titles: Record<string, string> = {
  idea: '编辑故事概述',
  story: '编辑故事方案',
  cast: '编辑人物档案',
  relations: '维护人物关系',
  ending: '编辑结局',
  plot: '编辑关键事件',
  state: '编辑创作规划',
  episode: '编辑本集规划',
}

const panelTitle = computed(() => titles[props.step] ?? '编辑内容')
const panelHint = computed(() => {
  if (props.step === 'idea') return '写下创作起点、故事梗概与核心概念，作为创意方向与故事方案的共同依据。'
  if (props.step === 'story') return '把背景、主线、冲突、关键事件与结局写成可直接指导分集的标准方案。'
  if (props.step === 'cast') return '补齐人物的身份、性格、目标与成长方向，外观约束继续供分镜与生成使用。'
  if (props.step === 'relations') return '逐行记录人物关系与变化时间，关系图与连续性检查共用这一份数据。'
  if (props.step === 'ending') return '确定最后一场的人物选择、收束方式与回扣开场钩子。'
  if (props.step === 'plot') return '修改当前集某一场的关键动作、转折与收尾，场次顺序不变。'
  if (props.step === 'state') return '确定目标集数、单集时长、整体节奏与人物发展阶段。'
  return '补齐本集标题、剧情目标、核心冲突、关键事件与结尾悬念。'
})

const fields = computed<FieldDef[]>(() => {
  if (props.step === 'idea') {
    return [
      { key: 'premise', label: '一句话故事', rows: 4, placeholder: '用一到两句话写清人物、处境与核心悬念。' },
      { key: 'selling', label: '核心卖点', rows: 3, placeholder: '观众为什么要点开、看完并讨论。' },
      { key: 'theme', label: '故事主题', rows: 2, placeholder: '这个故事最终想说明什么。' },
      { key: 'hook', label: '开场钩子', rows: 3, placeholder: '前三秒给观众看到或听到什么。' },
      { key: 'style', label: '影像风格', rows: 2, placeholder: '写实、悬疑、轻喜等整体基调。' },
    ]
  }
  if (props.step === 'story') {
    return [
      { key: 'oneLine', label: '一句话故事', rows: 3, placeholder: '一句话说清人物、处境与核心悬念。' },
      { key: 'synopsis', label: '故事梗概', rows: 4, placeholder: '按开端、发展、高潮与结局写清全剧走向。' },
      { key: 'theme', label: '故事主题', rows: 2, placeholder: '人物选择背后的价值判断。' },
      { key: 'background', label: '世界观与背景', rows: 3, placeholder: '地域、时代、家庭或行业规则。' },
      { key: 'style', label: '影像风格', rows: 2, placeholder: '色调、空间与镜头气质。' },
      { key: 'selling', label: '核心卖点', rows: 2, placeholder: '观众为什么看完还要讨论。' },
      { key: 'mainline', label: '故事主线', rows: 3, placeholder: '主角目标、阻力、升级与阶段结果。' },
      { key: 'conflict', label: '核心冲突', rows: 2, placeholder: '谁与谁为了什么正面冲突。' },
      { key: 'events', label: '关键事件', rows: 5, placeholder: '每行一件，按时间顺序写清因果与升级。' },
      { key: 'ending', label: '结局方向', rows: 3, placeholder: '最后如何收束并回扣开场钩子。' },
    ]
  }
  if (props.step === 'relations') {
    return [
      { key: 'relations', label: '人物关系与变化', rows: 9, placeholder: '每行一条：人物甲 → 人物乙：关系；从第几集开始变化。' },
    ]
  }
  if (props.step === 'ending') {
    return [
      { key: 'ending', label: '结局方向', rows: 5, placeholder: '最后一场谁做了什么选择，故事如何收束。' },
      { key: 'finalEpisode', label: '结局集', rows: 1, placeholder: '例如 24' },
      { key: 'closingMode', label: '收束方式', rows: 2, placeholder: '例如 关系和解 / 公开真相 / 留白。' },
      { key: 'closingHook', label: '回扣开场', rows: 3, placeholder: '结局如何回应开场的钩子。' },
      { key: 'aftertaste', label: '余味', rows: 3, placeholder: '结局留给观众的问题或情绪。' },
    ]
  }
  if (props.step === 'cast') {
    return [
      { key: 'name', label: '姓名', rows: 1 },
      { key: 'identity', label: '身份与职业', rows: 2, placeholder: '他在故事里的社会位置。' },
      { key: 'age', label: '年龄', rows: 1 },
      { key: 'build', label: '体型', rows: 1, placeholder: '身高体态，供分镜保持一致。' },
      { key: 'personality', label: '性格与行为', rows: 3, placeholder: '遇到压力时的固定反应。' },
      { key: 'look', label: '外观与气质', rows: 3, placeholder: '脸型、身形、标志性细节。' },
      { key: 'costume', label: '服装与造型', rows: 2 },
      { key: 'forbid', label: '一致性禁忌', rows: 2, placeholder: '不能出现的发型、配色或配饰。' },
      { key: 'goal', label: '人物目标', rows: 2, placeholder: '他这一季最想得到什么。' },
      { key: 'motivation', label: '动机与关系', rows: 3, placeholder: '他想要什么、害怕什么、与谁对立。' },
      { key: 'growth', label: '人物成长', rows: 3, placeholder: '从第几集开始发生不可逆的变化。' },
      { key: 'state', label: '状态变化', rows: 2, placeholder: '从哪一集起处境或立场变了。' },
    ]
  }
  if (props.step === 'plot') {
    return [
      { key: 'keyAction', label: '本场关键动作', rows: 3, placeholder: '人物在这一场做了什么、改变了什么。' },
      { key: 'turn', label: '转折或悬念', rows: 3, placeholder: '信息反转、关系变化或未解释的动作。' },
      { key: 'ending', label: '本场收尾', rows: 3, placeholder: '最后一句台词或最后一个画面。' },
    ]
  }
  if (props.step === 'state') {
    return [
      { key: 'targetEpisodes', label: '目标集数', rows: 1, placeholder: '例如 24' },
      { key: 'targetDuration', label: '单集时长', rows: 1, placeholder: '例如 90 秒' },
      { key: 'pace', label: '整体节奏', rows: 3, placeholder: '每几集完成一次关系变化、何时进入高潮。' },
      { key: 'castArc', label: '人物发展节点', rows: 4, placeholder: '主角与对手在开端、中段、结局分别处在什么位置。' },
      { key: 'nodes', label: '阶段节点', rows: 4, placeholder: '每行一个阶段：集次范围 + 阶段任务。' },
    ]
  }
  return [
    { key: 'title', label: '本集标题', rows: 1 },
    { key: 'goal', label: '剧情目标', rows: 3, placeholder: '这一集推进哪条线、完成哪个阶段结果。' },
    { key: 'conflict', label: '核心冲突', rows: 3, placeholder: '本集谁与谁为了什么正面冲突。' },
    { key: 'events', label: '关键事件', rows: 4, placeholder: '每行一件，按场内顺序写。' },
    { key: 'characters', label: '主要人物', rows: 2, placeholder: '用顿号分隔。' },
    { key: 'development', label: '人物发展', rows: 2, placeholder: '本集结束时人物关系或认知发生了什么变化。' },
    { key: 'outcome', label: '剧情推进结果', rows: 2, placeholder: '主线推进到哪一步。' },
    { key: 'hook', label: '结尾悬念', rows: 3, placeholder: '下一集必须接着看的理由。' },
    { key: 'status', label: '状态', rows: 1 },
  ]
})

function baseValue(key: string): string {
  if (props.step === 'idea') {
    if (key === 'premise') return props.content['idea']?.premise ?? String(props.briefs[0]?.note ?? '')
    if (key === 'selling') return props.content['idea']?.selling ?? String(props.chosenPlan?.selling ?? '')
    if (key === 'theme') return props.content['idea']?.theme ?? String(props.chosenPlan?.theme ?? '')
    if (key === 'hook') return props.content['idea']?.hook ?? String(props.chosenPlan?.hook ?? '')
    if (key === 'style') return props.content['idea']?.style ?? ''
  }
  if (props.step === 'story') {
    // 七项故事字段只带正式值进编辑框：现用素材在页面上标注来源，不能一打开就当成已写内容。
    if (key === 'selling') return props.content.story?.selling ?? String(props.chosenPlan?.selling ?? '')
    if (key === 'style') return props.content.story?.style ?? ''
    return String(props.content.story?.[key as keyof typeof props.content.story] ?? '')
  }
  if (props.step === 'relations') return props.content.story?.relations ?? ''
  if (props.step === 'ending') return String(props.content.story?.[key as keyof typeof props.content.story] ?? '')
  if (props.step === 'state') return String(props.content.story?.[key as keyof typeof props.content.story] ?? '')
  if (props.step === 'cast') {
    const person = props.characters.find((item) => String(item.id) === targetId.value)
    // 人物记录里身份常记在角色栏：和需求、卡片用同一份兜底，打开面板别显示成空白。
    if (key === 'identity') {
      return props.content[`cast.${targetId.value}`]?.identity ?? String(person?.identity ?? person?.role ?? '')
    }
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
  draftNote.value = ''
  rewriteConfirm.value = false
}

function setRewrite(value: boolean) {
  if (rewrite.value === value) return
  rewrite.value = value
  rewriteConfirm.value = false
  // 只要当前面板来自模板草稿，切换补空白/重写就立即重算，避免提示与按钮停在上一种模式。
  if (source.value === 'ai') generateDraft()
}

/** 生成可编辑的智能草稿；内容取自当前项目的简报、选定方向、人物与当前场次。 */
function generateDraft() {
  generating.value = true
  attempt.value += 1
  draftNote.value = ''
  const name = String(props.project?.name ?? '本项目').replace(/[《》]/g, '')
  const genre = String(props.project?.genre ?? '都市情感')
  const audience = String(props.project?.audience ?? '短剧观众')
  const brief = String(props.briefs[0]?.note ?? '').trim()
  const plan = props.chosenPlan
  const selling = String(plan?.selling ?? '').trim()
  const theme = String(plan?.theme ?? '').trim()
  const hook = String(plan?.hook ?? '').trim()
  const cast = props.characters.slice(0, 3).map((item) => String(item.name ?? '')).filter(Boolean)
  const lead = cast[0] ?? '主角'
  const rival = cast[1] ?? '对手'
  const scene = props.scenes[0]
  const episodeTitle = String(props.activeEpisode?.title ?? `第 ${props.ep} 集`)

  if (props.step === 'idea') {
    draft.value = {
      premise: brief || `${name}：${selling || `一个${genre}处境里的人，被一件无法解释的旧事推着向前。`}`,
      selling: selling || `用「一个核心悬念 + 每集一次关系变化」抓住${audience}，结尾持续留问题。`,
      theme: theme || `人如何在失去掌控时，仍然选择相信或放手。`,
      hook: hook || `开场三秒先给结果，再让观众追问原因：${name}的日常被一个异常细节打断。`,
    }
  } else if (props.step === 'story') {
    // 七项门禁字段一次补齐；只填空白，不覆盖已经写过的内容。
    const template = draftStoryPanel({
      projectName: name,
      genre,
      audience,
      brief,
      plan,
      cast: props.characters.map((item) => String(item.name ?? '')),
      // 故事结局指全剧最后一集，不能拿当前正在看的这一集顶替。
      lastEpisodeTitle: String(props.lastEpisodeTitle ?? '').trim() || `第 ${Number(props.project?.episodes ?? props.ep) || props.ep} 集`,
    })
    const merged = rewrite.value
      ? { values: { ...draft.value, ...template }, filled: Object.keys(template) }
      : fillEmptyFields(draft.value, template)
    draft.value = merged.values
    rewriteConfirm.value = false
    draftNote.value = rewrite.value
      ? `已按现有材料重写 ${merged.filled.length} 项故事字段；应用后会覆盖原有内容，请逐项核对。`
      : merged.filled.length
        ? `按现有材料补了 ${merged.filled.length} 项空白字段，原有内容未被覆盖；请逐项核对后再应用。`
        : '七项字段都已有内容，模板草稿没有覆盖；如需重写请切换到「重写七项」。'
  } else if (props.step === 'relations') {
    draft.value = {
      relations: [
        `${lead} → ${rival}：利益对手；第 1 集起互相试探，第 9 集因共同证据被迫合作。`,
        `${lead} → ${cast[2] ?? '配角'}：旧识；对方始终知道一部分真相，在第 12 集透露关键细节。`,
        `${rival} → ${cast[2] ?? '配角'}：上下级；第 18 集出现一次公开的保护动作，关系发生反转。`,
      ].join('\n'),
    }
  } else if (props.step === 'ending') {
    draft.value = {
      ending: `${lead}在最后一场公开所有证据，但没有把${rival}推上审判席，而是把选择权交回给${rival}；两人在最初相遇的空间完成最后一次对话。`,
      finalEpisode: String(props.project?.episodes ?? 24),
      closingMode: `以一次公开选择收束主线，同时闭合${lead}与${rival}的关系：不是和解，而是各自承担代价后重新划定边界。`,
      closingHook: `回扣开场三秒的异常细节：同一个动作再次出现，但这次由${lead}主动完成，观众才看懂开场的真正含义。`,
      aftertaste: `结局不解释${rival}的最终去向，只留下一个仍可被下一季接住的物件与一句未说完的话。`,
    }
  } else if (props.step === 'state') {
    const total = Number(props.project?.episodes ?? 24)
    draft.value = {
      targetEpisodes: String(total),
      targetDuration: String(props.project?.duration ?? '90 秒'),
      pace: `前 ${Math.max(1, Math.round(total / 3))} 集建立悬念与关系，中段每两集完成一次信息反转，最后三集连续收束。`,
      castArc: `${lead}从回避到主动求证；${rival}从维持秩序到承认失控。两人的关系在中段第一次公开破裂，结局重新选择合作。`,
      nodes: [
        `第 1–${Math.max(2, Math.round(total / 4))} 集：建立异常与人物关系`,
        `第 ${Math.round(total / 4) + 1}–${Math.round(total / 2)} 集：第一次拿到阶段答案`,
        `第 ${Math.round(total / 2) + 1}–${Math.round(total * .75)} 集：答案被推翻，关系破裂`,
        `第 ${Math.round(total * .75) + 1}–${total} 集：摊牌与结局选择`,
      ].join('\n'),
    }
  } else if (props.step === 'cast') {
    const person = props.characters.find((item) => String(item.id) === targetId.value)
    const role = String(person?.role ?? person?.identity ?? '核心人物')
    draft.value = {
      name: String(person?.name ?? lead),
      identity: `${String(person?.name ?? lead)}在故事里的身份是${role}，与主线利益直接相关。`,
      age: String(person?.age ?? 29),
      personality: `遇到压力时先沉默再行动，说话越平静，做出的选择越不可逆。`,
      look: `${person?.name ?? lead}：${String(person?.look ?? '瘦高，眼神克制，有一个能被反复识别的身体细节')}；说话前会先停半秒，情绪越强越安静。`,
      costume: `${String(person?.costume ?? '低饱和日常装')}；只保留一件贯穿全剧的旧物，颜色不抢画面。`,
      forbid: `不得出现与${role}身份不符的明亮饱和外套、夸张首饰或突然改变的发型。`,
      goal: `想${selling || '弄清真相并保住现有关系'}，但必须在公开场合做出一次不可回退的选择。`,
      motivation: `${person?.name ?? lead}想要${selling || '弄清真相并保住现有关系'}，又害怕答案会拆散唯一还在身边的人；与${rival}既合作又互相试探。`,
      growth: `从「先保住现状」转为「主动承担结果」，变化发生在中段关系破裂之后。`,
    }
  } else if (props.step === 'plot') {
    draft.value = {
      keyAction: `${scene?.slug ?? '本场'}：${lead}带着已经掌握的证据找到${rival}，对方先否认，随后在一个只有当事人知道的细节上露出破绽；在场的人各自隐瞒一部分。`,
      turn: hook || `当事人无意说出一句只有真凶才知道的话，${lead}第一次确认此前的判断并不完整。`,
      ending: `门在${lead}身后关上，镜头停在桌上那个尚未解释的动作，直接把问题抛给下一场。`,
    }
  } else {
    draft.value = {
      title: episodeTitle,
      goal: `第 ${props.ep} 集围绕「${episodeTitle}」推进${selling || '主线目标'}：先让${lead}拿到一个阶段答案，再让${rival}夺走一部分主动权。`,
      conflict: `${lead}要公开证据，${rival}要维持现有秩序；双方都握有一部分事实。`,
      events: [
        `${lead}进入场景，先发现一个与上一集矛盾的细节。`,
        `${rival}用一件旧物迫使${lead}暂时退让。`,
        `结尾出现新的证据，指向此前被忽略的人。`,
      ].join('\n'),
      characters: cast.slice(0, 3).join('、') || lead,
      development: `${lead}从怀疑转为确认，${rival}第一次显露出失控。`,
      outcome: `主线推进到「证据成立但尚不能公开」，为下一集留下选择压力。`,
      hook: hook || `结尾让观众看到${rival}一个未完成的动作，但不解释动机；下一集必须回答“他为什么现在才做”。`,
      status: '待生产',
    }
  }
  source.value = 'ai'
  generating.value = false
}

const canApply = computed(() => String(draft.value[fields.value[0]?.key ?? ''] ?? '').trim().length > 0)
const applyLabel = computed(() =>
  props.step === 'story' && rewrite.value && !rewriteConfirm.value ? '确认覆盖并应用' : '应用修改',
)

function apply() {
  if (props.step === 'story' && rewrite.value && !rewriteConfirm.value) {
    rewriteConfirm.value = true
    draftNote.value = '重写会覆盖故事七项正式字段。请再点一次「确认覆盖并应用」；只改个别字段请切回「只补空白」或直接手动编辑。'
    return
  }
  const values = Object.fromEntries(
    Object.entries(draft.value).filter(([, value]) => String(value ?? '').trim().length > 0),
  )
  const scope = ['relations', 'ending', 'state'].includes(props.step) ? 'story' : props.step
  emit('apply', {
    scope,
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
    rewrite.value = false
    rewriteConfirm.value = false
    targetId.value = props.step === 'cast' ? props.startCastId || String(props.characters[0]?.id ?? '') : String(props.scenes[0]?.no ?? '')
    resetDraft()
    if (props.mode === 'ai') generateDraft()
    // 从某个字段的「去补」进来时，焦点直接落在那个字段上。
    if (props.focusKey) {
      nextTick(() => {
        const target = panelRef.value?.querySelector<HTMLTextAreaElement>(`textarea[data-key="${props.focusKey}"]`)
        target?.focus()
      })
    }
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
.ce-source small { font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.ce-strategy { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 8px 18px; border-bottom: 1px solid var(--ds-border); }
.ce-strategy button { height: 26px; padding: 0 9px; font-size: 10.5px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.ce-strategy button.is-on { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.ce-strategy small { flex-basis: 100%; font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.ce-picker { display: grid; gap: 5px; padding: 12px 18px 0; }
.ce-picker label { font-size: 11px; color: var(--ds-text-muted); }
.ce-picker select { height: 34px; padding: 0 9px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-fields { display: grid; gap: 12px; padding: 14px 18px; overflow: auto; }
.ce-field { display: grid; gap: 5px; }
.ce-field span { display: flex; align-items: baseline; gap: 6px; font-size: 11.5px; color: var(--ds-text-secondary); }
.ce-field em { font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.ce-field textarea { width: 100%; padding: 8px 9px; font: inherit; font-size: 12px; line-height: 1.7; color: var(--ds-text-primary); resize: vertical; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-field textarea:focus { outline: none; border-color: var(--ds-interactive-line); }
.ce-note { margin: 0 18px 12px; padding: 8px 10px; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.ce-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 12px 18px; border-top: 1px solid var(--ds-border); }
.ce-foot > div { display: flex; gap: 8px; }
.ce-btn { height: 34px; padding: 0 14px; font-size: 12px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ce-btn:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.ce-btn.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.ce-btn:disabled { cursor: not-allowed; opacity: 0.55; }
@media (max-width: 860px) {
  .ce-panel { width: 100vw; }
}
</style>

