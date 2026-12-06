<template>
  <section class="epb" :class="{ 'is-modal-open': modal }">
    <aside class="epb-structure">
      <header class="epb-aside-head">
        <b>全剧结构</b>
        <small>七段推进与剧集承载</small>
      </header>
      <div class="epb-structure-list">
        <article v-for="item in structure" :key="item.key" class="epb-structure-item">
          <span class="epb-structure-no">{{ item.no }}</span>
          <div>
            <b>{{ item.label }}</b>
            <small>{{ item.note }}</small>
          </div>
          <em>{{ item.count }} 集</em>
        </article>
      </div>
      <div class="epb-aside-facts">
        <div><span>目标集数</span><b>{{ targetCount }} 集</b></div>
        <div><span>确认状态</span><b>{{ confirmed ? '已确认' : '待确认' }}</b></div>
        <div><span>时间线</span><b>{{ conflicts.length ? `${conflicts.length} 处待确认` : '未见冲突' }}</b></div>
        <div v-if="offStageNos.length"><span>阶段名</span><b class="is-warn">第 {{ offStageNos.join('、') }} 集不在七段内</b></div>
      </div>
      <button type="button" class="epb-link" @click="emit('select', 'task')">← 返回六区总览</button>
    </aside>

    <main class="epb-main">
      <article class="epb-card epb-head">
        <div>
          <div class="epb-title-row">
            <b>全剧分集规划</b>
            <span class="pill">{{ board.length }} 集</span>
            <span class="epb-state" :class="{ 'is-ok': confirmed }">{{ confirmed ? '分集大纲已确认' : '待确认分集大纲' }}</span>
          </div>
          <small>左侧是全剧结构，中央逐集调整；顺序、拆并集都只改规划与来源绑定，不改写已生产场次。</small>
        </div>
        <div class="epb-actions">
          <button type="button" class="epb-btn is-primary" :disabled="saving" @click="generateCandidate">按模板铺全剧骨架</button>
          <button type="button" class="epb-btn" @click="openCount">调整目标集数</button>
        </div>
        <div class="epb-progress">
          <div class="epb-progress-bar" role="progressbar" :aria-valuenow="progress.drafted" aria-valuemin="0" :aria-valuemax="progress.total" :aria-label="`集纲已排 ${progress.drafted} 集，共 ${progress.total} 集`">
            <i :style="{ width: `${progressPercent}%` }" aria-hidden="true"></i>
          </div>
          <p>
            已排初稿 <b>{{ progress.drafted }}</b> / {{ progress.total }} 集，八项齐备 <b>{{ progress.complete }}</b> 集
            <span v-if="progress.missingNos.length">· 未排：{{ missingText }}</span>
            <span v-else>· 全部集次已排初稿</span>
          </p>
          <p v-if="progress.gaps.length" class="epb-progress-gaps">
            缺项汇总：{{ progress.gaps.map((row) => `${row.label} ${row.count} 集`).join('、') }}
          </p>
        </div>
      </article>

      <article class="epb-card">
        <header class="epb-card-head">
          <div><b>逐集列表</b><small>拖动调整顺序；点选任意一集在下方编辑</small></div>
          <div class="epb-actions">
            <button type="button" class="epb-btn" :disabled="!active || board.length < 2 || saving" @click="openMerge">合并当前集与下一集</button>
            <button type="button" class="epb-btn" @click="scrollToEditor">编辑当前集</button>
          </div>
        </header>
        <div class="epb-episodes">
          <button
            v-for="(row, index) in board"
            :key="row.no"
            type="button"
            class="epb-episode"
            :class="{ 'is-on': row.no === active?.no, 'is-drag': dragIndex === index }"
            draggable="true"
            @click="pick(row.no)"
            @dragstart="startDrag(index, $event)"
            @dragover.prevent
            @drop="dropAt(index)"
            @dragend="dragIndex = -1"
          >
            <span class="epb-episode-no">{{ String(row.no).padStart(2, '0') }}</span>
            <b>{{ row.title || '未命名' }}</b>
            <small>{{ row.stage || '阶段待补' }}</small>
            <span class="epb-episode-state">{{ row.status || '待规划' }}</span>
            <i aria-hidden="true">⋮⋮</i>
          </button>
        </div>
      </article>

      <article v-if="active" ref="editor" class="epb-card epb-editor">
        <header class="epb-card-head">
          <div>
            <b>第 {{ active.no }} 集 · {{ active.title || '未命名' }}</b>
            <small>{{ active.stage || '阶段待补' }} · 来源场次 {{ active.sourceNos.length ? active.sourceNos.map((no) => `第 ${no} 集`).join('、') : '尚未绑定' }}</small>
          </div>
          <div class="epb-actions">
            <button type="button" class="epb-btn" :disabled="saving" @click="regenerateCurrent">重新生成本集</button>
            <button type="button" class="epb-btn" :disabled="saving" @click="openSplit">拆分本集</button>
            <button type="button" class="epb-btn is-primary" :disabled="!canEnterScript" :title="canEnterScript ? '' : '先确认分集大纲，才能进入分集剧本'" @click="emit('enter-script')">进入分集剧本</button>
          </div>
        </header>
        <div class="epb-form">
          <label class="epb-field is-wide"><span>集名</span><input :value="active.title" @change="saveField('title', $event)" /></label>
          <label class="epb-field is-wide"><span>剧情目标</span><textarea rows="2" :value="active.goal" @change="saveField('goal', $event)" /></label>
          <label class="epb-field is-wide"><span>核心冲突</span><textarea rows="2" :value="active.conflict" @change="saveField('conflict', $event)" /></label>
          <label class="epb-field is-wide"><span>关键事件</span><textarea rows="3" :value="active.events" @change="saveField('events', $event)" /></label>
          <label class="epb-field"><span>主要人物</span><input :value="active.characters" @change="saveField('characters', $event)" /></label>
          <label class="epb-field"><span>阶段</span><input :value="active.stage" @change="saveField('stage', $event)" /></label>
          <label class="epb-field is-wide"><span>人物发展</span><textarea rows="2" :value="active.development" @change="saveField('development', $event)" /></label>
          <label class="epb-field is-wide"><span>剧情推进结果</span><textarea rows="2" :value="active.result" @change="saveField('result', $event)" /></label>
          <label class="epb-field is-wide"><span>结尾悬念</span><textarea rows="2" :value="active.hook" @change="saveField('hook', $event)" /></label>
        </div>
        <div class="epb-story-events">
          <div class="epb-story-events-head">
            <b>故事方案里本集的事件</b>
            <span>{{ storyEventsHere.length }} 件</span>
          </div>
          <ul v-if="storyEventsHere.length">
            <li v-for="(item, index) in storyEventsHere" :key="index">{{ item }}</li>
          </ul>
          <p v-else>故事方案没有标到第 {{ active.no }} 集的事件；在关键事件页把事件标上本集后，这里会同步显示。</p>
        </div>
      </article>

      <article class="epb-card epb-confirm">
        <div class="epb-gate">
          <span v-for="check in gate.checks" :key="check.key" :class="{ 'is-ok': check.ok }">
            <button
              v-if="check.key === 'story' && !check.ok"
              type="button"
              class="epb-gate-go"
              :title="`去补故事方案：${check.note}`"
              @click="emit('select', 'story')"
            >! {{ check.label }} · {{ check.note }} → 去补</button>
            <template v-else>{{ check.ok ? '✓' : '!' }} {{ check.label }} · {{ check.note }}</template>
          </span>
        </div>
        <div class="epb-confirm-actions">
          <button type="button" class="epb-btn" :disabled="saving" @click="runCheck">要求检查</button>
          <button type="button" class="epb-btn is-primary" :disabled="saving || !gate.ok" :title="gate.blockers.join('；')" @click="openConfirm">
            {{ confirmed ? '重新确认分集规划' : '确认分集规划' }}
          </button>
        </div>
      </article>
    </main>

    <div v-if="modal === 'count'" class="epb-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="epb-modal" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>调整目标集数</b><button type="button" @click="modal = ''">×</button></header>
        <div class="epb-modal-body">
          <label class="epb-count-input"><span>目标集数</span><input v-model.number="draftCount" type="number" min="1" max="120" /></label>
          <p class="epb-note">{{ impact.title }}</p>
          <div class="epb-impact">
            <div><b>原安排</b><span v-for="row in impact.original" :key="row">{{ row }}</span></div>
            <div><b>新安排</b><span v-for="row in impact.next" :key="row">{{ row }}</span></div>
            <div><b>前后集影响</b><span v-for="row in impact.affected" :key="row">{{ row }}</span></div>
            <div><b>需重生成范围</b><span v-for="row in impact.regenerate" :key="row">{{ row }}</span></div>
          </div>
        </div>
        <footer>
          <button type="button" class="epb-btn" @click="modal = ''">返回修改</button>
          <button type="button" class="epb-btn is-primary" :disabled="draftCount < 1" @click="applyCount">确认重新规划</button>
        </footer>
      </div>
    </div>

    <div v-if="modal === 'candidate' && candidate" class="epb-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="epb-modal is-wide" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>全剧分集规划候选</b><button type="button" @click="modal = ''">×</button></header>
        <div class="epb-modal-body">
          <p class="epb-note">{{ candidate.generatedAt }} · {{ candidate.range }} · {{ candidate.items.length }} 集。应用候选后，原确认状态会失效，需要重新确认。</p>
          <p class="epb-note">这份骨架由本地模板按故事阶段铺开，没有调用模型：集名与目标是占位写法，需要真实内容请用右栏「生成分集大纲」。</p>
          <div class="epb-compare">
            <article v-for="row in candidate.items.slice(0, 10)" :key="row.no">
              <span>{{ String(row.no).padStart(2, '0') }}</span>
              <div>
                <b>{{ row.title }}</b>
                <small>{{ row.goal }}</small>
              </div>
              <em>{{ row.stage }}</em>
            </article>
          </div>
          <p v-if="candidate.items.length > 10" class="epb-more">其余 {{ candidate.items.length - 10 }} 集在应用后进入列表逐集检查。</p>
        </div>
        <footer>
          <button type="button" class="epb-btn" @click="modal = ''">取消</button>
          <button type="button" class="epb-btn" @click="generateCandidate">重新生成</button>
          <button type="button" class="epb-btn is-primary" @click="applyCandidate">应用候选</button>
        </footer>
      </div>
    </div>

    <div v-if="modal === 'change' && pending" class="epb-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="epb-modal" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>{{ pending.preview.title }}</b><button type="button" @click="modal = ''">×</button></header>
        <div class="epb-modal-body">
          <p v-if="pending.conflicts.length" class="epb-conflict">时间线冲突：{{ pending.conflicts.join('；') }}</p>
          <div class="epb-impact">
            <div><b>原始剧情安排</b><span v-for="row in pending.preview.original" :key="row">{{ row }}</span></div>
            <div><b>调整后的剧情安排</b><span v-for="row in pending.preview.next" :key="row">{{ row }}</span></div>
            <div><b>对前后集的影响</b><span v-for="row in pending.preview.affected" :key="row">{{ row }}</span></div>
            <div><b>需要重新生成</b><span v-for="row in pending.preview.regenerate" :key="row">{{ row }}</span></div>
          </div>
        </div>
        <footer>
          <button type="button" class="epb-btn" @click="modal = ''">返回修改</button>
          <button type="button" class="epb-btn is-primary" @click="applyPending">确认调整</button>
        </footer>
      </div>
    </div>

    <div v-if="modal === 'confirm'" class="epb-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="epb-modal is-wide" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>确认分集规划</b><button type="button" @click="modal = ''">×</button></header>
        <div class="epb-modal-body">
          <div class="epb-confirm-summary">
            <div><span>总集数</span><b>{{ board.length }} 集</b></div>
            <div><span>剧情节奏</span><b>{{ structure.filter((row) => row.count > 0).map((row) => row.label).join(' → ') }}</b></div>
            <div><span>结局安排</span><b>{{ board.at(-1)?.title || '未命名' }}</b></div>
            <div><span>检查结论</span><b>{{ gate.ok ? '全部通过' : '仍有阻断项' }}</b></div>
          </div>
          <div class="epb-confirm-list">
            <article v-for="row in board" :key="row.no">
              <span>{{ String(row.no).padStart(2, '0') }}</span>
              <div>
                <b>{{ row.title || '未命名' }}</b>
                <small>目标：{{ row.goal || '待补' }}</small>
                <small>事件：{{ row.events || '待补' }}</small>
                <small>收尾：{{ row.hook || '待补' }}</small>
              </div>
              <em>{{ row.stage }}</em>
            </article>
          </div>
          <p class="epb-note">确认后写为正式分集大纲版本，并开放分集剧本。后续修改会再次要求确认。</p>
        </div>
        <footer>
          <button type="button" class="epb-btn" @click="modal = ''">返回修改</button>
          <button type="button" class="epb-btn" @click="runCheck">要求检查</button>
          <button type="button" class="epb-btn" @click="modal = ''">暂不确认</button>
          <button type="button" class="epb-btn is-primary" :disabled="!gate.ok" @click="emit('confirm-plan')">确认全部分集</button>
        </footer>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 分集规划工作区：全剧结构、逐集列表、单集编辑与候选/拆并/确认弹窗。 */
