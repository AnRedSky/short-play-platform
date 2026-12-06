<template>
  <aside class="stage-generate" aria-label="模型生成面板">
    <header class="sg-head">
      <div>
        <span class="sg-kicker">模型生成</span>
        <b class="sg-title">{{ stage.label }}</b>
        <small>按钮触发 · 结果采用后才写进正文</small>
      </div>
      <button type="button" class="sg-collapse" title="收起生成面板" @click="$emit('collapse')">收起</button>
    </header>

    <div class="sg-context">
      <span>{{ stage.label }}</span>
      <span>第 {{ ep }} 集</span>
      <span>{{ selection || currentStep?.label || '未选中对象' }}</span>
    </div>

    <section class="sg-model" aria-labelledby="sg-model-label">
      <label id="sg-model-label" for="sg-model-select">使用模型</label>
      <select id="sg-model-select" v-model="profile" :disabled="Boolean(running) || loadingModels">
        <option v-if="!models.length" value="">暂无可用模型</option>
        <option v-for="row in models" :key="row.profile" :value="row.profile">
          {{ row.label }}（{{ modelBadge(row) }}） · {{ row.providerName }}
        </option>
      </select>
      <small v-if="currentModel">单次最长等待 {{ currentModel.timeoutSeconds }} 秒 · {{ currentModel.price || '按上游计费' }}</small>
      <p v-if="currentModel?.backup && !currentModel.primary" class="sg-note sg-cold" role="status">
        备用档在本机走中央处理器推理，冷启动可能要数分钟；赶时间请切回主模型。
      </p>
      <p v-if="loadingModels" class="sg-note">正在读取可用模型…</p>
      <p v-else-if="modelsError" class="sg-warn" role="alert">
        {{ modelsError }}
        <button type="button" @click="loadModels">重新读取</button>
      </p>
      <p v-else-if="modelsHint" class="sg-warn">
        {{ modelsHint }}
        <button type="button" @click="loadModels">重新读取</button>
      </p>
      <p v-else-if="!models.length" class="sg-warn">
        还没有读到模型清单
        <button type="button" @click="loadModels">重新读取</button>
      </p>
      <div v-if="excluded.length" class="sg-excluded">
        <button
          type="button"
          class="sg-excluded-toggle"
          :aria-expanded="showExcluded"
          aria-controls="sg-excluded-list"
          @click="showExcluded = !showExcluded"
        >
          <span>另有 {{ excluded.length }} 个登记模型不在本列表</span>
          <span class="sg-excluded-mark" aria-hidden="true">{{ showExcluded ? '收起' : '查看原因' }}</span>
        </button>
        <ul v-show="showExcluded" id="sg-excluded-list" class="sg-excluded-list">
          <li v-for="row in excluded" :key="row.profile">
            <b>{{ row.modelId }}</b>
            <small>{{ row.reason }}</small>
          </li>
        </ul>
      </div>
    </section>

    <section v-if="stageTasks.length" class="sg-actions" aria-labelledby="sg-actions-label">
      <h3 id="sg-actions-label" class="sg-section-title">可用的生成功能</h3>
      <div v-if="scriptStage" class="sg-scene">
        <label for="sg-scene-select">作用场次</label>
        <select id="sg-scene-select" v-model="sceneId" :disabled="Boolean(running)">
          <option value="">不指定场次</option>
          <option v-for="row in scenes" :key="row.id" :value="row.id">第 {{ row.no }} 场 · {{ row.location || '地点待定' }}</option>
        </select>
      </div>
      <div v-if="episodeStage" class="sg-scene">
        <label for="sg-plan-from">从第几集起</label>
        <select id="sg-plan-from" v-model.number="planStart" :disabled="Boolean(running)">
          <option v-for="no in planStartOptions" :key="no" :value="no">第 {{ no }} 集</option>
        </select>
      </div>
      <p v-if="episodeStage" class="sg-scope">
        本次范围：{{ planRange }}，共 {{ planCount }} 集<template v-if="planScale"> · 目标 {{ planScale }} 集</template>
      </p>
      <div class="sg-buttons" role="group" aria-label="生成功能">
        <button
          v-for="row in stageTasks"
          :key="row.task"
          type="button"
          :disabled="Boolean(running) || Boolean(blockedReason(row.task))"
          :title="blockedReason(row.task) || row.hint"
          @click="run(row)"
        >
          <b>{{ row.label }}</b>
          <small>{{ blockedReason(row.task) || row.hint }}</small>
        </button>
      </div>
      <label v-if="canUseInstruction" class="sg-instruction">
        <span>补充要求（可选）</span>
        <input v-model="instruction" type="text" maxlength="200" placeholder="例如：让顾沉先开口，结尾留一个反转" />
      </label>
    </section>

    <p v-else class="sg-empty">
      当前阶段还没有接入生成能力：{{ stage.label }}的产物在各自画布里生成，接入后会在这里出现对应按钮。
    </p>

    <div class="sg-scroll">
      <section class="sg-candidates" aria-labelledby="sg-candidates-label">
        <header class="sg-candidates-head">
          <h3 id="sg-candidates-label" class="sg-section-title">候选结果 · {{ candidates.length }} 条</h3>
          <div class="sg-candidates-tools">
            <button
              type="button"
              class="sg-candidates-action"
              :disabled="!candidates.length"
              title="把整库候选下载成一份文件，换设备或清缓存前先留底"
              @click="emit('export-candidates')"
            >
              导出全部
            </button>
            <button
              type="button"
              class="sg-candidates-action"
              title="读回此前导出的候选文件，与现有候选合并，重复的不再入库"
              @click="pickImportFile"
            >
              导入文件
            </button>
            <input ref="importInput" type="file" accept="application/json,.json" class="sg-candidates-file" @change="onImportFile" />
          </div>
        </header>
        <p class="sg-candidates-note">{{ shelfNote }}</p>
        <ul v-if="candidates.length">
          <li v-for="(row, index) in candidates" :key="row.at + row.title">
            <button type="button" class="sg-candidate-head" :aria-expanded="openCandidate === index" @click="toggleCandidate(index)">
              <b>{{ row.title }}</b>
              <small>{{ row.model }} · {{ row.at }}</small>
            </button>
            <div v-if="openCandidate === index" class="sg-candidate-body">
              <pre>{{ row.text }}</pre>
              <div class="sg-candidate-actions">
                <button type="button" @click="copyText(row.text)">复制原文</button>
                <button type="button" class="is-quiet" @click="dropCandidate(row)">删除这条</button>
              </div>
            </div>
          </li>
        </ul>
      </section>
      <div v-if="running" class="sg-running" role="status" aria-live="polite">
        <b>正在生成：{{ runningLabel }}</b>
        <small>已等待 {{ elapsed }} 秒 · 本机模型首次装载较慢，单次最长 {{ timeoutHint }} 秒</small>
        <small v-if="resumed" class="sg-running-resumed">{{ resumed }}</small>
        <button type="button" @click="abandon">不再等待</button>
      </div>

      <div v-if="failure" class="sg-error" role="alert">
        <b>本次生成没有成功</b>
        <p>{{ failure.message }}</p>
        <small v-if="failure.hint">{{ failure.hint }}</small>
        <div class="sg-error-actions">
          <button type="button" @click="retry">换一个模型重试</button>
          <button type="button" @click="failure = null">关闭</button>
        </div>
      </div>

      <article v-if="result" class="sg-result">
        <header>
          <b>{{ result.taskLabel }}</b>
          <span>{{ result.model.label }}</span>
        </header>
        <small>{{ result.model.providerName }} · 用时 {{ (result.latencyMs / 1000).toFixed(1) }} 秒 · 任务 {{ result.taskId.slice(0, 8) }}</small>
        <small v-if="result.usage" class="sg-usage">
          本次用量 {{ result.usage.quantity.toLocaleString('zh-CN') }} {{ result.usage.unit === 'token' ? '词元' : result.usage.unit }} ·
          计费 {{ result.usage.currency === 'CNY' ? '￥' : result.usage.currency }}{{ result.usage.amount.toFixed(2) }}
        </small>

        <ul v-if="result.warnings.length" class="sg-warnings">
          <li v-for="item in result.warnings" :key="item">{{ item }}</li>
        </ul>

        <ol v-if="result.structured?.blocks?.length" class="sg-blocks">
          <li v-for="(block, index) in result.structured.blocks" :key="index" :class="`is-${block.type}`">
            <span>{{ block.type === 'dialogue' || block.type === 'behavior' ? block.speaker || BLOCK_LABELS[block.type] : BLOCK_LABELS[block.type] }}</span>
            <p>{{ block.text }}</p>
          </li>
        </ol>

        <ol v-else-if="result.structured?.scenes?.length" class="sg-scenes">
          <li v-for="(scene, index) in result.structured.scenes" :key="index">
            <b>第 {{ index + 1 }} 场 · {{ scene.title }}</b>
            <small>{{ scene.space }} · {{ scene.location }} · {{ scene.time }}{{ scene.chars.length ? ' · ' + scene.chars.join('、') : '' }}</small>
            <p>{{ scene.summary || '（无场次概要）' }}</p>
          </li>
        </ol>

        <ol v-else-if="result.structured?.episodes?.length" class="sg-episodes">
          <li v-for="(row, index) in result.structured.episodes" :key="index">
            <header>
              <b>第 {{ planStart + index }} 集 · {{ row.title }}</b>
              <small v-if="row.stage">{{ row.stage }}</small>
            </header>
            <p>{{ row.goal }}</p>
            <small v-if="row.conflict">冲突：{{ row.conflict }}</small>
            <small v-if="row.events">事件：{{ row.events.replace(/\n/g, '；') }}</small>
            <small v-if="row.hook">悬念：{{ row.hook }}</small>
          </li>
        </ol>

        <div v-else-if="result.structured?.characters?.length" class="sg-story">
          <article v-for="person in result.structured.characters" :key="person.name">
            <b>{{ person.name }}</b>
            <small>{{ person.identity }}</small>
            <p>{{ person.personality }}</p>
            <p>{{ person.goal }}</p>
          </article>
        </div>

        <div v-else-if="result.structured?.targetEpisodes || result.structured?.targetDuration || result.structured?.pace" class="sg-plan">
          <div class="sg-plan-head">
            <b>{{ result.structured.targetEpisodes || '—' }} 集 · 单集 {{ result.structured.targetDuration || '—' }}</b>
          </div>
          <article v-if="result.structured.pace">
            <small>整体节奏</small>
            <p>{{ result.structured.pace }}</p>
          </article>
          <article v-if="result.structured.castArc">
            <small>人物发展节点</small>
            <p>{{ result.structured.castArc }}</p>
          </article>
          <article v-if="result.structured.nodes">
            <small>阶段节点</small>
            <p>{{ result.structured.nodes }}</p>
          </article>
        </div>

        <div v-else-if="result.structured?.relations?.length" class="sg-relations">
          <article v-for="(row, index) in result.structured.relations" :key="index">
            <b>{{ row.from }} → {{ row.to }}</b>
            <small>{{ row.type || '关系待补' }}{{ row.startEp ? ` · 第 ${row.startEp} 集起` : '' }}</small>
            <p v-if="row.change">{{ row.change }}</p>
          </article>
        </div>

        <ol v-else-if="result.structured?.events?.length" class="sg-events">
          <li v-for="(event, index) in result.structured.events" :key="index">
            <span>{{ String(index + 1).padStart(2, '0') }}</span>
            <p>{{ event }}</p>
          </li>
        </ol>

        <div v-else-if="result.structured?.background || result.structured?.mainline" class="sg-story">
          <article v-if="result.structured.background">
            <b>世界观与背景</b>
            <p>{{ result.structured.background }}</p>
          </article>
          <article v-if="result.structured.mainline">
            <b>故事主线</b>
            <p>{{ result.structured.mainline }}</p>
          </article>
          <article v-if="result.structured.conflict">
            <b>核心冲突</b>
            <p>{{ result.structured.conflict }}</p>
          </article>
          <article v-if="result.structured.ending">
            <b>结局方向</b>
            <p>{{ result.structured.ending }}</p>
          </article>
        </div>

        <div v-else-if="result.structured?.logline || result.structured?.synopsis || result.structured?.theme" class="sg-story">
          <article v-if="result.structured.logline">
            <b>一句话故事</b>
            <p>{{ result.structured.logline }}</p>
          </article>
          <article v-if="result.structured.synopsis">
            <b>故事梗概</b>
            <p>{{ result.structured.synopsis }}</p>
          </article>
          <article v-if="result.structured.theme">
            <b>主题</b>
            <p>{{ result.structured.theme }}</p>
          </article>
        </div>

        <div v-else-if="result.structured?.summary || result.structured?.beats?.length" class="sg-outline">
          <p>{{ result.structured.summary }}</p>
          <ol>
            <li v-for="(beat, index) in result.structured.beats ?? []" :key="index">{{ beat }}</li>
          </ol>
        </div>

        <pre v-else class="sg-raw">{{ result.text }}</pre>

        <div class="sg-result-actions">
          <button type="button" class="is-primary" :disabled="!canApply" :title="applyHint" @click="apply">{{ applyLabel }}</button>
          <button type="button" @click="keep">保留为候选</button>
          <button type="button" @click="copy">复制原文</button>
          <button type="button" class="is-quiet" @click="discard">放弃</button>
        </div>
        <small v-if="!canApply" class="sg-note">{{ applyHint }}</small>
      </article>

      <p v-if="!running && !result && !failure" class="sg-idle">
        选好模型后点上面的按钮开始生成。这个面板不做对话——按钮本身就是指令。
      </p>


    </div>
  </aside>
