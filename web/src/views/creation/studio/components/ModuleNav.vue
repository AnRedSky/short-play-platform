<template>
  <aside ref="navRef" class="ss-nav" aria-label="剧本创作导航">
    <header class="ss-nav-head">
      <span class="ss-nav-kicker">剧本创作工作台</span>
      <div class="ss-nav-work">
        <b>当前作品 · 创作流程</b>
        <small>《{{ store.doc.work.title }}》 · {{ store.doc.work.episodeCount }} 集 · {{ shortGenre }}</small>
      </div>
    </header>

    <section class="ss-nav-progress" aria-label="当前作品进度">
      <div class="ss-nav-progress-row">
        <span>当前作品 · 整体进度</span>
        <b>{{ store.overall }}%</b>
      </div>
      <div class="ss-bar" aria-hidden="true"><i :style="{ width: `${store.overall}%` }" /></div>
      <div class="ss-nav-progress-meta">
        <span>已完成 {{ doneCount }}/10</span>
        <span>{{ store.pending.length }} 项待办</span>
        <span class="is-now">当前 {{ currentModule.label }} · {{ store.modulePercent(store.moduleKey) }}%</span>
      </div>
      <button v-if="nextAction" type="button" class="ss-nav-next" @click="goNext">
        <span>下一步</span>
        <b>{{ nextAction.title }}</b>
        <i aria-hidden="true">→</i>
      </button>
      <span v-else class="ss-nav-next is-done">十步已齐，可进入剧本定稿</span>
    </section>

    <section class="ss-nav-block" aria-label="创作入口">
      <div class="ss-nav-block-head">
        <span>创作入口</span>
        <small>六种起点 · 同一工作台</small>
      </div>
      <div class="ss-entry-mini">
        <button
          v-for="entry in ENTRIES"
          :key="entry.key"
          type="button"
          class="ss-entry-mini-item"
          :class="{ 'is-current': store.doc.work.entry === entry.key }"
          :title="`${entry.audience}；${entry.outputs}`"
          @click="openEntry"
        >
          <AppIcon :name="entry.icon" :size="13" />
          <span>{{ entry.label }}</span>
          <i v-if="store.doc.work.entry === entry.key" aria-hidden="true" />
        </button>
      </div>
    </section>

    <section class="ss-nav-block ss-nav-flow" aria-label="创作流程">
      <div class="ss-nav-block-head">
        <span>创作流程</span>
        <small>十步主线 · 可跳转</small>
      </div>

      <div class="ss-flow-scroll">
        <div class="ss-flow">
          <template v-for="(item, index) in FLOW" :key="item.key">
            <div
              class="ss-flow-row"
              :class="{ 'is-active': store.moduleKey === item.key, 'is-done': modulePercent(item.key) >= 100 }"
            >
              <button
                type="button"
                class="ss-flow-main ss-nav-item"
                :aria-current="store.moduleKey === item.key ? 'page' : undefined"
                @click="selectFlow(item.key)"
              >
                <span class="ss-flow-no" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
                <span class="ss-flow-text">
                  <b>{{ item.label }}</b>
                  <small>{{ item.hint }}</small>
                </span>
                <span class="ss-flow-mark">{{ markText(item.key) }}</span>
              </button>
              <button
                v-if="item.key === 'script'"
                type="button"
                class="ss-flow-expand"
                :aria-label="episodeOpen ? '收起剧集列表' : '展开剧集列表'"
                :aria-expanded="episodeOpen"
                @click.stop="toggleEpisodes"
              >
                <span>{{ episodeOpen ? '收起' : `${store.doc.episodes.length}集` }}</span>
              </button>
            </div>

            <div v-if="item.key === 'script' && episodeOpen" ref="epListRef" class="ss-ep-list">
              <div class="ss-ep-list-head">
                <span>剧集 · {{ store.doc.episodes.length }}</span>
                <small>直接进入单集剧本</small>
              </div>
              <div class="ss-ep-grid">
                <button
                  v-for="ep in episodeRows"
                  :key="ep.no"
                  type="button"
                  class="ss-ep-item"
                  :class="[`is-${ep.tone}`, { 'is-active': store.episodeNo === ep.no }]"
                  :title="`第 ${ep.no} 集《${ep.title}》 · ${ep.scenes} 场 · ${ep.status}`"
                  @click="openEpisode(ep.no)"
                >
                  <i aria-hidden="true" />
                  <b>{{ String(ep.no).padStart(2, '0') }}</b>
                  <small>{{ ep.scenes }}</small>
                </button>
              </div>
            </div>
          </template>
        </div>
      </div>
    </section>

    <section class="ss-nav-manage" aria-label="创作管理">
      <div class="ss-nav-block-head">
        <span>创作管理</span>
        <small>成果可追溯</small>
      </div>
      <div class="ss-manage-rows">
        <button
          type="button"
          class="ss-manage-row"
          :class="{ 'is-active': store.moduleKey === 'manage' && store.drawers.version }"
          @click="openVersions"
        >
          <AppIcon name="history" :size="14" />
          <span>版本管理</span>
          <b>{{ store.doc.versions.length }}</b>
        </button>
        <button
          type="button"
          class="ss-manage-row"
          :class="{ 'is-active': store.moduleKey === 'manage' && !store.drawers.version }"
          @click="openRecords"
        >
          <AppIcon name="workbench" :size="14" />
          <span>创作记录</span>
          <b>{{ store.doc.logs.length }}</b>
        </button>
      </div>
    </section>

    <footer class="ss-nav-foot">
      <span>{{ doneCount }}/10 步已完成 · {{ store.pending.length }} 项待办</span>
      <span>{{ store.series?.status === '通过' ? '全剧审核已通过' : '全剧审核待完成' }}</span>
    </footer>
  </aside>
