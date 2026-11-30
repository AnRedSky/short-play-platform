<template>
  <section class="ctb">
    <header class="ctb-head">
      <div>
        <b>剧情连续性与场次状态</b>
        <small>人物、场景、道具、服装与场次绑定；状态变化登记后参与连续性检查。</small>
      </div>
      <span class="ctb-tag">{{ tracks.length }} 条状态变化</span>
    </header>

    <div class="ctb-kpis">
      <article><small>场次</small><b>{{ rows.length }}</b><span>已写正文的场次</span></article>
      <article><small>连续性提示</small><b :class="{ 'is-bad': summary.severe }">{{ issues.length }}</b><span>严重 {{ summary.severe }} · 一般 {{ summary.normal }} · 提示 {{ summary.hint }}</span></article>
      <article><small>本场状态</small><b>{{ current?.chars.length ?? 0 }}<em>人</em></b><span>{{ current?.props.length ?? 0 }} 件道具 / 服装</span></article>
      <article><small>上下文完整度</small><b>{{ rows.length ? '可检查' : '待补' }}</b><span>{{ rows.length ? '按已写正文检查八项' : '先写场次再检查' }}</span></article>
    </div>

    <div class="ctb-grid">
      <article class="ctb-card">
        <header><b>全剧场次</b><small>按集折叠，点选查看状态</small></header>
        <div class="ctb-list">
          <button
            v-for="row in rows"
            :key="`${row.ep}-${row.sceneId}`"
            type="button"
            :class="{ 'is-on': row.ep === activeEp && row.sceneId === activeScene, 'is-bad': issueCount(row) > 0 }"
            @click="pick(row)"
          >
            <span>E{{ String(row.ep).padStart(2, '0') }} · 第 {{ row.no }} 场</span>
            <em>{{ row.location || '地点待定' }}</em>
            <i v-if="issueCount(row)">{{ issueCount(row) }}</i>
          </button>
          <p v-if="!rows.length" class="ctb-empty">还没有场次正文，先到结构化正文写本集场次。</p>
        </div>
      </article>

      <article class="ctb-card">
        <header>
          <b>{{ current ? `第 ${current.ep} 集 / 第 ${current.no} 场` : '未选择场次' }}</b>
          <small>{{ current ? `${current.location || '地点待定'} · ${current.time || '时间待定'}` : '在左侧选择一个场次' }}</small>
        </header>

        <template v-if="current">
          <div class="ctb-states">
            <section>
              <header><b>人物状态</b><small>{{ current.chars.length }} 人</small></header>
              <ul>
                <li v-for="row in current.chars" :key="row.name">
                  <b>{{ row.name }}</b>
                  <small>{{ row.identity || '身份待补' }} · {{ row.costume || '服装待补' }}</small>
                  <span v-if="row.state">{{ row.state }}</span>
                </li>
                <li v-if="!current.chars.length" class="is-empty">本场没有登记出场人物。</li>
              </ul>
            </section>
            <section>
              <header><b>道具与服装</b><small>{{ current.props.length }} 件</small></header>
              <ul>
                <li v-for="row in current.props" :key="row.name">
                  <b>{{ row.name }}</b>
                  <small>{{ row.holder || '归属待补' }}</small>
                  <span v-if="row.state">{{ row.state }}</span>
                </li>
                <li v-if="!current.props.length" class="is-empty">本场正文没有提到已登记的道具。</li>
              </ul>
            </section>
          </div>

          <div class="ctb-tracked">
            <header><b>本场状态变化</b><small>{{ current.tracks.length }} 条</small></header>
            <ul>
              <li v-for="row in current.tracks" :key="row.id">
                <span>{{ row.object }}</span>
                <b>{{ row.ref }}</b>
                <small>{{ row.from || '—' }} → {{ row.to || '待填' }} · {{ row.note || '无说明' }}</small>
                <button type="button" class="ctb-link" @click="removeTrack(row.id)">删除</button>
              </li>
              <li v-if="!current.tracks.length" class="is-empty">本场还没有登记状态变化，人物的换装、受伤、道具转移都在这里记。</li>
            </ul>
          </div>

          <form class="ctb-form" @submit.prevent="saveTrack">
            <header><b>登记状态变化</b><small>变化必须落到具体场次，才能参与连续性检查</small></header>
            <div class="ctb-form-grid">
              <label><span>对象</span><select v-model="draft.object"><option v-for="item in objects" :key="item" :value="item">{{ item }}</option></select></label>
              <label><span>对象名</span><input v-model="draft.ref" type="text" placeholder="人物名、道具名或场景名" /></label>
              <label><span>变化前</span><input v-model="draft.from" type="text" placeholder="例如：完好" /></label>
              <label><span>变化后</span><input v-model="draft.to" type="text" placeholder="例如：被撕开" /></label>
              <label class="is-wide"><span>说明</span><input v-model="draft.note" type="text" placeholder="变化原因与剧情位置" /></label>
            </div>
            <footer>
              <small>{{ draft.object }}「{{ draft.ref || '待填' }}」将记录到第 {{ current.ep }} 集第 {{ current.no }} 场</small>
              <button type="submit" :disabled="!draft.ref.trim() || !draft.to.trim()">登记变化</button>
            </footer>
          </form>
        </template>
      </article>

      <article class="ctb-card">
        <header><b>连续性检查</b><small>八项：出场、身份、关系、状态、时间线、道具、服装、前后场</small></header>
        <ul class="ctb-issues">
          <li v-for="row in issues" :key="row.id" :class="`is-${row.level === '严重' ? 'bad' : row.level === '一般' ? 'warn' : 'hint'}`">
            <span>{{ row.level }}</span>
            <b>{{ row.title }}</b>
            <small>{{ row.check }} · {{ row.detail }}</small>
            <button v-if="row.ep" type="button" class="ctb-link" @click="emit('select', row.ep)">去第 {{ row.ep }} 集</button>
          </li>
          <li v-if="!issues.length" class="ctb-empty">当前没有连续性提示，状态与场次能对上。</li>
        </ul>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 连续性：把人物、场景、道具、服装的场次状态摆到一处，登记变化并跑八项检查。 */
