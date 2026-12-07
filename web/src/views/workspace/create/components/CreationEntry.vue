<template>
  <article class="entry-card">
    <header class="entry-head">
      <div>
        <b>{{ restoreSource ? '回撤改编' : '从零开始' }}</b>
        <small v-if="restoreSource">原稿与章节已保留；重新分析并提交后才会覆盖故事方案与分集建议。</small>
        <small v-else>先选创作方式，只写下最小信息；人物、分集与正文随后在各自工作区补。</small>
      </div>
      <span class="entry-tag">{{ restoreSource ? '回撤编辑' : '新作品' }}</span>
    </header>

    <div v-if="!restoreSource" class="methods" role="radiogroup" aria-label="创作方式">
      <button
        v-for="method in methods"
        :key="method.key"
        type="button"
        role="radio"
        :aria-checked="mode === method.key"
        :class="{ 'is-on': mode === method.key }"
        @click="mode = method.key"
      >
        <b>{{ method.title }}</b>
        <small>{{ method.desc }}</small>
      </button>
    </div>

    <p v-if="draftRestored" class="draft-hint" role="status">
      已恢复上次未提交的填写
      <button type="button" @click="discardDraft">清空草稿</button>
    </p>
    <p v-if="sourceNotice" class="draft-hint" role="status">{{ sourceNotice }}</p>

    <template v-if="mode === 'original'">
      <label class="field">
        <span>一句话故事</span>
        <textarea v-model="oneLine" rows="2" placeholder="谁，在什么处境下要做什么，卡在哪里。" />
      </label>
    </template>

    <template v-else>
      <div
        class="dropzone"
        :class="{ 'is-over': dragOver, 'is-busy': parsing }"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
      >
        <input
          ref="fileInput"
          type="file"
          accept=".txt,.md,.markdown,text/plain,text/markdown"
          class="file-input"
          @change="onPick"
        />
        <b>{{ parsing ? '正在读取文件…' : '拖入或选择文本文件' }}</b>
        <small>支持 txt 与 md，单个文件不超过 5 兆字节；Word、PDF 请先另存为文本。</small>
        <button type="button" class="ghost-btn" :disabled="parsing" @click="fileInput?.click()">
          选择文件
        </button>
      </div>

      <section v-if="parsed" class="parsed" aria-live="polite">
        <header>
          <div>
            <b>{{ fileName }}</b>
            <small>
              {{ parsed.charCount.toLocaleString('zh-CN') }} 字 ·
              识别 {{ parsed.chapters.length }} 章 ·
              {{ parsed.mode === 'chapters' ? '按章节切分' : '未识别章节，已按目标集数均分' }}
            </small>
          </div>
          <button type="button" class="ghost-btn" @click="resetImport">重新选择</button>
        </header>
        <ul class="chapter-list">
          <li v-for="chapter in visibleChapters" :key="chapter.no" class="chapter-item">
            <div class="chapter-row">
              <button
                type="button"
                class="chapter-toggle"
                :aria-expanded="isExpanded(chapter.no)"
                :aria-controls="chapterBodyId(chapter.no)"
                @click="toggleChapter(chapter.no)"
              >
                <span class="chapter-no">{{ String(chapter.no).padStart(2, '0') }}</span>
                <b>{{ chapter.title }}</b>
                <small>{{ chapter.chars }} 字</small>
                <span class="chapter-chevron" :class="{ 'is-open': isExpanded(chapter.no) }" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="chapter-preview"
                :aria-label="`预览 ${chapter.title}`"
                @click="openPreview(chapter.no)"
              >
                预览
              </button>
            </div>
            <p v-if="isExpanded(chapter.no)" :id="chapterBodyId(chapter.no)" class="chapter-excerpt">
              {{ chapter.body }}
            </p>
          </li>
        </ul>
        <button v-if="parsed.chapters.length > 5" type="button" class="link-btn" @click="showAll = !showAll">
          {{ showAll ? '收起章节' : `展开全部 ${parsed.chapters.length} 章` }}
        </button>

        <div v-if="analyzing" class="analysis-state" role="status" aria-live="polite">
          <span class="analysis-dot" aria-hidden="true" />
          <div>
            <b>正在做创作分析</b>
            <small>{{ analysisStage }}</small>
          </div>
        </div>
        <div v-else-if="analysis" class="analysis-done" aria-live="polite">
          <div class="analysis-done-head">
            <div>
              <b>创作分析完成</b>
              <small>{{ analysisSummary }}</small>
            </div>
            <button type="button" class="link-btn" :disabled="analyzing" @click="runAnalysis">重新分析</button>
          </div>
          <p>{{ analysisNote }}</p>
          <p v-if="analysis.readiness.needsReview" class="analysis-gap" role="status" aria-live="polite">
            <b>进入故事后需复核：</b>{{ analysis.readiness.note }}
            <span v-if="analysis.readiness.provisional">。人物、关系或事件中的占位会标为“待命名/待复核”，不会冒充原文事实。</span>
          </p>
          <div v-if="analysis.cast.length" class="analysis-cast">
            <span v-for="person in analysis.cast" :key="person.name">{{ person.name }}</span>
          </div>
        </div>
      </section>

      <label v-if="!parsed" class="field">
        <span>没有文件？直接粘贴梗概或开篇片段</span>
        <textarea v-model="synopsis" rows="4" placeholder="至少二十个字；这里只存为故事素材，不自动拆章分集。" />
      </label>
    </template>

    <div class="pair">
      <label class="field">
        <span>题材</span>
        <input v-model="genre" maxlength="20" placeholder="如：都市悬疑" />
      </label>
      <label class="field">
        <span>目标集数</span>
        <input v-model="episodes" type="number" min="1" max="60" inputmode="numeric" />
      </label>
    </div>

    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <footer class="entry-foot">
      <small>{{ restoreSource ? '取消回撤不改动已有内容；重新提交才会覆盖。' : mode === 'adapt' && parsed ? '导入并分析后进入故事创作，分集建议已写入分集规划。' : '只建立故事起点，不生成人物与集纲。' }}</small>
      <span class="actions">
        <button v-if="restoreSource" type="button" class="action" @click="emit('cancel')">取消回撤</button>
        <button v-if="!restoreSource" type="button" class="action" @click="emit('skip')">跳过设定，直接写第 1 集</button>
        <button type="button" class="action is-primary" :disabled="busy" @click="submit">
          {{ primaryLabel }}
        </button>
      </span>
    </footer>
  </article>

  <Teleport to="body">
    <div v-if="previewOpen && previewChapter" class="chapter-modal-mask" @click.self="closePreview">
      <section
        ref="previewPanel"
        class="chapter-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="chapter-modal-title"
        tabindex="-1"
        @keydown.left.prevent="previewPrev"
        @keydown.right.prevent="previewNext"
      >
        <header class="chapter-modal-head">
          <div>
            <span class="chapter-modal-position">{{ previewPosition }}</span>
            <b id="chapter-modal-title">{{ previewChapter.title }}</b>
            <small>{{ previewChapter.chars }} 字 · 来自 {{ fileName }}</small>
          </div>
          <button type="button" class="chapter-modal-close" aria-label="关闭章节预览" @click="closePreview">关闭</button>
        </header>
        <div class="chapter-modal-body" tabindex="0">
          <p>{{ previewChapter.body }}</p>
        </div>
        <footer class="chapter-modal-foot">
          <button type="button" class="ghost-btn" :disabled="previewIndex <= 0" @click="previewPrev">上一章</button>
          <span>{{ previewPosition }}</span>
          <button
            type="button"
            class="ghost-btn"
            :disabled="previewIndex >= (parsed?.chapters.length ?? 1) - 1"
            @click="previewNext"
          >
            下一章
          </button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useSessionStore } from '../../../../stores/session'
