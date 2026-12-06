<template>
  <section class="sde">
    <header class="sde-head">
      <div>
        <b>剧本正文</b>
        <small>按集 → 场次 → 动作、对白、人物行为、旁白、情境说明与转场组织；停止输入约一秒自动保存，也可按保存按钮立即落盘</small>
      </div>
      <div class="sde-actions">
        <span class="sde-save" :class="`is-${saveState}`">{{ saveLabel }}</span>
        <button v-if="saveState === 'error'" type="button" class="sde-btn is-primary" @click="saveNow">重试保存</button>
        <button type="button" class="sde-btn" @click="findOpen = !findOpen">{{ findOpen ? '收起查找' : '查找替换' }}</button>
        <button type="button" class="sde-btn" @click="openSceneModal">新增场次</button>
        <button type="button" class="sde-btn" @click="openStructureCandidate">生成场次结构</button>
        <!-- 两个按场生成的动作收进“更多”，把标题说明从折行里放出来；菜单可键盘进出、点外关闭。 -->
        <div ref="moreRef" class="sde-more" :class="{ 'is-open': moreOpen }">
          <button
            type="button"
            class="sde-btn is-more"
            aria-haspopup="menu"
            :aria-expanded="moreOpen"
            @click="toggleMore"
            @keydown.esc.stop="closeMore()"
          >
            更多<span aria-hidden="true">▾</span>
          </button>
          <div v-if="moreOpen" class="sde-more-menu" role="menu" aria-label="按场生成" @keydown.esc.stop="closeMore(true)">
            <button type="button" role="menuitem" :disabled="!activeScene" @click="pickMore('content')">
              <b>逐场生成</b>
              <small>按当前场次的地点、人物与目标生成动作和对白候选</small>
            </button>
            <button type="button" role="menuitem" :disabled="!activeScene" @click="pickMore('continue')">
              <b>续写本场</b>
              <small>接着本场最后一段往下写，不改动已有内容</small>
            </button>
          </div>
        </div>
      </div>
    </header>

    <p v-if="localDraft" class="sde-status is-draft" role="status">
      <span>本地还有一份没同步到服务器的正文，可能是上次保存失败留下的</span>
      <button type="button" class="sde-link" @click="restoreLocalDraft">恢复这份草稿</button>
      <button type="button" class="sde-link" @click="dropLocalDraft">丢弃</button>
    </p>

    <div v-if="findOpen" class="sde-find" role="search">
      <input
        v-model="findText"
        placeholder="查找台词或动作；组合键加 F 可随时唤起"
        aria-label="查找内容"
        @keydown.enter.prevent="gotoHit(1)"
      />
      <span class="sde-find-count">
        {{ findText.trim() ? `${findHits.length ? findIndex + 1 : 0} / ${findHits.length}` : '输入关键词' }}
      </span>
      <button type="button" class="sde-tool" aria-label="上一个命中" title="上一个" :disabled="!findHits.length" @click="gotoHit(-1)">↑</button>
      <button type="button" class="sde-tool" aria-label="下一个命中" title="下一个" :disabled="!findHits.length" @click="gotoHit(1)">↓</button>
      <input v-model="replaceText" placeholder="替换为" aria-label="替换为" />
      <button type="button" class="sde-btn" :disabled="!findHits.length" @click="replaceAll">全部替换</button>
      <span v-if="findMessage" class="sde-find-msg">{{ findMessage }}</span>
      <button type="button" class="sde-tool" aria-label="关闭查找" title="关闭" @click="findOpen = false">×</button>
    </div>

    <!-- 准入状态：检查项与交付门禁合成一条，先给结论，展开才看明细，避免两条横幅叠在正文上方。 -->
    <div class="sde-gate" :class="{ 'is-ok': gate?.ok && !checksPending.length && scriptDoc.structureConfirmed }" role="status">
      <div class="sde-gate-head">
        <b>{{ gatePending.length ? `还差 ${gatePending.length} 项才能提交审核` : '可提交剧本审核' }}</b>
        <span class="sde-gate-summary">
          检查{{ checksPending.length ? ` ${checksPending.length} 项待确认` : '四项通过' }} · 场次结构{{ scriptDoc.structureConfirmed ? '已确认' : '待确认' }}
        </span>
        <button type="button" class="sde-link" :aria-expanded="checkOpen" @click="checkOpen = !checkOpen">
          {{ checkOpen ? '收起明细' : '查看明细' }}
        </button>
      </div>
      <div class="sde-gate-pending">
        <span v-for="item in gatePending.slice(0, 4)" :key="item.key">{{ item.label }}：{{ item.note }}</span>
        <span v-if="gatePending.length > 4">另有 {{ gatePending.length - 4 }} 项待补齐</span>
        <span v-if="!gatePending.length">场次字段、内容块与结构确认齐备，可以提交剧本审核</span>
      </div>
    </div>

    <div v-if="checkOpen" class="sde-check">
      <article v-for="check in checks" :key="check.key" :class="{ 'is-ok': check.ok }">
        <b>{{ check.label }}</b>
        <span v-for="item in check.items.slice(0, 4)" :key="item">{{ item }}</span>
        <span v-if="!check.items.length">未发现问题</span>
      </article>
    </div>

    <div v-if="scenes.length" class="sde-body">
      <nav class="sde-rail" aria-label="场次目录">
        <div
          v-for="(scene, index) in scenes"
          :key="scene.id"
          class="sde-scene"
          :class="{
            'is-on': scene.id === activeId,
            'is-drag': dragIndex === index,
            'is-focus': scene.id === focusScene,
            'is-over-top': dragOver === index && dragOverEdge === 'top',
            'is-over-bottom': dragOver === index && dragOverEdge === 'bottom',
          }"
          draggable="true"
          @dragstart="startDrag(index, $event)"
          @dragover="overScene(index, $event)"
          @dragleave="clearDragOver"
          @drop.prevent="dropAt(index)"
          @dragend="clearDragOver"
        >
          <button
            type="button"
            class="sde-scene-pick"
            :data-scene-id="scene.id"
            :aria-current="scene.id === activeId ? 'true' : undefined"
            @click="activeId = scene.id"
            @keydown.alt.up.prevent="moveScene(index, -1)"
            @keydown.alt.down.prevent="moveScene(index, 1)"
          >
            <span class="sde-scene-no">{{ scene.no }}</span>
            <span class="sde-scene-main">
              <b>{{ isUnfilled(scene.location) ? '未写场景' : scene.location }}</b>
              <small>{{ scene.space || '内外景待定' }} · {{ scene.time || '时间待定' }} · {{ scene.blocks.length }} 段</small>
              <small v-if="gapOfScene(scene).length" class="sde-warn">{{ gapOfScene(scene).join(' · ') }}</small>
            </span>
          </button>
          <span class="sde-scene-tools">
            <button type="button" class="sde-tool" title="上移场次" aria-label="上移场次" :disabled="index === 0" @click.stop="moveScene(index, -1)">↑</button>
            <button type="button" class="sde-tool" title="下移场次" aria-label="下移场次" :disabled="index === scenes.length - 1" @click.stop="moveScene(index, 1)">↓</button>
          </span>
        </div>
        <p class="sde-rail-note">拖动场次可调整顺序；换地点时会提示补转场说明。</p>
      </nav>

      <article v-if="activeScene" class="sde-sheet">
        <header class="sde-scene-head">
          <label>
            <span>场次号</span>
            <input v-model="activeScene.no" aria-label="场次号" @input="touch" />
          </label>
          <label :class="{ 'is-warn': isUnfilled(activeScene.location) }">
            <span>场景 / 地点</span>
            <input
              v-model="activeScene.location"
              placeholder="例如 旧城邮局 · 柜台"
              :aria-describedby="isUnfilled(activeScene.location) ? 'sde-loc-warn' : undefined"
              @input="touch"
            />
            <em v-if="isUnfilled(activeScene.location)" id="sde-loc-warn" class="sde-field-warn">地点没写，下游场景需求会算作待补</em>
          </label>
          <label>
            <span>内外景</span>
            <select v-model="activeScene.space" aria-label="内外景" @change="touch">
              <option value="">待定</option>
              <option v-for="item in SPACE_OPTIONS" :key="item" :value="item">{{ item }}</option>
            </select>
          </label>
          <label>
            <span>时间</span>
            <input v-model="activeScene.time" placeholder="日 / 夜 / 黄昏" @input="touch" />
          </label>
          <button type="button" class="sde-delete" @click="removeScene(activeScene.id)">删除本场</button>
        </header>

        <label class="sde-goal" :class="{ 'is-focus': focusScene && !focusBlock && activeScene.id === focusScene }">
          <span>场次目标</span>
          <input v-model="activeScene.goal" placeholder="本场要完成什么，结束时局面有什么变化" @input="touch" />
        </label>

        <div class="sde-cast">
          <span>出场人物</span>
          <em v-for="name in activeScene.chars" :key="name">
            {{ name }}
            <button type="button" class="sde-cast-remove" :aria-label="`移除人物 ${name}`" title="移除人物" @click="removeCast(name)">×</button>
          </em>
          <select :value="''" aria-label="添加人物" @change="addCast($event)">
            <option value="">+ 添加人物</option>
            <option v-for="name in availableCast" :key="name" :value="name">{{ name }}</option>
          </select>
          <input
            v-if="!characterNames.length"
            class="sde-cast-input"
            placeholder="人物体系为空，可直接输入姓名"
            @change="addCastText($event)"
          />
        </div>

        <div class="sde-blocks">
          <div v-for="(block, index) in activeScene.blocks" :key="block.id" class="sde-block" :class="[`is-${block.type}`, { 'is-focus': block.id === focusBlock }]">
            <header>
              <select v-model="block.type" aria-label="内容类型" @change="touch">
                <option v-for="type in SCRIPT_BLOCK_TYPES" :key="type.key" :value="type.key">{{ type.label }}</option>
              </select>
              <select v-if="block.type === 'dialogue'" v-model="block.speaker" aria-label="说话人" :class="{ 'is-warn': speakerGap(block) }" :aria-describedby="speakerGap(block) ? `sde-spk-${block.id}` : undefined" @change="touch">
                <option value="">选择人物</option>
                <option v-for="person in castOptions" :key="person" :value="person">{{ person }}</option>
              </select>
              <span v-if="speakerGap(block)" :id="`sde-spk-${block.id}`" class="sde-block-warn">未标说话人</span>
              <input
                v-if="block.type === 'dialogue'"
                v-model="block.tone"
                class="sde-tone"
                aria-label="语气与情绪"
                placeholder="语气与情绪，例如 压着火"
                @input="touch"
              />
              <span class="sde-block-tools">
                <button type="button" class="sde-tool" title="AI 扩写本段" @click="openExpandCandidate(block)">扩写</button>
                <button type="button" class="sde-tool" title="AI 局部重写本段" @click="openRewriteCandidate(block)">重写</button>
                <button type="button" class="sde-tool" title="上移本段" aria-label="上移本段" :disabled="index === 0" @click="moveBlock(index, -1)">↑</button>
                <button type="button" class="sde-tool" title="下移本段" aria-label="下移本段" :disabled="index === activeScene.blocks.length - 1" @click="moveBlock(index, 1)">↓</button>
                <button type="button" class="sde-tool is-danger" title="删除本段" aria-label="删除本段" @click="removeBlock(index)">×</button>
              </span>
            </header>
            <textarea
              v-model="block.text"
              :data-block-id="block.id"
              :rows="block.type === 'dialogue' ? 2 : 3"
              :placeholder="hintOf(block.type)"
              @input="touch"
              @keydown.enter="onBlockEnter(index, $event)"
            />
          </div>
          <p v-if="!activeScene.blocks.length" class="sde-empty">本场还没有内容，先新增动作、对白、人物行为、旁白、情境说明或转场。</p>
        </div>

        <footer class="sde-foot">
          <button v-for="type in SCRIPT_BLOCK_TYPES" :key="type.key" type="button" class="sde-add" @click="addBlock(type.key)">
            + {{ type.label }}
          </button>
          <span class="sde-foot-end">
            <button v-if="activeScene.blocks.length" type="button" class="sde-add is-ai" @click="openDialogueCandidate">AI 补一句对白</button>
            <button
              type="button"
              class="sde-enter"
              :aria-pressed="enterBlock"
              :title="enterBlock ? '回车在当前段之后新建同类型段落；换档键加回车才是换行' : '回车只换行，不新建段落'"
              @click="toggleEnterBlock"
            >
              回车新建段落 · {{ enterBlock ? '开' : '关' }}
            </button>
          </span>
        </footer>
      </article>
    </div>

    <p v-else class="sde-empty">
      本集还没有正文场次。可以用「生成场次结构」按本集大纲排场，或手动「新增场次」开始写。
      <span v-if="shots.length" class="sde-empty-note">本集分镜已排 {{ shots.length }} 镜，场次正文仍待补。</span>
    </p>

    <div v-if="modal === 'scene'" class="sde-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="sde-modal" role="dialog" aria-modal="true" aria-labelledby="sde-scene-title" tabindex="-1">
        <header><b id="sde-scene-title">新增场次</b><button type="button" aria-label="关闭" @click="modal = ''">×</button></header>
        <div class="sde-modal-body">
          <div class="sde-form">
            <label><span>场景 / 地点</span><input v-model="draft.location" placeholder="例如 旧城邮局 · 柜台" /></label>
            <label>
              <span>内外景</span>
              <select v-model="draft.space">
                <option value="">待定</option>
                <option v-for="item in SPACE_OPTIONS" :key="item" :value="item">{{ item }}</option>
              </select>
            </label>
            <label><span>时间</span><input v-model="draft.time" placeholder="日 / 夜 / 黄昏" /></label>
            <label class="is-wide"><span>场次目标</span><input v-model="draft.goal" placeholder="本场要完成什么" /></label>
          </div>
          <div class="sde-cast">
            <span>出场人物</span>
            <em v-for="name in draft.chars" :key="name">
              {{ name }}
              <button type="button" class="sde-cast-remove" :aria-label="`移除人物 ${name}`" title="移除人物" @click="draft.chars = draft.chars.filter((row) => row !== name)">×</button>
            </em>
            <select :value="''" aria-label="添加人物" @change="addDraftCast($event)">
              <option value="">+ 添加人物</option>
              <option v-for="name in draftCastOptions" :key="name" :value="name">{{ name }}</option>
            </select>
          </div>
        </div>
        <footer>
          <button type="button" class="sde-btn" @click="modal = ''">取消</button>
          <button type="button" class="sde-btn is-primary" @click="createScene">创建场次</button>
        </footer>
      </div>
    </div>

    <div v-if="modal === 'candidate' && candidate" class="sde-mask" @click.self="modal = ''">
      <div ref="modalPanel" class="sde-modal is-wide" role="dialog" aria-modal="true" aria-labelledby="sde-candidate-title" tabindex="-1">
        <header><b id="sde-candidate-title">{{ candidate.title }}</b><button type="button" aria-label="关闭" @click="modal = ''">×</button></header>
        <div class="sde-modal-body">
          <p class="sde-note">{{ candidate.note }}</p>
          <div class="sde-diff">
            <div v-for="line in candidate.diff" :key="line">{{ line }}</div>
          </div>
          <div v-if="candidate.preview.length" class="sde-preview">
            <article v-for="row in candidate.preview" :key="row.id">
              <b>{{ row.no }} · {{ row.location || '地点待定' }}</b>
              <small>{{ row.space || '内外景待定' }} · {{ row.time || '时间待定' }} · {{ row.chars.join('、') || '人物待定' }}</small>
              <span>{{ row.goal || '未写场次目标' }}</span>
            </article>
          </div>
          <p class="sde-note">采用后只替换本次涉及的{{ candidate.kind === 'structure' ? '场次结构' : '本场内容' }}，其它场次保持不变。</p>
        </div>
        <footer>
          <button type="button" class="sde-btn" @click="modal = ''">放弃</button>
          <button type="button" class="sde-btn" @click="regenerateCandidate">继续修改</button>
          <button type="button" class="sde-btn" @click="restoreCandidate">恢复原内容</button>
          <button type="button" class="sde-btn is-primary" @click="applyCandidate">采用</button>
        </footer>
      </div>
    </div>
    <div v-if="undoState" class="sde-undo" role="status">
      <span>{{ undoState.label }}</span>
      <button type="button" class="sde-undo-run" @click="runUndo">撤销</button>
      <button type="button" class="sde-tool" title="关闭提示" aria-label="关闭撤销提示" @click="dismissUndo">×</button>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 结构化分集剧本：场次字段、六类内容块、拖动排序、分层生成候选与四态自动保存。 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { Row } from '../../../../services/types.ts'