</template>

<script setup lang="ts">
/** 右栏生成面板：功能按钮触发模型调用，调用前可选任意可用模型，结果先预览、采用后才落正文。 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError } from '../../../../api'
import type { Row } from '../../../../services/types.ts'
import {
  assistApi,
  type AssistExcludedModel,
  type AssistModel,
  type AssistResult,
  type AssistTaskDef,
} from '../../../../services/assist'
import type { StageDef } from '../helpers'
import type { ContentStore } from '../model'
import { readScriptDoc, type ScriptBlock, type ScriptScene } from '../domain/episode-script'
import { readEpisodeBoard } from '../domain/episode-plan'
import { clearPending, elapsedSince, readPending, savePending } from '../domain/assist-task-store'
import { candidateShelfNote } from '../domain/candidate-shelf'
import { readStoryEventLines } from '../domain/story-fields'

const props = defineProps<{
  stage: StageDef
  step: string
  /** 剧本阶段内部的分区（创作首页 / 故事创作 / 分集剧本 …），用来决定按钮归属。 */
  group?: string
  project?: Row
  ep: number
  selection: string
  content?: ContentStore
  episodes?: Row[]
  characters?: Row[]
}>()

const emit = defineEmits<{
  (event: 'collapse'): void
  (event: 'apply', payload: {
    kind: 'blocks' | 'scenes' | 'outline' | 'story' | 'storyline' | 'events' | 'relations' | 'plan' | 'episodePlans' | 'cast'
    task: string
    ep: number
    sceneId: string
    blocks: Array<{ type: ScriptBlock['type']; speaker: string; text: string }>
    scenes: Array<{ title: string; summary: string; space: string; location: string; time: string; chars: string[] }>
    summary: string
    beats: string[]
    story: { logline: string; synopsis: string; theme: string }
    line: { background: string; mainline: string; conflict: string; ending: string }
    events: string[]
    relations: Array<{ from: string; to: string; type: string; startEp: string; change: string }>
    plan: { targetEpisodes: string; targetDuration: string; pace: string; castArc: string; nodes: string }
    episodePlans: Array<{
      no: number
      title: string
      stage: string
      goal: string
      conflict: string
      events: string
      characters: string
      development: string
      result: string
      hook: string
    }>
    cast: Array<{ name: string; identity: string; personality: string; goal: string }>
  }): void
  (event: 'keep', payload: { title: string; model: string; text: string; at: string }): void
  (event: 'drop', payload: { title: string; at: string }): void
  (event: 'export-candidates'): void
  (event: 'import-candidates', payload: File): void
}>()

