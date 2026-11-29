<template>
  <section class="sde">
    <header class="sde-head">
      <div>
        <b>剧本正文</b>
        <small>按集 → 场次 → 动作、对白、旁白与转场组织，自动保存到本集内容</small>
      </div>
      <div class="sde-actions">
        <span class="sde-save" :class="{ 'is-dirty': dirty }">{{ dirty ? '未保存' : '已自动保存' }}</span>
        <button type="button" class="sde-btn" @click="saveNow">保存</button>
        <button type="button" class="sde-btn is-primary" @click="addScene">新增场次</button>
      </div>
    </header>

    <div v-if="scenes.length" class="sde-body">
      <nav class="sde-rail" aria-label="场次目录">
        <button
          v-for="(scene, index) in scenes"
          :key="scene.id"
          type="button"
          class="sde-scene"
          :class="{ 'is-on': scene.id === activeId }"
          @click="activeId = scene.id"
        >
          <span class="sde-scene-no">{{ scene.no }}</span>
          <span class="sde-scene-main">
            <b>{{ scene.location || '未写场景' }}</b>
            <small>{{ scene.time || '时间待定' }} · {{ scene.blocks.length }} 段</small>
          </span>
          <span class="sde-scene-tools">
            <em role="button" tabindex="0" title="上移场次" @click.stop="moveScene(index, -1)">↑</em>
            <em role="button" tabindex="0" title="下移场次" @click.stop="moveScene(index, 1)">↓</em>
          </span>
        </button>
        <p class="sde-rail-note">场次顺序会影响分镜拆解，调整后请同步检查相邻场衔接。</p>
      </nav>

      <article v-if="activeScene" class="sde-sheet">
        <header class="sde-scene-head">
          <label>
            <span>场次号</span>
            <input v-model="activeScene.no" aria-label="场次号" @input="touch" />
          </label>
          <label>
            <span>场景</span>
            <input v-model="activeScene.location" placeholder="例如 旧城邮局" @input="touch" />
          </label>
          <label>
            <span>时间</span>
            <input v-model="activeScene.time" placeholder="日 / 夜 / 黄昏" @input="touch" />
          </label>
          <label>
            <span>人物</span>
            <input v-model="activeScene.chars" placeholder="用顿号分隔" @input="touch" />
          </label>
          <button type="button" class="sde-delete" @click="removeScene(activeScene.id)">删除本场</button>
        </header>

        <div class="sde-blocks">
          <div v-for="(block, index) in activeScene.blocks" :key="block.id" class="sde-block" :class="`is-${block.type}`">
            <header>
              <select v-model="block.type" aria-label="内容类型" @change="touch">
                <option v-for="type in blockTypes" :key="type.key" :value="type.key">{{ type.label }}</option>
              </select>
              <select v-if="block.type === 'dialogue'" v-model="block.speaker" aria-label="说话人" @change="touch">
                <option value="">选择人物</option>
                <option v-for="person in characterNames" :key="person" :value="person">{{ person }}</option>
              </select>
              <span class="sde-block-tools">
                <em role="button" tabindex="0" title="上移" @click="moveBlock(index, -1)">↑</em>
                <em role="button" tabindex="0" title="下移" @click="moveBlock(index, 1)">↓</em>
                <em role="button" tabindex="0" title="删除" @click="removeBlock(index)">×</em>
              </span>
            </header>
            <textarea
              v-model="block.text"
              :rows="block.type === 'action' ? 3 : 2"
              :placeholder="placeholderOf(block.type)"
              @input="touch"
            />
          </div>
          <p v-if="!activeScene.blocks.length" class="sde-empty">本场还没有内容，先新增动作、对白、旁白或转场。</p>
        </div>

        <footer class="sde-foot">
          <button v-for="type in blockTypes" :key="type.key" type="button" class="sde-add" @click="addBlock(type.key)">
            + {{ type.label }}
          </button>
        </footer>
      </article>
    </div>

    <p v-else class="sde-empty">本集还没有场次。点击「新增场次」开始写第一场，或以分镜结果为基础继续整理。</p>
  </section>
</template>

<script setup lang="ts">
/** 结构化剧本正文：以场次与内容块为最小单位，编辑后自动保存到 content['script.N'].doc。 */
import { computed, ref, watch } from 'vue'
import type { Row } from '../../../../mock/db'

type BlockType = 'action' | 'dialogue' | 'narration' | 'transition'

interface ScriptBlock {
  id: string
  type: BlockType
  speaker: string
  text: string
}

interface ScriptScene {
  id: string
  no: string
  location: string
  time: string
  chars: string
  blocks: ScriptBlock[]
}

const props = defineProps<{
  ep: number
  doc?: string
  shots: Row[]
  characters: Row[]
  locations: Row[]
}>()

const emit = defineEmits<{
  (event: 'save', payload: { doc: string }): void
}>()

const blockTypes: Array<{ key: BlockType; label: string }> = [
  { key: 'action', label: '动作描述' },
  { key: 'dialogue', label: '对白' },
  { key: 'narration', label: '旁白' },
  { key: 'transition', label: '转场说明' },
]

