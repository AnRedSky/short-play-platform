<template>
  <section class="rvb">
    <header class="rvb-head">
      <div>
        <b>审核工作区</b>
        <small>左侧选范围，中间定位正文，右侧处理问题</small>
      </div>
      <div class="rvb-actions">
        <div class="rvb-modes" role="group" aria-label="审核方式">
          <button type="button" :class="{ 'is-on': scope === '全剧' }" @click="scope = '全剧'">全剧审核</button>
          <button type="button" :class="{ 'is-on': scope === '单集' }" @click="switchToEpisode">单集审核</button>
        </div>
        <select v-if="scope === '单集'" :value="ep" aria-label="审核剧集" @change="pickEpisode($event)">
          <option v-for="no in episodeOptions" :key="no" :value="no">第 {{ no }} 集</option>
        </select>
        <button type="button" class="rvb-btn" @click="recheck">重新检查</button>
        <button
          type="button"
          class="rvb-btn is-primary"
          :disabled="saving || !canOpenSubmit"
          :title="roundGate.openBlockers.join('；') || '可以发起审核'"
          @click="openSubmit"
        >
          发起{{ scope === '全剧' ? '全剧' : '单集' }}审核
        </button>
      </div>
    </header>

    <!-- 页面级概览已在上方给出四张指标卡；这里只补本面板特有的范围与轮次，避免同屏八个等权卡片。 -->
    <div class="rvb-summary">
      <span>审核范围 <b>{{ scope === '全剧' ? `全 ${totalEpisodes} 集` : `第 ${ep} 集` }}</b>，覆盖 {{ scopeIssues.length }} 条问题</span>
      <span>严重待处理 <b :class="{ 'is-bad': severeOpen > 0 }">{{ severeOpen }} 条</b>，清零后才能提交</span>
      <span>已处理 <b>{{ handledCount }} 条</b>，含采纳建议修改</span>
      <span>
        审核轮次 <b>{{ rounds.length }} 轮</b>（后端 {{ reviews.length }} · 本机 {{ rounds.length }}），{{ rounds[0] ? `最新 ${roundLabel(rounds[0])}` : '尚未发起' }}
      </span>
    </div>

    <!-- 二十集逐集结论：一格格看状态，点格子直接切到该集，不用一集集翻。 -->
    <div class="rvb-track" role="group" aria-label="逐集审核进度">
      <div class="rvb-track-head">
        <span class="rvb-track-sum">{{ reviewTrackSummary(track) }}</span>
        <span class="rvb-track-next">{{ trackNote }}</span>
        <button v-if="track.next !== null" type="button" class="rvb-link" @click="jumpNextReview">
          去第 {{ track.next }} 集
        </button>
      </div>
      <div class="rvb-track-cells">
        <button
          v-for="cell in track.cells"
          :key="cell.no"
          type="button"
          :class="[`is-${cell.state}`, { 'is-on': cell.no === focusEp }]"
          :title="`第 ${cell.no} 集 · ${reviewStateLabel(cell.state)}`"
          :aria-label="`第 ${cell.no} 集，${reviewStateLabel(cell.state)}，点此切到该集`"
          @click="openEpisode(cell.no)"
        >
          {{ cell.no }}
        </button>
      </div>
    </div>

    <!-- 正文缺口直接用可见条摆出来：它只拦「通过」，不拦「退回」，所以不放在按钮的禁用原因里。 -->
    <div v-if="gapRows.length" class="rvb-gaps" role="status">
      <span>正文缺口</span>
      <b>{{ scope === '全剧' ? `${gapRows.length} 集待补` : '本集待补' }}</b>
      <em>{{ gapNote }}</em>
      <button v-if="firstGap" type="button" class="rvb-btn rvb-gap-jump" @click="emit('locate', { ep: firstGap.ep, scene: firstGap.sceneId, block: firstGap.blockId })">
        去补第 {{ firstGap.ep }} 集 第 {{ firstGap.no }} 场
      </button>
      <small>缺口只影响「通过」，可以先退回返工</small>
    </div>

    <div class="rvb-grid">
      <aside class="rvb-scope">
        <b>问题范围</b>
        <button
          v-for="layer in layerCounts"
          :key="layer.key"
          type="button"
          :class="{ 'is-on': layer.key === activeLayer }"
          @click="activeLayer = layer.key"
        >
          <span>{{ layer.key }}</span><em>{{ layer.count }}</em>
        </button>

        <b class="rvb-sub">剧集导航</b>
        <div class="rvb-episodes">
          <button
            v-for="row in episodeNav"
            :key="row.no"
            type="button"
            :class="{ 'is-on': row.no === focusEp, 'is-bad': row.severe > 0 }"
            @click="openEpisode(row.no)"
          >
            <span>第 {{ row.no }} 集</span>
            <em>{{ row.open }} 待处理 · {{ navState(row.no) }}</em>
          </button>
        </div>
      </aside>

      <div class="rvb-locate">
        <header>
          <b>正文定位</b>
          <small>{{ locateTitle }}</small>
        </header>
        <div v-if="locateScene" class="rvb-scene">
          <div class="rvb-scene-head">
            <b :class="{ 'is-warn': isUnfilled(locateScene.location) }">第 {{ locateScene.no }} 场 · {{ isUnfilled(locateScene.location) ? '地点待定' : locateScene.location }}</b>
            <span>{{ locateScene.space || '内外景待定' }} · {{ locateScene.time || '时间待定' }} · {{ locateScene.chars.join('、') || '人物待定' }}</span>
            <p>{{ locateScene.goal || '本场还没有场次目标' }}</p>
          </div>
          <ul class="rvb-blocks">
            <li
              v-for="block in locateScene.blocks"
              :key="block.id"
              :class="{ 'is-on': block.id === hitBlock }"
            >
              <span>{{ blockLabel(block.type) }}</span>
              <p>{{ block.text || '（空段落）' }}</p>
            </li>
            <li v-if="!locateScene.blocks.length" class="is-empty">本场还没有内容块</li>
          </ul>
          <footer>
            <span>问题命中：{{ selectedIssue?.scene === locateScene.id ? '本场' : '本集' }}</span>
            <button type="button" class="rvb-link" @click="locateInScript">在分集剧本中打开</button>
          </footer>
        </div>
        <div v-else class="rvb-empty">
          <b>该问题不落在具体场次</b>
          <p>{{ selectedIssue?.description || '选择右侧问题后，这里会显示对应的剧本正文位置。' }}</p>
          <button v-if="selectedIssue" type="button" class="rvb-link" @click="locateInScript">打开相关编辑区</button>
        </div>

        <div v-if="candidate" class="rvb-candidate">
          <header>
            <b>{{ candidate.title }}</b>
            <small>候选，未采用前不改动正文</small>
          </header>
          <div class="rvb-diff">
            <div v-for="line in candidate.diff" :key="line">{{ line }}</div>
          </div>
          <ul class="rvb-blocks is-preview">
            <li v-for="block in candidateBlocks" :key="block.id">
              <span>{{ blockLabel(block.type) }}</span>
              <p>{{ block.text }}</p>
            </li>
          </ul>
          <footer>
            <button type="button" class="rvb-btn" @click="candidate = null">放弃</button>
            <button type="button" class="rvb-btn" @click="regenerate">继续修改</button>
            <button type="button" class="rvb-btn is-primary" @click="acceptCandidate">采用并标记已处理</button>
          </footer>
        </div>
      </div>

      <aside class="rvb-issues">
        <header>
          <b>{{ visibleIssues.length }} 条问题</b>
          <small>{{ listFilter === '全部' ? '严重问题必须先处理' : listFilter === '待处理' ? '只看还没结论的' : '只看严重问题' }}</small>
        </header>
        <div class="rvb-filters">
          <button
            v-for="item in listFilters"
            :key="item"
            type="button"
            :class="{ 'is-on': item === listFilter }"
            @click="listFilter = item"
          >
            {{ item }}
          </button>
        </div>
        <div class="rvb-list">
          <button
            v-for="row in pagedIssues"
            :key="row.id"
            type="button"
            class="rvb-issue"
            :class="{ 'is-on': row.id === selectedIssue?.id, 'is-severe': row.level === '严重', 'is-done': row.handle !== '待处理' }"
            @click="selectIssue(row)"
          >
            <span class="rvb-level">{{ row.level }}</span>
            <span class="rvb-issue-main">
              <b>{{ row.title }}</b>
              <small>{{ row.position }}</small>
            </span>
            <span class="rvb-handle">{{ row.handle }}</span>
          </button>
          <p v-if="!visibleIssues.length" class="rvb-empty-text">该范围没有待审问题。</p>
          <button
            v-if="visibleIssues.length > pagedIssues.length"
            type="button"
            class="rvb-link rvb-more"
            @click="listLimit += 20"
          >
            还有 {{ visibleIssues.length - pagedIssues.length }} 条，展开继续处理
          </button>
        </div>

        <div v-if="selectedIssue" class="rvb-detail">
          <header>
            <span class="rvb-level">{{ selectedIssue.level }}</span>
            <em v-if="selectedIssue.manual">需人工处理</em>
            <small>{{ selectedIssue.layer }} · {{ selectedIssue.handle }}</small>
          </header>
          <b>{{ selectedIssue.title }}</b>
          <p>{{ selectedIssue.description }}</p>
          <div class="rvb-tip"><span>建议</span>{{ selectedIssue.suggestion }}</div>
          <div class="rvb-detail-actions">
            <button v-if="selectedIssue.fix && !selectedIssue.manual" type="button" class="rvb-btn is-primary" @click="adoptSuggestion">
              采纳建议
            </button>
            <button type="button" class="rvb-btn" @click="locateInScript">定位并修改</button>
            <button type="button" class="rvb-btn" @click="mark(selectedIssue.id, 'fixed')">标记已处理</button>
            <button type="button" class="rvb-btn" @click="mark(selectedIssue.id, 'ignored')">忽略</button>
            <button v-if="selectedIssue.handle !== '待处理'" type="button" class="rvb-link" @click="mark(selectedIssue.id, 'open')">恢复待处理</button>
          </div>
        </div>
      </aside>
    </div>

    <article class="rvb-rounds">
      <header>
        <b>审核记录</b>
        <small>每轮记录范围、结论与问题统计，退回后重新提交形成复审</small>
      </header>
      <div class="rvb-round-list">
        <article v-for="row in rounds" :key="row.id" :class="{ 'is-back': row.result === '退回' }">
          <span class="rvb-round-no">第 {{ row.round }} 轮</span>
          <span class="rvb-round-scope">{{ roundLabel(row) }}</span>
          <b>{{ row.result === '退回' ? '退回返工' : '审核通过' }}</b>
          <span class="rvb-round-stat">{{ row.total }} 问题 · 严重 {{ row.severe }} · 已处理 {{ row.handled }} · 忽略 {{ row.ignored }}</span>
          <small>{{ row.by }} · {{ row.at }} · {{ row.version || '无版本' }}</small>
          <p v-if="row.note">{{ row.note }}</p>
          <button v-if="row.result === '退回'" type="button" class="rvb-link" @click="recheck">按本轮意见重新检查</button>
        </article>
        <p v-if="!rounds.length" class="rvb-empty-text">还没有审核记录。处理完严重问题后发起第一轮审核。</p>
      </div>
    </article>

    <div v-if="submitOpen" class="rvb-mask" @click.self="submitOpen = false">
      <div ref="modalPanel" class="rvb-modal" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>发起{{ scope === '全剧' ? '全剧' : '单集' }}审核</b><button type="button" @click="submitOpen = false">×</button></header>
        <div class="rvb-modal-body">
          <p class="rvb-note">
            审核范围：{{ scope === '全剧' ? `全 ${totalEpisodes} 集` : `第 ${ep} 集` }}；本轮将记录 {{ scopeIssues.length }} 条问题，其中严重 {{ severeOpen }} 条。
          </p>
          <ul class="rvb-gate">
            <li v-for="check in roundGate.checks" :key="check.label" :class="{ 'is-ok': check.ok }">
              <span>{{ check.ok ? '✓' : '!' }}</span>
              <b>{{ check.label }}</b>
              <small>{{ check.note }}</small>
            </li>
          </ul>
          <label class="rvb-field">
            <span>审核结论</span>
            <select v-model="draft.result">
              <option value="通过">通过（进入定稿）</option>
              <option value="退回">退回返工</option>
            </select>
          </label>
          <label class="rvb-field">
            <span>{{ draft.result === '退回' ? '退回原因' : '审核说明' }}</span>
            <textarea v-model="draft.note" rows="3" :placeholder="draft.result === '退回' ? '写清需要返工的范围与原因' : '记录本轮审核依据，便于复审对照'" />
          </label>
          <p v-if="draft.result === '退回'" class="rvb-note">退回后会保留本轮记录，处理完成后可再次发起，形成复审。</p>
          <p v-else-if="!roundGate.ok" class="rvb-note is-warn">还有 {{ roundGate.blockers.length }} 项未满足，通过结论需要先补齐；也可以先退回返工。</p>
        </div>
        <footer>
          <button type="button" class="rvb-btn" @click="submitOpen = false">取消</button>
          <button type="button" class="rvb-btn is-primary" :disabled="saving || !canSubmitDraft" @click="submitRound">确认提交</button>
        </footer>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 剧本审核：全剧与单集分开、问题定位到场次与内容块、建议先出候选、审核记录与退回复审。 */