import { computed, nextTick, ref, watch } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import { secondsOf } from '../helpers'
import { readStoryPlan } from '../domain/contracts'
import { storyEventsForEpisode } from '../domain/story-fields'
import type { GateResult } from '../domain/gates'
import {
  changePreview,
  episodePlanProgress,
  generateEpisodePlan,
  isStandardStage,
  mergePlan,
  readEpisodeBoard,
  readEpisodeCandidate,
  reorderPlan,
  resizeEpisodePlan,
  splitPlan,
  stageFor,
  timelineConflicts,
  type EpisodePlanItem,
  type PlanChangePreview,
} from '../domain/episode-plan'

const props = defineProps<{
  content: ContentStore
  project?: Row
  episodeRows: Row[]
  characters: Row[]
  ep: number
  saving: boolean
  /** 确认门禁由主页面统一算好：故事缺口与故事门禁同一口径，本组件不再自己拼兜底。 */
  gate: GateResult
}>()

const emit = defineEmits<{
  (event: 'select', step: string): void
  (event: 'episode', ep: number): void
  (event: 'apply', payload: { scope: string; id?: string; source: 'manual' | 'ai' | 'auto'; values: Record<string, string> }): void
  (event: 'confirm-plan'): void
  (event: 'enter-script'): void
}>()