</template>

<script setup lang="ts">
/** 剧本创作左侧导航：当前作品进度、六种创作入口、十步创作主线、版本与记录。 */
import { computed, nextTick, ref, watch } from 'vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { ENTRIES, MODULES, type ModuleKey } from '../../../../domain/creation/types'
import { scenesOfEpisode, episodeStatus } from '../../../../domain/creation/progress'

const store = useCreationStudioStore()

const FLOW: Array<{ key: ModuleKey; label: string; hint: string }> = [
  { key: 'task', label: '创作任务', hint: '进度 · 待办 · 下一步' },
  { key: 'idea', label: '故事构思', hint: '灵感 · 题材 · 卖点' },
  { key: 'story', label: '故事方案', hint: '主题 · 世界观 · 结局' },
  { key: 'cast', label: '人物设计', hint: '档案 · 关系 · 成长' },
  { key: 'plot', label: '剧情设计', hint: '主线 · 冲突 · 反转' },
  { key: 'state', label: '剧情状态', hint: '人物 · 场景 · 道具' },
  { key: 'episode', label: '分集规划', hint: '集数 · 目标 · 悬念' },
  { key: 'script', label: '分集剧本', hint: '场次 · 对白 · 钩子' },
  { key: 'review', label: '剧本审核', hint: '单集 · 全剧 · 连续性' },
  { key: 'deliver', label: '剧本定稿', hint: '版本 · 导出 · 交接' },
]

const shortGenre = computed(() => store.doc.work.genre.split(' / ')[0])
const currentModule = computed(() => MODULES.find((item) => item.key === store.moduleKey) ?? MODULES[0])
const doneCount = computed(() => FLOW.filter((item) => store.modulePercent(item.key) >= 100).length)
const nextAction = computed(() => store.nextSteps[0])

const episodeRows = computed(() =>
  store.doc.episodes.map((episode) => {
    const status = episodeStatus(store.doc, episode)
    const tone = status === '已审' ? 'done' : status === '待审' ? 'review' : status === '已写' ? 'writing' : 'todo'
    return {
      no: episode.no,
      title: episode.title,
      status,
      scenes: scenesOfEpisode(store.doc, episode.no).length,
      tone,
    }
  }),
)

const episodeOpen = ref(store.moduleKey === 'script')
const navRef = ref<HTMLElement | null>(null)
const epListRef = ref<HTMLElement[]>([])

watch(
  () => store.moduleKey,
  async (key) => {
    episodeOpen.value = key === 'script'
    await nextTick()
    navRef.value?.querySelector<HTMLElement>('.ss-flow-main[aria-current="page"]')?.scrollIntoView({ block: 'nearest' })
  },
  { immediate: true },
)

watch(episodeOpen, async (open) => {
  if (!open) return
  await nextTick()
  epListRef.value[0]?.scrollIntoView({ block: 'nearest' })
})

function modulePercent(key: ModuleKey): number {
  return store.modulePercent(key)
}

function markText(key: ModuleKey): string {
  if (store.moduleKey === key) return '当前'
  const percent = store.modulePercent(key)
  if (percent >= 100) return '完成'
  if (percent <= 0) return '待开始'
  return `${percent}%`
}

function selectFlow(key: ModuleKey) {
  store.selectModule(key)
  if (key === 'script') episodeOpen.value = true
}

function toggleEpisodes() {
  episodeOpen.value = !episodeOpen.value
}

function openEpisode(no: number) {
  store.selectEpisode(no)
  store.selectModule('script')
  episodeOpen.value = true
}

function openEntry() {
  store.drawers.entry = true
}

function openVersions() {
  store.selectModule('manage')
  store.drawers.version = true
}