import { computed, ref, watch } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import { buildReviewIssues, openIssueCount, reviewedEpisodeSet, writtenEpisodeSet, type IssueLayer, type ReviewIssue } from '../review'
import { readStoryPlan } from '../domain/contracts'
import {
  buildFixCandidate,
  buildRound,
  issueInScope,
  nextRoundNo,
  readReviewRounds,
  roundScopeLabel,
  returnedEpisodeSet,
  scopeEpisodes,
  type FixCandidate,
  type ReviewRound,
  type ReviewResult,
  type ReviewScope,
} from '../domain/review-center'
import { docFromShots, readScriptDoc, serializeScriptDoc, type ScriptBlock, type ScriptScene } from '../domain/episode-script'
import { describeDocGaps, docFieldGaps, isUnfilled } from '../domain/unfilled'
import { reviewStateLabel, reviewTrack, reviewTrackSummary } from '../domain/review-track'

const props = defineProps<{
  content: ContentStore
  ep: number
  totalEpisodes: number
  characters: Row[]
  locations: Row[]
  shots: Row[]
  episodes: Row[]
  states: Row[]
  reviews: Row[]
  scriptVersion?: string
  saving?: boolean
  operator?: string
}>()

const emit = defineEmits<{
  (event: 'apply', payload: { scope: string; id?: string; source: 'manual' | 'auto'; values: Record<string, string> }): void
  (event: 'locate', payload: { ep: number; scene?: string; block?: string }): void
  (event: 'episode', ep: number): void
  (event: 'review', payload: { scope: ReviewScope; ep: number; result: ReviewResult; note: string; round: ReviewRound }): void
}>()