import {
  SCRIPT_BLOCK_TYPES,
  SPACE_OPTIONS,
  blockDiff,
  checkEpisodeScriptGate,
  continueSceneBlocks,
  describeDiff,
  docFromShots,
  expandBlockText,
  generateDialogueBlock,
  generateSceneBlocks,
  generateSceneStructure,
  parseScriptDoc,
  rewriteBlockText,
  sceneChecks,
  serializeScriptDoc,
  type ScriptBlock,
  type ScriptBlockType,
  type ScriptDoc,
  type ScriptOutline,
  type ScriptScene,
} from '../domain/episode-script'
import { isUnfilled, sceneFieldGaps } from '../domain/unfilled'

type SaveState = 'saved' | 'dirty' | 'saving' | 'error'

interface Candidate {
  kind: 'structure' | 'content' | 'continue' | 'dialogue' | 'expand' | 'rewrite'
  title: string
  note: string
  diff: string[]
  preview: ScriptScene[]
  before: ScriptScene[]
  after: ScriptScene[]
  sceneId: string
  blockId: string
  variant: number
}

const props = defineProps<{
  ep: number
  doc?: string
  shots: Row[]
  characters: Row[]
  locations: Row[]
  outline?: ScriptOutline
  persist: (doc: string) => Promise<void>
  focus?: { ep: number; scene?: string; block?: string; at: number } | null
}>()