import { useModalFocus } from '../../../../composables/useModalFocus'
import {
  clearEntryDraft,
  readEntryDraft,
  saveEntryDraft,
  type EntryMethod,
  type EntryStartPayload,
} from '../domain/entry-draft'
import {
  buildImportMeta,
  buildSynopsis,
  readNovelFile,
  splitNovelChapters,
  NovelImportError,
  type NovelParseResult,
} from '../domain/novel-import'
import { analyzeNovel, type NovelAnalysis } from '../domain/novel-analysis'
import { readNovelSource, saveNovelSource } from '../domain/novel-source'
import { ensureStoryTrace, logStoryFlow } from '../domain/story-flow'

const props = defineProps<{
  projectId: string
  projectName?: string
  /** 从故事页回撤时打开入口，并读回本机保留的原稿。 */
  restoreSource?: boolean
  initialEpisodes?: string
  initialGenre?: string
}>()
const emit = defineEmits<{
  (event: 'submit', payload: EntryStartPayload): void
  (event: 'skip'): void
  (event: 'cancel'): void
}>()

const session = useSessionStore()
const methods: Array<{ key: EntryMethod; title: string; desc: string }> = [
  { key: 'original', title: '原创故事', desc: '从一句话开始，人物与集纲后面再补。' },
  { key: 'adapt', title: '小说改编', desc: '导入文本，识别章节并生成分集建议。' },
]