type LayerKey = '全部' | IssueLayer

const scope = ref<ReviewScope>('全剧')
const ep = ref(props.ep)
const activeLayer = ref<LayerKey>('全部')
const selectedIssueId = ref('')
const listFilter = ref<'全部' | '待处理' | '仅严重'>('全部')
const listFilters = ['全部', '待处理', '仅严重'] as const
const listLimit = ref(12)
const candidate = ref<FixCandidate | null>(null)
const submitOpen = ref(false)
const modalPanel = ref<HTMLElement | null>(null)

// 发起审核弹层：打开时焦点进入，Esc 关闭并回到触发按钮。
useModalFocus({
  open: submitOpen,
  panel: modalPanel,
  onClose: () => {
    submitOpen.value = false
  },
})
const draft = ref<{ result: ReviewResult; note: string }>({ result: '通过', note: '' })

watch(() => props.ep, (value) => {
  ep.value = value
})
watch(scope, () => {
  selectedIssueId.value = ''
  candidate.value = null
  listLimit.value = 12
})
watch([activeLayer, listFilter], () => {
  listLimit.value = 12
  selectedIssueId.value = ''
})

const allIssues = computed(() =>
  buildReviewIssues({
    content: props.content,
    episodes: props.episodes,
    shots: props.shots,
    states: props.states,
    reviews: props.reviews,
    characters: props.characters,
    totalEpisodes: props.totalEpisodes,
  }),
)
const reviewed = computed(() => reviewedEpisodeSet(props.reviews, props.totalEpisodes, props.content))
const written = computed(() => writtenEpisodeSet({ episodes: props.episodes, content: props.content }))
const scopeIssues = computed(() => allIssues.value.filter((row) => issueInScope(row, scope.value, ep.value)))
const visibleIssues = computed(() =>
  scopeIssues.value.filter((row) => {
    if (activeLayer.value !== '全部' && row.layer !== activeLayer.value) return false
    if (listFilter.value === '待处理') return row.handle === '待处理'
    if (listFilter.value === '仅严重') return row.level === '严重'
    return true
  }),
)
const pagedIssues = computed(() => visibleIssues.value.slice(0, listLimit.value))
const selectedIssue = computed<ReviewIssue | undefined>(() =>
  visibleIssues.value.find((row) => row.id === selectedIssueId.value) ?? visibleIssues.value[0],
)
const severeOpen = computed(() => openIssueCount(scopeIssues.value, '严重'))
const handledCount = computed(() => scopeIssues.value.filter((row) => row.handle === '已处理').length)
const rounds = computed(() => readReviewRounds(props.content))