import { computed, reactive, ref } from 'vue'
import type { Row } from '../../../../services/types.ts'
import type { ContentStore } from '../model'
import { readScriptDoc } from '../domain/episode-script'
import { buildSceneStates, continuityChecks, continuitySummary, nextTrackId, readStateTracks, type SceneStateRow, type StateObject, type StateTrack } from '../domain/continuity'

const props = defineProps<{
  content: ContentStore
  ep: number
  totalEpisodes: number
  characters: Row[]
  locations: Row[]
  propertyRows?: Row[]
  shots: Row[]
}>()

const emit = defineEmits<{
  (event: 'apply', payload: { scope: string; source: 'manual' | 'auto'; values: Record<string, string> }): void
  (event: 'select', ep: number): void
}>()

const objects: StateObject[] = ['人物', '场景', '道具', '服装']
const drafts = reactive({ object: '人物' as StateObject, ref: '', from: '', to: '', note: '' })
const draft = drafts
const activeEp = ref(props.ep)
const activeScene = ref('')

const scenes = computed(() =>
  Array.from({ length: Math.max(1, props.totalEpisodes) }, (_, index) => index + 1).flatMap((ep) =>
    readScriptDoc(props.content, ep).scenes.map((scene) => ({ ep, scene })),
  ),
)
const tracks = computed<StateTrack[]>(() => readStateTracks(props.content))
const rows = computed<SceneStateRow[]>(() =>
  buildSceneStates({
    content: props.content,
    characters: props.characters,
    props: props.propertyRows ?? [],
    scenes: scenes.value,
    tracks: tracks.value,
  }),
)
const issues = computed(() =>
  continuityChecks({
    content: props.content,
    characters: props.characters,
    props: props.propertyRows ?? [],
    scenes: scenes.value,
    tracks: tracks.value,
  }),
)
const summary = computed(() => continuitySummary(issues.value))

