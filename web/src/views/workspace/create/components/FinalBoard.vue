<template>
  <section class="fin">
    <header class="fin-head">
      <div>
        <b>{{ script ? scriptVersionText(script.version) : '未建立版本' }} · {{ scriptStatusLabel(script, Boolean(finalConfirmedAt)) }}</b>
        <small>{{ finalConfirmedAt ? `已定稿 ${finalConfirmedAt}` : script?.note || '确认定稿后生成正式版本，锁定为下游唯一基准。' }}</small>
      </div>
      <div class="fin-actions">
        <button type="button" class="fin-btn" @click="emit('version-save', { name: '手动版本', reason: '定稿页主动保存' })">保存当前版本</button>
        <button type="button" class="fin-btn is-primary" :disabled="saving || !finalReady" :title="finalBlockers.join('；')" @click="openFinal">确认定稿</button>
      </div>
    </header>

    <p v-if="drift.at" class="fin-drift">
      定稿后第 {{ drift.ep || '—' }} 集正文在 {{ drift.at }} 改过，当前内容已不是定稿快照；请生成新版本并重新审核。
      <button type="button" class="fin-link" @click="emit('version-save', { name: '定稿后修改版本', reason: `第 ${drift.ep || '—'} 集在定稿后修改` })">生成新版本</button>
    </p>

    <div class="fin-kpis">
      <article><small>集数</small><b>{{ summary.episodes }}<em>集</em></b><span>{{ written.length }} 集有正文</span></article>
      <article>
        <small>场次 / 内容块</small>
        <b>{{ summary.scenes }}<em>场</em></b>
        <span>按分镜整理 · {{ summary.blocks }} 段 · {{ summary.lines }} 段台词</span>
      </article>
      <article><small>审核覆盖</small><b>{{ summary.reviewed }}<em>/{{ totalEpisodes }}</em></b><span>有效通过轮次</span></article>
      <article><small>未处理问题</small><b :class="{ 'is-bad': severeOpen > 0 }">{{ openCount }}<em>条</em></b><span>其中严重 {{ severeOpen }} 条</span></article>
    </div>

    <div class="fin-grid">
      <article class="fin-card">
        <header><b>全剧预览</b><small>按集折叠场次，只读</small></header>
        <div class="fin-preview">
          <button
            v-for="row in previewRows"
            :key="row.ep"
            type="button"
            :class="{ 'is-on': row.ep === openEp, 'is-todo': row.scenes === 0 }"
            @click="openEp = openEp === row.ep ? 0 : row.ep"
          >
            <span>第 {{ row.ep }} 集</span>
            <em>{{ row.scenes ? `${row.scenes} 场 · ${row.blocks} 段` : '待补正文' }}</em>
          </button>
        </div>
        <div v-if="openEp" class="fin-scenes">
          <div v-for="scene in openScenes" :key="scene.id" class="fin-scene">
            <b>第 {{ scene.no }} 场 · {{ scene.location || '地点待定' }}</b>
            <small>{{ scene.space || '内外景待定' }} · {{ scene.time || '时间待定' }} · {{ scene.chars.join('、') || '人物待定' }}</small>
            <p>{{ scene.goal || '本场没有场次目标' }}</p>
            <ul>
              <li v-for="block in scene.blocks" :key="block.id"><span>{{ blockLabel(block.type) }}</span>{{ block.text || '（空段落）' }}</li>
            </ul>
          </div>
          <p v-if="!openScenes.length" class="fin-empty">该集还没有正文。</p>
        </div>
      </article>

      <article class="fin-card">
        <header><b>定稿前检查</b><small>本页确认定稿的操作条件 · {{ passedChecks }}/{{ finalChecks.length }} 项通过</small></header>
        <ul class="fin-checks">
          <li v-for="check in finalChecks" :key="check.key" :class="{ 'is-ok': check.ok }">
            <span>{{ check.ok ? '✓' : '!' }}</span>
            <b>{{ check.label }}</b>
            <button
              v-if="!check.ok && check.target"
              type="button"
              class="fin-go"
              :aria-label="`去处理：${check.label}`"
              @click="emit('check-go', check.target)"
            >
              去处理
            </button>
            <small>{{ check.note }}</small>
          </li>
        </ul>
        <div class="fin-issues">
          <header>
            <b>未处理问题</b>
            <!-- 这里只列前 5 条：条数更多时给一条去审核页看全量的路，别让人以为问题只有这些。 -->
            <button
              v-if="openIssues.length > 5"
              type="button"
              class="fin-link"
              @click="emit('check-go', { kind: 'step', step: 'review' })"
            >
              查看全部 {{ openIssues.length }} 条
            </button>
            <small v-else>{{ openIssues.length }} 条</small>
          </header>
          <ul>
            <li v-for="row in openIssues.slice(0, 5)" :key="row.id">
              <span class="fin-level" :class="{ 'is-severe': row.level === '严重' }">{{ row.level }}</span>
              <b>{{ row.title }}</b>
              <button
                v-if="issueTarget(row)"
                type="button"
                class="fin-go"
                :aria-label="`去处理：${row.title}`"
                @click="goIssue(row)"
              >
                去处理
              </button>
              <small>{{ row.position }}</small>
            </li>
            <li v-if="!openIssues.length" class="fin-empty">没有未处理问题，可以进入定稿。</li>
          </ul>
          <small v-if="openIssues.length > 5" class="fin-issues-more">
            这里只列前 5 条，其余 {{ openIssues.length - 5 }} 条在剧本审核页逐条处理
          </small>
        </div>
      </article>

      <article class="fin-card">
        <header>
          <b>版本与定稿记录</b>
          <small v-if="versions.length">{{ versions.length }} 个版本 · {{ records.length }} 次定稿</small>
          <small v-else>{{ records.length }} 次定稿 · 本机没有版本快照</small>
        </header>
        <div class="fin-records">
          <div v-for="row in records" :key="row.id">
            <b>定稿 · {{ row.version }}</b>
            <small>{{ row.at }} · {{ row.by }}</small>
            <p>{{ row.episodes }} 集 · {{ row.scenes }} 场 · 审核 {{ row.reviewed }} 集 · 严重 {{ row.severe }} 条</p>
            <p v-if="row.note">{{ row.note }}</p>
          </div>
          <p v-if="!records.length" class="fin-empty">还没有定稿记录，确认定稿后在这里留档。</p>
        </div>
        <div class="fin-versions">
          <div v-for="row in versions.slice(0, 3)" :key="row.id">
            <b>{{ row.name }}</b>
            <small>{{ row.at }} · {{ row.by }}</small>
            <button type="button" class="fin-link" @click="openCompare(row.id)">对比</button>
            <button type="button" class="fin-link" @click="emit('version-restore', row.id)">恢复</button>
          </div>
          <p v-if="!versions.length && records.length" class="fin-empty">版本快照只保存在做过定稿的这台设备；换设备后仍能看到定稿记录，逐句对比与恢复需回原设备。</p>
        </div>
      </article>
    </div>

    <article class="fin-card">
      <header>
        <div>
          <b>生产需求交接</b><small>六类需求按锁定剧本提取，可改描述、补说明，确认后交给资产生产；这一项单独判，不影响六区里的剧本定稿</small>
          <small v-if="handoffSummary" class="fin-snap">快照 {{ handoffSnapshot?.version }}：{{ handoffSummary }}</small>
        </div>
        <div class="fin-acts">
          <span v-if="handoffAt" class="fin-tag">已交接 {{ handoffAt }}</span>
          <button
            type="button"
            class="fin-btn"
            :disabled="!canExport"
            :title="canExport ? '把六类需求导出为交接清单文件' : '还没有可导出的生产需求'"
            @click="exportHandoff"
          >
            导出交接清单
          </button>
          <button type="button" class="fin-btn is-primary" :disabled="saving || !handoffGate.ok" :title="handoffBlockers.join('；')" @click="openHandoff">{{ handoffAt ? '重新确认交接' : '确认交接' }}</button>
        </div>
        <span class="fin-export-msg" role="status">{{ exportMsg }}</span>
      </header>
      <p v-if="!handoffGate.ok && handoffBlockers.length" class="fin-block">
        <b>还不能交接</b>
        <span>{{ handoffBlockers.join('；') }}</span>
      </p>
      <p v-if="handoffChanges.changed" class="fin-drift">
        <b>已交接，但需求已变</b>
        <span>{{ handoffChanges.reasons.join('；') }}——请核对后重新确认交接，下游按新快照排期。</span>
      </p>
      <div class="fin-tabs">
        <button
          v-for="group in needGroups"
          :key="group.key"
          type="button"
          :class="{ 'is-on': group.key === activeNeed, 'is-gap': gapOf(group.key).empty }"
          @click="activeNeed = group.key"
        >
          {{ group.key }}<em>{{ group.items.length }}</em>
        </button>
      </div>
      <div class="fin-need-head">
        <p class="fin-need-note">{{ activeGroup?.note }}<span v-if="gapOf(activeNeed).missing"> · 还有 {{ gapOf(activeNeed).missing }} 项字段待补</span></p>
        <!-- 字段在定稿页只能看不能改：给一条回档案页的路，别让人对着「待补」猜去哪。 -->
        <button v-if="activeArchive && activeMissing" type="button" class="fin-go" @click="emit('need-go', activeNeed)">
          {{ archiveLabel }}
        </button>
      </div>
      <!-- 待补落在哪几场：点一下直接跳到那一集那一场，不用回正文里一集集翻。 -->
      <div v-if="activeGroup?.gaps?.length" class="fin-gaps">
        <b>待补位置</b>
        <button
          v-for="spot in activeGroup.gaps.slice(0, 6)"
          :key="`${spot.ep}-${spot.sceneId}-${spot.blockId ?? ''}`"
          type="button"
          class="fin-gap"
          @click="emit('locate', { ep: spot.ep, scene: spot.sceneId, block: spot.blockId })"
        >
          E{{ String(spot.ep).padStart(2, '0') }} 第 {{ spot.no }} 场 · {{ spot.label }}
        </button>
        <small v-if="activeGroup.gaps.length > 6">另有 {{ activeGroup.gaps.length - 6 }} 处，补完上一批会继续列出</small>
      </div>
      <div class="fin-needs">
        <div v-for="item in activeGroup?.items ?? []" :key="item.id" class="fin-need">
          <header><b>{{ item.name }}</b><small>{{ item.desc || item.subtitle }}</small></header>
          <input
            class="fin-desc"
            type="text"
            :value="item.desc"
            :placeholder="`改写需求描述：${item.subtitle}`"
            @change="emit('need-save', { id: item.id, values: { desc: ($event.target as HTMLInputElement).value } })"
          />
          <dl>
            <div v-for="row in item.fields" :key="row.key" :class="{ 'is-gap': row.value === '待补' }">
              <dt>{{ row.label }}</dt><dd>{{ row.value }}</dd>
            </div>
          </dl>
          <label class="fin-note">
            <span>补充说明</span>
            <textarea
              rows="2"
              :value="item.note"
              placeholder="补充下游需要知道的细节：材质、状态、参考画面"
              @change="emit('need-save', { id: item.id, values: { note: ($event.target as HTMLTextAreaElement).value } })"
            />
          </label>
        </div>
        <p v-if="!activeGroup?.items.length" class="fin-empty">这一类还没有提取到需求，先在剧本与档案里补齐对应信息。</p>
      </div>
    </article>

    <div v-if="finalOpen" class="fin-mask" @click.self="finalOpen = false">
      <div ref="modalPanel" class="fin-modal" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>确认剧本定稿</b><button type="button" @click="finalOpen = false">×</button></header>
        <div class="fin-modal-body">
          <dl class="fin-facts">
            <div><dt>当前版本</dt><dd>{{ script?.version || '未建立版本' }}</dd></div>
            <div><dt>总集数</dt><dd>{{ summary.episodes }} 集</dd></div>
            <div><dt>总场次数</dt><dd>{{ summary.scenes }} 场</dd></div>
            <div><dt>审核结果</dt><dd>{{ summary.reviewed }}/{{ totalEpisodes }} 集通过</dd></div>
            <div><dt>未处理问题</dt><dd>{{ openCount }} 条（严重 {{ severeOpen }} 条）</dd></div>
            <div><dt>定稿时间</dt><dd>{{ recordAt }}</dd></div>
          </dl>
          <section class="fin-next">
            <b>定稿后的后续生产</b>
            <ul>
              <li>锁定当前内容快照，下游只读引用，不再接受静默覆盖。</li>
              <li>按六类需求交接：人物 {{ countOf('人物') }} 项、场景 {{ countOf('场景') }} 项、道具 {{ countOf('道具') }} 项、服装 {{ countOf('服装') }} 项。</li>
              <li>定稿后再修改剧本，必须生成新版本并重新审核。</li>
            </ul>
          </section>
          <label class="fin-field">
            <span>定稿说明</span>
            <textarea v-model="finalNote" rows="2" placeholder="记录本次定稿依据，便于返工时对照" />
          </label>
        </div>
        <footer>
          <button type="button" class="fin-btn" @click="finalOpen = false">取消</button>
          <button type="button" class="fin-btn is-primary" :disabled="saving" @click="submitFinal">确认定稿</button>
        </footer>
      </div>
    </div>

    <div v-if="handoffOpen" class="fin-mask" @click.self="handoffOpen = false">
      <div ref="modalPanel" class="fin-modal" role="dialog" aria-modal="true" tabindex="-1">
        <header><b>确认生产交接</b><button type="button" @click="handoffOpen = false">×</button></header>
        <div class="fin-modal-body">
          <ul class="fin-checks">
            <li v-for="group in needGroups" :key="group.key" :class="{ 'is-ok': group.items.length > 0 }">
              <span>{{ group.items.length ? '✓' : '!' }}</span>
              <b>{{ group.key }}需求</b>
              <small>{{ group.items.length }} 项{{ gapOf(group.key).missing ? ` · ${gapOf(group.key).missing} 项字段待补` : ' · 字段已齐' }}</small>
            </li>
          </ul>
          <p class="fin-empty-text">确认后生成交接快照，把六类需求的条目明细一起存下来，下游按这份快照排期；快照不随之后改的剧本漂移，需求有变时这里会提示重新确认。</p>
        </div>
        <footer>
          <button type="button" class="fin-btn" @click="handoffOpen = false">取消</button>
          <button type="button" class="fin-btn is-primary" :disabled="saving" @click="submitHandoff">确认交接</button>
        </footer>
      </div>
    </div>
    <div v-if="compareOpen && compareVersion" class="fin-mask" @click.self="compareOpen = false">
      <div ref="comparePanel" class="fin-modal is-wide" role="dialog" aria-modal="true" aria-labelledby="fin-compare-title" tabindex="-1">
        <header>
          <b id="fin-compare-title">版本对比 · {{ compareVersion.name }} → 当前正文</b>
          <button type="button" aria-label="关闭" @click="compareOpen = false">×</button>
        </header>
        <div class="fin-modal-body">
          <div class="fin-compare-bar">
            <label>
              <span>对比集</span>
              <select v-model.number="compareEp">
                <option v-for="no in totalEpisodes" :key="no" :value="no">第 {{ no }} 集</option>
              </select>
            </label>
            <span>{{ compareVersion.at }} 保存；右侧为当前正文，不改变任何数据</span>
          </div>

          <div class="fin-compare-sum">
            <span>场次新增 <b>{{ compareSummary.场次新增 }}</b></span>
            <span>场次删除 <b>{{ compareSummary.场次删除 }}</b></span>
            <span>场次改动 <b>{{ compareSummary.场次改动 }}</b></span>
            <span>新增句子 <b class="is-add">{{ compareSummary.新增句子 }}</b></span>
            <span>删去句子 <b class="is-del">{{ compareSummary.删去句子 }}</b></span>
          </div>

          <p v-if="compareEmpty" class="fin-empty-text">这一集与所选版本逐句一致，没有差异。</p>

          <div v-else class="fin-compare-list">
            <article v-for="row in compareRows" :key="row.no">
              <header>
                <b>第 {{ row.no }} 场 · {{ row.title }}</b>
                <span v-if="row.state === 'added'" class="is-add">整场新增</span>
                <span v-else-if="row.state === 'removed'" class="is-del">整场删除</span>
                <span v-else>有改动</span>
              </header>
              <div v-for="field in row.fields" :key="field.label" class="fin-compare-field">
                <span>{{ field.label }}</span>
                <em class="is-del">{{ field.before }}</em>
                <em class="is-add">{{ field.after }}</em>
              </div>
              <ul v-if="row.lines.length">
                <li v-for="(line, at) in row.lines" :key="`${row.no}-${at}`" :class="line.kind === 'add' ? 'is-add' : 'is-del'">
                  {{ line.kind === 'add' ? '+ ' : '− ' }}{{ line.text }}
                </li>
              </ul>
            </article>
          </div>
        </div>
        <footer>
          <button type="button" class="fin-btn" @click="compareOpen = false">关闭</button>
        </footer>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 剧本定稿：全剧预览、定稿前六项检查、版本与定稿记录、六类生产需求与交接。 */