function openRecords() {
  store.drawers.version = false
  store.selectModule('manage')
}

function goNext() {
  if (!nextAction.value) return
  selectFlow(nextAction.value.module)
}
</script>

<style scoped>
.ss-nav {
  overflow: hidden;
}

.ss-nav-head {
  flex: none;
  gap: 8px;
  padding-bottom: 8px;
}

.ss-nav-work {
  display: grid;
  gap: 2px;
}

.ss-nav-work b {
  font-size: 14px;
  font-weight: 650;
  color: var(--ds-text-primary);
}

.ss-nav-work small {
  overflow: hidden;
  font-size: 10px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ss-nav-progress {
  display: grid;
  flex: none;
  gap: 5px;
  margin: 8px 0 2px;
  padding: 8px;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}

.ss-nav-progress-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: 10px;
  color: var(--ds-text-muted);
}

.ss-nav-progress-row b {
  font-family: var(--mono);
  font-size: 13px;
  color: var(--ds-text-primary);
}

.ss-nav-progress-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 7px;
  font-size: 9.5px;
  color: var(--ds-text-disabled);
}

.ss-nav-progress-meta .is-now {
  color: var(--ds-interactive);
}

.ss-nav-next {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 5px;
  width: 100%;
  margin-top: 1px;
  padding: 6px 7px;
  text-align: left;
  cursor: pointer;
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  border-radius: 4px;
}

.ss-nav-next span {
  flex: none;
  padding: 1px 4px;
  font-size: 9px;
  color: var(--ds-interactive);
  border: 1px solid var(--ds-interactive-line);
  border-radius: 3px;
}

.ss-nav-next b {
  overflow: hidden;
  font-size: 10px;
  font-weight: 580;
  color: var(--ds-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ss-nav-next i {
  font-style: normal;
  font-size: 11px;
  color: var(--ds-interactive);
}

.ss-nav-next.is-done {
  display: block;
  color: var(--ds-ok);
  font-size: 10px;
}

.ss-nav-block {
  flex: none;
  padding-top: 7px;
}

.ss-nav-block-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  padding: 2px 8px 4px;
}

.ss-nav-block-head span {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--ds-text-secondary);
}

.ss-nav-block-head small {
  font-size: 8.5px;
  color: var(--ds-text-disabled);
}

.ss-entry-mini {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 3px;
  padding: 0 4px;
}

.ss-entry-mini-item {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  padding: 4px 5px;
  text-align: left;
  cursor: pointer;
  color: var(--ds-text-muted);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 4px;
}

.ss-entry-mini-item:hover {
  color: var(--ds-text-primary);
  border-color: var(--ds-border-strong);
}

.ss-entry-mini-item.is-current {
  color: var(--ds-text-primary);
  border-color: var(--ds-interactive-line);
}

.ss-entry-mini-item span {
  overflow: hidden;
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ss-entry-mini-item i {
  width: 4px;
  height: 4px;
  margin-left: auto;
  flex: none;
  border-radius: 50%;
  background: var(--ds-interactive);
}

.ss-nav-flow {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding-bottom: 0;
}

.ss-flow-scroll {
  flex: 1;
  min-height: 0;
  padding: 2px 0 4px;
  overflow-y: auto;
  scrollbar-width: thin;
}

.ss-flow {
  position: relative;
  display: grid;
  gap: 0;
  padding: 2px 4px;
}

.ss-flow::before {
  position: absolute;
  top: 8px;
  bottom: 8px;
  left: 17px;
  width: 1px;
  content: '';
  background: var(--ds-border);
}

.ss-flow-row {
  position: relative;
  display: flex;
  align-items: stretch;
  gap: 1px;
  border-radius: var(--radius-s);
}

.ss-flow-row.is-active {
  background: var(--ds-interactive-soft);
}

.ss-flow-main {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) auto;
  align-items: center;
  gap: 5px;
  flex: 1;
  min-width: 0;
  padding: 3px 5px;
  text-align: left;
  cursor: pointer;
  background: none;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: var(--radius-s);
  color: var(--ds-text-muted);
}

.ss-flow-main:hover {
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
}

.ss-flow-row.is-active .ss-flow-main {
  border-left-color: var(--ds-interactive);
  color: var(--ds-text-primary);
}

.ss-flow-no {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 17px;
  height: 17px;
  font-family: var(--mono);
  font-size: 8px;
  color: var(--ds-text-disabled);
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border);
  border-radius: 50%;
}

.ss-flow-row.is-active .ss-flow-no {
  color: var(--ds-on-interactive);
  background: var(--ds-interactive);
  border-color: var(--ds-interactive);
}

.ss-flow-row.is-done .ss-flow-no {
  color: var(--ds-ok);
  border-color: var(--ds-ok);
}