const current = computed<SceneStateRow | null>(() => {
  const hit = rows.value.find((row) => row.ep === activeEp.value && row.sceneId === activeScene.value)
  if (hit) return hit
  return rows.value.find((row) => row.ep === props.ep) ?? rows.value[0] ?? null
})

function issueCount(row: SceneStateRow): number {
  return issues.value.filter((item) => item.ep === row.ep && (!item.scene || item.scene === row.sceneId)).length
}

function pick(row: SceneStateRow) {
  activeEp.value = row.ep
  activeScene.value = row.sceneId
}

function persist(list: StateTrack[]) {
  emit('apply', { scope: 'state.track', source: 'manual', values: { items: JSON.stringify(list.slice(-60)) } })
}

function saveTrack() {
  const scene = current.value
  if (!scene || !draft.ref.trim() || !draft.to.trim()) return
  persist([
    ...tracks.value,
    {
      id: nextTrackId(tracks.value),
      ep: scene.ep,
      scene: scene.sceneId,
      object: draft.object,
      ref: draft.ref.trim(),
      from: draft.from.trim(),
      to: draft.to.trim(),
      note: draft.note.trim(),
      at: new Date().toLocaleString('zh-CN', { hour12: false }),
    },
  ])
  draft.ref = ''
  draft.from = ''
  draft.to = ''
  draft.note = ''
}

function removeTrack(id: string) {
  persist(tracks.value.filter((row) => row.id !== id))
}
</script>