const emit = defineEmits<{
  (event: 'dirty', value: boolean): void
  (event: 'structure-confirm'): void
}>()

const scenes = ref<ScriptScene[]>([])
const structureConfirmed = ref('')
const activeId = ref('')
const saveState = ref<SaveState>('saved')
const checkOpen = ref(false)
const modal = ref<'' | 'scene' | 'candidate'>('')
const candidate = ref<Candidate | null>(null)
const dragIndex = ref(-1)
/** 拖拽经过的场次与落点边缘：没有这条指示，用户看不清会插到哪两场之间。 */
const dragOver = ref(-1)
const dragOverEdge = ref<'top' | 'bottom'>('top')
const focusBlock = ref('')
const focusScene = ref('')
/** 删除是高频动作，改成即时生效加撤销条，避免为每次删块弹一次确认打断写作。 */
const undoState = ref<{ label: string; run: () => void } | null>(null)
const modalPanel = ref<HTMLElement | null>(null)
/** “更多”菜单：两个按场生成动作收在这里，点外或按 Esc 关闭。 */
const moreOpen = ref(false)
const moreRef = ref<HTMLElement | null>(null)

function toggleMore() {
  moreOpen.value = !moreOpen.value
  if (!moreOpen.value) return
  /** 点按默认会把焦点留在按钮上，等这一拍过去再把焦点交给第一项，键盘用户按一次就能选。 */
  setTimeout(() => moreRef.value?.querySelector<HTMLElement>('[role="menuitem"]')?.focus(), 30)
}

function closeMore(refocus = false) {
  moreOpen.value = false
  if (refocus) moreRef.value?.querySelector<HTMLElement>('.sde-btn.is-more')?.focus()
}

function onMoreOutside(event: MouseEvent) {
  if (!moreOpen.value) return
  if (moreRef.value?.contains(event.target as Node)) return
  moreOpen.value = false
}

/** 选中菜单项后先收起再执行，避免候选弹层压在菜单上。 */
function pickMore(kind: 'content' | 'continue') {
  moreOpen.value = false
  if (kind === 'content') openContentCandidate()
  else openContinueCandidate()
}
/** 保存失败时留在本地的一份正文，重进这一集可以恢复，避免网络抖动直接吞掉一屏字。 */
const route = useRoute()
const localDraft = ref('')
const draftKey = computed(() => {
  const project = String(route.query.project ?? '')
  return project ? `sp-script-draft:${project}:${props.ep}` : ''
})
const draft = ref({ location: '', space: '内景', time: '日', goal: '', chars: [] as string[] })
let timer: ReturnType<typeof setTimeout> | undefined
let undoTimer: ReturnType<typeof setTimeout> | undefined
let focusTimer: ReturnType<typeof setTimeout> | undefined
let loadedEp = 0

const scriptDoc = computed<ScriptDoc>(() => ({ scenes: scenes.value, structureConfirmed: structureConfirmed.value }))
const characterNames = computed(() => props.characters.map((row) => String(row.name ?? '')).filter(Boolean))
const castOptions = computed(() => [...new Set([...characterNames.value, ...(props.outline?.characters ? splitNames(props.outline.characters) : [])])])
const availableCast = computed(() => {
  const used = new Set(activeScene.value?.chars ?? [])
  return castOptions.value.filter((name) => !used.has(name))
})
const draftCastOptions = computed(() => castOptions.value.filter((name) => !draft.value.chars.includes(name)))
const activeScene = computed(() => scenes.value.find((scene) => scene.id === activeId.value) ?? scenes.value[0])
/** 场次条上的缺口小字：缺地点、有对白没标说话人。与交接门禁的待补口径同源。 */
function gapOfScene(scene: ScriptScene): string[] {
  return sceneFieldGaps(scene)
}

/** 这一句有正文却没标说话人：下拉标橙框，旁边出一行小字。 */
function speakerGap(block: ScriptBlock): boolean {
  return block.type === 'dialogue' && String(block.text ?? '').trim() !== '' && isUnfilled(block.speaker)
}
const checks = computed(() => sceneChecks(scenes.value, characterNames.value))
const gate = computed(() => checkEpisodeScriptGate(scriptDoc.value, characterNames.value))
/** 交付门禁只展示未通过项，避免把已满足的检查堆在正文上方。 */
const gatePending = computed(() => gate.value.checks.filter((item) => !item.ok))
/** 检查摘要只看未通过项，结构确认单独一句，不与检查项重复计数。 */
const checksPending = computed(() => checks.value.filter((check) => !check.ok))
const saveLabel = computed(() => {
  if (saveState.value === 'saving') return '正在保存'
  if (saveState.value === 'error') return '保存失败'
  if (saveState.value === 'dirty') return '存在未保存修改'
  return '已保存'
})