import { computed, ref } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import { buildReviewIssues, issueTarget, openIssueCount, reviewedEpisodeSet, writtenEpisodeSet, type ReviewIssue } from '../review'
import { checkFinalGate, checkHandoffGate } from '../domain/gates'
import { scriptStatusLabel, scriptVersionText } from '../domain/script-status'
import { buildHandoffPackage, handoffFileName } from '../domain/handoff-export'
import {
  buildFinalChecks,
  buildFinalRecord,
  buildFinalSummary,
  buildHandoffSnapshot,
  extractNeedGroups,
  handoffDrift,
  needGaps,
  readEpisodeScenes,
  readFinalDrift,
  readFinalRecords,
  readHandoffSnapshot,
  type FinalRecord,
  type FinalCheckTarget,
  type HandoffSnapshot,
  type NeedKey,
  type NeedGroup,
} from '../domain/final-cut'
import { SCRIPT_BLOCK_TYPES, parseScriptDoc, type ScriptBlockType, type ScriptScene } from '../domain/episode-script'
import type { ScriptVersionRecord } from '../versions'

const props = defineProps<{
  content: ContentStore
  ep: number
  totalEpisodes: number
  characters: Row[]
  locations: Row[]
  propertyRows?: Row[]
  shots: Row[]
  episodes: Row[]
  states: Row[]
  reviews: Row[]
  script?: Row
  versions: ScriptVersionRecord[]
  /** 项目名只用于导出清单的标题与文件名。 */
  projectName?: string
  saving?: boolean
  operator?: string
  dirty?: boolean
}>()