const layerCounts = computed(() => {
  const layers: IssueLayer[] = ['故事', '人物', '分集', '场次', '内容质量']
  return [
    { key: '全部' as LayerKey, count: scopeIssues.value.length },
    ...layers.map((layer) => ({ key: layer as LayerKey, count: scopeIssues.value.filter((row) => row.layer === layer).length })),
  ]
})

const episodeOptions = computed(() => Array.from({ length: Math.max(1, props.totalEpisodes) }, (_, index) => index + 1))

// 正文缺口与写作区、定稿页同源：地点占位与没标说话人都算没写。只拦「通过」，退回不受影响——退回本身就是去补它。
const gapRows = computed(() =>
  (scope.value === '全剧' ? episodeOptions.value : [ep.value])
    .map((no) => ({ no, gaps: docFieldGaps(readScriptDoc(props.content, no), no) }))
    .filter((row) => row.gaps.items.length),
)
const gapNote = computed(() =>
  gapRows.value.length
    ? `${gapRows.value.slice(0, 2).map((row) => `第 ${row.no} 集 ${describeDocGaps(row.gaps)}`).join('；')}${gapRows.value.length > 2 ? ` 等 ${gapRows.value.length} 集` : ''}`
    : '各集场次地点与说话人都已写清',
)
/** 第一处缺口：直接跳到那一场，省去在审核页与正文之间来回找。 */
const firstGap = computed(() => gapRows.value[0]?.gaps.items[0])

/** 逐集审核结论：已通过、退回待改、待审、未写正文四种，二十集一眼看完，不用一集集点开。 */
const track = computed(() =>
  reviewTrack({
    total: props.totalEpisodes,
    written: written.value,
    passed: reviewed.value,
    returned: returnedEpisodeSet(rounds.value, props.totalEpisodes),
  }),
)
const trackNote = computed(() => {
  const next = track.value.next
  if (next === null) return track.value.returned.length ? '退回的集已全部改完' : '全部集已通过审核'
  const state = track.value.cells.find((cell) => cell.no === next)?.state
  return `下一待审：第 ${next} 集${state === 'returned' ? '（退回待改）' : ''}`
})

function jumpNextReview() {
  const next = track.value.next
  if (next !== null) openEpisode(next)
}

/** 剧集导航沿用逐集进度里的状态词，两处口径一致。 */
function navState(no: number): string {
  const cell = track.value.cells.find((row) => row.no === no)
  return cell ? reviewStateLabel(cell.state) : '未写正文'
}

const episodeNav = computed(() =>
  episodeOptions.value.map((no) => {
    const rows = allIssues.value.filter((row) => row.episode === no)
    return {
      no,
      open: rows.filter((row) => row.handle === '待处理').length,
      severe: rows.filter((row) => row.handle === '待处理' && row.level === '严重').length,
      reviewed: reviewed.value.includes(no),
    }
  }),
)
const focusEp = computed(() => (scope.value === '单集' ? ep.value : selectedIssue.value?.episode || props.ep))

const docOf = computed(() => {
  const no = selectedIssue.value?.episode || focusEp.value
  const stored = readScriptDoc(props.content, no)
  if (stored.scenes.length) return { ep: no, doc: stored }
  return { ep: no, doc: { scenes: docFromShots(props.shots.filter((row) => Number(row.ep) === no), props.locations), structureConfirmed: '' } }
})