const mode = ref<EntryMethod>('original')
const oneLine = ref('')
const synopsis = ref('')
const genre = ref('')
const episodes = ref('4')
const error = ref('')
const draftRestored = ref(false)
const draftEnabled = ref(true)
const sourceNotice = ref('')
const submitting = ref(false)
let draftReady = false

const fileInput = ref<HTMLInputElement | null>(null)
const dragOver = ref(false)
const parsing = ref(false)
const fileName = ref('')
const parsed = ref<NovelParseResult | null>(null)
const showAll = ref(false)
const expandedChapters = ref<number[]>([])
const previewOpen = ref(false)
const previewIndex = ref(-1)
const previewPanel = ref<HTMLElement | null>(null)
const analysis = ref<NovelAnalysis | null>(null)
const analyzing = ref(false)
const analysisStage = ref('')
let analysisSeq = 0
let analysisTimer: ReturnType<typeof setTimeout> | undefined

const previewChapter = computed(() => {
  const rows = parsed.value?.chapters ?? []
  return rows[previewIndex.value] ?? null
})
const analysisSummary = computed(() => {
  if (!analysis.value) return ''
  const stats = analysis.value.stats
  return `已分析 ${stats.chapters} 章：${stats.characters} 位人物 · ${stats.relations} 条关系 · ${stats.events} 件事件`
})
const analysisNote = computed(() => analysis.value?.notes[0] ?? '')
const previewPosition = computed(() => {
  const total = parsed.value?.chapters.length ?? 0
  return `第 ${previewIndex.value + 1} / ${total} 章`
})

useModalFocus({
  open: previewOpen,
  panel: previewPanel,
  onClose: closePreview,
  initial: '.chapter-modal-close',
})

const userId = computed(() => String(session.identity?.userId || ''))
const visibleChapters = computed(() =>
  parsed.value ? (showAll.value ? parsed.value.chapters : parsed.value.chapters.slice(0, 5)) : [],
)
const total = computed(() => Math.trunc(Number(episodes.value) || 0))
const busy = computed(() => parsing.value || analyzing.value || submitting.value)
const primaryLabel = computed(() => {
  if (mode.value === 'original') return '从零开始创作'
  if (analyzing.value) return '正在分析小说…'
  if (submitting.value) return '正在进入故事创作…'
  if (props.restoreSource) return analysis.value?.readiness.needsReview ? '重新分析并进入故事创作' : '重新分析并覆盖故事创作'
  if (parsed.value) return analysis.value?.readiness.needsReview ? '进入故事创作并补齐' : '导入并分析，进入故事创作'
  return '用梗概开始'
})

/** 草稿只存表单，不存解析后章节：全文太大，刷新后重新选文件更诚实。 */
function restoreDraft() {
  draftRestored.value = false
  draftEnabled.value = true
  const saved = props.projectId ? readEntryDraft(userId.value, props.projectId) : null
  if (saved) {
    mode.value = saved.method
    oneLine.value = saved.oneLine
    synopsis.value = saved.synopsis
    genre.value = saved.genre
    episodes.value = saved.episodes
    draftRestored.value = true
  }
  draftReady = true
}