const modal = ref<'count' | 'candidate' | 'change' | 'confirm' | ''>('')
const modalPanel = ref<HTMLElement | null>(null)

// 四个弹层互斥渲染，共用一份焦点管理：Esc 关闭、Tab 不跑到背景、关闭后归还焦点。
useModalFocus({
  open: computed(() => modal.value !== ''),
  panel: modalPanel,
  onClose: () => {
    modal.value = ''
  },
})
const draftCount = ref(1)
const dragIndex = ref(-1)
const editor = ref<HTMLElement | null>(null)
const pending = ref<{ items: EpisodePlanItem[]; preview: PlanChangePreview; conflicts: string[] } | null>(null)

const board = computed(() => readEpisodeBoard(props.content, props.episodeRows, Number(props.project?.episodes ?? 0)))
const targetCount = computed(() => Number(props.content['episode.board']?.targetCount ?? board.value.length))
const confirmed = computed(() => Boolean(props.content['episode.confirm']?.confirmed))
/** 生成候选只读正式故事方案，不再拿项目名或分集标题拼一份假的故事。 */
const story = computed(() => readStoryPlan(props.content))
const conflicts = computed(() => timelineConflicts(board.value))
const gate = computed(() => props.gate)
const canEnterScript = computed(() => confirmed.value)
const candidate = computed(() => readEpisodeCandidate(props.content))
const progress = computed(() => episodePlanProgress(board.value, targetCount.value))
const progressPercent = computed(() =>
  progress.value.total ? Math.min(100, Math.round((progress.value.drafted / progress.value.total) * 100)) : 0,
)
/** 未排集次最多列六个，再多就报数量，避免把一段话铺满整行。 */
const missingText = computed(() => {
  const nos = progress.value.missingNos
  if (!nos.length) return ''
  const head = nos.slice(0, 6).join('、')
  return nos.length > 6 ? `第 ${head} 集起，共 ${nos.length} 集` : `第 ${head} 集`
})
/** 故事方案里标到本集的事件，和本页的事件栏并排看，避免两处各写一套对不上。 */
const storyEventsHere = computed(() => storyEventsForEpisode(props.content.story?.events, active.value?.no ?? 0))
const impact = computed(() => changePreview(board.value, draftCount.value, secondsOf(props.project?.duration, 90)))
const active = computed(() => board.value.find((row) => row.no === props.ep) ?? board.value[0])