const scenes = ref<ScriptScene[]>([])
const activeId = ref('')
const dirty = ref(false)
const loadedEp = ref(0)
let timer: ReturnType<typeof setTimeout> | undefined

const characterNames = computed(() =>
  props.characters.map((row) => String(row.name ?? '')).filter(Boolean),
)
const activeScene = computed(() => scenes.value.find((scene) => scene.id === activeId.value) ?? scenes.value[0])

function uid(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

function blockOf(type: BlockType, text = '', speaker = ''): ScriptBlock {
  return { id: uid('b'), type, speaker, text }
}

function fromShots(): ScriptScene[] {
  const groups = new Map<string, Row[]>()
  for (const shot of props.shots) {
    const key = String(shot.scene ?? '01')
    groups.set(key, [...(groups.get(key) ?? []), shot])
  }
  return [...groups.entries()]
    .sort(([left], [right]) => Number(left) - Number(right))
    .map(([no, list]) => {
      const locationId = String(list[0]?.refs ?? '').match(/LC-\d+/)?.[0] ?? ''
      const location = props.locations.find((row) => String(row.id) === locationId)
      return {
        id: uid('s'),
        no,
        location: String(location?.name ?? list[0]?.location ?? ''),
        time: String(list[0]?.time ?? location?.type ?? ''),
        chars: [...new Set(list.flatMap((shot) => String(shot.chars ?? '').split(/[、,，]/).map((row) => row.trim()).filter(Boolean)))].join('、'),
        blocks: list.flatMap((shot) => {
          const blocks = [blockOf('action', String(shot.desc ?? ''))]
          if (String(shot.line ?? '').trim()) blocks.push(blockOf('dialogue', String(shot.line), String(shot.chars ?? '').split(/[、,，]/)[0] ?? ''))
          return blocks
        }),
      }
    })
}

function normalize(raw: unknown): ScriptScene[] {
  if (!Array.isArray(raw)) return []
  return raw.map((entry) => {
    const row = (entry ?? {}) as Record<string, unknown>
    const blocks = Array.isArray(row.blocks) ? row.blocks : []
    return {
      id: String(row.id ?? uid('s')),
      no: String(row.no ?? ''),
      location: String(row.location ?? ''),
      time: String(row.time ?? ''),
      chars: String(row.chars ?? ''),
      blocks: blocks.map((item) => {
        const block = (item ?? {}) as Record<string, unknown>
        const type = String(block.type ?? 'action') as BlockType
        return {
          id: String(block.id ?? uid('b')),
          type: blockTypes.some((entry) => entry.key === type) ? type : 'action',
          speaker: String(block.speaker ?? ''),
          text: String(block.text ?? ''),
        }
      }),
    }
  })
}

function load() {
  loadedEp.value = props.ep
  let stored: unknown = null
  try {
    stored = props.doc ? JSON.parse(props.doc) : null
  } catch {
    stored = null
  }
  scenes.value = normalize(stored)
  if (!scenes.value.length) scenes.value = fromShots()
  activeId.value = scenes.value[0]?.id ?? ''
  dirty.value = false
}

watch(() => props.ep, load, { immediate: true })
watch(
  () => props.doc,
  (value) => {
    if (!value || loadedEp.value !== props.ep) return
    if (value === JSON.stringify(scenes.value)) return
    let parsed: unknown = null
    try {
      parsed = JSON.parse(value)
    } catch {
      parsed = null
    }
    if (!Array.isArray(parsed) || dirty.value) return
    scenes.value = normalize(parsed)
    activeId.value = scenes.value[0]?.id ?? ''
  },
)

function touch() {
  dirty.value = true
  if (timer) clearTimeout(timer)
  timer = setTimeout(saveNow, 900)
}

function saveNow() {
  if (timer) clearTimeout(timer)
  timer = undefined
  if (!dirty.value) return
  emit('save', { doc: JSON.stringify(scenes.value) })
  dirty.value = false
}

function addScene() {
  const scene: ScriptScene = {
    id: uid('s'),
    no: String(scenes.value.length + 1).padStart(2, '0'),
    location: '',
    time: '',
    chars: '',
    blocks: [blockOf('action')],
  }
  scenes.value = [...scenes.value, scene]
  activeId.value = scene.id
  touch()
}

function removeScene(id: string) {
  scenes.value = scenes.value.filter((scene) => scene.id !== id)
  activeId.value = scenes.value[0]?.id ?? ''
  touch()
}

function moveScene(index: number, delta: number) {
  const next = index + delta
  if (next < 0 || next >= scenes.value.length) return
  const list = [...scenes.value]
  const [row] = list.splice(index, 1)
  list.splice(next, 0, row)
  scenes.value = list
  touch()
}

function addBlock(type: BlockType) {
  if (!activeScene.value) return
  activeScene.value.blocks.push(blockOf(type))
  touch()
}

function removeBlock(index: number) {
  if (!activeScene.value) return
  activeScene.value.blocks.splice(index, 1)
  touch()
}

function moveBlock(index: number, delta: number) {
  if (!activeScene.value) return
  const next = index + delta
  if (next < 0 || next >= activeScene.value.blocks.length) return
  const list = activeScene.value.blocks
  const [row] = list.splice(index, 1)
  list.splice(next, 0, row)
  touch()
}

function placeholderOf(type: BlockType): string {
  if (type === 'dialogue') return '写人物此刻说出口的话，不上解释。'
  if (type === 'narration') return '写画外音或字幕旁白。'
  if (type === 'transition') return '例如：切至次日清晨，邮局门口。'
  return '写人物动作、环境变化与可见细节。'
}
</script>

<style scoped>
.sde { display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.sde-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-head b { display: block; font-size: 13px; color: var(--ds-text-primary); }
.sde-head small { font-size: 10.5px; color: var(--ds-text-muted); }
.sde-actions { display: flex; align-items: center; gap: 6px; }
.sde-save { font-size: 10.5px; color: var(--ds-success); }
.sde-save.is-dirty { color: var(--ds-warning); }
.sde-btn { height: 26px; padding: 0 9px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.sde-btn.is-primary { color: #fff; background: var(--ds-interactive); border-color: var(--ds-interactive); }
.sde-body { display: grid; grid-template-columns: 164px minmax(0, 1fr); gap: 10px; min-height: 0; }
.sde-rail { display: flex; flex-direction: column; gap: 5px; max-height: 100%; padding: 8px; overflow: auto; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-scene { display: grid; grid-template-columns: 26px minmax(0, 1fr) auto; gap: 5px; padding: 7px 6px; text-align: left; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: 6px; }
.sde-scene:hover { background: var(--ds-surface-2); }
.sde-scene.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sde-scene-no { display: grid; place-items: center; height: 22px; font-size: 10px; color: var(--ds-text-muted); background: var(--ds-surface-2); border-radius: 4px; }
.sde-scene-main { display: grid; gap: 2px; min-width: 0; }
.sde-scene-main b { overflow: hidden; font-size: 11px; color: var(--ds-text-primary); text-overflow: ellipsis; white-space: nowrap; }
.sde-scene-main small { font-size: 9.5px; color: var(--ds-text-muted); }
.sde-scene-tools { display: flex; flex-direction: column; gap: 1px; }
.sde-scene-tools em, .sde-block-tools em { font-size: 10px; font-style: normal; color: var(--ds-text-disabled); cursor: pointer; }
.sde-scene-tools em:hover, .sde-block-tools em:hover { color: var(--ds-interactive); }
.sde-rail-note { margin: 4px; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-disabled); }
.sde-sheet { display: flex; flex-direction: column; gap: 9px; min-width: 0; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sde-scene-head { display: grid; grid-template-columns: 70px minmax(0, 1fr) 80px minmax(0, 1fr) auto; gap: 8px; align-items: end; }
.sde-scene-head label { display: grid; gap: 3px; min-width: 0; }
.sde-scene-head span { font-size: 9.5px; color: var(--ds-text-muted); }
.sde-scene-head input { width: 100%; height: 27px; padding: 0 7px; font-size: 11px; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-delete { height: 27px; padding: 0 8px; font-size: 10px; color: var(--ds-danger); cursor: pointer; background: transparent; border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-blocks { display: flex; flex-direction: column; gap: 6px; overflow: auto; }
.sde-block { display: grid; gap: 5px; padding: 7px 8px; background: var(--ds-surface-2); border-left: 2px solid var(--ds-border-strong); border-radius: 5px; }
.sde-block.is-dialogue { border-left-color: var(--ds-interactive); }
.sde-block.is-narration { border-left-color: var(--ds-warning); }
.sde-block.is-transition { border-left-color: var(--ds-text-disabled); }
.sde-block header { display: flex; align-items: center; gap: 6px; }
.sde-block select { height: 24px; padding: 0 5px; font-size: 10px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.sde-block-tools { display: flex; gap: 8px; margin-left: auto; }
.sde-block textarea { width: 100%; padding: 6px 8px; font-size: 11.5px; line-height: 1.65; color: var(--ds-text-primary); resize: vertical; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.sde-foot { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 7px; border-top: 1px solid var(--ds-border); }
.sde-add { height: 25px; padding: 0 9px; font-size: 10px; color: var(--ds-text-secondary); cursor: pointer; background: transparent; border: 1px dashed var(--ds-border-strong); border-radius: 5px; }
.sde-add:hover { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.sde-empty { padding: 24px; font-size: 11px; color: var(--ds-text-muted); text-align: center; background: var(--ds-surface-1); border: 1px dashed var(--ds-border); border-radius: var(--radius-m); }
@media (max-width: 980px) {
  .sde-body { grid-template-columns: minmax(0, 1fr); }
  .sde-rail { max-height: 140px; }
  .sde-scene-head { grid-template-columns: 60px minmax(0, 1fr) 70px; }
}
</style>