<style scoped>
.ctb { display: flex; flex-direction: column; gap: 9px; min-height: 0; }
.ctb-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.ctb-head b { font-size: 13px; color: var(--ds-text-primary); }
.ctb-head small { display: block; margin-top: 2px; font-size: 10.5px; color: var(--ds-text-muted); }
.ctb-tag { padding: 2px 8px; font-size: 9.5px; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.ctb-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 7px; }
.ctb-kpis article { display: flex; flex-direction: column; gap: 1px; padding: 7px 9px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.ctb-kpis small { font-size: 9.5px; color: var(--ds-text-muted); }
.ctb-kpis b { font-size: 15px; color: var(--ds-text-primary); }
.ctb-kpis b.is-bad { color: var(--ds-danger); }
.ctb-kpis b em { margin-left: 2px; font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.ctb-kpis span { font-size: 9.5px; color: var(--ds-text-disabled); }
.ctb-grid { display: grid; grid-template-columns: 220px minmax(0, 1fr) minmax(0, 0.85fr); gap: 8px; min-height: 0; }
.ctb-card { display: flex; flex-direction: column; gap: 7px; min-width: 0; padding: 9px 10px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.ctb-card > header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px; }
.ctb-card > header b { font-size: 12px; color: var(--ds-text-primary); }
.ctb-card > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.ctb-list { display: flex; flex-direction: column; gap: 3px; max-height: 460px; overflow: auto; }
.ctb-list button { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 1px 6px; padding: 5px 7px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.ctb-list button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.ctb-list button.is-bad { border-left: 2px solid var(--ds-danger); }
.ctb-list button span { font-size: 10px; color: var(--ds-text-secondary); }
.ctb-list button em { grid-column: 1; font-size: 9px; font-style: normal; color: var(--ds-text-disabled); }
.ctb-list button i { grid-row: 1 / span 2; grid-column: 2; align-self: center; width: 16px; height: 16px; font-size: 9px; font-style: normal; line-height: 16px; color: #fff; text-align: center; background: var(--ds-danger); border-radius: 50%; }
.ctb-states { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.ctb-states section { display: flex; flex-direction: column; gap: 4px; padding: 7px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.ctb-states header { display: flex; align-items: baseline; justify-content: space-between; }
.ctb-states header b { font-size: 10.5px; color: var(--ds-text-primary); }
.ctb-states header small { font-size: 9px; color: var(--ds-text-muted); }
.ctb-states ul, .ctb-tracked ul, .ctb-issues { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; list-style: none; }
.ctb-states li { display: grid; grid-template-columns: minmax(0, 1fr); gap: 1px; padding: 4px 5px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.ctb-states li b { font-size: 10px; color: var(--ds-text-secondary); }
.ctb-states li small { font-size: 9px; color: var(--ds-text-disabled); }
.ctb-states li span { font-size: 9.5px; color: var(--ds-warning); }
.ctb-tracked { display: flex; flex-direction: column; gap: 4px; }
.ctb-tracked header { display: flex; align-items: baseline; justify-content: space-between; }
.ctb-tracked header b { font-size: 10.5px; color: var(--ds-text-primary); }
.ctb-tracked header small { font-size: 9px; color: var(--ds-text-muted); }
.ctb-tracked li { display: grid; grid-template-columns: 34px minmax(0, 1fr) auto; gap: 2px 6px; padding: 4px 6px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 4px; }
.ctb-tracked li span { font-size: 9px; color: var(--ds-text-disabled); }
.ctb-tracked li b { font-size: 10px; color: var(--ds-text-secondary); }
.ctb-tracked li small { grid-column: 2; font-size: 9px; color: var(--ds-text-muted); }
.ctb-tracked li button { grid-row: 1 / span 2; grid-column: 3; align-self: center; }
.ctb-form { display: flex; flex-direction: column; gap: 6px; padding: 8px; background: var(--ds-surface-2); border: 1px dashed var(--ds-border); border-radius: 6px; }
.ctb-form header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px; }
.ctb-form header b { font-size: 10.5px; color: var(--ds-text-primary); }
.ctb-form header small { font-size: 9px; color: var(--ds-text-muted); }
.ctb-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px 8px; }
.ctb-form-grid label { display: grid; gap: 2px; }
.ctb-form-grid label.is-wide { grid-column: 1 / -1; }
.ctb-form-grid span { font-size: 9px; color: var(--ds-text-disabled); }
.ctb-form-grid input, .ctb-form-grid select { height: 24px; padding: 0 6px; font-family: inherit; font-size: 10px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 5px; }
.ctb-form footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; }
.ctb-form footer small { font-size: 9px; color: var(--ds-text-disabled); }
.ctb-form footer button { height: 24px; padding: 0 10px; font-size: 10px; color: #fff; cursor: pointer; background: var(--ds-interactive); border: 0; border-radius: 5px; }
.ctb-form footer button:disabled { cursor: not-allowed; opacity: 0.5; }
.ctb-issues { max-height: 500px; overflow: auto; }
.ctb-issues li { display: grid; grid-template-columns: 26px minmax(0, 1fr); gap: 2px 6px; padding: 5px 7px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-left-width: 2px; border-radius: 5px; }
.ctb-issues li.is-bad { border-left-color: var(--ds-danger); }
.ctb-issues li.is-warn { border-left-color: var(--ds-warning); }
.ctb-issues li.is-hint { border-left-color: var(--ds-border); }
.ctb-issues li span { font-size: 9px; color: var(--ds-text-muted); }
.ctb-issues li.is-bad span { color: var(--ds-danger); }
.ctb-issues li.is-warn span { color: var(--ds-warning); }
.ctb-issues li b { font-size: 10px; color: var(--ds-text-primary); }
.ctb-issues li small { grid-column: 2; font-size: 9px; line-height: 1.5; color: var(--ds-text-muted); }
.ctb-issues li button { grid-column: 2; justify-self: start; }
.ctb-link { padding: 0; font-size: 9px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 0; }
.ctb-empty { margin: 0; padding: 10px; font-size: 9.5px; line-height: 1.6; color: var(--ds-text-muted); text-align: center; background: var(--ds-surface-2); border: 1px dashed var(--ds-border); border-radius: 5px; }
.ctb-states li.is-empty, .ctb-tracked li.is-empty { font-size: 9px; color: var(--ds-text-disabled); }
@media (max-width: 1280px) {
  .ctb-grid { grid-template-columns: minmax(0, 1fr); }
  .ctb-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