.ss-flow-text {
  display: grid;
  gap: 0;
  min-width: 0;
}

.ss-flow-text b {
  overflow: hidden;
  font-size: 11px;
  font-weight: 580;
  line-height: 1.35;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ss-flow-row.is-active .ss-flow-text b {
  font-weight: 650;
}

.ss-flow-text small {
  overflow: hidden;
  font-size: 8.5px;
  line-height: 1.2;
  color: var(--ds-text-disabled);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ss-flow-mark {
  flex: none;
  font-family: var(--mono);
  font-size: 9px;
  color: var(--ds-text-disabled);
}

.ss-flow-row.is-active .ss-flow-mark {
  color: var(--ds-interactive);
}

.ss-flow-row.is-done .ss-flow-mark {
  color: var(--ds-ok);
}

.ss-flow-expand {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  padding: 0 2px;
  cursor: pointer;
  font-family: var(--mono);
  font-size: 8px;
  color: var(--ds-text-disabled);
  background: none;
  border: 0;
}

.ss-flow-expand:hover {
  color: var(--ds-text-secondary);
}

.ss-ep-list {
  margin: 2px 5px 3px 27px;
  padding: 4px;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 5px;
}

.ss-ep-list-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  padding: 0 2px 4px;
  font-size: 9px;
  color: var(--ds-text-secondary);
}

.ss-ep-list-head small {
  font-size: 8.5px;
  color: var(--ds-text-disabled);
}

.ss-ep-grid {
  display: grid;
  grid-template-columns: repeat(8, minmax(0, 1fr));
  gap: 2px;
}

.ss-ep-item {
  display: grid;
  grid-template-columns: 4px minmax(0, 1fr);
  align-items: center;
  gap: 2px;
  padding: 3px;
  cursor: pointer;
  color: var(--ds-text-muted);
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border);
  border-radius: 3px;
}

.ss-ep-item:hover {
  border-color: var(--ds-border-strong);
}

.ss-ep-item.is-active {
  color: var(--ds-text-primary);
  background: var(--ds-interactive-soft);
  border-color: var(--ds-interactive);
}

.ss-ep-item i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--ds-text-disabled);
}

.ss-ep-item.is-done i { background: var(--ds-ok); }
.ss-ep-item.is-review i { background: var(--ds-warn); }
.ss-ep-item.is-writing i { background: var(--ds-interactive); }

.ss-ep-item b {
  font-family: var(--mono);
  font-size: 9px;
  font-weight: 500;
}

.ss-ep-item small {
  display: none;
}

.ss-nav-manage {
  flex: none;
  margin-top: 2px;
  padding-top: 6px;
  border-top: 1px solid var(--ds-border);
}

.ss-manage-rows {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 3px;
  padding: 0 4px;
}

.ss-manage-row {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px;
  cursor: pointer;
  font-size: 10px;
  color: var(--ds-text-muted);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: 4px;
}

.ss-manage-row:hover {
  color: var(--ds-text-primary);
  border-color: var(--ds-border-strong);
}

.ss-manage-row.is-active {
  color: var(--ds-text-primary);
  background: var(--ds-interactive-soft);
  border-color: var(--ds-interactive-line);
}

.ss-manage-row.is-active :deep(.ds-icon) {
  color: var(--ds-interactive);
}

.ss-manage-row b {
  margin-left: auto;
  font-family: var(--mono);
  font-size: 9px;
  font-weight: 500;
  color: var(--ds-text-disabled);
}

.ss-nav-foot {
  display: grid;
  flex: none;
  gap: 1px;
  padding-top: 7px;
  font-size: 9px;
  color: var(--ds-text-disabled);
}

@media (max-width: 900px) {
  .ss-nav {
    overflow-x: auto;
    overflow-y: hidden;
  }

  .ss-nav-head,
  .ss-nav-progress,
  .ss-nav-block-head,
  .ss-entry-mini,
  .ss-nav-manage,
  .ss-nav-foot {
    display: none;
  }

  .ss-nav-block,
  .ss-nav-flow {
    flex: none;
    padding-top: 0;
  }

  .ss-flow-scroll {
    overflow: visible;
    padding: 0;
  }

  .ss-flow {
    display: flex;
    gap: 2px;
    padding: 0;
  }

  .ss-flow::before {
    display: none;
  }

  .ss-flow-row {
    flex: none;
  }

  .ss-flow-main {
    display: inline-flex;
    width: auto;
    gap: 3px;
    padding: 6px 8px;
  }

  .ss-flow-no,
  .ss-flow-text small,
  .ss-flow-mark {
    display: none;
  }

  .ss-flow-expand,
  .ss-ep-list {
    display: none;
  }
}
</style>