const structure = computed(() => {
  const defs = [
    { key: 'open', label: '故事开端', note: '日常与异常第一次出现' },
    { key: 'conflict', label: '主要矛盾形成', note: '双方目标正面冲突' },
    { key: 'relation', label: '人物关系发展', note: '合作与试探同时发生' },
    { key: 'escalate', label: '剧情冲突升级', note: '代价扩大，立场对撞' },
    { key: 'turn', label: '中段关键转折', note: '旧解释被推翻' },
    { key: 'climax', label: '故事高潮', note: '所有选择集中爆发' },
    { key: 'ending', label: '最终结局', note: '收束主线并回扣开场' },
  ]
  return defs.map((row, index) => {
    // 标准名用包含匹配（容忍「04 剧情冲突升级」这种前缀）；手写成七段之外的名字，
    // 按集号位置归入对应阶段，否则这一集在结构卡里会凭空消失。
    const list = board.value.filter((item) =>
      isStandardStage(item.stage)
        ? item.stage.includes(row.label)
        : stageFor(item.no, targetCount.value || board.value.length).label === row.label,
    )
    const first = list[0]?.no
    const last = list.at(-1)?.no
    return {
      ...row,
      no: String(index + 1).padStart(2, '0'),
      count: list.length,
      note: first ? `${row.note} · ${first === last ? `第 ${first} 集` : `第 ${first}–${last} 集`}` : row.note,
    }
  })
})
/** 阶段名不在七段内的集次：结构卡按集号兜底归位，侧栏仍点名提醒改回标准名。 */
const offStageNos = computed(() => board.value.filter((item) => !isStandardStage(item.stage)).map((item) => String(item.no)))