const emit = defineEmits<{
  (event: 'apply', payload: { scope: string; id?: string; source: 'manual' | 'auto'; values: Record<string, string> }): void
  (event: 'version-save', payload: { name: string; reason: string }): void
  (event: 'version-restore', id: string): void
  (event: 'need-save', payload: { id: string; values: Record<string, string> }): void
  (event: 'final-confirm', payload: { at: string; record: FinalRecord }): void
  (event: 'handoff-confirm', payload: { at: string; note: string; snapshot: HandoffSnapshot }): void
  (event: 'locate', payload: { ep: number; scene?: string; block?: string }): void
  (event: 'check-go', target: FinalCheckTarget): void
  (event: 'need-go', group: NeedKey): void
}>()

const blockLabels = new Map(SCRIPT_BLOCK_TYPES.map((row) => [row.key, row.label]))
function blockLabel(type: ScriptBlockType | string): string {
  return blockLabels.get(type as ScriptBlockType) ?? '内容'
}

const openEp = ref(0)
const activeNeed = ref<NeedKey>('人物')
const finalOpen = ref(false)
const handoffOpen = ref(false)
const modalPanel = ref<HTMLElement | null>(null)

/* ---------------- 版本逐句对比 ---------------- */

const compareOpen = ref(false)
const compareId = ref('')
const compareEp = ref(props.ep)
const comparePanel = ref<HTMLElement | null>(null)