const PROFILE_KEY = 'sp-create-generate-profile'
const BLOCK_LABELS: Record<string, string> = {
  action: '动作',
  dialogue: '对白',
  behavior: '行为',
  narration: '旁白',
  transition: '转场',
}

/**
 * 按钮归属：剧本创作这个阶段内部还分了「故事创作 / 分集规划 / 分集剧本」等分区，
 * 故事方案只属于故事创作，分集大纲只属于分集规划，场次与正文只属于分集剧本，三边不混。
 */
const bucket = computed(() => {
  if (props.stage.key !== 'script') return props.stage.key
  if (props.group === 'story') return 'story'
  if (props.group === 'episode') return 'episode'
  return 'script'
})
const scriptStage = computed(() => bucket.value === 'script')
const episodeStage = computed(() => bucket.value === 'episode')
// 按钮目录由后端下发，这里只按当前归属取自己那几颗，剧本动作不会跑到故事页。
const stageTasks = computed(() => tasks.value.filter((row) => (row.stage || 'script') === bucket.value))
const currentStep = computed(() => props.stage.steps.find((item) => item.key === props.step))
const contentStore = computed<ContentStore>(() => props.content ?? {})

const models = ref<AssistModel[]>([])
const excluded = ref<AssistExcludedModel[]>([])
const showExcluded = ref(false)
const tasks = ref<AssistTaskDef[]>([])
const modelsHint = ref('')
const modelsError = ref('')
const loadingModels = ref(false)
const profile = ref('')

const sceneId = ref('')
const instruction = ref('')
const running = ref<AssistTaskDef | null>(null)
const elapsed = ref(0)
const failure = ref<{ message: string; hint: string } | null>(null)
const result = ref<AssistResult | null>(null)
const openCandidate = ref(-1)
/** 恢复上次未完成任务时的一句说明，任务结束后自动收起。 */
const resumed = ref('')

let timer: number | undefined
let seq = 0
// 每点一次按钮就换一个令牌：迟到的轮询结果不会覆盖新一轮的界面。
let runToken = 0
let activeTaskId = ''
// 恢复只跑一份：项目信息与挂载时机都会触发一次尝试。
let resuming = false

const currentModel = computed(() => models.value.find((row) => row.profile === profile.value) ?? null)

/** 下拉里的身份标签：主模型是默认可跑通的那一档，备用档在本机明显更慢，先说清楚。 */
function modelBadge(row: AssistModel): string {
  if (row.primary) return '主模型'
  if (row.backup) return '备用，较慢'
  return row.capability || '可用'
}
const timeoutHint = computed(() => currentModel.value?.timeoutSeconds ?? 60)
const runningLabel = computed(() => running.value?.label ?? '')
const scenes = computed<ScriptScene[]>(() => readScriptDoc(contentStore.value, props.ep).scenes)
const targetScene = computed(() => scenes.value.find((row) => row.id === sceneId.value) ?? null)
const canUseInstruction = computed(() => !running.value)

/**
 * 分集大纲按区间排：一次 6 集，最多 8 集，且不越过创作规划的目标集数。
 * 起点默认落在「已有集纲的下一集」，让人点一次就能接着排，不必手动找断点。
 */