function splitNames(value: string): string[] {
  return [...new Set(String(value).split(/[、,，;；/]/).map((row) => row.trim()).filter(Boolean))]
}

function blockOf(type: ScriptBlockType, value = '', speaker = '', tone = ''): ScriptBlock {
  return { id: `b-${Math.random().toString(36).slice(2, 9)}`, type, speaker, tone, text: value }
}

function hintOf(type: ScriptBlockType): string {
  return SCRIPT_BLOCK_TYPES.find((entry) => entry.key === type)?.hint ?? ''
}

/** 没有正文时按已有分镜搭一份可编辑骨架，保证旧项目打开即可继续写。 */
function fromShots(): ScriptScene[] {
  return docFromShots(props.shots, props.locations)
}

function load() {
  loadedEp = props.ep
  if (timer) clearTimeout(timer)
  timer = undefined
  const parsed = parseScriptDoc(props.doc)
  scenes.value = parsed.scenes.length ? parsed.scenes : fromShots()
  structureConfirmed.value = parsed.structureConfirmed
  activeId.value = scenes.value[0]?.id ?? ''
  saveState.value = 'saved'
  emit('dirty', false)
  const saved = readDraft()
  localDraft.value = saved && saved !== (props.doc ?? '') ? saved : ''
}

function readDraft(): string {
  if (!draftKey.value) return ''
  try {
    return localStorage.getItem(draftKey.value) ?? ''
  } catch {
    return ''
  }
}

function writeDraft(payload: string) {
  if (!draftKey.value) return
  try {
    localStorage.setItem(draftKey.value, payload)
  } catch {
    // 本地存储不可用时只保留错误状态，正文仍在内存里，重试仍可继续。
  }
}

function clearDraft() {
  localDraft.value = ''
  if (!draftKey.value) return
  try {
    localStorage.removeItem(draftKey.value)
  } catch {
    // 忽略清理失败，下次保存成功会再清一次。
  }
}

/** 恢复本地草稿属于可逆操作，给撤销条，避免一按就把服务器上的版本盖掉。 */
function restoreLocalDraft() {
  if (!localDraft.value) return
  const parsed = parseScriptDoc(localDraft.value)
  if (!parsed.scenes.length) {
    dropLocalDraft()
    return
  }
  const snapshot = serializeScriptDoc(scriptDoc.value)
  const snapshotConfirmed = structureConfirmed.value
  scenes.value = parsed.scenes
  structureConfirmed.value = parsed.structureConfirmed
  activeId.value = scenes.value[0]?.id ?? ''
  localDraft.value = ''
  touch()
  pushUndo('已恢复本地草稿', () => {
    scenes.value = parseScriptDoc(snapshot).scenes
    structureConfirmed.value = snapshotConfirmed
    activeId.value = scenes.value[0]?.id ?? ''
    touch()
  })
}

function dropLocalDraft() {
  clearDraft()
}

watch(() => props.ep, load, { immediate: true })

watch(
  () => props.doc,
  (value) => {
    if (!value || loadedEp !== props.ep) return
    if (value === serializeScriptDoc(scriptDoc.value)) return
    if (saveState.value === 'dirty' || saveState.value === 'saving') return
    const parsed = parseScriptDoc(value)
    scenes.value = parsed.scenes
    structureConfirmed.value = parsed.structureConfirmed
    activeId.value = scenes.value.some((scene) => scene.id === activeId.value) ? activeId.value : scenes.value[0]?.id ?? ''
  },
)

function touch() {
  saveState.value = 'dirty'
  emit('dirty', true)
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => void saveNow(), 900)
}

/** 审核定位：选中命中场次、滚动到命中段落并短暂高亮。切页时正文尚未装载，先挂起再补一次。 */
let pendingFocus: { ep: number; scene?: string; block?: string } | null = null

function applyFocus(target: { ep: number; scene?: string; block?: string }) {
  if (target.scene && scenes.value.some((scene) => scene.id === target.scene)) {
    activeId.value = target.scene
    pendingFocus = null
  } else if (target.scene) {
    pendingFocus = target
  }
  focusScene.value = target.scene ?? ''
  focusBlock.value = target.block ?? ''
  void nextTick(() => {
    const node = focusBlock.value ? document.querySelector('.sde-block.is-focus') : document.querySelector('.sde-goal.is-focus')
    node?.scrollIntoView({ block: 'center' })
  })
  if (focusTimer) clearTimeout(focusTimer)
  focusTimer = setTimeout(() => {
    focusBlock.value = ''
    focusScene.value = ''
  }, 3600)
}

watch(
  () => props.focus?.at,
  () => {
    const target = props.focus
    if (!target || target.ep !== props.ep) return
    applyFocus(target)
  },
  { immediate: true },
)

/** 正文装载完成后补一次定位，避免切页瞬间找不到命中场次。 */
watch(
  () => scenes.value.map((scene) => scene.id).join(','),
  () => {
    if (!pendingFocus || pendingFocus.ep !== props.ep) return
    applyFocus(pendingFocus)
  },
)

/** 保存后回读父级正文，确认写入成功才回到“已保存”，否则停在“保存失败”。 */
async function saveNow(): Promise<boolean> {
  if (timer) clearTimeout(timer)
  timer = undefined
  /** 失败态也要放行，重试保存才能真的再写一次；只有已保存且无改动时才直接返回。 */
  if (saveState.value !== 'dirty' && saveState.value !== 'error') return true
  const payload = serializeScriptDoc(scriptDoc.value)
  saveState.value = 'saving'
  try {
    await props.persist(payload)
    await nextTick()
    if (props.doc !== payload) throw new Error('正文没有写回工作区')
    saveState.value = 'saved'
    emit('dirty', false)
    clearDraft()
    return true
  } catch {
    saveState.value = 'error'
    emit('dirty', true)
    writeDraft(payload)
    return false
  }
}

async function flush(): Promise<boolean> {
  if (saveState.value === 'dirty') return saveNow()
  return saveState.value !== 'error'
}

defineExpose({ flush })

/* ---------------- 当集查找与替换 ---------------- */

const findOpen = ref(false)
const findText = ref('')
const replaceText = ref('')
const findIndex = ref(0)
const findMessage = ref('')

interface FindHit {
  sceneId: string
  sceneNo: string
  blockId: string
}

/** 只查内容块正文：场次字段量少，混进来反而让命中数虚高、跳转落点不明。 */
const findHits = computed<FindHit[]>(() => {
  const keyword = findText.value.trim()
  if (!keyword) return []
  const hits: FindHit[] = []
  scenes.value.forEach((scene) => {
    scene.blocks.forEach((block) => {
      if (!block.text || !block.text.includes(keyword)) return
      hits.push({ sceneId: scene.id, sceneNo: scene.no, blockId: block.id })
    })
  })
  return hits
})

watch(findText, () => {
  findIndex.value = 0
  findMessage.value = ''
})

function gotoHit(delta: number) {  if (!findHits.value.length) return
  const size = findHits.value.length
  findIndex.value = (findIndex.value + delta + size) % size
  const hit = findHits.value[findIndex.value]
  activeId.value = hit.sceneId
  focusScene.value = hit.sceneId
  focusBlock.value = hit.blockId
  void nextTick(() => {
    document.querySelector<HTMLElement>('.sde-block.is-focus')?.scrollIntoView({ block: 'center' })
  })
  if (focusTimer) clearTimeout(focusTimer)
  focusTimer = setTimeout(() => {
    focusBlock.value = ''
    focusScene.value = ''
  }, 3600)
}