const compareVersion = computed(() => props.versions.find((row) => row.id === compareId.value) ?? null)

function scenesOf(content: ContentStore | undefined, ep: number): ScriptScene[] {
  return parseScriptDoc(content?.[`script.${ep}`]?.doc).scenes
}

const comparePair = computed(() => ({
  before: scenesOf(compareVersion.value?.content, compareEp.value),
  after: scenesOf(props.content, compareEp.value),
}))

interface SentenceLine {
  kind: 'add' | 'remove'
  text: string
}

interface SceneDiff {
  no: string
  title: string
  state: 'added' | 'removed' | 'changed' | 'same'
  fields: Array<{ label: string; before: string; after: string }>
  lines: SentenceLine[]
}

/** 按句号类标点断句：编剧改动通常以句子为单位，逐字对比反而看不清重点。 */
function sentencesOf(scene: ScriptScene): string[] {
  const out: string[] = []
  scene.blocks.forEach((block) => {
    String(block.text ?? '')
      .split(/(?<=[。！？!?；;\n])/)
      .map((row) => row.trim())
      .filter(Boolean)
      .forEach((row) => out.push(row))
  })
  return out
}

/** 用多重集合差标记新增与删去，保留的句子不再列出，差异列表才不会淹没重点。 */
function diffSentences(before: string[], after: string[]): SentenceLine[] {
  const remains = new Map<string, number>()
  before.forEach((row) => remains.set(row, (remains.get(row) ?? 0) + 1))
  const lines: SentenceLine[] = []
  after.forEach((row) => {
    const left = remains.get(row) ?? 0
    if (left > 0) remains.set(row, left - 1)
    else lines.push({ kind: 'add', text: row })
  })
  const removed: SentenceLine[] = []
  remains.forEach((left, row) => {
    for (let i = 0; i < left; i += 1) removed.push({ kind: 'remove', text: row })
  })
  return [...removed, ...lines]
}