function pick(no: number) {
  emit('episode', no)
}

function saveField(key: keyof EpisodePlanItem, event: Event) {
  if (!active.value) return
  emit('apply', {
    scope: 'episode',
    id: String(active.value.no),
    source: 'manual',
    values: { [key]: String((event.target as HTMLInputElement | HTMLTextAreaElement).value) },
  })
}

function applyBoard(items: EpisodePlanItem[], target = items.length) {
  emit('apply', {
    scope: 'episode.board',
    source: 'manual',
    values: {
      items: JSON.stringify(items),
      targetCount: String(target),
      updatedAt: new Date().toLocaleString('zh-CN', { hour12: false }),
    },
  })
}

function generateCandidate() {
  const next = generateEpisodePlan({
    total: targetCount.value,
    story: story.value,
    titles: props.episodeRows.map((row) => String(row.title ?? '')),
    characters: props.characters.map((row) => String(row.name ?? '')),
    seeds: board.value,
  })
  emit('apply', {
    scope: 'episode.candidate',
    source: 'ai',
    values: {
      items: JSON.stringify(next),
      generatedAt: new Date().toLocaleString('zh-CN', { hour12: false }),
      range: '全剧',
      source: '本地模板骨架，未调用模型',
    },
  })
  modal.value = 'candidate'
}

function applyCandidate() {
  if (!candidate.value) return
  applyBoard(candidate.value.items, candidate.value.items.length)
  modal.value = ''
}

function regenerateCurrent() {
  if (!active.value) return
  const generated = generateEpisodePlan({
    total: board.value.length,
    story: story.value,
    titles: props.episodeRows.map((row) => String(row.title ?? '')),
    characters: props.characters.map((row) => String(row.name ?? '')),
    seeds: board.value,
  })[active.value.no - 1]
  if (!generated) return
  const next = board.value.map((row) => (row.no === active.value?.no ? { ...generated, sourceNos: row.sourceNos, status: '待确认' } : row))
  pending.value = {
    items: next,
    preview: {
      title: `重新生成第 ${active.value.no} 集`,
      original: [`第 ${active.value.no} 集《${active.value.title || '未命名'}》：${active.value.goal || '待补'}`],
      next: [`第 ${active.value.no} 集《${generated.title}》：${generated.goal}`],
      affected: ['本集剧情目标、关键事件与集尾悬念将被替换', '前后集衔接需要在确认后复核'],
      regenerate: [`第 ${active.value.no} 集大纲`],
    },
    conflicts: [],
  }
  modal.value = 'change'
}

function openCount() {
  draftCount.value = board.value.length
  modal.value = 'count'
}