const planScale = computed(() => {
  const raw = String(contentStore.value.story?.targetEpisodes ?? '').replace(/[^\d]/g, '')
  return Number(raw) || Number(props.project?.episodes ?? 0) || 0
})
/** 已排到第几集：以「写了剧情目标」为准，只有集名的占位不算排过。 */
function resumePoint(): number {
  const board = readEpisodeBoard(contentStore.value, props.episodes ?? [], planScale.value || 1)
  const drafted = board.filter((row) => String(row.goal ?? '').trim())
  const last = drafted.length ? Math.max(...drafted.map((row) => row.no)) : 0
  const cap = planScale.value || last + 1 || 1
  return Math.min(Math.max(1, last + 1), Math.max(1, cap))
}
const planStart = ref(1)
const planStartOptions = computed(() => {
  const size = Math.min(120, planScale.value || 12)
  return Array.from({ length: size }, (_, index) => index + 1)
})
const planCount = computed(() => {
  const room = planScale.value ? planScale.value - planStart.value + 1 : 8
  return Math.max(1, Math.min(6, 8, room))
})
const planRange = computed(() => {
  const end = planStart.value + planCount.value - 1
  return planStart.value === end ? `第 ${planStart.value} 集` : `第 ${planStart.value}–${end} 集`
})

type Candidate = { title: string; model: string; text: string; at: string }

/** 候选结果存在内容仓里（上限见候选库领域），面板按最新在前展示，可展开看原文、复制或删除。 */
const candidates = computed<Candidate[]>(() => {
  const raw = contentStore.value['assist.recent']?.items
  if (!raw) return []
  try {
    const rows = JSON.parse(String(raw)) as Candidate[]
    return Array.isArray(rows) ? [...rows].reverse() : []
  } catch {
    return []
  }
})
const shelfNote = computed(() => candidateShelfNote(candidates.value.length))

/** 导入走一个隐藏的文件框：同一个文件可以反复选，选完就清空，避免第二次不触发。 */
const importInput = ref<HTMLInputElement | null>(null)
function pickImportFile() {
  importInput.value?.click()
}
function onImportFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) emit('import-candidates', file)
}

/** 场次相关按钮的前置条件写在这里，按钮上直接显示「缺什么」，不只做灰化。 */
function blockedReason(task: string): string {
  if (!models.value.length) return '暂无可用模型：请先在企业设置里配置文本模型'
  if (!scriptStage.value) {
    if (task !== 'episode_plans') return ''
    // 排集纲要先有骨架：只有一句话故事时排出来的是另一条主线。
    const story = contentStore.value.story ?? {}
    if (!String(story.mainline ?? '').trim() && !String(story.oneLine ?? '').trim()) {
      return '还缺故事主线：先在故事创作拆分主线'
    }
    if (planScale.value && planStart.value > planScale.value) {
      return `第 ${planStart.value} 集已超出创作规划的目标 ${planScale.value} 集`
    }
    return ''
  }
  if (task === 'scene_structure') return scenes.value.length ? '本集已有场次，生成后会追加到末尾' : ''
  if (!scenes.value.length) return '本集还没有场次：先用「生成场次清单」建场'
  if (!sceneId.value) return '先在上方选择作用场次'
  if (task === 'continue_scene' && !(targetScene.value?.blocks.length)) return '本场还没有内容：用「生成本场正文」起笔'
  if (task === 'script_polish' && !(targetScene.value?.blocks.length)) return '本场还没有内容可打磨'
  return ''
}

const canApply = computed(() => {
  const data = result.value?.structured
  if (!data) return false
  if (data.blocks?.length) return Boolean(sceneId.value)
  if (data.scenes?.length) return true
  if (data.episodes?.length) return true
  if (data.characters?.length) return true
  if (data.events?.length) return true
  if (data.relations?.length) return true
  if (data.targetEpisodes || data.targetDuration || data.pace) return true
  if (data.background || data.mainline || data.conflict || data.ending) return true
  if (data.logline || data.synopsis || data.theme) return true
  return false
})

const applyHint = computed(() => {
  const data = result.value?.structured
  if (!data) return '这次没有可解析的结构化内容，只能复制原文'
  if (data.blocks?.length && !sceneId.value) return '先选择作用场次再采用'
  if (data.episodes?.length) return `采用后写入${planRange.value}大纲，已有这几集的大纲会被这次结果覆盖，分集规划需要重新确认`
  if (data.summary || data.beats?.length) return '分集概述不直接改正文，可复制到分集大纲'
  if (data.characters?.length) return '采用后写入人物档案，没有的人物会按小传先建档'
  if (data.events?.length) return '采用后按顺序写入关键事件，故事方案与正文不受影响'
  if (data.relations?.length) return '采用后整体替换人物关系表，原有关系会被这次结果覆盖'
  if (data.targetEpisodes || data.targetDuration || data.pace) return '采用后写入创作规划，已有集数、时长与节奏会被这次结果覆盖'
  if (data.background || data.mainline || data.conflict || data.ending) return '采用后写入故事主线四项，故事方案与正文不受影响'
  if (data.logline || data.synopsis || data.theme) return '采用后写入故事方案，正文不受影响'
  return ''
})

/** 按钮文案跟着结果走：写正文、写故事方案、写人物档案是三种不同的后果。 */
const applyLabel = computed(() => {
  const data = result.value?.structured
  if (!data) return '采用'
  if (data.blocks?.length) {
    const scene = targetScene.value
    return scene ? `采用到第 ${scene.no} 场` : '采用到本场'
  }
  if (data.scenes?.length) return `追加 ${data.scenes.length} 场`
  if (data.episodes?.length) return `写入 ${data.episodes.length} 集大纲`
  if (data.characters?.length) return '写入人物档案'
  if (data.events?.length) return `写入 ${data.events.length} 件关键事件`
  if (data.relations?.length) return `写入 ${data.relations.length} 条关系`
  if (data.targetEpisodes || data.targetDuration || data.pace) return '写入创作规划'
  if (data.background || data.mainline || data.conflict || data.ending) return '写入故事主线'
  if (data.logline || data.synopsis || data.theme) return '写入故事方案'
  return '采用'
})

function loadModels() {
  const projectId = String(props.project?.id ?? '')
  if (!projectId) return
  loadingModels.value = true
  modelsError.value = ''
  assistApi
    .models(projectId)
    .then((data) => {
      models.value = data.models ?? []
      excluded.value = data.excluded ?? []
      tasks.value = data.tasks ?? []
      modelsHint.value = data.hint ?? ''
      const stored = window.localStorage.getItem(PROFILE_KEY) ?? ''
      const preferred = data.models?.some((row) => row.profile === stored) ? stored : data.defaultProfile
      profile.value = preferred || data.models?.[0]?.profile || ''
    })
    .catch((error: unknown) => {
      models.value = []
      excluded.value = []
      tasks.value = []
      modelsError.value = error instanceof Error ? error.message : '模型清单读取失败'
    })
    .finally(() => {
      loadingModels.value = false
    })
}