const compareDiffs = computed<SceneDiff[]>(() => {
  const { before, after } = comparePair.value
  const map = new Map<string, { before?: ScriptScene; after?: ScriptScene }>()
  before.forEach((scene) => map.set(scene.no, { before: scene }))
  after.forEach((scene) => {
    const entry = map.get(scene.no) ?? {}
    entry.after = scene
    map.set(scene.no, entry)
  })

  return [...map.entries()]
    .sort((a, b) => String(a[0]).localeCompare(String(b[0])))
    .map(([no, entry]) => {
      const beforeScene = entry.before
      const afterScene = entry.after
      if (!beforeScene && afterScene) {
        return {
          no,
          title: afterScene.location || '未写场景',
          state: 'added' as const,
          fields: [],
          lines: sentencesOf(afterScene).map((text) => ({ kind: 'add' as const, text })),
        }
      }
      if (beforeScene && !afterScene) {
        return {
          no,
          title: beforeScene.location || '未写场景',
          state: 'removed' as const,
          fields: [],
          lines: sentencesOf(beforeScene).map((text) => ({ kind: 'remove' as const, text })),
        }
      }
      if (!beforeScene || !afterScene) {
        return { no, title: '—', state: 'same' as const, fields: [], lines: [] }
      }
      const fields: Array<{ label: string; before: string; after: string }> = []
      const pairs: Array<[string, string | undefined, string | undefined]> = [
        ['地点', beforeScene.location, afterScene.location],
        ['内外景', beforeScene.space, afterScene.space],
        ['时间', beforeScene.time, afterScene.time],
        ['场次目标', beforeScene.goal, afterScene.goal],
      ]
      pairs.forEach(([label, left, right]) => {
        if ((left ?? '') !== (right ?? '')) fields.push({ label, before: left || '未填', after: right || '未填' })
      })
      const lines = diffSentences(sentencesOf(beforeScene), sentencesOf(afterScene))
      return {
        no,
        title: afterScene.location || beforeScene.location || '未写场景',
        state: fields.length || lines.length ? ('changed' as const) : ('same' as const),
        fields,
        lines,
      }
    })
})

const compareSummary = computed(() => {
  const rows = compareDiffs.value
  return {
    场次新增: rows.filter((row) => row.state === 'added').length,
    场次删除: rows.filter((row) => row.state === 'removed').length,
    场次改动: rows.filter((row) => row.state === 'changed').length,
    新增句子: rows.reduce((sum, row) => sum + row.lines.filter((line) => line.kind === 'add').length, 0),
    删去句子: rows.reduce((sum, row) => sum + row.lines.filter((line) => line.kind === 'remove').length, 0),
  }
})

const compareEmpty = computed(() => compareDiffs.value.every((row) => row.state === 'same'))
const compareRows = computed(() => compareDiffs.value.filter((row) => row.state !== 'same'))

function openCompare(id: string) {
  compareId.value = id
  compareEp.value = props.ep
  compareOpen.value = true
}

useModalFocus({
  open: compareOpen,
  panel: comparePanel,
  onClose: () => {
    compareOpen.value = false
  },
})

// 定稿确认与生产交接两个弹层共用一份焦点管理。
useModalFocus({
  open: computed(() => finalOpen.value || handoffOpen.value),
  panel: modalPanel,
  onClose: () => {
    finalOpen.value = false
    handoffOpen.value = false
  },
})
const finalNote = ref('')
const recordAt = new Date().toLocaleString('zh-CN', { hour12: false })

const localProps = computed<Row[]>(() => props.propertyRows ?? [])

const allScenes = computed(() =>
  Array.from({ length: Math.max(1, props.totalEpisodes) }, (_, index) => index + 1).flatMap((no) =>
    readEpisodeScenes(props.content, no, props.shots).map((scene) => ({ ep: no, scene })),
  ),
)

const previewRows = computed(() =>
  Array.from({ length: Math.max(1, props.totalEpisodes) }, (_, index) => {
    const no = index + 1
    const rows = allScenes.value.filter((row) => row.ep === no)
    return { ep: no, scenes: rows.length, blocks: rows.reduce((sum, row) => sum + row.scene.blocks.length, 0) }
  }),
)
const openScenes = computed(() => allScenes.value.filter((row) => row.ep === openEp.value).map((row) => row.scene))

const written = computed(() => writtenEpisodeSet({ episodes: props.episodes, content: props.content }))
const reviewed = computed(() => reviewedEpisodeSet(props.reviews, props.totalEpisodes, props.content))