function applyCount() {
  const generated = generateEpisodePlan({
    total: draftCount.value,
    story: story.value,
    titles: props.episodeRows.map((row) => String(row.title ?? '')),
    characters: props.characters.map((row) => String(row.name ?? '')),
    seeds: board.value,
  })
  const sized = resizeEpisodePlan(board.value, draftCount.value)
  const next = generated.map((row) => {
    const kept = board.value[row.no - 1]
    return kept?.title ? { ...row, ...kept, no: row.no, stage: kept.stage || row.stage } : row
  })
  applyBoard(next, draftCount.value)
  if (sized.removed > 0) {
    pending.value = null
  }
  modal.value = ''
}

function openSplit() {
  if (!active.value) return
  const result = splitPlan(board.value, active.value.no - 1)
  pending.value = { items: result.items, preview: result.preview, conflicts: timelineConflicts(result.items) }
  modal.value = 'change'
}

function openMerge() {
  if (!active.value) return
  const result = mergePlan(board.value, active.value.no - 1)
  if (!result.preview.original.length) return
  pending.value = { items: result.items, preview: result.preview, conflicts: timelineConflicts(result.items) }
  modal.value = 'change'
}

function applyPending() {
  if (!pending.value) return
  applyBoard(pending.value.items, pending.value.items.length)
  pending.value = null
  modal.value = ''
}

function startDrag(index: number, event: DragEvent) {
  dragIndex.value = index
  event.dataTransfer?.setData('text/plain', String(index))
}

function dropAt(index: number) {
  if (dragIndex.value < 0 || dragIndex.value === index) return
  const next = reorderPlan(board.value, dragIndex.value, index)
  const list = timelineConflicts(next)
  if (!list.length) {
    applyBoard(next, next.length)
    dragIndex.value = -1
    return
  }
  pending.value = {
    items: next,
    preview: {
      title: `调整集序：第 ${dragIndex.value + 1} 集移动到第 ${index + 1} 集`,
      original: [`原顺序：第 ${dragIndex.value + 1} 集在第 ${index + 1} 集之前`],
      next: [`新顺序：该集移动到第 ${index + 1} 位，后续集号顺延`],
      affected: list,
      regenerate: ['受影响区间的集尾悬念与承接句'],
    },
    conflicts: list,
  }
  modal.value = 'change'
  dragIndex.value = -1
}

function openConfirm() {
  if (!gate.value.ok) return
  modal.value = 'confirm'
}

function runCheck() {
  modal.value = 'confirm'
}

