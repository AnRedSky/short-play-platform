<template>
  <div class="ss-page">
    <StudioTopBar />

    <div class="ss-body">
      <ModuleNav />

      <main class="ss-main">
        <header class="ss-module-head">
          <div class="ss-module-meta">
            <span class="ss-module-kicker">{{ groupLabel }} / 模块 {{ String(moduleIndex + 1).padStart(2, '0') }}</span>
            <span class="ss-module-title">
              {{ store.moduleLabel(store.moduleKey) }}
              <small>{{ headerMeta }}</small>
            </span>
            <p class="ss-module-desc">{{ MODULE_DESC[store.moduleKey] }}</p>
          </div>
          <div class="ss-module-actions">
            <span class="ss-tag">完成 {{ store.modulePercent(store.moduleKey) }}%</span>
            <button type="button" class="ss-mini-btn" :disabled="moduleIndex === 0" @click="step(-1)">上一模块</button>
            <button type="button" class="ss-mini-btn" :disabled="moduleIndex === MODULES.length - 1" @click="step(1)">下一模块</button>
            <button v-if="store.moduleKey !== 'task'" type="button" class="ss-mini-btn" @click="store.selectModule('task')">回到任务</button>
          </div>
        </header>

        <div v-if="store.doc.work.locked" class="ss-lock-bar">
          <b>正式剧本已定稿并锁定</b>
          <span>创作区编辑已冻结；如需修改，请从版本管理恢复历史版本后重新走审核。</span>
          <button type="button" class="ss-mini-btn" @click="openVersions">版本管理</button>
        </div>

        <section ref="contentRef" class="ss-content" :class="{ 'is-frozen': frozen }" :inert="frozen || undefined">
          <component :is="currentView" :key="store.moduleKey" />
        </section>
      </main>

      <AiAssistant />
    </div>

    <EntryDialog />
    <ProgressDrawer />
    <VersionDrawer />
    <ReviewDrawer />
    <FinalizeDrawer />
  </div>
</template>