watch(
  () => [props.projectId, userId.value],
  () => restoreDraft(),
  { immediate: true },
)
watch([mode, oneLine, synopsis, genre, episodes], () => {
  if (!draftReady || !draftEnabled.value || !props.projectId) return
  saveEntryDraft(userId.value, props.projectId, {
    method: mode.value,
    oneLine: oneLine.value,
    synopsis: synopsis.value,
    genre: genre.value,
    episodes: episodes.value,
    updatedAt: new Date().toISOString(),
  })
})

function discardDraft() {
  if (props.projectId) clearEntryDraft(userId.value, props.projectId)
  mode.value = 'original'
  oneLine.value = ''
  synopsis.value = ''
  genre.value = ''
  episodes.value = '4'
  error.value = ''
  draftRestored.value = false
  resetImport()
}

/** 从故事页回撤：读回本机原稿，恢复章节、题材与目标集数，再重跑一次分析。 */
async function loadRestoredSource() {
  if (!props.restoreSource) return
  draftEnabled.value = false
  sourceNotice.value = ''
  mode.value = 'adapt'
  const source = props.projectId ? await readNovelSource(props.projectId) : null
  if (!source) {
    episodes.value = props.initialEpisodes || episodes.value
    genre.value = props.initialGenre || genre.value
    sourceNotice.value = '本机没有保留这份原稿的全文，请重新选择文件；当前故事内容不会被清除。'
    return
  }
  fileName.value = source.fileName || '未命名原稿'
  parsed.value = {
    mode: source.mode,
    chapters: source.chapters,
    charCount: source.charCount,
  }
  episodes.value = source.targetEpisodes || props.initialEpisodes || episodes.value
  genre.value = source.genre || props.initialGenre || genre.value
  showAll.value = false
  expandedChapters.value = []
  previewOpen.value = false
  previewIndex.value = -1
  synopsis.value = buildSynopsis(source.chapters)
  sourceNotice.value = ''
  await nextTick()
  if (analysisTimer) {
    clearTimeout(analysisTimer)
    analysisTimer = undefined
  }
  await runAnalysis()
}

onMounted(() => {
  void loadRestoredSource()
})

function resetImport() {
  analysisSeq += 1
  if (analysisTimer) clearTimeout(analysisTimer)
  parsed.value = null
  fileName.value = ''
  showAll.value = false
  expandedChapters.value = []
  analysis.value = null
  analyzing.value = false
  analysisStage.value = ''
  previewOpen.value = false
  previewIndex.value = -1
  error.value = ''
  if (fileInput.value) fileInput.value.value = ''
}

function chapterBodyId(no: number) {
  return `entry-chapter-body-${props.projectId || 'local'}-${no}`
}

function isExpanded(no: number) {
  return expandedChapters.value.includes(no)
}

function toggleChapter(no: number) {
  expandedChapters.value = isExpanded(no)
    ? expandedChapters.value.filter((row) => row !== no)
    : [...expandedChapters.value, no]
}

function openPreview(no: number) {
  const chapters = parsed.value?.chapters ?? []
  const index = chapters.findIndex((chapter) => chapter.no === no)
  if (index < 0) return
  previewIndex.value = index
  previewOpen.value = true
}

function closePreview() {
  previewOpen.value = false
  previewIndex.value = -1
}

function previewPrev() {
  if (previewIndex.value > 0) previewIndex.value -= 1
}

function previewNext() {
  const total = parsed.value?.chapters.length ?? 0
  if (previewIndex.value < total - 1) previewIndex.value += 1
}

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