// 项目信息可能比面板晚一步就绪：就绪后再读模型清单，避免面板停在「暂无可用模型」。
// 恢复上次任务也挂在这里：刷新后面板先挂载、项目后到，只在挂载时试一次会漏掉。
watch(
  () => props.project?.id,
  (next) => {
    if (!next) return
    loadModels()
    void resumePending()
  },
  { immediate: true },
)

watch(
  // 集纲写入后 board 会变长：起点随之落到下一段，点一次就能接着排。
  () => [props.project?.id, props.ep, String(props.content?.['episode.board']?.items ?? '').length],
  () => {
    sceneId.value = ''
    result.value = null
    failure.value = null
    planStart.value = resumePoint()
  },
  { immediate: true },
)

watch(profile, (next) => {
  if (next) window.localStorage.setItem(PROFILE_KEY, next)
})

onBeforeUnmount(() => {
  stopTimer()
  // 面板被卸载时让旧轮询失效：重新挂载后由恢复逻辑接一条新的，避免两边同时拉同一个任务。
  runToken += 1
})

/**
 * 接回上次未完成的任务。
 *
 * 生成跑在后端，切分区、切集或刷新都会让面板重新挂载；接回任务号继续等，比重新点一次省时省钱。
 * 任务已经不在服务端（超时、服务重启）时清掉记录并说明，不让人对着空面板等。
 */
async function resumePending() {
  const projectId = String(props.project?.id ?? '')
  if (!projectId || running.value || resuming) return
  const pending = readPending(projectId)
  if (!pending) return
  if (failure.value) return
  resuming = true
  const known = tasks.value.find((item) => item.task === pending.task)
  running.value = known ?? {
    task: pending.task,
    label: pending.taskLabel,
    hint: '',
    stage: pending.stageKey,
  }
  planningRestore(pending)
  resumed.value = `接着等上次的任务：${pending.taskLabel}（${pending.submittedAt.slice(11, 16)} 提交）`
  const token = ++runToken
  startTimer(elapsedSince(pending.submittedAt))
  try {
    result.value = await waitForResult(projectId, pending.taskId, token)
  } catch (error) {
    if (token !== runToken) return
    const detail = error instanceof ApiError ? (error.details as Record<string, unknown> | undefined) : undefined
    failure.value = {
      message: error instanceof Error ? error.message : '生成失败',
      hint: String(detail?.hint ?? '上次的任务已经接不上了，可能需要重新生成'),
    }
  } finally {
    resuming = false
    if (token === runToken) {
      running.value = null
      activeTaskId = ''
      stopTimer()
      resumed.value = ''
      clearPending()
    }
  }
}

/** 恢复时把集纲起点与场次沿用提交时的取值，采用结果才不会把集号写错位。 */
function planningRestore(pending: { planStart: number; sceneId: string }) {
  planStart.value = Math.max(1, Number(pending.planStart) || 1)
  sceneId.value = String(pending.sceneId ?? '')
}

function stopTimer() {
  if (timer) window.clearInterval(timer)
  timer = undefined
}

function startTimer(baseSeconds = 0) {
  stopTimer()
  elapsed.value = Math.max(0, Math.trunc(baseSeconds))
  timer = window.setInterval(() => {
    elapsed.value += 1
  }, 1000)
}

function episodeRow() {
  return (props.episodes ?? []).find((row) => Number(row.no) === props.ep)
}

function sceneText(scene: ScriptScene | null): string {
  if (!scene) return ''
  return scene.blocks
    .map((block) => {
      if (block.type === 'dialogue') return `${block.speaker || '角色'}：${block.text}`
      if (block.type === 'transition' || block.type === 'context') return `【${BLOCK_LABELS[block.type] ?? block.type}】${block.text}`
      return block.text
    })
    .join('\n')
    .slice(0, 4000)
}

/**
 * 人物设定：后端只有身份与目标，性格与补充写在本地工作区的 cast.<id> 里。
 * 只把名字交给模型，它就会自己给人物安排一套职业与动机，采用后与正文对不上。
 */
function castProfiles() {
  const store = contentStore.value
  return (props.characters ?? [])
    .slice(0, 6)
    .map((item) => {
      const id = String(item.id ?? '')
      const local = (id ? store[`cast.${id}`] : undefined) ?? {}
      return {
        name: String(item.name ?? ''),
        identity: String(local.identity ?? item.role ?? ''),
        personality: String(local.personality ?? ''),
        goal: String(local.goal ?? item.goal ?? ''),
      }
    })
    .filter((row) => row.name)
}

/** 本集其他场次只给标题与一句概述：够用来避免跳场，又不会把提示词撑爆。 */
function episodeSceneDigest() {
  return scenes.value
    .filter((row) => row.id !== sceneId.value)
    .slice(0, 4)
    .map((row) => ({
      title: `第 ${row.no} 场${row.location ? ` ${row.location}` : ''}`,
      summary: String(row.goal ?? ''),
    }))
}

/** 已有关系交给模型：同一对人物不重复写，也不要在重新生成时把上一版凭空丢掉。 */
function existingRelations() {
  const raw = contentStore.value['story.relationships']?.items
  if (!raw) return []
  try {
    const rows = JSON.parse(String(raw)) as Array<Record<string, unknown>>
    return rows
      .map((row) => ({
        from: String(row.from ?? ''),
        to: String(row.to ?? ''),
        type: String(row.type ?? ''),
        startEp: String(row.startEp ?? ''),
        change: String(row.change ?? ''),
      }))
      .filter((row) => row.from && row.to)
      .slice(0, 10)
  } catch {
    return []
  }
}

/** 已有集纲只带这一段之前的三集：够承接上一段的结果，又不把上下文撑爆。 */
function previousPlans() {
  const board = readEpisodeBoard(contentStore.value, props.episodes ?? [], planScale.value)
  return board
    .filter((row) => row.no < planStart.value)
    .slice(-3)
    .map((row) => ({ no: String(row.no), title: row.title, goal: row.goal }))
}

