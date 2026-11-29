<template>
  <aside class="script-flow-nav" aria-label="剧本创作流程导航">
    <header class="sf-head">
      <span class="sf-kicker">剧本创作工作台</span>
      <b class="sf-title">{{ project?.name || '当前作品' }}</b>
      <small class="sf-sub">{{ project?.code || '—' }} · {{ episodeRows.length }} 集 · 六区创作</small>
    </header>

    <div class="sf-progress">
      <div class="sf-progress-top">
        <span>当前作品进度</span>
        <b>{{ percent }}%</b>
      </div>
      <div class="sf-bar" aria-hidden="true"><span :style="{ width: `${percent}%` }" /></div>
      <small>{{ doneCount }}/6 个工作区已完整 · {{ nextGroup ? `下一步：${nextGroup.label}` : '创作主线已全部完成' }}</small>
    </div>

    <section class="sf-entry" aria-label="创作入口">
      <button type="button" class="sf-entry-head" :aria-expanded="entryOpen" @click="entryOpen = !entryOpen">
        <span>创作入口</span>
        <b>{{ currentEntry.label }}</b>
        <small>{{ entryOpen ? '收起' : '两个入口' }}</small>
      </button>
      <div v-if="entryOpen" class="sf-entry-grid">
        <button
          v-for="mode in creationEntries"
          :key="mode.key"
          type="button"
          class="sf-entry-item"
          :class="{ 'is-on': mode.key === entry }"
          :title="`${mode.note}；进入${stage.steps.find((item) => item.key === mode.startStep)?.label ?? mode.startStep}`"
          @click="emit('entry', mode.key)"
        >
          <AppIcon :name="mode.icon" :size="13" />
          <span>{{ mode.label }}</span>
        </button>
      </div>
    </section>

    <div class="sf-flow-scroll">
      <ol class="sf-flow-main">
        <li v-for="(group, index) in scriptNavGroups" :key="group.key">
          <div class="sf-step" :class="{ 'is-active': group.key === activeGroup.key, 'is-done': groupDone(group) }">
            <button type="button" class="sf-step-btn" @click="pickGroup(group)">
              <span class="sf-no">{{ String(index + 1).padStart(2, '0') }}</span>
              <span class="sf-text">
                <b>{{ group.label }}</b>
                <small>{{ group.hint }}</small>
              </span>
              <span class="sf-state">{{ groupState(group) }}</span>
            </button>
            <button
              v-if="group.key === 'episode'"
              type="button"
              class="sf-ep-toggle"
              :aria-expanded="epOpen"
              @click="epOpen = !epOpen"
            >
              {{ episodeRows.length }} 集 · {{ epOpen ? '收起' : '展开' }}
            </button>
          </div>

          <div v-if="group.key === 'episode' && epOpen" class="sf-ep-grid" aria-label="直接选择集次">
            <button
              v-for="row in episodeRows"
              :key="row.no"
              type="button"
              class="sf-ep-item"
              :class="{ 'is-on': Number(row.no) === ep }"
              :title="`第 ${row.no} 集 · ${row.title || '未命名'}`"
              @click="pickEpisode(Number(row.no))"
            >
              {{ String(row.no).padStart(2, '0') }}
            </button>
          </div>
        </li>
      </ol>
    </div>

    <footer class="sf-foot">
      <span>{{ activeLabel }}</span>
      <b>第 {{ ep }} 集</b>
      <small>{{ script?.version || '未建立版本' }} · {{ script?.status || '草稿' }}</small>
    </footer>
  </aside>
</template>

<script setup lang="ts">
/** 剧本阶段的六区创作主线：切换步骤只换中央工作区，不再跳独立页面。 */
import { computed, ref } from 'vue'
import type { Row } from '../../../../mock/db'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { scriptNavGroups, scriptNavGroupOf, creationEntries, creationEntryOf, type StageDef, type ScriptNavGroup } from '../helpers'
import type { FlowAudit } from '../audit'