/** 导入后自动分析；目标集数或题材一变，分集建议与主题需要重算。 */
async function runAnalysis() {
  if (!parsed.value) return
  const seq = (analysisSeq += 1)
  analyzing.value = true
  error.value = ''
  analysisStage.value = '正在梳理章节与人物…'
  ensureStoryTrace(props.projectId)
  logStoryFlow('entry.analysis.start', {
    chapters: parsed.value.chapters.length,
    chars: parsed.value.charCount,
    targetEpisodes: total.value,
    genre: genre.value,
  })
  await sleep(90)
  if (seq !== analysisSeq) return
  analysisStage.value = '正在归纳主线与冲突…'
  await sleep(90)
  if (seq !== analysisSeq) return
  try {
    const result = analyzeNovel(parsed.value.chapters, total.value, {
      fileName: fileName.value,
      genre: genre.value,
    })
    if (seq !== analysisSeq) return
    analysisStage.value = '正在生成故事方案…'
    await sleep(90)
    if (seq !== analysisSeq) return
    analysis.value = result
    analysisStage.value = ''
    logStoryFlow('entry.analysis.end', {
      characters: result.stats.characters,
      relations: result.stats.relations,
      events: result.stats.events,
      provisional: result.readiness.provisional,
      readiness: result.readiness.ok ? '可进入' : '缺口',
      missing: result.readiness.missing,
    }, result.readiness.ok ? 'info' : 'warn')
    // 故事梗概与一句话严格取自分析结果，避免入口显示与故事页两套口径。
    synopsis.value = result.story.synopsis
  } catch {
    if (seq !== analysisSeq) return
    analysis.value = null
    analysisStage.value = ''
    logStoryFlow('entry.analysis.end', { error: '创作分析没有完成' }, 'error')
    error.value = '创作分析没有完成，可保留章节摘要继续，或重试分析。'
  } finally {
    if (seq === analysisSeq) analyzing.value = false
  }
}

watch(
  [episodes, genre],
  () => {
    if (!parsed.value) return
    if (analysisTimer) clearTimeout(analysisTimer)
    analysisTimer = setTimeout(() => void runAnalysis(), 320)
  },
)

function validate(): boolean {
  error.value = ''
  if (!Number.isInteger(total.value) || total.value < 1 || total.value > 60) {
    error.value = '目标集数写 1 到 60 之间的整数'
    return false
  }
  if (mode.value === 'original') {
    if (oneLine.value.trim().length < 6) {
      error.value = '用一句话写清主角、处境与目标，至少六个字'
      return false
    }
    return true
  }
  if (!parsed.value && synopsis.value.trim().length < 20) {
    error.value = '梗概或片段至少二十个字，后面才好拆集'
    return false
  }
  return true
}

async function applyFile(file: File) {
  parsing.value = true
  error.value = ''
  sourceNotice.value = ''
  try {
    const read = await readNovelFile(file)
    const result = splitNovelChapters(read.text, total.value)
    fileName.value = read.name
    parsed.value = result
    expandedChapters.value = []
    parsing.value = false
    // 导入后先取章节摘要兜底，再触发创作分析覆盖为故事方案。
    synopsis.value = buildSynopsis(result.chapters)
    showAll.value = false
    await runAnalysis()
  } catch (reason) {
    resetImport()
    error.value =
      reason instanceof NovelImportError
        ? reason.message
        : reason instanceof Error
          ? reason.message
          : '文件读取失败'
  } finally {
    parsing.value = false
  }
}

function onPick(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) void applyFile(file)
}

function onDrop(event: DragEvent) {
  dragOver.value = false
  const file = event.dataTransfer?.files?.[0]
  if (file) void applyFile(file)
}