function buildInput() {
  const story = contentStore.value.story ?? {}
  const idea = contentStore.value.idea ?? {}
  const row = episodeRow()
  return {
    projectName: String(props.project?.name ?? ''),
    genre: String(props.project?.genre ?? ''),
    logline: String(story.oneLine ?? ''),
    synopsis: String(story.synopsis ?? ''),
    theme: String(story.theme ?? idea.theme ?? ''),
    premise: String(idea.premise ?? ''),
    background: String(story.background ?? ''),
    mainline: String(story.mainline ?? ''),
    conflict: String(story.conflict ?? ''),
    ending: String(story.ending ?? ''),
    events: readStoryEventLines(story.events)
      .slice(0, 10)
      .map((row) => (row.episode ? `第${row.episode}集｜${row.text}` : row.text)),
    relations: existingRelations(),
    targetEpisodes: String(story.targetEpisodes ?? ''),
    targetDuration: String(story.targetDuration ?? ''),
    pace: String(story.pace ?? ''),
    castArc: String(story.castArc ?? ''),
    nodes: String(story.nodes ?? ''),
    // 排分集大纲只带上一段的三集：够承接，又不把上下文撑爆。
    planFrom: planStart.value,
    planCount: planCount.value,
    existingPlans: previousPlans(),
    style: String(props.project?.style ?? ''),
    characters: (props.characters ?? []).map((item) => String(item.name ?? '')).filter(Boolean).slice(0, 12),
    castProfiles: castProfiles(),
    episodeScenes: episodeSceneDigest(),
    episodeNo: props.ep,
    episodeTitle: String(row?.title ?? ''),
    episodeGoal: String(row?.goal ?? row?.outcome ?? ''),
    episodeHook: String(row?.hook ?? ''),
    sceneTitle: targetScene.value ? `第 ${targetScene.value.no} 场` : '',
    sceneLocation: targetScene.value?.location ?? '',
    sceneTime: targetScene.value?.time ?? '',
    sceneSpace: targetScene.value?.space ?? '',
    sceneGoal: targetScene.value?.goal ?? '',
    existingText: sceneText(targetScene.value),
    instruction: instruction.value.trim(),
  }
}

function newKey(): string {
  const cryptoApi = window.crypto
  if (cryptoApi?.randomUUID) return cryptoApi.randomUUID()
  seq += 1
  return `assist-${Date.now()}-${seq}`
}

async function run(row: AssistTaskDef) {
  if (running.value) return
  if (blockedReason(row.task) && blockedReason(row.task) !== '本集已有场次，生成后会追加到末尾') return
  const projectId = String(props.project?.id ?? '')
  if (!projectId) {
    failure.value = { message: '还没有选定项目，无法生成', hint: '先在项目列表里选择项目再回到工作台' }
    return
  }
  running.value = row
  failure.value = null
  result.value = null
  resumed.value = ''
  const token = ++runToken
  startTimer()
  try {
    const submission = await assistApi.submit(
      projectId,
      { task: row.task, profile: profile.value, input: buildInput() },
      newKey(),
    )
    if (token !== runToken) return
    activeTaskId = submission.taskId
    // 记下任务号与还原界面所需的上下文：切分区、切集或刷新后还能接回这条任务。
    savePending({
      projectId,
      taskId: submission.taskId,
      task: row.task,
      taskLabel: submission.taskLabel || row.label,
      stageKey: String(props.stage.key ?? ''),
      ep: props.ep,
      planStart: planStart.value,
      sceneId: sceneId.value,
      submittedAt: submission.submittedAt || new Date().toISOString(),
      modelLabel: submission.model?.label ?? '',
    })
    result.value = await waitForResult(projectId, submission.taskId, token)
  } catch (error) {
    if (token !== runToken) return
    const detail = error instanceof ApiError ? (error.details as Record<string, unknown> | undefined) : undefined
    failure.value = {
      message: error instanceof Error ? error.message : '生成失败',
      hint: String(detail?.hint ?? ''),
    }
  } finally {
    if (token === runToken) {
      running.value = null
      activeTaskId = ''
      stopTimer()
      clearPending()
    }
  }
}

/** 轮询任务：前几次密一点，之后放慢到两秒一次，等太久也不至于把接口打满。 */
async function waitForResult(projectId: string, taskId: string, token: number): Promise<AssistResult> {
  let wait = 800
  for (;;) {
    const data = await assistApi.task(projectId, taskId)
    if (token !== runToken) throw new Error('已停止等待')
    if (data.status === 'succeeded') return data
    if (data.status === 'cancelled' || data.status === 'failed') {
      throw new Error(data.status === 'cancelled' ? '已停止等待' : '生成失败')
    }
    await new Promise((resolve) => window.setTimeout(resolve, wait))
    wait = Math.min(wait + 400, 2000)
  }
}

function retry() {
  const row = tasks.value.find((item) => item.task === result.value?.task) ?? running.value
  const fallback = row ?? tasks.value[0]
  failure.value = null
  if (fallback) void run(fallback)
}

/** 停止等待 = 真的取消任务：后台不会再产出结果，已经发生的上游调用仍会计费。 */
function abandon() {
  const projectId = String(props.project?.id ?? '')
  const taskId = activeTaskId
  runToken += 1
  activeTaskId = ''
  running.value = null
  stopTimer()
  resumed.value = ''
  clearPending()
  failure.value = {
    message: '已停止等待',
    hint: '任务已取消，不会再给出结果；取消前上游已经发生的调用仍会计费',
  }
  if (projectId && taskId) void assistApi.cancel(projectId, taskId).catch(() => {})
}

function apply() {
  const data = result.value?.structured
  if (!result.value || !data) return
  const kind = data.blocks?.length
    ? 'blocks'
    : data.scenes?.length
      ? 'scenes'
      : data.episodes?.length
        ? 'episodePlans'
        : data.characters?.length
          ? 'cast'
          : data.events?.length
            ? 'events'
            : data.relations?.length
              ? 'relations'
              : data.targetEpisodes || data.targetDuration || data.pace
                ? 'plan'
                : data.background || data.mainline || data.conflict || data.ending
                  ? 'storyline'
                  : data.logline || data.synopsis || data.theme
                    ? 'story'
                    : 'outline'
  emit('apply', {
    kind,
    task: result.value.task,
    ep: props.ep,
    sceneId: sceneId.value,
    blocks: data.blocks ?? [],
    scenes: data.scenes ?? [],
    summary: data.summary ?? '',
    beats: data.beats ?? [],
    story: {
      logline: data.logline ?? '',
      synopsis: data.synopsis ?? '',
      theme: data.theme ?? '',
    },
    line: {
      background: data.background ?? '',
      mainline: data.mainline ?? '',
      conflict: data.conflict ?? '',
      ending: data.ending ?? '',
    },
    events: data.events ?? [],
    relations: data.relations ?? [],
    plan: {
      targetEpisodes: data.targetEpisodes ?? '',
      targetDuration: data.targetDuration ?? '',
      pace: data.pace ?? '',
      castArc: data.castArc ?? '',
      nodes: data.nodes ?? '',
    },
    episodePlans: (data.episodes ?? []).map((row, index) => ({
      ...row,
      // 模型只保证顺序，真实集号按这次请求的起点换算。
      no: planStart.value + index,
    })),
    cast: data.characters ?? [],
  })
  result.value = null
}