function replaceAll() {
  const keyword = findText.value.trim()
  if (!keyword) return
  const snapshot = serializeScriptDoc(scriptDoc.value)
  const snapshotConfirmed = structureConfirmed.value
  let count = 0
  scenes.value = scenes.value.map((scene) => ({
    ...scene,
    blocks: scene.blocks.map((block) => {
      if (!block.text || !block.text.includes(keyword)) return block
      const parts = block.text.split(keyword)
      count += parts.length - 1
      return { ...block, text: parts.join(replaceText.value) }
    }),
  }))
  if (!count) {
    findMessage.value = `正文里没有找到「${keyword}」`
    return
  }
  touch()
  findMessage.value = `已替换 ${count} 处`
  pushUndo(`已替换 ${count} 处「${keyword}」`, () => {
    scenes.value = parseScriptDoc(snapshot).scenes
    structureConfirmed.value = snapshotConfirmed
    activeId.value = scenes.value[0]?.id ?? ''
    touch()
  })
}

/** 组合键加 F 打开查找，遮罩类弹层打开时由弹层自己接管取消键，不会互相抢。 */
function onFindKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
    event.preventDefault()
    findOpen.value = true
    void nextTick(() => document.querySelector<HTMLInputElement>('.sde-find input')?.focus())
    return
  }
  if (event.key === 'Escape' && findOpen.value) findOpen.value = false
}

window.addEventListener('keydown', onFindKeydown)
document.addEventListener('mousedown', onMoreOutside)

const modalOpen = computed(() => modal.value !== '')

// 两个弹层互斥渲染，共用同一个面板引用：Esc 关闭、焦点循环与归还都走这一份实现。
useModalFocus({
  open: modalOpen,
  panel: modalPanel,
  onClose: () => {
    modal.value = ''
  },
})

function openSceneModal() {  draft.value = {
    location: props.locations[0] ? String(props.locations[0].name ?? '') : '',
    space: '内景',
    time: '日',
    goal: '',
    chars: [],
  }
  modal.value = 'scene'
}

function addDraftCast(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  ;(event.target as HTMLSelectElement).value = ''
  if (value && !draft.value.chars.includes(value)) draft.value.chars = [...draft.value.chars, value]
}

function createScene() {
  const no = String(scenes.value.length + 1).padStart(2, '0')
  const scene: ScriptScene = {
    id: `s-${Math.random().toString(36).slice(2, 9)}`,
    no,
    location: draft.value.location,
    space: draft.value.space,
    time: draft.value.time,
    chars: [...draft.value.chars],
    goal: draft.value.goal,
    blocks: [blockOf('action')],
  }
  scenes.value = [...scenes.value, scene]
  activeId.value = scene.id
  modal.value = ''
  touch()
}

function pushUndo(label: string, run: () => void) {
  if (undoTimer) clearTimeout(undoTimer)
  undoState.value = { label, run }
  undoTimer = setTimeout(() => {
    undoState.value = null
    undoTimer = undefined
  }, 8000)
}

function dismissUndo() {
  if (undoTimer) clearTimeout(undoTimer)
  undoTimer = undefined
  undoState.value = null
}

function runUndo() {
  const item = undoState.value
  dismissUndo()
  item?.run()
}

function removeScene(id: string) {
  const removed = scenes.value.find((scene) => scene.id === id)
  if (!removed) return
  const snapshot = [...scenes.value]
  scenes.value = scenes.value.filter((scene) => scene.id !== id)
  activeId.value = scenes.value[0]?.id ?? ''
  touch()
  pushUndo(`已删除第 ${removed.no} 场「${removed.location || '未写场景'}」`, () => {
    scenes.value = snapshot
    activeId.value = removed.id
    touch()
  })
}

function startDrag(index: number, event: DragEvent) {
  dragIndex.value = index
  event.dataTransfer?.setData('text/plain', String(index))
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}

function overScene(index: number, event: DragEvent) {
  if (dragIndex.value < 0) return
  event.preventDefault()
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  dragOver.value = index
  dragOverEdge.value = event.clientY - rect.top > rect.height / 2 ? 'bottom' : 'top'
}

function clearDragOver() {
  dragOver.value = -1
}

function dropAt(index: number) {
  const from = dragIndex.value
  dragIndex.value = -1
  dragOver.value = -1
  if (from < 0) return
  let to = dragOverEdge.value === 'bottom' ? index + 1 : index
  if (from < to) to -= 1
  if (to === from) return
  const list = [...scenes.value]
  const [row] = list.splice(from, 1)
  list.splice(to, 0, row)
  scenes.value = list.map((scene, at) => ({ ...scene, no: String(at + 1).padStart(2, '0') }))
  checkOpen.value = true
  touch()
}

function moveScene(index: number, delta: number) {
  const next = index + delta
  if (next < 0 || next >= scenes.value.length) return
  const list = [...scenes.value]
  const [row] = list.splice(index, 1)
  list.splice(next, 0, row)
  scenes.value = list.map((scene, at) => ({ ...scene, no: String(at + 1).padStart(2, '0') }))
  touch()
  // 重排后把焦点送回同一场，键盘连续调整不会跑丢。
  void nextTick(() => document.querySelector<HTMLElement>(`[data-scene-id="${row.id}"]`)?.focus())
}

function addCast(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  ;(event.target as HTMLSelectElement).value = ''
  if (!activeScene.value || !value) return
  if (!activeScene.value.chars.includes(value)) activeScene.value.chars = [...activeScene.value.chars, value]
  touch()
}

function addCastText(event: Event) {
  const input = event.target as HTMLInputElement
  const value = input.value.trim()
  if (!activeScene.value || !value) return
  activeScene.value.chars = [...new Set([...activeScene.value.chars, value])]
  input.value = ''
  touch()
}

function removeCast(name: string) {
  if (!activeScene.value) return
  activeScene.value.chars = activeScene.value.chars.filter((row) => row !== name)
  touch()
}

function addBlock(type: ScriptBlockType) {
  if (!activeScene.value) return
  activeScene.value.blocks = [...activeScene.value.blocks, blockOf(type)]
  touch()
}

/* ---------------- 回车新建下一段 ---------------- */

const ENTER_BLOCK_KEY = 'sp-script-enter-block'
/** 剧本是一段一段往前推的，回车建段默认开启；关掉后回车只换行，偏好按浏览器记住。 */
const enterBlock = ref(true)
try {
  if (localStorage.getItem(ENTER_BLOCK_KEY) === '0') enterBlock.value = false
} catch {
  // 本地存储不可用时按默认开启处理。
}

function toggleEnterBlock() {
  enterBlock.value = !enterBlock.value
  try {
    localStorage.setItem(ENTER_BLOCK_KEY, enterBlock.value ? '1' : '0')
  } catch {
    // 记不住偏好不影响本次写作，沿用当前开关状态。
  }
}

/** 输入法组合中的回车是选词，不是建段，必须放过；换档键加回车保留为换行。 */
function onBlockEnter(index: number, event: KeyboardEvent) {
  if (!enterBlock.value || event.shiftKey) return
  if (event.isComposing || event.keyCode === 229) return
  const scene = activeScene.value
  const row = scene?.blocks[index]
  if (!scene || !row) return
  event.preventDefault()
  const next = blockOf(row.type, '', row.speaker ?? '', '')
  scene.blocks = [...scene.blocks.slice(0, index + 1), next, ...scene.blocks.slice(index + 1)]
  touch()
  void nextTick(() => {
    document.querySelector<HTMLTextAreaElement>(`[data-block-id="${next.id}"]`)?.focus()
  })
}