async function submit() {
  if (!validate()) return
  if (mode.value === 'adapt' && parsed.value) {
    if (!analysis.value) await runAnalysis()
    if (!analysis.value) return
    const storyTheme = genre.value.trim() || analysis.value.story.theme
    const story: Record<string, string> = { ...analysis.value.story, theme: storyTheme, targetEpisodes: String(total.value) }
    submitting.value = true
    ensureStoryTrace(props.projectId)
    logStoryFlow('entry.submit.start', {
      chapters: parsed.value.chapters.length,
      storyFields: Object.values(story).filter((value) => String(value ?? '').trim()).length,
      characters: analysis.value.cast.length,
      relations: analysis.value.relations.length,
      boardItems: analysis.value.boardItems.length,
      readiness: analysis.value.readiness.ok ? '可进入' : '缺口',
    })
    // 原稿只用于回撤阅读，不能让本机数据库的阻塞拖住进入故事创作；失败状态由原稿面板提示。
    void saveNovelSource(props.projectId, {
      fileName: fileName.value,
      fileType: fileName.value.split('.').pop()?.toLowerCase() ?? '',
      charCount: parsed.value.charCount,
      mode: parsed.value.mode,
      chapters: parsed.value.chapters,
      importedAt: new Date().toISOString(),
      targetEpisodes: String(total.value),
      genre: genre.value,
    }).then((result) => {
      logStoryFlow('source.save', { ok: result.ok, fallback: Boolean(result.fallback), message: result.message }, result.ok ? 'info' : 'warn')
    })
    submitting.value = false
    const payload: EntryStartPayload = {
      method: 'adapt',
      oneLine: story.oneLine,
      synopsis: story.synopsis,
      theme: storyTheme,
      targetEpisodes: total.value,
      story,
      cast: analysis.value.cast,
      relationRows: analysis.value.relations,
      boardItems: JSON.stringify(analysis.value.boardItems),
      importMeta: JSON.stringify(
        buildImportMeta(fileName.value, fileName.value.split('.').pop()?.toLowerCase() ?? '', parsed.value),
      ),
      analysisSummary: analysisSummary.value,
      goStep: 'story',
    }
    draftEnabled.value = false
    if (props.projectId) clearEntryDraft(userId.value, props.projectId)
    draftRestored.value = false
    emit('submit', payload)
    return
  }
  const payload: EntryStartPayload = {
    method: 'original',
    oneLine: oneLine.value.trim(),
    synopsis: '',
    theme: genre.value.trim(),
    targetEpisodes: total.value,
    goStep: 'story',
  }
  draftEnabled.value = false
  if (props.projectId) clearEntryDraft(userId.value, props.projectId)
  draftRestored.value = false
  emit('submit', payload)
}
</script>

<style scoped>
.entry-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-interactive-line);
  border-radius: 10px;
}

.entry-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.entry-head b {
  font-size: 14px;
  font-weight: 650;
  letter-spacing: -0.01em;
  color: var(--ds-text-primary);
}