const props = defineProps<{
  stage: StageDef
  activeStep: string
  entry: string
  project?: Row
  script?: Row
  episodeRows: Row[]
  creativePlans: Row[]
  characters: Row[]
  shots: Row[]
  states: Row[]
  reviews: Row[]
  ep: number
  audit?: FlowAudit
}>()

const emit = defineEmits<{
  (event: 'select', key: string): void
  (event: 'episode', ep: number): void
  (event: 'entry', key: string): void
}>()

const epOpen = ref(false)
const entryOpen = ref(false)
const currentEntry = computed(() => creationEntryOf(props.entry))
const activeGroup = computed(() => scriptNavGroupOf(props.activeStep))

const activeLabel = computed(() => activeGroup.value.label)

/** 完成判定优先取统一的创作审计，避免导航、引导和页头各算一套。 */
function isDone(key: string): boolean {
  const audited = props.audit?.items.find((row) => row.key === key)
  if (audited) return audited.state === 'done'
  switch (key) {
    case 'task':
      return Boolean(props.project)
    case 'idea':
      return props.creativePlans.length > 0
    case 'story':
      return props.creativePlans.some((row) => Boolean(row.chosen))
    case 'cast':
      return props.characters.length > 0
    case 'plot':
      return props.shots.length > 0
    case 'state':
      return props.states.length > 0
    case 'episode':
      return props.episodeRows.length > 0
    case 'script':
      return Boolean(props.script)
    case 'review':
      return props.reviews.length > 0
    case 'deliver':
      return String(props.script?.status ?? '').includes('正式') || props.script?.locked === true
    default:
      return false
  }
}

function groupDone(group: ScriptNavGroup): boolean {
  return group.steps.every((key) => isDone(key))
}

function groupState(group: ScriptNavGroup): string {
  const done = group.steps.filter((key) => isDone(key)).length
  if (done === group.steps.length) return '已成稿'
  if (group.key === activeGroup.value.key) return '进行中'
  return done > 0 ? '待完善' : '待开始'
}

function pickGroup(group: ScriptNavGroup) {
  const next = props.audit?.items.find((row) => group.steps.includes(row.key) && row.state !== 'done')
  emit('select', next?.target ?? group.defaultStep)
}

const doneCount = computed(() => scriptNavGroups.filter((group) => groupDone(group)).length)
const percent = computed(() => props.audit?.percent ?? Math.round((doneCount.value / scriptNavGroups.length) * 100))
const nextGroup = computed(() => {
  const target = props.audit?.next?.key
  const group = scriptNavGroups.find((item) => item.steps.includes(String(target ?? '')))
  return group ?? scriptNavGroups.find((item) => !groupDone(item))
})

function pickEpisode(no: number) {
  emit('episode', no)
  emit('select', 'script')
}
</script>