function removeBlock(index: number) {
  if (!activeScene.value) return
  const scene = activeScene.value
  const removed = scene.blocks[index]
  if (!removed) return
  const snapshot = [...scene.blocks]
  scene.blocks = scene.blocks.filter((_row, at) => at !== index)
  touch()
  const label = removed.type === 'dialogue' ? '一句对白' : '一段内容'
  pushUndo(`已删除${label}`, () => {
    scene.blocks = snapshot
    touch()
  })
}

function moveBlock(index: number, delta: number) {
  if (!activeScene.value) return
  const next = index + delta
  if (next < 0 || next >= activeScene.value.blocks.length) return
  const list = [...activeScene.value.blocks]
  const [row] = list.splice(index, 1)
  list.splice(next, 0, row)
  activeScene.value.blocks = list
  touch()
}

const outlineInput = computed(() => ({
  outline: props.outline ?? {},
  characters: characterNames.value,
  locations: props.locations.map((row) => String(row.name ?? '')).filter(Boolean),
}))

function cloneScenes(list: ScriptScene[]): ScriptScene[] {
  return JSON.parse(JSON.stringify(list)) as ScriptScene[]
}

function openStructureCandidate() {
  const after = generateSceneStructure({ ...outlineInput.value, existing: cloneScenes(scenes.value) })
  if (!after.length) return
  candidate.value = {
    kind: 'structure',
    title: '场次结构候选',
    note: `按本集大纲排出 ${after.length} 场，采用后需要确认结构，再逐场生成内容。`,
    diff: [`当前 ${scenes.value.length} 场 → 候选 ${after.length} 场`],
    preview: after,
    before: cloneScenes(scenes.value),
    after,
    sceneId: '',
    blockId: '',
    variant: 0,
  }
  modal.value = 'candidate'
}

function openContentCandidate() {
  const scene = activeScene.value
  if (!scene) return
  const blocks = generateSceneBlocks(scene, outlineInput.value, 0)
  const after = scenes.value.map((row) => (row.id === scene.id ? { ...row, blocks } : row))
  candidate.value = {
    kind: 'content',
    title: `逐场生成 · 第 ${scene.no} 场`,
    note: '只重写本场内容，其它场次的正文不会变化。',
    diff: describeDiff(cloneScenes(scenes.value), after),
    preview: [],
    before: cloneScenes(scenes.value),
    after,
    sceneId: scene.id,
    blockId: '',
    variant: 0,
  }
  modal.value = 'candidate'
}

function openContinueCandidate() {
  const scene = activeScene.value
  if (!scene) return
  const blocks = [...scene.blocks, ...continueSceneBlocks(scene, outlineInput.value, 0)]
  const after = scenes.value.map((row) => (row.id === scene.id ? { ...row, blocks } : row))
  candidate.value = {
    kind: 'continue',
    title: `续写本场 · 第 ${scene.no} 场`,
    note: '续写只在本场末尾追加段落，已写内容保持原样。',
    diff: [`新增 ${blocks.length - scene.blocks.length} 段：人物行为、对白与收尾动作`],
    preview: [],
    before: cloneScenes(scenes.value),
    after,
    sceneId: scene.id,
    blockId: '',
    variant: 0,
  }
  modal.value = 'candidate'
}

function openDialogueCandidate() {
  const scene = activeScene.value
  if (!scene) return
  const block = generateDialogueBlock(scene, outlineInput.value, 0)
  const after = scenes.value.map((row) => (row.id === scene.id ? { ...row, blocks: [...row.blocks, block] } : row))
  candidate.value = {
    kind: 'dialogue',
    title: `补一句对白 · 第 ${scene.no} 场`,
    note: '对白追加在本场末尾，人物与语气可以继续手动调整。',
    diff: blockDiff('', block.text),
    preview: [],
    before: cloneScenes(scenes.value),
    after,
    sceneId: scene.id,
    blockId: block.id,
    variant: 0,
  }
  modal.value = 'candidate'
}

function openExpandCandidate(block: ScriptBlock) {
  const scene = activeScene.value
  if (!scene) return
  const next = expandBlockText(block)
  const after = scenes.value.map((row) =>
    row.id === scene.id ? { ...row, blocks: row.blocks.map((item) => (item.id === block.id ? { ...item, text: next } : item)) } : row,
  )
  candidate.value = {
    kind: 'expand',
    title: '动作扩写候选',
    note: '扩写只补可见细节，不改变原段落方向。',
    diff: blockDiff(block.text, next),
    preview: [],
    before: cloneScenes(scenes.value),
    after,
    sceneId: scene.id,
    blockId: block.id,
    variant: 0,
  }
  modal.value = 'candidate'
}

function openRewriteCandidate(block: ScriptBlock) {
  const scene = activeScene.value
  if (!scene) return
  const next = rewriteBlockText(block, 0)
  const after = scenes.value.map((row) =>
    row.id === scene.id ? { ...row, blocks: row.blocks.map((item) => (item.id === block.id ? { ...item, text: next } : item)) } : row,
  )
  candidate.value = {
    kind: 'rewrite',
    title: '局部重写候选 · 更克制',
    note: '局部重写只替换这一段；不需要时可以直接恢复原内容。',
    diff: blockDiff(block.text, next),
    preview: [],
    before: cloneScenes(scenes.value),
    after,
    sceneId: scene.id,
    blockId: block.id,
    variant: 0,
  }
  modal.value = 'candidate'
}

/** 继续修改：换一版候选，原正文仍然不动。 */
function regenerateCandidate() {
  const current = candidate.value
  if (!current) return
  const variant = current.variant + 1
  const scene = scenes.value.find((row) => row.id === current.sceneId)
  let after = current.before
  let title = current.title
  let diff = current.diff
  if (current.kind === 'structure') {
    const generated = generateSceneStructure({ ...outlineInput.value, existing: cloneScenes(current.before) })
    after = generated
    diff = [`当前 ${current.before.length} 场 → 新候选 ${generated.length} 场`]
  } else if (scene && current.kind === 'content') {
    after = current.before.map((row) => (row.id === scene.id ? { ...row, blocks: generateSceneBlocks(scene, outlineInput.value, variant) } : row))
    diff = ['按另一版节奏重写本场，段落顺序与人物动作有变化']
  } else if (scene && current.kind === 'continue') {
    after = current.before.map((row) =>
      row.id === scene.id ? { ...row, blocks: [...row.blocks, ...continueSceneBlocks(scene, outlineInput.value, variant)] } : row,
    )
    diff = ['换一版续写方向：改由旁白与人物行为收尾']
  } else if (scene && current.kind === 'dialogue') {
    const block = generateDialogueBlock(scene, outlineInput.value, variant)
    after = current.before.map((row) => (row.id === scene.id ? { ...row, blocks: [...row.blocks, block] } : row))
    diff = blockDiff('', block.text)
  } else if (scene && (current.kind === 'expand' || current.kind === 'rewrite') && current.blockId) {
    const target = current.before.find((row) => row.id === scene.id)?.blocks.find((block) => block.id === current.blockId)
    const next = current.kind === 'expand' ? expandBlockText(target ?? blockOf('action')) : rewriteBlockText(target ?? blockOf('action'), variant)
    after = current.before.map((row) =>
      row.id === scene.id
        ? { ...row, blocks: row.blocks.map((block) => (block.id === current.blockId ? { ...block, text: next } : block)) }
        : row,
    )
    if (current.kind === 'rewrite') title = `局部重写候选 · ${['更克制', '更锋利', '更口语', '更有画面'][variant % 4]}`
    diff = blockDiff(target?.text ?? '', next)
  }
  candidate.value = { ...current, title, diff, after, variant }
}