const issues = computed<ReviewIssue[]>(() =>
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
const severeOpen = computed(() => openIssueCount(issues.value, '严重'))
const openCount = computed(() => openIssueCount(issues.value))
const openIssues = computed(() => issues.value.filter((row) => row.handle === '待处理'))

/** 问题行「去处理」：按问题自己的落点交给外层，和定稿前检查走同一条跳转。 */
function goIssue(row: ReviewIssue) {
  const target = issueTarget(row)
  if (target) emit('check-go', target)
}

const finalChecks = computed(() =>
  buildFinalChecks({
    written: written.value,
    total: props.totalEpisodes,
    scenes: allScenes.value,
    severeOpen: severeOpen.value,
    storyConfirmed: Boolean(props.content['story.confirm']?.confirmed),
    planConfirmed: Boolean(props.content['episode.confirm']?.confirmed),
    upstreamPending: Boolean(props.content['impact.pending']?.object),
    dirty: Boolean(props.dirty),
    episodeStats: props.episodes.map((row) => ({
      no: Number(row.no ?? 0),
      scenes: Number(row.scenes ?? 0),
      blocks: Number(row.blocks ?? 0),
    })),
  }),
)
const passedChecks = computed(() => finalChecks.value.filter((row) => row.ok).length)

const summary = computed(() =>
  buildFinalSummary({
    episodes: props.totalEpisodes,
    scenes: allScenes.value,
    written: written.value.length,
    reviewed: reviewed.value.length,
    severe: severeOpen.value,
    open: openCount.value,
  }),
)

const finalGate = computed(() =>
  checkFinalGate({
    hasScript: Boolean(props.script),
    totalEpisodes: props.totalEpisodes,
    writtenCount: written.value.length,
    reviewedCount: reviewed.value.length,
    severeOpen: severeOpen.value,
  }),
)
const finalReady = computed(() => finalGate.value.ok && finalChecks.value.every((row) => row.ok))
const finalBlockers = computed(() => [
  ...finalGate.value.blockers,
  ...finalChecks.value.filter((row) => !row.ok).map((row) => `${row.label}：${row.note}`),
])

const needGroups = computed<NeedGroup[]>(() =>
  extractNeedGroups({
    content: props.content,
    characters: props.characters,
    locations: props.locations,
    props: localProps.value,
    shots: props.shots,
    scenes: allScenes.value,
  }),
)
const gaps = computed(() => needGaps(needGroups.value))
function gapOf(key: NeedKey) {
  return gaps.value.find((row) => row.key === key) ?? { key, empty: true, missing: 0, pending: 0 }
}
const activeGroup = computed(() => needGroups.value.find((row) => row.key === activeNeed.value))

/** 需求字段待补时能回哪一页：人物去人物体系，场景、道具、服装都在素材页的场景与道具。 */
const ARCHIVE_STEP: Partial<Record<NeedKey, string>> = { 人物: 'cast', 场景: 'scene', 道具: 'scene', 服装: 'scene' }
const activeArchive = computed(() => ARCHIVE_STEP[activeNeed.value] ?? '')
const activeMissing = computed(() =>
  (activeGroup.value?.items ?? []).some((item) => item.fields.some((row) => row.value === '待补')),
)
const archiveLabel = computed(() => (activeNeed.value === '人物' ? '去补人物档案' : '去补场景与道具档案'))
const countOf = (key: NeedKey) => needGroups.value.find((row) => row.key === key)?.items.length ?? 0

const finalConfirmedAt = computed(() => String(props.content['final.confirm']?.confirmed ?? ''))
const handoffAt = computed(() => String(props.content['final.handoff']?.confirmed ?? ''))
const handoffSnapshot = computed(() => readHandoffSnapshot(props.content))
const handoffChanges = computed(() => handoffDrift(handoffSnapshot.value, needGroups.value, String(props.script?.version ?? '')))
/** 已交接过就把快照里的六类条数摆出来，证明下游拿到的是当时那份单子。 */
const handoffSummary = computed(() =>
  (handoffSnapshot.value?.groups ?? []).map((row) => `${row.key} ${row.items.length}`).join(' · '),
)
const handoffGate = computed(() =>
  checkHandoffGate({
    hasScript: Boolean(props.script),
    finalConfirmed: finalConfirmedAt.value,
    needs: needGroups.value.map((row) => ({
      key: row.key,
      note: row.note,
      items: row.items.map((item) => item.name),
      pending: row.pending ?? 0,
    })),
    requiredKeys: ['人物', '场景', '道具', '服装', '声音', '视觉'],
  }),
)
const handoffBlockers = computed(() => handoffGate.value.blockers)
const canExport = computed(() => needGroups.value.some((group) => group.items.length > 0))
const exportMsg = ref('')

/** 导出发生在本地：把当前六类需求拼成清单并直接下载，不等后端另开接口。 */
function exportHandoff() {
  if (!canExport.value) return
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  const text = buildHandoffPackage({
    projectName: props.projectName,
    version: String(handoffSnapshot.value?.version ?? props.script?.version ?? ''),
    handoffAt: handoffAt.value,
    exportedAt: at,
    groups: needGroups.value,
  })
  const file = handoffFileName({
    projectName: props.projectName,
    version: String(handoffSnapshot.value?.version ?? props.script?.version ?? ''),
    groups: needGroups.value,
  })
  const url = URL.createObjectURL(new Blob([`\ufeff${text}`], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = file
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  exportMsg.value = `已导出 ${needGroups.value.reduce((sum, group) => sum + group.items.length, 0)} 项生产需求`
  window.setTimeout(() => {
    exportMsg.value = ''
  }, 4000)
}

const records = computed(() => readFinalRecords(props.content))
const drift = computed(() => readFinalDrift(props.content))

function openFinal() {
  if (!finalReady.value) return
  finalNote.value = `全 ${props.totalEpisodes} 集、${summary.value.scenes} 场、${summary.value.blocks} 段内容，审核 ${summary.value.reviewed} 集通过。`
  finalOpen.value = true
}

function submitFinal() {
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  const version = String(props.script?.version ?? 'v?')
  const record = buildFinalRecord({
    version,
    by: props.operator || '当前用户',
    at,
    summary: summary.value,
    note: finalNote.value.trim() || '按定稿门禁确认正式版本',
  })
  emit('final-confirm', { at, record })
  finalOpen.value = false
}

function openHandoff() {
  if (!handoffGate.value.ok) return
  handoffOpen.value = true
}

function submitHandoff() {
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  const counts = needGroups.value.map((row) => `${row.key} ${row.items.length} 项`).join('、')
  const snapshot = buildHandoffSnapshot({
    at,
    by: props.operator || '当前用户',
    version: String(props.script?.version ?? ''),
    groups: needGroups.value,
  })
  emit('handoff-confirm', { at, note: `已交接：${counts}`, snapshot })
  handoffOpen.value = false
}
</script>

<style scoped>
.fin { display: flex; flex-direction: column; gap: 9px; min-height: 0; }
.fin-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.fin-head b { font-size: 13px; color: var(--ds-text-primary); }
.fin-head small { display: block; margin-top: 2px; font-size: 10.5px; color: var(--ds-text-muted); }
.fin-tag { padding: 2px 7px; font-size: 9.5px; color: var(--ds-success); background: var(--ds-success-soft); border-radius: 999px; }
.fin-snap { display: block; color: var(--ds-text-secondary) !important; font-variant-numeric: tabular-nums; }
.fin-block { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 7px 10px; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.fin-gaps { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 7px 10px; background: var(--ds-warn-soft); border: 1px solid color-mix(in srgb, var(--ds-warn) 45%, transparent); border-radius: var(--radius-s); }
.fin-gaps > b { font-size: var(--text-2xs); color: var(--ds-warn); }
.fin-gaps > small { font-size: var(--text-2xs); color: var(--ds-text-muted); }
.fin-gap { padding: 2px 8px; font-size: var(--text-2xs); color: var(--ds-warn); cursor: pointer; background: var(--ds-surface-1); border: 1px solid color-mix(in srgb, var(--ds-warn) 45%, transparent); border-radius: var(--radius-pill); }
.fin-gap:hover { border-color: var(--ds-warn); }
.fin-gap:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.fin-block b { color: var(--ds-text-primary); font-weight: 600; }
.fin-actions { display: flex; gap: 6px; }
.fin-btn { height: 26px; padding: 0 11px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.fin-btn:disabled { cursor: not-allowed; opacity: 0.5; }
.fin-btn.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.fin-btn:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 2px; }
.fin-acts { flex-direction: row !important; flex-wrap: wrap; align-items: center; gap: 8px; }
.fin-export-msg { flex-basis: 100%; font-size: 9.5px; color: var(--ds-success); }
.fin-export-msg:empty { display: none; }
.fin-link { padding: 0; font-size: 10px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 0; }
.fin-link:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 2px; }
.fin-drift { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0; padding: 8px 11px; font-size: 10.5px; line-height: 1.6; color: var(--ds-warning); background: var(--ds-warning-soft); border: 1px solid var(--ds-warning-line, var(--ds-border)); border-radius: var(--radius-s); }
.fin-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
.fin-kpis article { display: flex; flex-direction: column; gap: 1px; padding: 7px 9px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.fin-kpis small { font-size: 9.5px; color: var(--ds-text-muted); }
.fin-kpis b { font-size: 15px; color: var(--ds-text-primary); }
.fin-kpis b.is-bad { color: var(--ds-danger); }
.fin-kpis b em { margin-left: 2px; font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.fin-kpis span { font-size: 9.5px; color: var(--ds-text-muted); }
.fin-grid { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr) minmax(0, 0.95fr); gap: 8px; min-height: 0; }
.fin-card { display: flex; flex-direction: column; gap: 7px; min-width: 0; padding: 9px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.fin-card > header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px; }
.fin-card > header b { font-size: 12px; color: var(--ds-text-primary); }
.fin-card > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.fin-card > header > div { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.fin-preview { display: flex; flex-wrap: wrap; gap: 4px; max-height: 150px; overflow: auto; }
.fin-preview button { display: grid; gap: 1px; padding: 4px 7px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.fin-preview button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.fin-preview button.is-todo { border-style: dashed; }
.fin-preview button.is-todo span, .fin-preview button.is-todo em { color: var(--ds-warning); }
.fin-preview button span { font-size: 10px; color: var(--ds-text-secondary); }
.fin-preview button em { font-size: 9px; font-style: normal; color: var(--ds-text-muted); }
.fin-scenes { display: flex; flex-direction: column; gap: 6px; max-height: 260px; overflow: auto; }
.fin-scene { padding: 7px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.fin-scene b { font-size: 11px; color: var(--ds-text-primary); }
.fin-scene small { display: block; margin-top: 1px; font-size: 9.5px; color: var(--ds-text-muted); }
.fin-scene p { margin: 4px 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.fin-scene ul { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; list-style: none; }
.fin-scene li { display: grid; grid-template-columns: 48px minmax(0, 1fr); gap: 4px; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.fin-scene li span { font-size: 9px; color: var(--ds-text-muted); }
.fin-checks { display: flex; flex-direction: column; gap: 4px; margin: 0; padding: 0; list-style: none; }
.fin-checks li { display: grid; grid-template-columns: 14px minmax(0, 1fr) auto; gap: 2px 6px; padding: 5px 7px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.fin-checks li > span { font-size: 10px; color: var(--ds-danger); }
.fin-checks li.is-ok > span { color: var(--ds-success); }
.fin-checks li b { font-size: 10.5px; color: var(--ds-text-primary); }
.fin-checks li small { grid-column: 2 / -1; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.fin-go { display: inline-flex; align-items: center; align-self: start; justify-self: end; min-height: 24px; padding: 1px 6px; font-size: 9.5px; cursor: pointer; color: var(--ds-interactive); background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: 4px; }
.fin-go:hover { background: var(--ds-interactive-soft); }
.fin-go:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; }
.fin-issues { display: flex; flex-direction: column; gap: 4px; }
.fin-issues header { display: flex; align-items: baseline; justify-content: space-between; }
.fin-issues header b { font-size: 11px; color: var(--ds-text-primary); }
.fin-issues header small { font-size: 9.5px; color: var(--ds-text-muted); }
.fin-issues ul { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; list-style: none; }
.fin-issues li { display: grid; grid-template-columns: 30px minmax(0, 1fr) auto; gap: 5px; align-items: baseline; font-size: 10px; color: var(--ds-text-secondary); }
.fin-issues li small { grid-column: 2; font-size: 9px; color: var(--ds-text-muted); }
.fin-issues li.fin-empty { grid-template-columns: minmax(0, 1fr); text-align: left; }
.fin-issues-more { font-size: 9px; color: var(--ds-text-muted); }
.fin-level { font-size: 9px; color: var(--ds-warning); }
.fin-level.is-severe { color: var(--ds-danger); }
.fin-records, .fin-versions { display: flex; flex-direction: column; gap: 5px; }
.fin-records > div, .fin-versions > div { padding: 6px 7px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.fin-records b, .fin-versions b { font-size: 10.5px; color: var(--ds-text-primary); }
.fin-records small, .fin-versions small { display: block; margin-top: 1px; font-size: 9px; color: var(--ds-text-muted); }
.fin-records p { margin: 3px 0 0; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-secondary); }
.fin-versions > div { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; }
.fin-versions > div b, .fin-versions > div small { flex: 1 1 100%; }
.fin-tabs { display: flex; flex-wrap: wrap; gap: 4px; }
.fin-tabs button { display: flex; align-items: center; gap: 4px; height: 24px; padding: 0 9px; font-size: 10px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.fin-tabs button em { font-size: 9px; font-style: normal; color: var(--ds-text-muted); }
.fin-tabs button.is-on { color: var(--ds-text-primary); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.fin-tabs button.is-gap { border-style: dashed; }
.fin-need-head { display: flex; gap: 8px; align-items: center; justify-content: space-between; }
.fin-need-note { margin: 0; font-size: 9.5px; color: var(--ds-text-muted); }
.fin-needs { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 7px; max-height: 320px; overflow: auto; }
.fin-need { display: flex; flex-direction: column; gap: 5px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.fin-need header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
.fin-need header b { font-size: 11px; color: var(--ds-text-primary); }
.fin-need header small { font-size: 9px; color: var(--ds-text-muted); }
.fin-need dl { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3px 8px; margin: 0; }
.fin-need dl div { display: grid; gap: 1px; }
.fin-need dt { font-size: 9px; color: var(--ds-text-muted); }
.fin-need dd { margin: 0; font-size: 10px; line-height: 1.5; color: var(--ds-text-secondary); }
.fin-need dl div.is-gap dd { color: var(--ds-warning); }
.fin-desc { width: 100%; height: 22px; padding: 0 6px; font-family: inherit; font-size: 9.5px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.fin-desc::placeholder { color: var(--ds-text-muted); }
.fin-note { display: grid; gap: 2px; }
.fin-note span { font-size: 9px; color: var(--ds-text-muted); }
.fin-note textarea, .fin-field textarea { width: 100%; padding: 4px 6px; font-family: inherit; font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; resize: vertical; }
.fin-field { display: grid; gap: 3px; }
.fin-field span { font-size: 9.5px; color: var(--ds-text-muted); }
.fin-empty { margin: 0; padding: 10px; font-size: 10px; color: var(--ds-text-muted); text-align: center; background: var(--ds-surface-2); border: 1px dashed var(--ds-border); border-radius: 5px; }
.fin-empty-text { margin: 0; font-size: 10px; line-height: 1.6; color: var(--ds-text-muted); }
.fin-mask { position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: 24px; background: rgb(0 0 0 / 55%); }
.fin-modal { display: flex; flex-direction: column; width: min(560px, 100%); max-height: min(86vh, 720px); overflow: hidden; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); box-shadow: var(--shadow-2); }
.fin-modal > header { display: flex; align-items: center; justify-content: space-between; padding: 11px 14px; border-bottom: 1px solid var(--ds-border); }
.fin-modal > header b { font-size: 13px; color: var(--ds-text-primary); }
.fin-modal > header button { width: 22px; height: 22px; font-size: 14px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; }
.fin-modal-body { display: flex; flex-direction: column; gap: 9px; padding: 12px 14px; overflow: auto; }
.fin-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 10px; margin: 0; }
.fin-facts div { display: grid; gap: 1px; padding: 6px 8px; background: var(--ds-surface-2); border-radius: 5px; }
.fin-facts dt { font-size: 9px; color: var(--ds-text-muted); }
.fin-facts dd { margin: 0; font-size: 11px; color: var(--ds-text-primary); }
.fin-next { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 6px; }
.fin-next b { font-size: 11px; color: var(--ds-text-primary); }
.fin-next ul { display: flex; flex-direction: column; gap: 3px; margin: 0; padding-left: 16px; }
.fin-next li { font-size: 10px; line-height: 1.6; color: var(--ds-text-secondary); }
.fin-modal > footer { display: flex; justify-content: flex-end; gap: 6px; padding: 10px 14px; border-top: 1px solid var(--ds-border); }
/* 版本对比：先给数量摘要，再按场次列句级差异；保留的句子不列，免得看不清改动。 */
.fin-modal.is-wide { width: min(760px, 100%); }
.fin-compare-bar { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; }
.fin-compare-bar label { display: grid; gap: 4px; }
.fin-compare-bar span { font-size: 11px; color: var(--ds-text-muted); }
.fin-compare-bar select { height: 30px; padding: 0 7px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border-strong); border-radius: 5px; }
.fin-compare-sum { display: flex; flex-wrap: wrap; gap: 4px 14px; padding: 8px 10px; font-size: 11.5px; line-height: 1.6; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.fin-compare-sum b { color: var(--ds-text-primary); }
.fin-compare-list { display: grid; gap: 8px; }
.fin-compare-list article { padding: 8px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.fin-compare-list header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 8px; font-size: 12px; color: var(--ds-text-secondary); }
.fin-compare-list ul { display: grid; gap: 3px; margin: 6px 0 0; padding: 0; font-size: 12px; line-height: 1.65; list-style: none; }
.fin-compare-field { display: flex; flex-wrap: wrap; gap: 4px 8px; margin-top: 4px; font-size: 11.5px; }
.fin-compare-field span { color: var(--ds-text-muted); }
.fin-compare-field em { font-style: normal; }
.fin-compare-sum .is-add, .fin-compare-list .is-add { color: var(--ds-success); }
.fin-compare-sum .is-del, .fin-compare-list .is-del { color: var(--ds-danger); }
.fin-compare-field em.is-del, .fin-compare-list li.is-del { text-decoration: line-through; opacity: 0.85; }
@media (max-width: 1280px) {
  .fin-grid { grid-template-columns: minmax(0, 1fr); }
  .fin-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