function keep() {
  if (!result.value) return
  emit('keep', {
    title: result.value.taskLabel,
    model: result.value.model.label,
    text: result.value.text,
    at: new Date().toLocaleString('zh-CN', { hour12: false }),
  })
  result.value = null
}

function copy() {
  if (!result.value) return
  copyText(result.value.text)
}

function copyText(text: string) {
  if (text) void navigator.clipboard?.writeText(text)
}

function toggleCandidate(index: number) {
  openCandidate.value = openCandidate.value === index ? -1 : index
}

function dropCandidate(row: Candidate) {
  openCandidate.value = -1
  emit('drop', { title: row.title, at: row.at })
}

function discard() {
  result.value = null
}
</script>

<style scoped>
.stage-generate {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--ds-surface-1);
  border-left: 1px solid var(--ds-border);
}
.sg-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px 9px;
  border-bottom: 1px solid var(--ds-border);
}
.sg-head > div { display: grid; gap: 2px; }
.sg-kicker { font-size: 9.5px; letter-spacing: .14em; color: var(--ds-text-muted); }
.sg-title { font-size: 13px; font-weight: 650; color: var(--ds-text-primary); }
.sg-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.sg-collapse {
  flex: none; min-width: 44px; height: 24px; padding: 0 8px;
  font-size: 10px; color: var(--ds-text-muted); cursor: pointer;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px;
}
.sg-collapse:hover { color: var(--ds-text-primary); border-color: var(--ds-interactive-line); }
.sg-context {
  display: flex; flex-wrap: wrap; gap: 4px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--ds-border);
}
.sg-context span {
  padding: 2px 6px; font-size: 10px; color: var(--ds-text-muted);
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px;
}
.sg-model { display: grid; gap: 4px; padding: 9px 12px; border-bottom: 1px solid var(--ds-border); }
.sg-model label { font-size: 9.5px; color: var(--ds-text-muted); }
.sg-model select {
  height: 28px; padding: 0 6px;
  font-family: inherit; font-size: 10.5px; color: var(--ds-text-secondary);
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px;
}
.sg-model small { font-size: 9.5px; color: var(--ds-text-muted); }
/* 登记了却不出现的原因：默认收成一行，点开逐条看，不占住面板高度。 */
.sg-excluded { display: grid; gap: 4px; margin-top: 2px; }
.sg-excluded-toggle {
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  width: 100%; min-height: 24px; padding: 2px 6px;
  font-family: inherit; font-size: 10.5px; text-align: left; cursor: pointer;
  color: var(--ds-text-secondary);
  background: transparent; border: 1px dashed var(--ds-border); border-radius: 5px;
}
.sg-excluded-toggle:hover { color: var(--ds-text-primary); border-color: var(--ds-interactive-line); }
.sg-excluded-mark { font-size: 10px; color: var(--ds-text-muted); }
.sg-excluded-list { display: grid; gap: 3px; margin: 0; padding: 0; list-style: none; }
.sg-excluded-list li {
  display: grid; gap: 1px; padding: 4px 6px;
  background: var(--ds-surface-2); border-radius: 4px;
}
.sg-excluded-list b { font-size: 10px; font-weight: 600; color: var(--ds-text-secondary); word-break: break-all; }
.sg-excluded-list small { font-size: 9.5px; line-height: 1.45; color: var(--ds-text-muted); }
.sg-section-title {
  margin: 0 0 5px; font-size: 9.5px; font-weight: 600; letter-spacing: .08em;
  color: var(--ds-text-muted); text-transform: uppercase;
}
.sg-actions { display: grid; gap: 7px; padding: 9px 12px; border-bottom: 1px solid var(--ds-border); }
.sg-scene { display: grid; gap: 3px; }
.sg-scene label { font-size: 9.5px; color: var(--ds-text-muted); }
.sg-scene select {
  height: 26px; padding: 0 6px;
  font-family: inherit; font-size: 10.5px; color: var(--ds-text-secondary);
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px;
}
.sg-buttons { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; }
.sg-buttons button {
  display: grid; gap: 2px; min-height: 46px; padding: 6px 7px;
  text-align: left; cursor: pointer;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px;
}
.sg-buttons button b { font-size: 11px; font-weight: 600; color: var(--ds-text-primary); }
.sg-buttons button small { font-size: 9px; line-height: 1.45; color: var(--ds-text-muted); }
.sg-buttons button:hover:not(:disabled) { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.sg-buttons button:disabled { cursor: not-allowed; opacity: .55; }
.sg-buttons button:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.sg-instruction { display: grid; gap: 3px; }
.sg-instruction span { font-size: 9.5px; color: var(--ds-text-muted); }
.sg-instruction input {
  height: 26px; padding: 0 7px; font: inherit; font-size: 10.5px;
  color: var(--ds-text-primary); background: var(--ds-surface-2);
  border: 1px solid var(--ds-border); border-radius: 5px;
}
.sg-instruction input:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.sg-empty { margin: 0; padding: 12px; font-size: 10.5px; line-height: 1.7; color: var(--ds-text-muted); }
.sg-scroll { flex: 1; min-height: 0; overflow: auto; overflow-x: hidden; display: flex; flex-direction: column; gap: 9px; padding: 10px 12px; }
.sg-idle { margin: 0; font-size: 10.5px; line-height: 1.7; color: var(--ds-text-muted); }
.sg-note { font-size: 9.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sg-cold { padding: 5px 7px; margin: 0; color: var(--ds-warning); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-left: 2px solid var(--ds-warning); border-radius: 4px; }
.sg-warn { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 0; font-size: 9.5px; line-height: 1.6; color: var(--ds-warning); }
.sg-warn button, .sg-running button, .sg-error-actions button {
  height: 22px; padding: 0 8px; font-size: 9.5px; cursor: pointer;
  color: var(--ds-text-secondary); background: var(--ds-surface-2);
  border: 1px solid var(--ds-border); border-radius: 4px;
}
.sg-running { display: grid; gap: 5px; padding: 9px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-interactive-line); border-radius: 7px; }
.sg-running b { font-size: 11px; color: var(--ds-text-primary); }
.sg-running small { font-size: 9.5px; line-height: 1.55; color: var(--ds-text-muted); }
.sg-running small.sg-running-resumed { color: var(--ds-text-secondary); }
.sg-running button { justify-self: start; }
.sg-error { display: grid; gap: 5px; padding: 9px 10px; background: var(--ds-danger-soft, var(--ds-surface-2)); border: 1px solid var(--ds-danger); border-radius: 7px; }
.sg-error b { font-size: 11px; color: var(--ds-danger); }
.sg-error p { margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-error small { font-size: 9.5px; line-height: 1.55; color: var(--ds-text-muted); }
.sg-error-actions { display: flex; flex-wrap: wrap; gap: 5px; }
.sg-result { display: grid; gap: 6px; padding: 9px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 7px; }
.sg-result > header { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; }
.sg-result > header b { font-size: 11.5px; color: var(--ds-text-primary); }
.sg-result > header span { padding: 1px 6px; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 9px; color: var(--ds-interactive); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sg-result > small { font-size: 9px; color: var(--ds-text-muted); }
.sg-result > small.sg-usage { color: var(--ds-text-secondary); }
.sg-warnings { display: grid; gap: 3px; margin: 0; padding-left: 14px; }
.sg-warnings li { font-size: 9px; line-height: 1.55; color: var(--ds-warning); }
.sg-blocks, .sg-scenes { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; }
.sg-blocks li { padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left-width: 2px; border-radius: 4px; }
.sg-blocks li.is-dialogue { border-left-color: var(--ds-interactive-line); }
.sg-blocks li.is-action { border-left-color: var(--ds-border); }
.sg-blocks li.is-parenthetical { border-left-color: var(--ds-warning); }
.sg-blocks li span { font-size: 8.5px; color: var(--ds-text-muted); }
.sg-blocks li p { margin: 1px 0 0; overflow-wrap: anywhere; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-scenes li { display: grid; gap: 1px; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-scenes li b { font-size: 10px; color: var(--ds-text-primary); }
.sg-scenes li small { font-size: 8.5px; color: var(--ds-text-muted); }
.sg-scenes li p { margin: 1px 0 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.sg-events { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.sg-events li { display: grid; grid-template-columns: 16px 1fr; gap: 6px; align-items: start; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-events li span { font-size: 9px; font-variant-numeric: tabular-nums; color: var(--ds-text-muted); }
.sg-events li p { margin: 0; overflow-wrap: anywhere; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-relations { display: grid; gap: 5px; }
.sg-relations article { display: grid; gap: 2px; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left: 2px solid var(--ds-interactive-line); border-radius: 4px; }
.sg-relations b { font-size: 10px; color: var(--ds-text-primary); }
.sg-relations small { font-size: 9px; color: var(--ds-text-muted); }
.sg-relations p { margin: 0; overflow-wrap: anywhere; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-plan { display: grid; gap: 5px; }
.sg-plan-head { padding: 5px 7px; font-size: 11px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-plan article { display: grid; gap: 2px; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left: 2px solid var(--ds-interactive-line); border-radius: 4px; }
.sg-plan small { font-size: 9px; color: var(--ds-text-muted); }
.sg-plan p { margin: 0; overflow-wrap: anywhere; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-scope { margin: 0; padding: 4px 7px; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-episodes { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.sg-episodes li { display: grid; gap: 1px; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left: 2px solid var(--ds-interactive-line); border-radius: 4px; }
.sg-episodes li header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px; }
.sg-episodes li b { font-size: 10px; color: var(--ds-text-primary); }
.sg-episodes li header small { padding: 0 4px; font-size: 8.5px; color: var(--ds-text-muted); background: var(--ds-surface-2); border-radius: 999px; }
.sg-episodes li p { margin: 1px 0 0; overflow-wrap: anywhere; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.sg-episodes li small { overflow-wrap: anywhere; font-size: 9px; line-height: 1.5; color: var(--ds-text-muted); }
.sg-outline { display: grid; gap: 4px; }
.sg-story { display: grid; gap: 5px; }
.sg-story article { display: grid; gap: 2px; padding: 5px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-left: 2px solid var(--ds-interactive-line); border-radius: 4px; }
.sg-story b { font-size: 10px; color: var(--ds-text-primary); }
.sg-story small { font-size: 9px; color: var(--ds-text-muted); }
.sg-story p { margin: 0; overflow-wrap: anywhere; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sg-outline p { margin: 0; font-size: 10.5px; line-height: 1.65; color: var(--ds-text-secondary); }
.sg-outline ol { display: grid; gap: 3px; margin: 0; padding-left: 16px; }
.sg-outline li { font-size: 9.5px; line-height: 1.55; color: var(--ds-text-muted); }
.sg-raw { max-height: 220px; margin: 0; overflow: auto; padding: 6px 7px; font-family: inherit; font-size: 10px; line-height: 1.6; color: var(--ds-text-secondary); white-space: pre-wrap; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-result-actions { display: flex; flex-wrap: wrap; gap: 5px; }
.sg-result-actions button { height: 24px; padding: 0 9px; font-size: 10px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sg-result-actions button.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; }
.sg-result-actions button.is-quiet { color: var(--ds-text-muted); }
.sg-result-actions button:disabled { cursor: not-allowed; opacity: .5; }
.sg-candidates { display: grid; gap: 5px; padding-top: 8px; border-top: 1px dashed var(--ds-border); }
.sg-candidates-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sg-candidates-tools { display: flex; flex: none; gap: 4px; }
.sg-candidates-action {
  flex: none; padding: 2px 6px; font: inherit; font-size: 10px; color: var(--ds-text-secondary);
  cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px;
}
.sg-candidates-action:hover:not(:disabled) { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sg-candidates-action:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.sg-candidates-action:disabled { cursor: not-allowed; opacity: .5; }
.sg-candidates-file { display: none; }
.sg-candidates-note { margin: 0; font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sg-candidates ul { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.sg-candidates li { background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.sg-candidate-head {
  display: grid; gap: 1px; width: 100%; min-height: 40px; padding: 6px 8px;
  text-align: left; cursor: pointer; background: transparent; border: 0; border-radius: 5px;
}
.sg-candidate-head b { font-size: 10.5px; color: var(--ds-text-primary); }
.sg-candidate-head small { font-size: 9px; color: var(--ds-text-muted); }
.sg-candidate-head:hover { background: var(--ds-interactive-soft); }
.sg-candidate-head:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: -1px; }
.sg-candidate-body { display: grid; gap: 5px; padding: 0 8px 8px; }
.sg-candidate-body pre {
  max-height: 180px; margin: 0; overflow: auto; padding: 6px 7px;
  font-family: inherit; font-size: 9.5px; line-height: 1.6; color: var(--ds-text-secondary);
  white-space: pre-wrap; overflow-wrap: anywhere;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px;
}
.sg-candidate-actions { display: flex; flex-wrap: wrap; gap: 5px; }
.sg-candidate-actions button {
  height: 24px; padding: 0 9px; font-size: 9.5px; color: var(--ds-text-secondary); cursor: pointer;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px;
}
.sg-candidate-actions button.is-quiet { color: var(--ds-text-muted); }
.sg-candidate-actions button:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
</style>