function applyCandidate() {
  const current = candidate.value
  if (!current) return
  const isStructure = current.kind === 'structure'
  scenes.value = cloneScenes(current.after)
  if (isStructure) structureConfirmed.value = new Date().toLocaleString('zh-CN', { hour12: false })
  activeId.value = isStructure ? scenes.value[0]?.id ?? '' : current.sceneId
  modal.value = ''
  candidate.value = null
  touch()
  /** 结构确认要等正文落盘后再记版本，避免快照取到旧结构。 */
  if (isStructure) {
    void saveNow().then((ok) => {
      if (ok) emit('structure-confirm')
    })
  }
}

function restoreCandidate() {
  const current = candidate.value
  if (!current) return
  scenes.value = cloneScenes(current.before)
  modal.value = ''
  candidate.value = null
  touch()
}

onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
  if (undoTimer) clearTimeout(undoTimer)
  if (focusTimer) clearTimeout(focusTimer)
  window.removeEventListener('keydown', onFindKeydown)
  document.removeEventListener('mousedown', onMoreOutside)
})
</script>

<style scoped>
.sde { display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.sde-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-head > div:first-child { flex: 1 1 300px; min-width: 0; }
.sde-head b { display: block; font-size: 14px; color: var(--ds-text-primary); }
.sde-head small { font-size: 11.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sde-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.sde-save { padding: 3px 9px; font-size: 11.5px; color: var(--ds-success); background: var(--ds-success-soft); border-radius: 999px; }
.sde-save.is-dirty { color: var(--ds-warning); background: var(--ds-warning-soft); }
.sde-save.is-saving { color: var(--ds-info); background: var(--ds-info-soft, var(--ds-surface-2)); }
.sde-save.is-error { color: var(--ds-danger); background: var(--ds-danger-soft); }
.sde-btn { height: 32px; padding: 0 11px; font-size: 12px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border-strong); border-radius: 6px; }
.sde-btn:disabled { cursor: not-allowed; opacity: 0.5; }
.sde-btn.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
/* 更多菜单：面板浮在按钮下方，不挤压标题行。 */
.sde-more { position: relative; }
.sde-btn.is-more { display: inline-flex; align-items: center; gap: 4px; }
.sde-more.is-open .sde-btn.is-more { border-color: var(--ds-interactive-line); color: var(--ds-interactive); }
.sde-more-menu { position: absolute; top: calc(100% + 4px); right: 0; z-index: 30; display: grid; gap: 2px; width: 258px; padding: 5px; background: var(--ds-surface-1); border: 1px solid var(--ds-border-strong); border-radius: var(--radius-s); box-shadow: var(--ds-shadow-pop, 0 12px 28px rgba(0, 0, 0, 0.28)); }
.sde-more-menu button { display: grid; gap: 2px; padding: 7px 9px; text-align: left; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: 5px; }
.sde-more-menu button:hover, .sde-more-menu button:focus-visible { background: var(--ds-surface-2); border-color: var(--ds-border); outline: none; }
.sde-more-menu button:disabled { cursor: not-allowed; opacity: 0.5; }
.sde-more-menu b { font-size: 12px; font-weight: 580; color: var(--ds-text-primary); }
.sde-more-menu small { font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sde-status { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 10px; padding: 8px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sde-status span { font-size: 11.5px; color: var(--ds-warning); }
.sde-status span.is-ok { color: var(--ds-success); }
.sde-status.is-draft { align-items: center; }
.sde-status.is-draft span { color: var(--ds-text-secondary); }
.sde-find { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 8px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-find input { flex: 1 1 180px; min-width: 150px; height: 30px; padding: 0 8px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border-strong); border-radius: 5px; }
.sde-find-count { font-size: 11.5px; color: var(--ds-text-muted); }
.sde-find-msg { font-size: 11.5px; color: var(--ds-success); }
.sde-structure { font-size: 11.5px; font-style: normal; color: var(--ds-warning); }
.sde-structure.is-ok { color: var(--ds-success); }
.sde-link { margin-left: auto; padding: 4px 0; font-size: 11.5px; color: var(--ds-text-secondary); cursor: pointer; background: transparent; border: 0; }
.sde-link:hover { color: var(--ds-interactive); }
.sde-check { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; padding: 8px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sde-check article { display: flex; flex-direction: column; gap: 2px; padding: 6px 7px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-check b { font-size: 11.5px; color: var(--ds-warning); }
.sde-check article.is-ok b { color: var(--ds-success); }
.sde-check span { font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.sde-body { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 10px; min-height: 0; }
.sde-rail { display: flex; flex-direction: column; gap: 5px; max-height: 100%; padding: 8px; overflow: auto; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-scene { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px; align-items: center; padding: 5px 6px; cursor: grab; background: transparent; border: 1px solid transparent; border-radius: 6px; }
.sde-scene:hover { background: var(--ds-surface-2); }
.sde-scene.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sde-scene.is-drag { opacity: 0.5; }
/* 拖拽落点提示：两像素的插入线，明确会插在这两场之间。 */
.sde-scene.is-over-top::before,
.sde-scene.is-over-bottom::after { content: ''; position: absolute; right: 2px; left: 2px; height: 2px; background: var(--ds-interactive); border-radius: 2px; }
.sde-scene.is-over-top::before { top: -3px; }
.sde-scene.is-over-bottom::after { bottom: -3px; }
.sde-scene-pick { display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 6px; align-items: center; min-width: 0; padding: 2px; text-align: left; color: inherit; cursor: pointer; background: transparent; border: 0; border-radius: 5px; }
.sde-scene-no { display: grid; place-items: center; height: 24px; font-size: 11px; color: var(--ds-text-muted); background: var(--ds-surface-2); border-radius: 4px; }
.sde-scene-main { display: grid; gap: 2px; min-width: 0; }
.sde-scene-main b { overflow: hidden; font-size: 13px; color: var(--ds-text-primary); text-overflow: ellipsis; white-space: nowrap; }
.sde-scene-main small { overflow: hidden; font-size: 11px; color: var(--ds-text-muted); text-overflow: ellipsis; white-space: nowrap; }
.sde-scene-main small.sde-warn { color: var(--ds-warn); white-space: normal; text-overflow: clip; }
.sde-scene-tools { display: flex; flex-direction: column; gap: 2px; }
/* 工具按钮按规范最小目标尺寸 24×24 起步：原来 10 像素宽的文字箭头既难点也点不准。 */
.sde-tool { display: inline-grid; place-items: center; min-width: 26px; height: 26px; padding: 0 7px; font-family: inherit; font-size: 12px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-tool:hover:not(:disabled) { color: var(--ds-interactive); border-color: var(--ds-interactive-line); }
.sde-tool:disabled { opacity: 0.4; cursor: not-allowed; }
.sde-tool.is-danger:hover:not(:disabled) { color: var(--ds-danger); border-color: var(--ds-danger); background: var(--ds-danger-soft); }
.sde-rail-note { margin: 4px; font-size: 11px; line-height: 1.55; color: var(--ds-text-muted); }
.sde-sheet { display: flex; flex-direction: column; gap: 9px; min-width: 0; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-scene-head { display: grid; grid-template-columns: 68px minmax(0, 1fr) 88px 88px auto; gap: 8px; align-items: end; }
.sde-scene-head label, .sde-goal, .sde-form label { display: grid; gap: 4px; min-width: 0; }
.sde-scene-head span, .sde-goal span, .sde-form span { font-size: 11px; color: var(--ds-text-muted); }
.sde-field-warn { font-size: var(--text-2xs); font-style: normal; line-height: 1.45; color: var(--ds-warn); }
.sde-scene-head label.is-warn input { border-color: color-mix(in srgb, var(--ds-warn) 55%, transparent); }
.sde-block-warn {
  padding: 0 var(--space-half);
  font-size: var(--text-2xs);
  line-height: 18px;
  color: var(--ds-warn);
  border: 1px solid color-mix(in srgb, var(--ds-warn) 55%, transparent);
  border-radius: var(--radius-s);
}
.sde-block header select.is-warn { border-color: color-mix(in srgb, var(--ds-warn) 55%, transparent); }
.sde-scene-head input, .sde-scene-head select, .sde-goal input, .sde-form input, .sde-form select {
  width: 100%; height: 32px; padding: 0 8px; font-size: 13px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border-strong); border-radius: 5px;
}
.sde-delete { height: 32px; padding: 0 10px; font-size: 12px; color: var(--ds-danger); cursor: pointer; background: transparent; border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-cast { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.sde-cast > span { font-size: 11px; color: var(--ds-text-muted); }
.sde-cast em { display: inline-flex; align-items: center; gap: 2px; padding: 2px 2px 2px 9px; font-size: 12px; font-style: normal; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sde-cast-remove { display: inline-grid; place-items: center; width: 22px; height: 22px; padding: 0; font-size: 13px; font-family: inherit; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; border-radius: 4px; }
.sde-cast-remove:hover { color: var(--ds-danger); background: var(--ds-danger-soft); }
.sde-cast select, .sde-cast-input { height: 30px; padding: 0 7px; font-size: 12px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px dashed var(--ds-border-strong); border-radius: 5px; }
.sde-blocks { display: flex; flex-direction: column; gap: 6px; overflow: auto; }
.sde-block { display: grid; gap: 5px; padding: 7px 8px; background: var(--ds-surface-2); border-left: 2px solid var(--ds-border-strong); border-radius: 5px; }
.sde-block.is-focus { outline: 2px solid var(--ds-danger); outline-offset: 1px; box-shadow: 0 0 0 4px var(--ds-danger-soft); }
.sde-scene.is-focus { outline: 2px solid var(--ds-danger); outline-offset: 1px; background: var(--ds-danger-soft); }
.sde-goal.is-focus { padding: 4px; outline: 2px solid var(--ds-danger); outline-offset: 1px; border-radius: 6px; box-shadow: 0 0 0 4px var(--ds-danger-soft); }
.sde-block.is-dialogue { border-left-color: var(--ds-interactive); }
.sde-block.is-behavior { border-left-color: var(--ds-success); }
.sde-block.is-narration { border-left-color: var(--ds-warning); }
.sde-block.is-context { border-left-color: var(--ds-info, var(--ds-border-strong)); }
.sde-block.is-transition { border-left-color: var(--ds-text-muted); }
.sde-block header { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.sde-block select { height: 30px; padding: 0 6px; font-size: 12px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sde-tone { width: 160px; height: 30px; padding: 0 7px; font-size: 12px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sde-block-tools { display: flex; gap: 4px; margin-left: auto; }
.sde-block textarea { width: 100%; padding: 8px 10px; font-size: 14px; line-height: 1.75; color: var(--ds-text-primary); resize: vertical; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-foot { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 7px; border-top: 1px solid var(--ds-border); }
.sde-add { height: 32px; padding: 0 11px; font-size: 12px; color: var(--ds-text-secondary); cursor: pointer; background: transparent; border: 1px dashed var(--ds-border-strong); border-radius: 5px; }
.sde-add:hover { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.sde-add.is-ai { margin-left: auto; color: var(--ds-interactive); border-style: solid; border-color: var(--ds-interactive-line); }
/* 右侧写作开关：与新增段落按钮同高，但用文字按钮，避免再抢一个主按钮位置。 */
.sde-foot-end { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-left: auto; }
.sde-foot-end .sde-add.is-ai { margin-left: 0; }
.sde-enter { height: 32px; padding: 0 6px; font-size: 11.5px; color: var(--ds-text-muted); cursor: pointer; background: none; border: 0; border-radius: 5px; }
.sde-enter:hover { color: var(--ds-text-primary); background: var(--ds-surface-2); }
.sde-enter[aria-pressed='true'] { color: var(--ds-success); }
.sde-empty { padding: 24px; font-size: 12.5px; line-height: 1.7; color: var(--ds-text-muted); text-align: center; background: var(--ds-surface-1); border: 1px dashed var(--ds-border); border-radius: var(--radius-m); }
.sde-empty-note { display: block; margin-top: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.sde-gate {
  display: flex; flex-direction: column; gap: 4px; margin: 0 0 16px; padding: 8px 12px;
  font-size: 11.5px; line-height: 1.65; color: var(--ds-text-secondary);
  background: var(--ds-surface-1); border: 1px solid var(--ds-border);
  border-left: 3px solid var(--ds-warn); border-radius: var(--radius-m);
}
.sde-gate-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
.sde-gate b { color: var(--ds-text-primary); font-size: 12px; }
.sde-gate-summary { color: var(--ds-text-muted); }
.sde-gate-pending { display: flex; flex-wrap: wrap; gap: 4px 12px; }
.sde-gate.is-ok { border-left-color: var(--ds-ok); }
.sde-gate-pending span { color: var(--ds-text-muted); }
.sde-mask { position: fixed; inset: 0; z-index: 130; display: grid; place-items: center; padding: 24px; background: rgba(9, 13, 20, 0.36); backdrop-filter: blur(2px); }
.sde-modal { display: flex; flex-direction: column; width: min(560px, 94vw); max-height: min(760px, 88vh); overflow: hidden; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: var(--shadow-3); }
.sde-modal.is-wide { width: min(720px, 94vw); }
.sde-modal header { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--ds-border); }
.sde-modal header b { font-size: 14px; color: var(--ds-text-primary); }
.sde-modal header button { width: 26px; height: 26px; font-size: 16px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; }
.sde-modal-body { display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; overflow: auto; }
.sde-modal footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 7px; padding: 10px 14px; border-top: 1px solid var(--ds-border); }
.sde-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.sde-form .is-wide { grid-column: 1 / -1; }
.sde-note { margin: 0; font-size: 12px; line-height: 1.7; color: var(--ds-text-secondary); }
.sde-diff { display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sde-diff div { font-size: 12px; line-height: 1.65; color: var(--ds-text-secondary); }
.sde-preview { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.sde-preview article { display: flex; flex-direction: column; gap: 3px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-preview b { font-size: 12.5px; color: var(--ds-text-primary); }
.sde-preview small { font-size: 11px; color: var(--ds-text-muted); }
.sde-preview span { font-size: 11.5px; line-height: 1.6; color: var(--ds-text-secondary); }
@media (max-width: 1100px) {
  .sde-check { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.sde-undo {
  position: sticky; bottom: 8px; z-index: 3; display: flex; align-items: center; gap: 10px;
  align-self: flex-start; margin-top: 4px; padding: 8px 10px;
  font-size: 12px; color: var(--ds-text-secondary);
  background: var(--ds-surface-3); border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-m); box-shadow: var(--shadow-2);
}
.sde-undo-run { height: 30px; padding: 0 12px; font-size: 12px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: 5px; }
.sde-undo-run:hover { background: var(--ds-interactive-soft); }
@media (max-width: 980px) {
  .sde-head { flex-direction: column; align-items: flex-start; justify-content: flex-start; }
  .sde-head > div:first-child { flex: 0 0 auto; }
  .sde-body { grid-template-columns: minmax(0, 1fr); align-items: start; }
  .sde-rail { max-height: 120px; }
  .sde-scene-head { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sde-delete { justify-self: start; }
  .sde-preview, .sde-form { grid-template-columns: minmax(0, 1fr); }
}
</style>