/** 采纳建议修复完后问题本身会消失，用 pinned 记住刚才定位的场次，正文区域不跳到别处。 */
const pinnedScene = ref('')
const pinnedBlock = ref('')
const hitScene = computed(() => selectedIssue.value?.scene || pinnedScene.value)
const hitBlock = computed(() => selectedIssue.value?.block ?? pinnedBlock.value)

const locateScene = computed<ScriptScene | undefined>(() => {
  const rows = docOf.value.doc.scenes
  if (!rows.length) return undefined
  const id = hitScene.value
  const hit = id ? rows.find((scene) => scene.id === id) : undefined
  return hit ?? (selectedIssue.value?.episode ? rows[0] : undefined)
})
const locateTitle = computed(() => {
  if (!selectedIssue.value) return '选择问题后显示对应正文'
  if (selectedIssue.value.episode) return `第 ${selectedIssue.value.episode} 集 · ${selectedIssue.value.position}`
  return selectedIssue.value.position
})

const candidateBlocks = computed(() => {
  const rows = candidate.value?.doc.scenes ?? []
  const hit = selectedIssue.value?.scene ? rows.find((scene) => scene.id === selectedIssue.value?.scene) : rows[0]
  if (!hit) return []
  if (selectedIssue.value?.fix === 'sceneGoal') return hit.blocks
  return hit.blocks.slice(-3)
})

const roundGate = computed(() => {
  const story = readStoryPlan(props.content)
  const storyKeys: Array<keyof typeof story> = ['oneLine', 'synopsis', 'theme', 'background', 'mainline', 'conflict', 'ending']
  const storyFilled = storyKeys.filter((key) => String(story[key] ?? '').trim()).length
  const scopeWritten = scope.value === '全剧' ? written.value.length : written.value.includes(ep.value) ? 1 : 0
  const scopeTotal = scope.value === '全剧' ? props.totalEpisodes : 1
  const scenesReady = props.episodes
    .filter((row) => Number(row.no) === ep.value || scope.value === '全剧')
    .every((row) => Number(row.scenes ?? 0) > 0)
  const checks: Array<{ key: string; label: string; ok: boolean; note: string }> = [
    { key: 'story', label: '剧本结构完整', ok: storyFilled === storyKeys.length, note: `故事方案 ${storyFilled}/${storyKeys.length} 项` },
    { key: 'cast', label: '人物设定齐备', ok: props.characters.length >= 2, note: `${props.characters.length} 个核心人物` },
    { key: 'written', label: scope.value === '全剧' ? '全剧正文已完成' : '本集正文已完成', ok: scopeWritten >= scopeTotal, note: `${scopeWritten}/${scopeTotal} 集` },
    { key: 'scenes', label: '场次结构完整', ok: scenesReady, note: scenesReady ? '范围内每集都有场次' : '仍有集没有场次' },
  ]
  const severe = scopeIssues.value.filter((row) => row.handle === '待处理' && row.level === '严重').length
  const open = scopeIssues.value.filter((row) => row.handle === '待处理').length
  const passChecks = [
    ...checks,
    { key: 'gaps', label: scope.value === '全剧' ? '全剧正文缺口已补' : '本集正文缺口已补', ok: gapRows.value.length === 0, note: gapNote.value },
    { key: 'severe', label: '严重问题已处理', ok: severe === 0, note: severe ? `还有 ${severe} 条待处理` : '严重问题已清零' },
    { key: 'handled', label: '问题处理记录完整', ok: open === 0, note: open ? `还有 ${open} 条未留处理记录` : '所有问题都有结论' },
  ]
  const backOk = checks.every((check) => check.ok)
  return {
    checks: passChecks,
    ok: passChecks.every((check) => check.ok),
    backOk,
    // 打开弹层只受这四项限制；严重问题与缺口只影响「通过」，不该出现在「点不了」的原因里。
    openBlockers: checks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`),
    blockers: passChecks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`),
  }
})

/** 退回只需要范围与结构齐备，不再要求问题清零——退回本身就是处理问题的入口。 */
const canOpenSubmit = computed(() => roundGate.value.ok || roundGate.value.backOk)
const canSubmitDraft = computed(() =>
  draft.value.result === '退回' ? roundGate.value.backOk && Boolean(draft.value.note.trim()) : roundGate.value.ok,
)

function blockLabel(type: ScriptBlock['type']): string {
  const map: Record<string, string> = {
    action: '动作描述',
    dialogue: '人物对白',
    behavior: '人物行为',
    narration: '旁白',
    context: '情境说明',
    transition: '转场说明',
  }
  return map[type] ?? type
}

function roundLabel(row: ReviewRound): string {
  return `${roundScopeLabel(row)} · ${row.result}`
}

function switchToEpisode() {
  scope.value = '单集'
}

function pickEpisode(event: Event) {
  const value = Number((event.target as HTMLSelectElement).value)
  if (!value) return
  ep.value = value
  selectedIssueId.value = ''
  candidate.value = null
  emit('episode', value)
}

function openEpisode(no: number) {
  scope.value = '单集'
  ep.value = no
  selectedIssueId.value = ''
  candidate.value = null
  emit('episode', no)
}