<style scoped>
.script-flow-nav {
  display: flex; flex-direction: column; min-height: 0; height: 100%;
  padding: 10px 8px;
  background: var(--ds-surface-1);
  border-right: 1px solid var(--ds-border);
}
.sf-head { display: grid; gap: 2px; padding: 2px 8px 10px; border-bottom: 1px solid var(--ds-border); }
.sf-kicker { font-family: var(--mono); font-size: 9.5px; letter-spacing: .12em; color: var(--ds-text-disabled); }
.sf-title { font-size: 14px; font-weight: 650; color: var(--ds-text-primary); }
.sf-sub { font-size: 10.5px; color: var(--ds-text-muted); }
.sf-progress { display: grid; gap: 4px; margin-top: 6px; padding: 7px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sf-progress-top { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.sf-progress-top span { font-size: 10.5px; color: var(--ds-text-muted); }
.sf-progress-top b { font-size: 15px; color: var(--ds-text-primary); }
.sf-bar { height: 4px; border-radius: 4px; background: var(--ds-surface-3); overflow: hidden; }
.sf-bar span { display: block; height: 100%; background: var(--ds-interactive); }
.sf-progress small { font-size: 10px; line-height: 1.5; color: var(--ds-text-disabled); }
.sf-entry { display: grid; gap: 5px; margin-top: 6px; padding: 6px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sf-entry-head { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 6px; width: 100%; padding: 0; text-align: left; cursor: pointer; background: none; border: 0; }
.sf-entry-head span { font-size: 10.5px; color: var(--ds-text-secondary); }
.sf-entry-head b { min-width: 0; font-size: 10.5px; font-weight: 560; color: var(--ds-interactive); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sf-entry-head small { font-size: 9px; color: var(--ds-text-disabled); }
.sf-entry-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3px; }
.sf-entry-item { display: flex; align-items: center; gap: 5px; min-width: 0; padding: 4px 6px; text-align: left; cursor: pointer; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sf-entry-item:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sf-entry-item.is-on { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sf-entry-item span { font-size: 10px; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sf-flow-scroll { flex: 1; min-height: 0; overflow-y: auto; margin: 8px -2px 0; padding: 0 2px; }
.sf-flow-main { list-style: none; display: flex; flex-direction: column; gap: 2px; margin: 0; padding: 0; }
.sf-step { display: flex; align-items: stretch; border-left: 2px solid transparent; border-radius: var(--radius-s); }
.sf-step:hover { background: var(--ds-surface-2); }
.sf-step.is-active { background: var(--ds-interactive-soft); border-left-color: var(--ds-interactive); }
.sf-step-btn { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto; align-items: center; gap: 6px; flex: 1; min-width: 0; padding: 3px 8px; text-align: left; cursor: pointer; border: 0; background: none; color: var(--ds-text-muted); }
.sf-no { font-family: var(--mono); font-size: 10px; color: var(--ds-text-disabled); }
.sf-step.is-active .sf-no { color: var(--ds-interactive); }
.sf-text { display: grid; gap: 1px; min-width: 0; }
.sf-text b { font-size: 12.5px; font-weight: 560; color: var(--ds-text-secondary); }
.sf-text small { font-size: 10px; color: var(--ds-text-disabled); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sf-step.is-active .sf-text b { color: var(--ds-text-primary); }
.sf-step.is-active .sf-text small { color: var(--ds-text-muted); }
.sf-state { font-size: 9.5px; color: var(--ds-text-disabled); white-space: nowrap; }
.sf-step.is-done .sf-state { color: var(--ds-success); }
.sf-step.is-active .sf-state { color: var(--ds-interactive); }
.sf-ep-toggle { flex: none; padding: 0 7px; font-size: 9.5px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sf-ep-toggle:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sf-ep-grid { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 3px; margin: 3px 0 6px 8px; padding: 6px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sf-ep-item { padding: 3px 0; font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 3px; }
.sf-ep-item:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sf-ep-item.is-on { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sf-foot { display: grid; gap: 2px; padding: 9px 8px 2px; border-top: 1px solid var(--ds-border); }
.sf-foot span { font-size: 10px; color: var(--ds-text-disabled); }
.sf-foot b { font-size: 11.5px; color: var(--ds-text-secondary); }
.sf-foot small { font-size: 10px; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

@media (max-width: 1100px) {
  .script-flow-nav { padding: 6px; }
  .sf-head, .sf-progress, .sf-foot { display: none; }
  .sf-entry { display: none; }
  .sf-flow-scroll { margin: 0; overflow: auto; }
  .sf-flow-main { flex-direction: row; gap: 4px; }
  .sf-step { flex: none; border-left: 0; border-bottom: 2px solid transparent; }
  .sf-step.is-active { border-bottom-color: var(--ds-interactive); }
  .sf-text b { white-space: nowrap; }
  .sf-text small, .sf-state, .sf-no { display: none; }
  .sf-step-btn { width: auto; padding: 6px 8px; }
  .sf-ep-toggle { display: none; }
  .sf-ep-grid { position: absolute; z-index: 12; margin: 46px 0 0; box-shadow: var(--shadow-2); }
}
</style>