function scrollToEditor() {
  void nextTick(() => editor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

watch(confirmed, (value) => {
  if (value && modal.value === 'confirm') modal.value = ''
})
</script>

<style scoped>
.epb { display: grid; grid-template-columns: 224px minmax(0, 1fr); gap: 12px; align-items: start; min-width: 0; }
.epb-structure { position: sticky; top: 0; display: flex; flex-direction: column; gap: 8px; padding: 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.epb-aside-head { display: flex; flex-direction: column; gap: 2px; padding: 2px 4px 8px; border-bottom: 1px solid var(--ds-border); }
.epb-aside-head b { font-size: 13px; color: var(--ds-text-primary); }
.epb-aside-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.epb-structure-list { display: flex; flex-direction: column; gap: 5px; }
.epb-structure-item { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; gap: 5px; padding: 7px 6px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-structure-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); }
.epb-structure-item b { display: block; font-size: 11px; color: var(--ds-text-primary); }
.epb-structure-item small { display: block; margin-top: 2px; font-size: 9.5px; line-height: 1.45; color: var(--ds-text-muted); }
.epb-structure-item em { font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); white-space: nowrap; }
.epb-aside-facts { display: flex; flex-direction: column; gap: 4px; padding-top: 8px; border-top: 1px dashed var(--ds-border); }
.epb-aside-facts div { display: flex; justify-content: space-between; gap: 6px; font-size: 10.5px; color: var(--ds-text-muted); }
.epb-aside-facts b { font-weight: 600; color: var(--ds-text-primary); text-align: right; }
.epb-aside-facts b.is-warn { color: var(--ds-warning); font-weight: 600; }
.epb-link { padding: 7px 4px 0; font-size: 10.5px; color: var(--ds-text-muted); text-align: left; cursor: pointer; background: transparent; border: 0; border-top: 1px solid var(--ds-border); }
.epb-link:hover { color: var(--ds-interactive); }
.epb-main { display: flex; flex-direction: column; gap: var(--space-2); min-width: 0; }
.epb-card { display: flex; flex-direction: column; gap: 10px; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.epb-head { display: flex; flex-direction: row; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.epb-progress { flex-basis: 100%; display: grid; gap: 5px; padding-top: 8px; border-top: 1px solid var(--ds-border); }
.epb-progress-bar { height: 4px; overflow: hidden; background: var(--ds-surface-2); border-radius: 999px; }
.epb-progress-bar i { display: block; height: 100%; background: var(--ds-interactive); border-radius: 999px; transition: width .2s ease; }
.epb-progress p { margin: 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.epb-progress p b { font-variant-numeric: tabular-nums; color: var(--ds-text-primary); }
.epb-progress-gaps { color: var(--ds-warning); }
@media (prefers-reduced-motion: reduce) {
  .epb-progress-bar i { transition: none; }
}
.epb-title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.epb-title-row b { font-size: 15px; color: var(--ds-text-primary); }
.epb-head small, .epb-card-head small { display: block; margin-top: 3px; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-muted); }
.epb-state { padding: 2px 7px; font-size: 10px; color: var(--ds-warning); background: var(--ds-warning-soft); border: 1px solid var(--ds-warning-line, var(--ds-border)); border-radius: 999px; }
.epb-state.is-ok { color: var(--ds-success); background: var(--ds-success-soft); border-color: var(--ds-success-line, var(--ds-border)); }
.epb-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.epb-btn { padding: 5px 9px; font-size: 11px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-btn:hover:not(:disabled) { border-color: var(--ds-interactive-line); }
.epb-btn.is-primary { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.epb-btn:disabled { cursor: not-allowed; opacity: 0.55; }
.epb-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.epb-card-head b { font-size: 12.5px; color: var(--ds-text-primary); }
.epb-episodes { display: grid; grid-template-columns: repeat(auto-fill, minmax(142px, 1fr)); gap: 7px; max-height: 360px; padding: 2px; overflow: auto; }
.epb-episode { position: relative; display: flex; flex-direction: column; gap: 3px; min-height: 76px; padding: 8px 24px 8px 9px; text-align: left; cursor: grab; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-episode:hover, .epb-episode.is-on { background: var(--ds-surface-3); border-color: var(--ds-interactive-line); }
.epb-episode.is-drag { opacity: 0.5; }
.epb-episode-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); }
.epb-episode b { display: block; overflow: hidden; font-size: 11.5px; color: var(--ds-text-primary); text-overflow: ellipsis; white-space: nowrap; }
.epb-episode small { display: block; overflow: hidden; font-size: 9.5px; color: var(--ds-text-muted); text-overflow: ellipsis; white-space: nowrap; }
.epb-episode-state { display: inline-block; margin-top: 2px; font-size: 9.5px; color: var(--ds-info); }
.epb-episode i { position: absolute; top: 6px; right: 7px; font-size: 11px; font-style: normal; color: var(--ds-text-muted); }
.epb-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 10px; }
.epb-field { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.epb-field.is-wide { grid-column: 1 / -1; }
.epb-field span { font-size: 10px; color: var(--ds-text-muted); }
.epb-field input, .epb-field textarea { width: 100%; padding: 6px 8px; font-size: 11.5px; line-height: 1.55; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); resize: vertical; }
.epb-field input:focus, .epb-field textarea:focus { outline: none; border-color: var(--ds-interactive-line); }
.epb-story-events { display: flex; flex-direction: column; gap: 6px; padding: 8px 10px; background: var(--ds-surface-1); border: 1px dashed var(--ds-border); border-radius: var(--radius-m); }
.epb-story-events-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.epb-story-events-head b { font-size: 11px; color: var(--ds-text-primary); }
.epb-story-events-head span { font-size: 10px; color: var(--ds-text-muted); }
.epb-story-events ul { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; }
.epb-story-events li { font-size: 11px; line-height: 1.5; color: var(--ds-text-secondary); }
.epb-story-events li::before { margin-right: 6px; color: var(--ds-interactive); content: '·'; }
.epb-story-events p { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.epb-confirm { gap: 8px; }
.epb-gate { display: flex; flex-wrap: wrap; gap: 5px 10px; }
.epb-gate span { font-size: 10px; line-height: 1.5; color: var(--ds-warning); }
.epb-gate span.is-ok { color: var(--ds-success); }
.epb-gate-go { display: inline-flex; align-items: center; min-height: 24px; padding: 0 8px; font-size: 10.5px; line-height: 1.4; color: var(--ds-warning); background: transparent; border: 1px dashed var(--ds-warning-line, var(--ds-warning)); border-radius: var(--radius-s); cursor: pointer; }
.epb-gate-go:hover { background: var(--ds-warning-soft, transparent); }
.epb-gate-go:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; }
.epb-confirm-actions { display: flex; justify-content: flex-end; gap: 6px; }
.epb-mask { position: fixed; inset: 0; z-index: 120; display: grid; place-items: center; padding: 24px; background: rgba(13, 18, 28, 0.45); backdrop-filter: blur(2px); }
.epb-modal { display: flex; flex-direction: column; width: min(620px, 94vw); max-height: min(760px, 88vh); overflow: hidden; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: var(--shadow-3); }
.epb-modal.is-wide { width: min(780px, 94vw); }
.epb-modal header { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--ds-border); }
.epb-modal header b { font-size: 14px; color: var(--ds-text-primary); }
.epb-modal header button { width: 26px; height: 26px; font-size: 16px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; }
.epb-modal-body { display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; overflow: auto; }
.epb-modal footer { display: flex; justify-content: flex-end; gap: 7px; padding: 10px 14px; border-top: 1px solid var(--ds-border); }
.epb-count-input { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--ds-text-muted); }
.epb-count-input input { width: 92px; padding: 6px 8px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-note { margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); }
.epb-impact { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.epb-impact > div { display: flex; flex-direction: column; gap: 3px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-impact b { font-size: 10.5px; color: var(--ds-text-primary); }
.epb-impact span { font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.epb-conflict { margin: 0; padding: 7px 9px; font-size: 10.5px; line-height: 1.55; color: var(--ds-danger); background: var(--ds-danger-soft); border: 1px solid var(--ds-danger-line, var(--ds-border)); border-radius: var(--radius-s); }
.epb-compare { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.epb-compare article { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; gap: 5px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-compare article > span { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); }
.epb-compare b { display: block; font-size: 11px; color: var(--ds-text-primary); }
.epb-compare small { display: block; margin-top: 2px; font-size: 9.5px; line-height: 1.45; color: var(--ds-text-muted); }
.epb-compare em { align-self: start; font-size: 9px; font-style: normal; color: var(--ds-text-muted); white-space: nowrap; }
.epb-more { margin: 0; font-size: 10px; color: var(--ds-text-muted); }
.epb-confirm-summary { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.epb-confirm-summary div { display: flex; justify-content: space-between; gap: 8px; padding: 7px 9px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-confirm-summary span { font-size: 10px; color: var(--ds-text-muted); }
.epb-confirm-summary b { overflow: hidden; font-size: 10.5px; color: var(--ds-text-primary); text-align: right; text-overflow: ellipsis; white-space: nowrap; }
.epb-confirm-list { display: flex; flex-direction: column; gap: 6px; max-height: 330px; padding-right: 4px; overflow: auto; }
.epb-confirm-list article { display: grid; grid-template-columns: 24px minmax(0, 1fr) auto; gap: 6px; padding: 7px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.epb-confirm-list article > span { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); }
.epb-confirm-list b { display: block; font-size: 11px; color: var(--ds-text-primary); }
.epb-confirm-list small { display: block; margin-top: 2px; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.epb-confirm-list em { align-self: start; font-size: 9px; font-style: normal; color: var(--ds-text-muted); white-space: nowrap; }

@media (max-width: 1100px) {
  .epb { grid-template-columns: minmax(0, 1fr); }
  .epb-structure { position: static; }
  .epb-structure-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .epb-aside-facts { display: none; }
}
@media (max-width: 760px) {
  .epb-structure-list, .epb-compare, .epb-impact, .epb-confirm-summary { grid-template-columns: minmax(0, 1fr); }
  .epb-form { grid-template-columns: minmax(0, 1fr); }
  .epb-field.is-wide { grid-column: auto; }
  .epb-head { flex-direction: column; }
  .epb-mask { padding: 10px; }
}
</style>