function selectIssue(row: ReviewIssue) {
  selectedIssueId.value = row.id
  pinnedScene.value = row.scene ?? ''
  pinnedBlock.value = row.block ?? ''
  candidate.value = null
  if (scope.value === '全剧' && row.episode) ep.value = row.episode
}

function recheck() {
  selectedIssueId.value = ''
  candidate.value = null
  emit('apply', { scope: 'review.check', source: 'auto', values: { at: new Date().toLocaleString('zh-CN', { hour12: false }) } })
}

function mark(id: string, status: 'fixed' | 'ignored' | 'open') {
  emit('apply', {
    scope: 'review.issue',
    id,
    source: 'manual',
    values: {
      status,
      note: status === 'fixed' ? '已按建议处理并标记完成' : status === 'ignored' ? '用户确认本剧可忽略' : '重新进入待处理',
      at: new Date().toLocaleString('zh-CN', { hour12: false }),
    },
  })
}

function adoptSuggestion() {
  const row = selectedIssue.value
  if (!row) return
  const built = buildFixCandidate(row, docOf.value.doc)
  if (!built) return
  candidate.value = built
}

function regenerate() {
  const row = selectedIssue.value
  if (!row) return
  const built = buildFixCandidate({ ...row, suggestion: `${row.suggestion}（换一版写法）` }, docOf.value.doc)
  if (built) candidate.value = built
}

/** 采用候选：写入本集正文并同时标记问题已处理。 */
function acceptCandidate() {
  const row = selectedIssue.value
  const built = candidate.value
  if (!row || !built) return
  emit('apply', { scope: `script.${docOf.value.ep}`, source: 'manual', values: { doc: serializeScriptDoc(built.doc) } })
  mark(row.id, 'fixed')
  candidate.value = null
}

function locateInScript() {
  const row = selectedIssue.value
  emit('locate', { ep: row?.episode || focusEp.value, scene: row?.scene, block: row?.block })
}

function openSubmit() {
  if (!canOpenSubmit.value) return
  draft.value = {
    result: roundGate.value.ok ? '通过' : '退回',
    note: roundGate.value.ok
      ? `范围 ${scope.value === '全剧' ? `全 ${props.totalEpisodes} 集` : `第 ${ep.value} 集`}，问题 ${scopeIssues.value.length} 条，严重问题已清零。`
      : '',
  }
  submitOpen.value = true
}

function submitRound() {
  if (!canSubmitDraft.value) return
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  const round = buildRound({
    round: nextRoundNo(props.content),
    scope: scope.value,
    episodes: scopeEpisodes(scope.value, ep.value, props.totalEpisodes),
    result: draft.value.result,
    note: draft.value.note.trim(),
    by: props.operator || '当前用户',
    at,
    issues: scopeIssues.value,
    version: props.scriptVersion || '',
  })
  submitOpen.value = false
  emit('review', { scope: scope.value, ep: ep.value, result: draft.value.result, note: draft.value.note.trim(), round })
}
</script>