.entry-head small {
  display: block;
  margin-top: 3px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.entry-tag {
  flex: none;
  padding: 3px 8px;
  font-size: 10px;
  color: var(--ds-interactive);
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  border-radius: 999px;
}

.methods {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.methods button {
  display: grid;
  gap: 4px;
  padding: 10px 12px;
  text-align: left;
  cursor: pointer;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.methods button:hover {
  border-color: var(--ds-border-strong);
}

.methods button.is-on {
  background: var(--ds-interactive-soft);
  border-color: var(--ds-interactive-line);
}

.methods button:focus-visible {
  outline: 2px solid var(--ds-focus-ring);
  outline-offset: 1px;
}

.methods b {
  font-size: 12px;
  font-weight: 600;
  color: var(--ds-text-primary);
}

.methods small {
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ds-text-muted);
}

.field {
  display: grid;
  gap: 5px;
}

.field > span {
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.field textarea,
.field input {
  width: 100%;
  padding: 8px 10px;
  font-family: inherit;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ds-text-primary);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.field textarea {
  resize: vertical;
}

.field textarea:focus,
.field input:focus {
  outline: 2px solid var(--ds-focus-ring);
  outline-offset: 1px;
}

.pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 140px;
  gap: 8px;
}

.dropzone {
  position: relative;
  display: grid;
  justify-items: center;
  gap: 6px;
  padding: 20px 16px;
  text-align: center;
  background: var(--ds-surface-2);
  border: 1px dashed var(--ds-border-strong);
  border-radius: 10px;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.dropzone.is-over {
  background: var(--ds-interactive-soft);
  border-color: var(--ds-interactive);
}

.dropzone.is-busy {
  opacity: 0.72;
}

.dropzone b {
  font-size: 12px;
  color: var(--ds-text-primary);
}

.dropzone small {
  max-width: 48ch;
  font-size: 10.5px;
  line-height: 1.55;
  color: var(--ds-text-muted);
}

.file-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.ghost-btn,
.link-btn {
  padding: 6px 10px;
  font-size: 11px;
  color: var(--ds-text-secondary);
  cursor: pointer;
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.ghost-btn:hover {
  color: var(--ds-text-primary);
  border-color: var(--ds-border-strong);
}

.link-btn {
  justify-self: start;
  padding: 0;
  color: var(--ds-interactive);
  background: transparent;
  border: 0;
}

.link-btn:hover {
  text-decoration: underline;
}

.parsed {
  display: grid;
  gap: 8px;
  padding: 12px;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 10px;
}

.parsed header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.parsed header b {
  font-size: 12px;
  color: var(--ds-text-primary);
}

.parsed header small {
  display: block;
  margin-top: 4px;
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ds-text-muted);
}

.chapter-list {
  display: grid;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.chapter-item {
  background: var(--ds-surface-1);
  border: 1px solid transparent;
  border-radius: var(--radius-s);
}

.chapter-item:has(.chapter-toggle[aria-expanded='true']) {
  border-color: var(--ds-interactive-line);
}

.chapter-row {
  display: flex;
  align-items: center;
  gap: 4px;
  padding-right: 6px;
}

.chapter-toggle {
  display: grid;
  flex: 1;
  grid-template-columns: 26px minmax(0, 1fr) auto 14px;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  padding: 6px 8px;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: var(--radius-s);
}

.chapter-toggle:hover {
  background: var(--ds-surface-2);
}

.chapter-toggle:focus-visible,
.chapter-preview:focus-visible,
.chapter-modal-close:focus-visible,
.chapter-modal-body:focus-visible {
  outline: 2px solid var(--ds-focus-ring);
  outline-offset: 1px;
}

.chapter-no {
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ds-text-muted);
}

.chapter-toggle b {
  overflow: hidden;
  font-size: 11.5px;
  font-weight: 580;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chapter-toggle small {
  font-size: 10px;
  color: var(--ds-text-muted);
  white-space: nowrap;
}

.chapter-chevron {
  width: 7px;
  height: 7px;
  border-right: 1px solid var(--ds-text-muted);
  border-bottom: 1px solid var(--ds-text-muted);
  transform: rotate(-45deg);
  transition: transform 0.15s ease;
}

.chapter-chevron.is-open {
  transform: rotate(45deg);
}

.chapter-preview {
  padding: 4px 8px;
  font-family: inherit;
  font-size: 10.5px;
  color: var(--ds-interactive);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--ds-interactive-line);
  border-radius: var(--radius-s);
}

.chapter-preview:hover {
  background: var(--ds-interactive-soft);
}

.chapter-excerpt {
  max-height: 220px;
  margin: 0;
  padding: 0 12px 10px 42px;
  overflow: auto;
  font-size: 11px;
  line-height: 1.75;
  color: var(--ds-text-secondary);
  white-space: pre-wrap;
}

.analysis-state,
.analysis-done {
  display: grid;
  gap: 4px;
  padding: 10px 12px;
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-interactive-line);
  border-radius: var(--radius-s);
}

.analysis-state {
  grid-template-columns: 16px minmax(0, 1fr);
  align-items: center;
}

.analysis-state b,
.analysis-done b {
  display: block;
  font-size: 11.5px;
  color: var(--ds-text-primary);
}

.analysis-state small,
.analysis-done small {
  display: block;
  margin-top: 2px;
  font-size: 10.5px;
  line-height: 1.55;
  color: var(--ds-text-muted);
}

.analysis-dot {
  width: 8px;
  height: 8px;
  background: var(--ds-interactive);
  border-radius: 50%;
  box-shadow: 0 0 0 4px var(--ds-interactive-soft);
  animation: analysis-pulse 1.2s ease-in-out infinite;
}

.analysis-done-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.analysis-done p {
  margin: 2px 0 0;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ds-text-secondary);
}

.analysis-gap {
  padding: 7px 9px;
  color: var(--ds-text-primary) !important;
  background: color-mix(in srgb, var(--ds-warning, #d6a84f) 12%, transparent);
  border-left: 2px solid var(--ds-warning, #d6a84f);
  border-radius: 4px;
}

.analysis-gap b {
  display: inline;
  font-size: 10.5px;
}

.analysis-cast {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 2px;
}

.analysis-cast span {
  padding: 2px 8px;
  font-size: 10px;
  color: var(--ds-text-secondary);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 999px;
}

@keyframes analysis-pulse {
  0%, 100% { opacity: 0.5; }
  50% { opacity: 1; }
}

.chapter-modal-mask {
  position: fixed;
  inset: 0;
  z-index: 120;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgb(0 0 0 / 62%);
}

.chapter-modal {
  display: flex;
  flex-direction: column;
  width: min(720px, 100%);
  max-height: min(78vh, 760px);
  overflow: hidden;
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border-strong);
  border-radius: 12px;
  box-shadow: 0 24px 64px rgb(0 0 0 / 45%);
}

.chapter-modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px;
  border-bottom: 1px solid var(--ds-border);
}

.chapter-modal-position {
  display: block;
  margin-bottom: 4px;
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ds-text-muted);
}

.chapter-modal-head b {
  display: block;
  font-size: 14px;
  color: var(--ds-text-primary);
}

.chapter-modal-head small {
  display: block;
  margin-top: 4px;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.chapter-modal-close {
  flex: 0 0 auto;
  min-height: 32px;
  padding: 6px 10px;
  font-family: inherit;
  font-size: 11px;
  color: var(--ds-text-secondary);
  cursor: pointer;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.chapter-modal-body {
  flex: 1;
  min-height: 200px;
  padding: 16px 20px;
  overflow: auto;
  outline-offset: -2px;
}

.chapter-modal-body p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.9;
  color: var(--ds-text-secondary);
  white-space: pre-wrap;
}

.chapter-modal-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-top: 1px solid var(--ds-border);
}

.chapter-modal-foot span {
  font-family: var(--mono);
  font-size: 10px;
  color: var(--ds-text-muted);
}

.chapter-modal-foot .ghost-btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.draft-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 11px;
  color: var(--ds-text-muted);
}