<script setup lang="ts">
/** 剧本创作工作台外壳：顶栏、左导航、中央模块工作区、右侧智能助手、五个抽屉层。 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import StudioTopBar from './components/StudioTopBar.vue'
import ModuleNav from './components/ModuleNav.vue'
import AiAssistant from './components/AiAssistant.vue'
import EntryDialog from './components/EntryDialog.vue'
import ProgressDrawer from './components/ProgressDrawer.vue'
import VersionDrawer from './components/VersionDrawer.vue'
import ReviewDrawer from './components/ReviewDrawer.vue'
import FinalizeDrawer from './components/FinalizeDrawer.vue'
import TaskModule from './modules/TaskModule.vue'
import IdeaModule from './modules/IdeaModule.vue'
import StoryModule from './modules/StoryModule.vue'
import CastModule from './modules/CastModule.vue'
import PlotModule from './modules/PlotModule.vue'
import StateModule from './modules/StateModule.vue'
import EpisodeModule from './modules/EpisodeModule.vue'
import ScriptModule from './modules/ScriptModule.vue'
import ReviewModule from './modules/ReviewModule.vue'
import FinalizeModule from './modules/FinalizeModule.vue'
import ManageModule from './modules/ManageModule.vue'
import { useCreationStudioStore } from '../../../stores/creationStudio'
import { MODULES, type ModuleKey } from '../../../domain/creation/types'
import './studio.css'

const store = useCreationStudioStore()
const route = useRoute()
const contentRef = ref<HTMLElement | null>(null)

const VIEWS = {
  task: TaskModule,
  idea: IdeaModule,
  story: StoryModule,
  cast: CastModule,
  plot: PlotModule,
  state: StateModule,
  episode: EpisodeModule,
  script: ScriptModule,
  review: ReviewModule,
  deliver: FinalizeModule,
  manage: ManageModule,
} satisfies Record<ModuleKey, unknown>

const MODULE_DESC: Record<ModuleKey, string> = {
  task: '进入工作台先看这里：当前任务清单、整体进度、待完成事项与智能推荐的下一步，不必从头填起。',
  idea: '记录灵感与定位，AI 只做拓展与提炼，创意取舍由你确认。',
  story: '把背景、世界观、核心矛盾、主线与结局写成可指导全剧的标准化故事方案。',
  cast: '人物档案、关系图谱、成长弧线与利益冲突放在一屏，保证行为逻辑前后一致。',
  plot: '主线与支线、关键事件、反转与高潮的结构化管理，附剧情结构图与时间线。',
  state: '统一管理人物、道具、场景的状态变化，每条状态都关联具体集与场次，只做剧本设定。',
  episode: '按集定义目标、冲突、关键事件、人物变化与结尾悬念；可 AI 生成大纲，也可手动重排。',
  script: '按集 → 场次 → 场景 → 人物 → 动作 → 对白组织；可自由选择任意一集，无强制顺序。',
  review: '故事逻辑、人物动机、剧情连贯、状态一致、分集结构、对白、节奏、钩子八维检查。',
  deliver: '审核通过后在这里锁定正式剧本版本，自动提取生产需求并交接，不混入素材生产。',
  manage: '版本、修改日志、AI 生成记录与变更轨迹都在这里，可回溯、可对比。',
}

const currentView = computed(() => VIEWS[store.moduleKey])
// 定稿后创作区冻结；定稿交付与创作管理仍可操作（交接、恢复版本、查看记录）。
const frozen = computed(
  () => store.doc.work.locked && store.moduleKey !== 'deliver' && store.moduleKey !== 'manage',
)
const moduleIndex = computed(() => MODULES.findIndex((item) => item.key === store.moduleKey))
const groupLabel = computed(() => MODULES[moduleIndex.value]?.group ?? '总览')
const headerMeta = computed(() => {
  if (store.moduleKey === 'script' && store.activeEpisode) {
    return `第 ${store.activeEpisode.no} 集 · ${store.activeScenes.length} 场 · ${store.doc.scenes.length} 场全剧`
  }
  if (store.moduleKey === 'review') return `已审 ${store.doc.reviews.filter((item) => item.scope === 'episode').length} 集`
  if (store.moduleKey === 'manage') return `${store.versions.length} 个版本 · ${store.doc.logs.length} 条记录`
  return `${store.doc.work.episodeCount} 集 · ${store.doc.scenes.length} 场`
})

function step(delta: number) {
  const next = MODULES[moduleIndex.value + delta]
  if (next) store.selectModule(next.key)
}

function openVersions() {
  store.selectModule('manage')
  store.drawers.version = true
}

let timer = 0

/** 查询参数是模块深链的真实来源：地址变化必须带动中央内容切换，而不只是改导航高亮。 */
function applyQuery() {
  const moduleQuery = typeof route.query.module === 'string' ? route.query.module : ''
  store.selectModule(MODULES.some((item) => item.key === moduleQuery) ? (moduleQuery as ModuleKey) : 'task')
  const episodeQuery = Number(route.query.episode)
  if (episodeQuery && store.doc.episodes.some((item) => item.no === episodeQuery)) store.selectEpisode(episodeQuery)
}

watch(
  () => route.query.module,
  () => applyQuery(),
)
watch(
  () => route.query.episode,
  () => applyQuery(),
)
watch(
  () => store.moduleKey,
  async () => {
    await nextTick()
    contentRef.value?.scrollTo({ top: 0 })
  },
)

onMounted(() => {
  applyQuery()
  if (window.innerWidth <= 1360) store.aiOpen = false
  timer = window.setInterval(() => store.tickAuto(), 1000)
})

onBeforeUnmount(() => {
  window.clearInterval(timer)
  if (store.dirty) void store.save('auto')
})
</script>