<style scoped>
.rvb { display: flex; flex-direction: column; gap: 9px; min-height: 0; }
.rvb-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.rvb-head > div:first-child { flex: 1 1 260px; min-width: 0; }
.rvb-head b { display: block; font-size: 13px; color: var(--ds-text-primary); }
.rvb-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.rvb-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.rvb-modes { display: flex; padding: 2px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.rvb-modes button { height: 22px; padding: 0 9px; font-size: 10.5px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; border-radius: 4px; }
.rvb-modes button.is-on { color: var(--ds-text-primary); background: var(--ds-surface-1); box-shadow: var(--shadow-1); }
.rvb-actions select { height: 26px; padding: 0 6px; font-size: 10.5px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.rvb-btn { height: 26px; padding: 0 10px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.rvb-btn:disabled { cursor: not-allowed; opacity: 0.5; }
.rvb-btn.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.rvb-link { padding: 0; font-size: 10px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 0; }
.rvb-summary { display: flex; flex-wrap: wrap; gap: 4px 16px; padding: 8px 12px; font-size: 11.5px; line-height: 1.65; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.rvb-summary b { font-size: 12px; color: var(--ds-text-primary); }
.rvb-summary b.is-bad { color: var(--ds-danger); }
.rvb-track { display: flex; flex-direction: column; gap: 6px; padding: 8px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.rvb-gaps { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; padding: 8px 12px; font-size: 11px; color: var(--ds-warn); background: var(--ds-warn-soft); border: 1px solid color-mix(in srgb, var(--ds-warn) 45%, transparent); border-radius: var(--radius-s); }
.rvb-gaps b { font-size: 11.5px; }
.rvb-gaps em { flex: 1 1 320px; min-width: 0; font-style: normal; line-height: 1.5; }
.rvb-gaps small { font-size: var(--text-2xs); color: var(--ds-text-muted); }
.rvb-gap-jump { height: 22px; padding: 0 9px; font-size: var(--text-2xs); color: var(--ds-warn); background: var(--ds-surface-1); border-color: color-mix(in srgb, var(--ds-warn) 45%, transparent); }
.rvb-gap-jump:hover { border-color: var(--ds-warn); }
.rvb-track-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; font-size: 11px; color: var(--ds-text-muted); }
.rvb-track-sum { color: var(--ds-text-secondary); }
.rvb-track-cells { display: flex; flex-wrap: wrap; gap: 3px; }
.rvb-track-cells button {
  min-width: 26px; padding: 3px 5px; font-size: 10.5px; font-variant-numeric: tabular-nums;
  color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-2);
  border: 1px solid var(--ds-border); border-radius: 4px;
}
.rvb-track-cells button:hover { border-color: var(--ds-border-strong); color: var(--ds-text-primary); }
.rvb-track-cells button.is-passed { color: var(--ds-success); background: color-mix(in srgb, var(--ds-success) 12%, transparent); border-color: color-mix(in srgb, var(--ds-success) 38%, transparent); }
.rvb-track-cells button.is-returned { color: var(--ds-warning); background: color-mix(in srgb, var(--ds-warning) 14%, transparent); border-color: color-mix(in srgb, var(--ds-warning) 42%, transparent); }
.rvb-track-cells button.is-waiting { color: var(--ds-text-secondary); }
.rvb-track-cells button.is-blank { color: var(--ds-text-muted); border-style: dashed; }
.rvb-track-cells button.is-on { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.rvb-track-cells button:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 1px; }
.rvb-grid { display: grid; grid-template-columns: 104px minmax(0, 1fr) minmax(228px, 0.86fr); gap: 8px; min-height: 0; }
.rvb-scope { display: flex; flex-direction: column; gap: 3px; padding: 7px 6px; overflow: auto; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.rvb-scope > b { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-scope .rvb-sub { margin-top: 6px; }
.rvb-scope > button { display: flex; align-items: center; justify-content: space-between; gap: 4px; padding: 4px 5px; font-size: 10px; color: var(--ds-text-secondary); text-align: left; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: 5px; }
.rvb-scope > button:hover { background: var(--ds-surface-2); }
.rvb-scope > button.is-on { color: var(--ds-text-primary); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.rvb-scope > button em { font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.rvb-episodes { display: flex; flex-direction: column; gap: 2px; max-height: 220px; overflow: auto; }
.rvb-episodes button { display: grid; gap: 1px; padding: 3px 4px; text-align: left; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: 4px; }
.rvb-episodes button:hover { background: var(--ds-surface-2); }
.rvb-episodes button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.rvb-episodes button span { font-size: 9.5px; color: var(--ds-text-secondary); }
.rvb-episodes button.is-bad span { color: var(--ds-danger); }
.rvb-episodes button em { font-size: 8.5px; font-style: normal; color: var(--ds-text-muted); }
.rvb-locate { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 9px 10px; overflow: auto; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.rvb-locate > header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
.rvb-locate > header b { font-size: 12px; color: var(--ds-text-primary); }
.rvb-locate > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-scene { display: flex; flex-direction: column; gap: 6px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.rvb-scene-head b { font-size: 11px; color: var(--ds-text-primary); }
.rvb-scene-head b.is-warn { color: var(--ds-warn); }
.rvb-scene-head span { display: block; margin-top: 1px; font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-scene-head p { margin: 4px 0 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.rvb-blocks { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; }
.rvb-blocks li { display: grid; grid-template-columns: 44px minmax(0, 1fr); gap: 5px; padding: 5px 6px; background: var(--ds-surface-1); border: 1px solid transparent; border-radius: 4px; }
.rvb-blocks li.is-on { border-color: var(--ds-danger); box-shadow: 0 0 0 1px var(--ds-danger-soft); }
.rvb-blocks li span { font-size: 9px; color: var(--ds-text-muted); }
.rvb-blocks li p { margin: 0; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-secondary); }
.rvb-blocks li.is-empty { display: block; font-size: 10px; color: var(--ds-text-muted); }
.rvb-scene footer { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.rvb-scene footer span { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-empty { display: flex; flex-direction: column; gap: 4px; padding: 14px; background: var(--ds-surface-2); border: 1px dashed var(--ds-border); border-radius: var(--radius-s); }
.rvb-empty b { font-size: 11px; color: var(--ds-text-secondary); }
.rvb-empty p { margin: 0; font-size: 10px; line-height: 1.6; color: var(--ds-text-muted); }
.rvb-candidate { display: flex; flex-direction: column; gap: 6px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.rvb-candidate > header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px; }
.rvb-candidate > header b { font-size: 11px; color: var(--ds-text-primary); }
.rvb-candidate > header small { font-size: 9.5px; color: var(--ds-warning); }
.rvb-diff { display: flex; flex-direction: column; gap: 2px; padding: 6px 7px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.rvb-diff div { font-size: 10px; line-height: 1.5; color: var(--ds-text-secondary); }
.rvb-blocks.is-preview { max-height: 150px; overflow: auto; }
.rvb-candidate footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.rvb-issues { display: flex; flex-direction: column; gap: 6px; min-width: 0; padding: 9px 10px; overflow: auto; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.rvb-issues > header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px; }
.rvb-issues > header b { font-size: 12px; color: var(--ds-text-primary); }
.rvb-issues > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-filters { display: flex; flex-wrap: wrap; gap: 3px; padding: 0 8px 6px; }
.rvb-filters button { height: 20px; padding: 0 7px; font-size: 9.5px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.rvb-filters button.is-on { color: var(--ds-text-primary); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.rvb-more { align-self: center; margin: 4px 0; font-size: 10px; }
.rvb-list { display: flex; flex-direction: column; gap: 4px; max-height: 300px; overflow: auto; }
.rvb-issue { display: grid; grid-template-columns: 30px minmax(0, 1fr) auto; gap: 6px; align-items: start; padding: 6px 7px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid transparent; border-radius: 5px; }
.rvb-issue:hover { border-color: var(--ds-border-strong); }
.rvb-issue.is-on { border-color: var(--ds-interactive); }
.rvb-issue.is-severe .rvb-level { color: var(--ds-danger); }
.rvb-issue.is-done { opacity: 0.62; }
.rvb-level { font-size: 9.5px; color: var(--ds-warning); }
.rvb-issue-main { display: grid; gap: 1px; min-width: 0; }
.rvb-issue-main b { font-size: 10.5px; color: var(--ds-text-primary); }
.rvb-issue-main small { font-size: 9px; color: var(--ds-text-muted); }
.rvb-handle { font-size: 9px; color: var(--ds-text-muted); }
.rvb-detail { display: flex; flex-direction: column; gap: 5px; padding-top: 7px; border-top: 1px solid var(--ds-border); }
.rvb-detail header { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.rvb-detail header em { padding: 1px 5px; font-size: 9px; font-style: normal; color: var(--ds-warning); background: var(--ds-warning-soft); border-radius: 999px; }
.rvb-detail header small { margin-left: auto; font-size: 9px; color: var(--ds-text-muted); }
.rvb-detail > b { font-size: 11.5px; color: var(--ds-text-primary); }
.rvb-detail > p { margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.rvb-tip { padding: 6px 7px; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); background: var(--ds-interactive-soft); border-radius: 4px; }
.rvb-tip span { margin-right: 5px; font-size: 9px; color: var(--ds-interactive); }
.rvb-detail-actions { display: flex; flex-wrap: wrap; gap: 5px; }
.rvb-detail-actions .rvb-btn { height: 24px; padding: 0 8px; font-size: 10px; }
.rvb-rounds { display: flex; flex-direction: column; gap: 6px; padding: 9px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.rvb-rounds > header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
.rvb-rounds > header b { font-size: 12px; color: var(--ds-text-primary); }
.rvb-rounds > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-round-list { display: flex; flex-direction: column; gap: 4px; max-height: 168px; overflow: auto; }
.rvb-round-list article { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; padding: 6px 8px; background: var(--ds-surface-2); border-left: 2px solid var(--ds-success); border-radius: 4px; }
.rvb-round-list article.is-back { border-left-color: var(--ds-danger); }
.rvb-round-no { font-size: 10px; color: var(--ds-text-muted); }
.rvb-round-scope { font-size: 10px; color: var(--ds-text-secondary); }
.rvb-round-list article b { font-size: 10.5px; color: var(--ds-success); }
.rvb-round-list article.is-back b { color: var(--ds-danger); }
.rvb-round-stat { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-round-list article small { margin-left: auto; font-size: 9px; color: var(--ds-text-muted); }
.rvb-round-list article p { flex: 1 0 100%; margin: 0; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.rvb-empty-text { margin: 0; padding: 12px; font-size: 10px; color: var(--ds-text-muted); text-align: center; }
.rvb-mask { position: fixed; inset: 0; z-index: 130; display: grid; place-items: center; padding: 24px; background: rgba(9, 13, 20, 0.36); backdrop-filter: blur(2px); }
.rvb-modal { display: flex; flex-direction: column; width: min(560px, 94vw); max-height: 86vh; overflow: hidden; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: var(--shadow-3); }
.rvb-modal header { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--ds-border); }
.rvb-modal header b { font-size: 14px; color: var(--ds-text-primary); }
.rvb-modal header button { width: 26px; height: 26px; font-size: 16px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; }
.rvb-modal-body { display: flex; flex-direction: column; gap: 9px; padding: 12px 14px; overflow: auto; }
.rvb-modal footer { display: flex; justify-content: flex-end; gap: 7px; padding: 10px 14px; border-top: 1px solid var(--ds-border); }
.rvb-note { margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); }
.rvb-note.is-warn { color: var(--ds-warning); }
.rvb-gate { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 8px 10px; list-style: none; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.rvb-gate li { display: grid; grid-template-columns: 12px 92px minmax(0, 1fr); gap: 6px; align-items: baseline; }
.rvb-gate li span { font-size: 10px; color: var(--ds-warning); }
.rvb-gate li.is-ok span { color: var(--ds-success); }
.rvb-gate li b { font-size: 10px; color: var(--ds-text-secondary); }
.rvb-gate li small { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-field { display: grid; gap: 3px; }
.rvb-field > span { font-size: 9.5px; color: var(--ds-text-muted); }
.rvb-field select, .rvb-field textarea { width: 100%; padding: 5px 7px; font-size: 10.5px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
@media (max-width: 1180px) {
  .rvb-grid { grid-template-columns: 144px minmax(0, 1fr); }
  .rvb-issues { grid-column: 1 / -1; }
  .rvb-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 980px) {
  .rvb-grid { grid-template-columns: minmax(0, 1fr); }
  .rvb-scope { max-height: 180px; }
}
</style>