.draft-hint button {
  padding: 4px 0;
  font-size: 11px;
  color: var(--ds-interactive);
  cursor: pointer;
  background: transparent;
  border: 0;
}

.draft-hint button:hover {
  text-decoration: underline;
}

.error {
  margin: 0;
  font-size: 11px;
  color: var(--ds-danger);
}

.entry-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--ds-border);
}

.entry-foot small {
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.action {
  height: 28px;
  padding: 0 10px;
  font-size: 11px;
  color: var(--ds-text-secondary);
  cursor: pointer;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.action:hover {
  color: var(--ds-text-primary);
  border-color: var(--ds-border-strong);
}

.action.is-primary {
  color: var(--ds-on-interactive);
  background: var(--ds-interactive);
  border-color: var(--ds-interactive);
}

.action:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

@media (max-width: 720px) {
  .methods,
  .pair {
    grid-template-columns: minmax(0, 1fr);
  }

  .entry-foot {
    align-items: flex-start;
    flex-direction: column;
  }

  .actions {
    flex-wrap: wrap;
  }

  .chapter-toggle {
    grid-template-columns: 22px minmax(0, 1fr) 14px;
  }

  .chapter-toggle small {
    display: none;
  }

  .chapter-excerpt {
    padding-left: 12px;
  }

  .chapter-modal-mask {
    align-items: stretch;
    padding: 0;
  }

  .chapter-modal {
    width: 100%;
    max-height: 100vh;
    border: 0;
    border-radius: 0;
  }

  .chapter-modal-head,
  .chapter-modal-body,
  .chapter-modal-foot {
    padding-right: 16px;
    padding-left: 16px;
  }
}
</style>
