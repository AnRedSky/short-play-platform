<template>
  <div class="create-page">
    <StageTabs
      :items="navItems"
      :active="stage"
      :current-project-stage="String(projectStore.current?.stageKey ?? '')"
      @select="switchStage"
    />

    <div
      class="create-body"
      :class="{
        'is-panel-open': panelOpen,
        'is-assistant-closed': !assistantOpen,
        'is-script': stage === 'script',
        'is-story-mode': stage === 'script' && storyCreationSteps.includes(step),
      }"
    >
      <ProjectBar
        class="work-topbar"
        :project="project"
        :ep="ep"
        :episodes="projectEpisodes"
        :script="script"
        :timeline="timeline"
        :dirty="dirty"
        :saving="saving"
        :saved-at="savedAt"
        :panel-open="panelOpen"
        :migratable="migratable"
        :migrating="migrating"
        @update:ep="switchEpisode"
        @save="save"
        @preview="previewOpen = true"
        @export="exportEpisode"
        @toggle-panel="panelOpen = !panelOpen"
        @migrate="migrateLocalScripts"
      />

      <ScriptFlowNav
        v-if="stage === 'script'"
        class="work-nav is-script-nav"
        :active-step="step"
        :project="project"
        :script="script"
        :final-confirmed="Boolean(content['final.confirm']?.confirmed)"
        :episode-rows="episodeRows"
        :episode-count="episodeCount"
        :creative-plans="creativePlans"
        :characters="characters"
        :shots="allShots"
        :states="episodeStates"
        :reviews="reviews"
        :ep="ep"
        :audit="flowAudit"
        @select="switchStep"
        @episode="switchEpisode"
      />
      <WorkNav v-else :stage="activeStage" :active-step="step" :percent="stagePercent" @select="switchStep" />

      <div class="canvas-area" :class="{ 'is-loading': loading }">
        <div v-if="!loading && !error && isDraftProject" class="draft-banner" role="status">
          <span v-if="isScriptFinalized">
            <b>剧本已定稿，项目仍在草稿</b>
            定稿与交接记录已保存在工作台；要进入拍摄排期与后续生产，仍需在生命周期里启动创意策划并推进项目状态。
          </span>
          <span v-else>
            <b>项目仍在草稿</b>
            现在写的内容会照常保存，但项目状态要点「启动创意策划」才会进入创意策划；工作台里的审核与交接记录不替代项目流转。
          </span>
          <button
            class="btn primary"
            :disabled="!session.can('project.manage')"
            :title="session.can('project.manage') ? '打开生命周期与状态机' : permissionHint('project.manage')"
            @click="openLifecycle"
          >
            去生命周期启动
          </button>
        </div>

        <div class="canvas-scroll">
          <p v-if="loading" class="canvas-loading">正在读取 {{ project?.name || '项目' }} 的创作数据…</p>
          <EmptyState v-else-if="error" title="工作台数据没能加载" :desc="error" compact />

          <div v-if="!loading && !error && stage === 'script' && impactPending" class="impact-banner" role="status">
            <span>
              <b>上游修改待分析</b>
              {{ impactPending.object }}的{{ impactPending.field }}：{{ impactPending.from || '空' }} → {{ impactToText }}。{{ impactBrief }}。
            </span>
            <span class="impact-banner-actions">
              <button type="button" class="is-primary" @click="impactOpen = true">生成影响报告</button>
              <button type="button" @click="deferImpact">暂不处理</button>
            </span>
          </div>

          <ScriptFlowCanvas
            v-if="!loading && !error && stage === 'script'"
            ref="scriptCanvas"
            :step="step"
            :entry="entry"
            :entry-choice="entryChoice"
            :content="content"
            :start-cast-id="selectedCastId"
            :open-cast-for="castFix"
            :project="project"
            :saving="saving"
            :script="script"
            :shots="visibleShots"
            :all-shots="allShots"
            :ep="ep"
            :selected-id="selectedShotId"
            :episode-rows="episodeRows"
            :states="episodeStates"
            :reviews="reviews"
            :characters="characters"
            :locations="locations"
            :creative-plans="creativePlans"
            :briefs="briefs"
            :timeline="timeline"
            :audit="flowAudit"
            :versions="versions"
            :episode-plan-locked="episodePlanLocked"
            :episode-gate="episodeGate"
            :focus="scriptFocus"
            :project-props="projectProps"
            :script-dirty="scriptDraftDirty"
            @select="switchStep"
            @entry="openEntry"
            @entry-choice="pickEntryChoice"
            @entry-submit="submitEntry"
            @start="startEntry"
            @apply="applyContent"
            @story-confirm="confirmStory"
            @episode-confirm="confirmEpisodePlan"
            @cast-create="openCastCreate"
            @cast-delete="deleteCast"
            @review="runReview"
            @review-round="runReview"
            @locate="locateReviewIssue"
            @episode="switchEpisode"
            @cast="openCast"
            @cast-fix-done="castFix = null"
            @select-shot="selectShot"
            @update="updateField"
            @version-save="saveVersion"
            @version-restore="restoreVersion"
            @final-confirm="confirmFinal"
            @handoff-confirm="confirmHandoff"
            @check-go="goFinalCheck"
            @need-go="goNeedArchive"
            @script-dirty="scriptDraftDirty = $event"
            @structure-confirm="recordScriptStructure"
          />
          <AssetsCanvas
            v-else-if="stage === 'assets'"
            :step="step"
            :characters="characters"
            :content="content"
            :locations="locations"
            :props-list="projectProps"
            :assets="projectAssets"
            :selected-id="selectedCastId || selectedSceneId"
            :baselines="baselineRows"
            :baseline-text="baselineText"
            @select="selectCast"
            @cast-fix="openCastFix"
            @baseline="makeBaseline"
            @baseline-apply="applyBaseline"
            @prop-create="openPropCreate"
            @scene-create="openSceneCreate"
            @prop-edit="openPropEdit"
            @scene-edit="openSceneEdit"
          />
          <StoryboardCanvas
            v-else-if="stage === 'storyboard'"
            :shots="visibleShots"
            :ep="ep"
            :selected-id="selectedShotId"
            :step="step"
            @select="selectShot"
          />
          <VideoCanvas
            v-else-if="stage === 'video'"
            :tasks="epTasks"
            :shots="visibleShots"
            :selected-id="selectedShotId"
            :step="step"
            :stage="videoStage ?? undefined"
            :batch="videoBatch"
            :pilot="videoPilot"
            :busy="videoBusy"
            :tasks-error="tasksError"
            @select="selectShot"
            @submit="submitShotVideo"
            @pause="pauseVideoTask"
            @retry="retryVideoTask"
            @pick="pickVideoCandidate"
            @batch="submitEpisodeVideo"
            @batch-retry="retryBatchShot"
            @pilot="submitVideoPilot"
            @export-package="exportVideoPackage"
          />
          <VoiceCanvas
            v-else-if="stage === 'voice'"
            :step="step"
            :stage="voiceStage ?? undefined"
            :diff="subtitleDiff"
            :busy="voiceBusy"
            :dialogues="epDialogues"
            :profiles="voiceProfiles"
            :audio="epAudio"
            :subtitles="epSubtitles"
            @audition="auditionDialogue"
            @resynth="resynthDialogue"
            @save-line="saveSubtitleLine"
            @snapshot="snapshotSubtitle"
            @diff="loadSubtitleDiff"
            @regenerate="regenerateSubtitle"
            @generate="generateAudio"
          />
          <CutCanvas
            v-else-if="stage === 'cut'"
            :step="step"
            :timeline="timeline"
            :clips="shotClips"
            :subtitle="subtitle"
            :quality="qualityText"
            :delivery-ready="deliveryReady"
            :selected-id="selectedShotId"
            :dialogue-count="epDialogues.length"
            :audio-count="epAudio.length"
            :subtitle-count="epSubtitles.length"
            :stage="cutStage ?? undefined"
            :busy="cutBusy"
            :variants="currentOutputVariants"
            :finecut="finecutCard ?? undefined"
            @rebuild="rebuildTimeline"
            @freeze="freezeTimeline"
            @mix="alignMix"
            @save-finecut="saveFinecut"
          />
          <DeliveryCanvas
            v-else
            :step="step"
            :project="project"
            :ep="ep"
            :shots="visibleShots"
            :clips="shotClips"
            :timeline="timeline"
            :subtitle="subtitle"
            :quality="qualityText"
            :delivery-ready="deliveryReady"
            :selected-id="selectedShotId"
            :export-count="exportCount"
            :dialogue-count="epDialogues.length"
            :output="currentOutput"
            :exporting="exporting"
            :export-notice="exportNotice"
            :blockers="cutBlockers"
            @select="selectShot"
            @export="exportEpisode"
            @batch-export="exportPendingEpisodes"
            @upload-manual="uploadManualOutput"
          />
        </div>

        <EditTimeline
          v-if="timelineVisible"
          class="canvas-timeline"
          :shots="visibleShots"
          :dialogues="epDialogues"
          :audio="epAudio"
          :subtitles="epSubtitles"
          :ep="ep"
          :timeline="timeline"
          :selected-id="selectedShotId"
          :collapsed="timelineCollapsed"
          :busy="exporting"
          @select="selectShot"
          @toggle="timelineCollapsed = !timelineCollapsed"
          @render="renderTimeline"
        />
      </div>

      <StageGeneratePanel
        v-if="assistantOpen && !panelOpen"
        id="stage-generate"
        :stage="activeStage"
        :step="step"
        :group="stage === 'script' ? scriptNavGroupOf(step).key : ''"
        :project="project"
        :ep="ep"
        :selection="selectedLabel"
        :content="content"
        :episodes="plannedEpisodes"
        :characters="characters"
        @collapse="toggleAssistant"
        @apply="applyGenerated"
        @keep="keepGenerated"
        @drop="dropGenerated"
        @export-candidates="exportCandidates"
        @import-candidates="importCandidates"
      />
      <ResourcePanel
        v-else-if="panelOpen"
        :active-tab="resourceTab"
        :visible="panelOpen"
        :characters="characters"
        :locations="locations"
        :assets="projectAssets"
        :models="models"
        :ai="ai"
        :shot="selectedShot"
        :cast="selectedCastRow"
        :scene="selectedSceneRow"
        :selected-cast-id="selectedCastId"
        @update:tab="resourceTab = $event"
        @toggle="panelOpen = false"
        @select="selectResource"
        @update:ai="updateAi"
        @update:shot="updateField"
      />
      <aside v-else class="assistant-rail" aria-label="生成面板收起区">
        <button
          type="button"
          class="assistant-rail-btn"
          :aria-expanded="false"
          aria-controls="stage-generate"
          title="展开模型生成面板"
          @click="toggleAssistant"
        >
          <span>模型生成</span>
        </button>
      </aside>

      <div v-if="panelOpen" class="panel-backdrop" @click="panelOpen = false" />

      <footer class="stage-status" aria-label="工作区状态栏">
        <span class="ss-state" :class="{ 'is-dirty': dirty }">
          <i aria-hidden="true" />
          {{ saving ? '正在保存…' : dirty ? '有未保存改动' : `本机已保存 · ${savedAt}` }}
        </span>
        <span class="ss-sep" aria-hidden="true">|</span>
        <button
          type="button"
          class="ss-cloud"
          :class="`is-${cloud.state}`"
          :title="cloudDetail"
          :aria-label="`${cloudLabel}，${cloudDetail}`"
          @click="retryCloud"
        >
          {{ cloudLabel }}
        </button>
        <button
          type="button"
          class="ss-cloud-auto"
          :class="{ 'is-on': cloudAutoLoad }"
          :aria-pressed="cloudAutoLoad ? 'true' : 'false'"
          :title="cloudAutoLoad ? '云端较新时自动载入：已开启，点此关闭' : '云端较新时自动载入：已关闭，点此开启'"
          @click="toggleCloudAutoLoad"
        >
          <span class="ss-auto-dot" aria-hidden="true"></span>
          自动载入
        </button>
        <span class="ss-sep" aria-hidden="true">|</span>
        <span class="ss-stage">{{ activeStage.label }}</span>
        <span class="ss-muted">/</span>
        <span class="ss-step">{{ currentStepLabel }}</span>
        <span class="ss-sep" aria-hidden="true">|</span>
        <span class="ss-ep">第 {{ ep }} 集</span>
        <span class="ss-muted ss-scale" title="按拍摄单位统计：同一处场景的一组镜头记一个镜组，与正文的「场」不是同一口径">· 分镜 {{ visibleShots.length }} 镜（{{ sceneCount }} 个镜组）</span>
        <span class="ss-selection">{{ selectedLabel }}</span>
        <span class="ss-spacer" />
        <button type="button" class="ss-ai" :aria-pressed="assistantOpen" @click="toggleAssistant">
          <i aria-hidden="true" />
          {{ assistantName }} · {{ assistantOpen ? '已展开' : '已收起' }}
        </button>
        <span class="ss-sep" aria-hidden="true">|</span>
        <span class="ss-muted">{{ project?.code || project?.id || '—' }}</span>
        <span class="ss-hint">快捷保存已启用</span>
      </footer>
    </div>

    <ImpactDialog
      v-if="impactOpen && impactReport"
      :report="impactReport"
      @confirm="confirmImpact"
      @defer="deferImpact"
      @close="impactOpen = false"
    />

    <div v-if="pendingEpisode !== null" class="guard-mask" @click.self="pendingEpisode = null">
      <div ref="guardPanel" class="guard" role="dialog" aria-modal="true" aria-labelledby="guard-title" tabindex="-1">
        <header><b id="guard-title">第 {{ ep }} 集还有未保存修改</b></header>
        <p>切换剧集前可以先把本集正文写回工作区，也可以放弃这次改动。取消则留在本集继续编辑。</p>
        <footer>
          <button type="button" class="guard-btn" @click="pendingEpisode = null">取消</button>
          <button type="button" class="guard-btn" @click="discardThenSwitch">放弃修改</button>
          <button type="button" class="guard-btn is-primary" @click="saveThenSwitch">保存并切换</button>
        </footer>
      </div>
    </div>

    <Transition name="preview-fade">
      <div v-if="previewOpen" class="preview-mask" @click.self="previewOpen = false">
        <figure class="preview-frame">
          <header>
            <span>{{ project?.name }} · 第 {{ ep }} 集</span>
            <button type="button" aria-label="关闭预览" @click="previewOpen = false">×</button>
          </header>
          <div class="preview-stage" :style="{ aspectRatio: '9 / 16' }">
            <p class="preview-line">{{ selectedShot?.line || selectedShot?.desc || '本集尚未选出镜头' }}</p>
            <span class="preview-tag">{{ selectedShot ? `${shotLabel(selectedShot)} · ${selectedShot.frame || '镜头'}` : '预览' }}</span>
          </div>
          <footer>
            <span>{{ timeline?.duration || totalDurationText }}</span>
            <span>{{ selectedShot?.status || '—' }}</span>
          </footer>
        </figure>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
/** 创作工作台：顶部项目栏 / 顶部阶段导航 / 左侧流程工作导航 / 中央画布（内嵌时间线）/ 右侧资源面板。 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { Row } from '../../../services/types.ts'
import { describeWorkbenchError, gateFailureReasons, workbenchApi } from '../../../services/workbench'
import { creationApi } from '../../../services/creation'
import { videoApi } from '../../../services/video'
import {
  baselineResultText,
  baselineSummary,
  toBaselineRows,
} from '../../../composables/visualBaseline'
import { useProjectStore } from '../../../stores/project'
import { useModalFocus } from '../../../composables/useModalFocus'
import { useSessionStore } from '../../../stores/session'
import { permissionHint } from '../../../config/permissions'
import { useUiStore } from '../../../stores/ui'
import EmptyState from '../../../components/ui/EmptyState.vue'
import ProjectBar from './components/ProjectBar.vue'
import StageTabs from './components/StageTabs.vue'
import WorkNav from './components/WorkNav.vue'
import ScriptFlowNav from './components/ScriptFlowNav.vue'
import ResourcePanel from './components/ResourcePanel.vue'
import StageGeneratePanel from './components/StageGeneratePanel.vue'
import EditTimeline from './components/EditTimeline.vue'
import ScriptFlowCanvas from './canvases/ScriptFlowCanvas.vue'
import AssetsCanvas from './canvases/AssetsCanvas.vue'
import StoryboardCanvas from './canvases/StoryboardCanvas.vue'
import VideoCanvas from './canvases/VideoCanvas.vue'
import VoiceCanvas from './canvases/VoiceCanvas.vue'
import CutCanvas from './canvases/CutCanvas.vue'
import DeliveryCanvas from './canvases/DeliveryCanvas.vue'
import {
  buildShotClips,
  creationEntries,
  creationEntryOf,
  normalizeChoiceKey,
  normalizeEntryKey,
  scriptNavGroupOf,
  stageOf,
  stages,
  statusTone,
  storyCreationSteps,
  type AiParams,
  type CreationChoiceKey,
  type CreationEntryKey,
  type ResourceTab,
  type StageKey,
} from './helpers'
import type { EntrySubmitPayload, ImportMode } from './entry'
import { draftToScriptDoc } from './entry'
import { auditScriptFlow } from './audit'
import { buildReviewIssues, reviewedEpisodeSet, writtenEpisodeSet } from './review'
import { parseRelationText, readStoryPlan, readStoryRelations, relationSummary } from './domain/contracts'
import { parseScriptDoc, readScriptDoc, serializeScriptDoc, type ScriptBlock, type ScriptScene } from './domain/episode-script'
import { checkReviewGate, checkStoryGate, missingStoryFields } from './domain/gates'
import { checkEpisodePlanGate, readEpisodeBoard, resizeEpisodePlan, stageFor } from './domain/episode-plan'
import { readReviewRounds, type ReviewRound } from './domain/review-center'
import { readStoryEvents } from './domain/story-fields'
import { readFinalRecords, readEpisodeScenes, type FinalCheckTarget, type FinalRecord } from './domain/final-cut'
import { isUnfilled } from './domain/unfilled'
import { loadEpisodeDoc, saveEpisodeDoc } from './domain/episode-script-bridge'
import { buildBundle, retryTargets, runMigration } from './domain/workspace-migration'
import { shotPrompt } from './domain/video-actions'
import { pilotLimitsText } from '../../../composables/videoPilot'
import { shotLabel } from '../../../composables/shotLabel'
import {
  failureLines,
  latestOutput,
  manualUploadText,
  readBatchReport,
  renderSuccessText,
} from './domain/delivery-export'
import { buildImpactReport } from './domain/continuity'
import ImpactDialog from './components/ImpactDialog.vue'
import { clearLegacyKeys, loadWorkspace, saveWorkspace, type ContentStore } from './model'
import { clockLabel, cloudSyncLabel, hydrateDecision, readCloudAutoLoad, writeCloudAutoLoad } from './domain/cloud-sync'
import { CANDIDATE_LIMIT, appendCandidate, candidatesFileName, candidatesToJson, exportStamp, mergeCandidates, parseCandidateFile } from './domain/candidate-shelf'
import { workspaceApi } from '../../../services/workspace'
import {
  createVersion,
  loadVersions,
  mergeVersions,
  readCloudVersions,
  withVersionLedger,
  withoutVersionLedger,
  type ScriptVersionRecord,
} from './versions'

const route = useRoute()
const router = useRouter()
const projectStore = useProjectStore()
const session = useSessionStore()
const ui = useUiStore()

const EDIT_KEY = 'sp_create_edits_v1'
const AI_KEY = 'sp_create_ai_v1'

const workflow = ref<Row | null>(null)
const loading = ref(true)
const error = ref('')
/** 角色视觉基线概览：只读接口，页面据此显示谁定了脸、哪几集偏离。 */
const baselines = ref<Row>({})
const baselineRows = computed(() => toBaselineRows(baselines.value.characters as Row[]))
const baselineText = computed(() => baselineSummary(baselines.value))

const stageKeys = stages.map((item) => item.key)
function stageFromQuery(value: unknown): StageKey {
  return stageKeys.includes(value as StageKey) ? (value as StageKey) : 'script'
}
function stepFromQuery(value: unknown, fallback: string): string {
  return typeof value === 'string' && value ? value : fallback
}

const stage = ref<StageKey>(stageFromQuery(route.query.stage))
const step = ref(stepFromQuery(route.query.step, stageOf(stage.value).steps[0].key))
/** 每个阶段记住上次停留的步骤，切走再切回时回到原来的工作区域。 */
const lastSteps = ref<Record<StageKey, string>>(
  Object.fromEntries(stages.map((item) => [item.key, item.steps[0].key])) as Record<StageKey, string>,
)
lastSteps.value[stage.value] = step.value
const resourceTab = ref<ResourceTab>('prop')
const panelOpen = ref(false)
/** 右侧助手默认收起：1600 宽下收起后正文可多出约 280 像素，需要时再展开。 */
const ASSISTANT_KEY = 'sp-create-assistant-open'
const assistantOpen = ref(false)
try {
  if (localStorage.getItem(ASSISTANT_KEY) === '1') assistantOpen.value = true
} catch {
  // 记不住偏好时按默认收起处理。
}

function toggleAssistant() {
  assistantOpen.value = !assistantOpen.value
  if (assistantOpen.value) panelOpen.value = false
  try {
    localStorage.setItem(ASSISTANT_KEY, assistantOpen.value ? '1' : '0')
  } catch {
    // 偏好写入失败不影响本次展开。
  }
}
const timelineCollapsed = ref(false)
const previewOpen = ref(false)

const ep = ref(1)
/** 当前创作入口：按项目记住入口与二级方式，切换阶段或刷新后仍保留。 */
const entry = ref<CreationEntryKey>('idea')
const entryChoice = ref<CreationChoiceKey>('spark')
/** 剧本阶段手动编辑/智能草稿的结构化内容，按项目整份保存。 */
const content = ref<ContentStore>({})
const versions = ref<ScriptVersionRecord[]>([])
const selectedShotId = ref('')
const selectedCastId = ref('')
/** 素材页「去补档案」：切回人物体系并把这位人物的编辑面板直接打开。 */
const castFix = ref<{ id: string; at: number } | null>(null)
const selectedSceneId = ref('')

const saving = ref(false)
const savedAt = ref('刚刚')
/**
 * 云端镜像状态：本地内容仓照旧即时落盘，云端只是镜像。
 * - `revision` 是读到的云端版本号，写回时带上，避免把别人先写的内容盖掉；
 * - `conflict` 表示云端已被别人写过，本地这份不自动覆盖，等下一次改动或手动重试。
 */
const cloud = ref<{ state: 'idle' | 'syncing' | 'synced' | 'failed' | 'newer' | 'conflict'; revision: number; at: string }>({
  state: 'idle',
  revision: 0,
  at: '',
})
const cloudLabel = computed(() => cloudSyncLabel(cloud.value.state, cloud.value.at, cloud.value.revision))
const cloudDetail = computed(() => {
  if (cloud.value.state === 'conflict') return '云端内容比本机新：本次改动仍会保存在本机，点这里把本机内容推上去'
  if (cloud.value.state === 'newer') return '云端有更晚的版本：本机这份没有改动时可按需载入，点这里用云端版本覆盖本机'
  if (cloud.value.state === 'failed') return '上次推送失败，点这里重试'
  return '工作区内容在云端留一份镜像，换设备或清缓存后可恢复'
})
/** 云端较新时是否自动载入：默认关闭，本机优先；开关只存本机，不跟账号走。 */
const cloudAutoLoad = ref(readCloudAutoLoad(typeof localStorage === 'undefined' ? null : localStorage))

function toggleCloudAutoLoad() {
  cloudAutoLoad.value = !cloudAutoLoad.value
  writeCloudAutoLoad(typeof localStorage === 'undefined' ? null : localStorage, cloudAutoLoad.value)
  ui.toast(
    cloudAutoLoad.value ? '已开启：进场时若云端更晚，自动载入云端版本' : '已关闭：云端更晚时只提示，不动本机内容',
    'info',
  )
}
const savedEdits = ref<Record<string, Record<string, string>>>(loadJson(EDIT_KEY))
const draftEdits = ref<Record<string, Record<string, string>>>({})
const storedAi = loadJson<Partial<AiParams>>(AI_KEY)
const ai = ref<AiParams>({
  model: storedAi.model || '按能力路由',
  ratio: storedAi.ratio || '1080×1920 · 竖屏',
  maxDuration: storedAi.maxDuration ?? 6,
  consistency: storedAi.consistency ?? 65,
})

const project = computed<Row | undefined>(() => workflow.value?.project)
/** 草稿项目能写内容但状态不前进：在这一层说明白，并给一条去启动的路。 */
const isDraftProject = computed(() => String(project.value?.status ?? '') === '草稿')
/** 定稿已经完成时，草稿提示改为「记录已在工作台、项目流转另走生命周期」，不再说审核做不下去。 */
const isScriptFinalized = computed(() => Boolean(content.value['final.confirm']?.confirmed))

function openLifecycle() {
  const target = String(project.value?.id ?? '')
  // 生命周期页按当前项目取数：先切到本项目再跳，避免落到别的项目或空项目。
  if (target) projectStore.select(target)
  router.push({ path: '/projects/lifecycle', query: target ? { project: target } : {} })
}
const episodeRows = computed<Row[]>(() => (workflow.value?.episodes ?? []) as Row[])
const plannedEpisodes = computed(() => readEpisodeBoard(content.value, episodeRows.value, Number(project.value?.episodes ?? 0)))
const episodes = computed<number[]>(() => plannedEpisodes.value.map((row) => row.no))
/** 页头集数下拉：规划里还没有的集（例如审核页跳到第 7 集）也要能选中，否则下拉会显示空白。 */
const projectEpisodes = computed<number[]>(() => {
  const list = new Set(episodes.value)
  list.add(Math.max(1, ep.value))
  return [...list].sort((left, right) => left - right)
})
const script = computed<Row | undefined>(() => (workflow.value?.scripts ?? [])[0])
const characters = computed<Row[]>(() => workflow.value?.characters ?? [])
const locations = computed<Row[]>(() => workflow.value?.locations ?? [])
const projectProps = computed<Row[]>(() => (workflow.value?.props ?? []) as Row[])
const projectAssets = computed<Row[]>(() => workflow.value?.assets ?? [])
const episodeStates = computed<Row[]>(() => (workflow.value?.episodeStates ?? []) as Row[])
const reviews = computed<Row[]>(() => (workflow.value?.reviews ?? []) as Row[])
const creativePlans = computed<Row[]>(() => (workflow.value?.creativePlans ?? []) as Row[])
const briefs = computed<Row[]>(() => (workflow.value?.briefs ?? []) as Row[])
/** 全剧十步的唯一完成度口径，导航、引导与页头共用。 */
const flowAudit = computed(() =>
  auditScriptFlow({
    project: project.value,
    entry: entry.value,
    briefs: briefs.value,
    creativePlans: creativePlans.value,
    characters: characters.value,
    episodeRows: episodeRows.value,
    states: episodeStates.value,
    reviews: reviews.value,
    shots: (workflow.value?.shots ?? []) as Row[],
    script: script.value,
    content: content.value,
    ep: ep.value,
  }),
)

const allShots = computed<Row[]>(() => workflow.value?.shots ?? [])
const totalEpisodes = computed(() => Math.max(1, plannedEpisodes.value.length || Number(project.value?.episodes ?? 1)))
/** 正文写到第几集：分集记录为空但正文已有场次时，页头与导航按正文口径显示。 */
const writtenEpisodes = computed(() => {
  let last = 0
  for (const [key, value] of Object.entries(content.value)) {
    const matched = /^script\.(\d+)$/.exec(key)
    if (!matched) continue
    if (parseScriptDoc(value?.doc).scenes.length) last = Math.max(last, Number(matched[1]))
  }
  return last
})
const episodeCount = computed(() => Math.max(episodeRows.value.length, writtenEpisodes.value))
const activePlanEpisode = computed(() => plannedEpisodes.value.find((row) => row.no === ep.value))
const activeSourceNos = computed(() => {
  const list = activePlanEpisode.value?.sourceNos ?? []
  return list.length ? list : [ep.value]
})
const episodePlanHasBoard = computed(() => Boolean(content.value['episode.board']?.items))
const episodePlanConfirmed = computed(() => Boolean(content.value['episode.confirm']?.confirmed))
const episodePlanLocked = computed(() => episodePlanHasBoard.value && !episodePlanConfirmed.value)
/** 分集剧本正文是否有未保存修改；切集、离开页面前都读这一份状态。 */
const scriptDraftDirty = ref(false)
const pendingEpisode = ref<number | null>(null)
const guardPanel = ref<HTMLElement | null>(null)

// 切集守卫是阻断式弹层，必须让键盘用户一眼看到、Esc 能退出，关闭后回到原来那集。
useModalFocus({
  open: computed(() => pendingEpisode.value !== null),
  panel: guardPanel,
  onClose: () => {
    pendingEpisode.value = null
  },
})
const scriptCanvas = ref<{ flushScript?: () => Promise<boolean> } | null>(null)
/** 审核问题定位到正文后，把命中的场次与内容块交给编辑器高亮。 */
const scriptFocus = ref<{ ep: number; scene?: string; block?: string; at: number } | null>(null)

/** 上游修改影响：待分析记录只做提示，报告在打开时按当前正文与分集大纲计算。 */
const impactOpen = ref(false)
const impactPending = computed(() => {
  const row = content.value['impact.pending']
  return row?.object && row?.field ? row : null
})
/** 改后值自己可能带句号，模板再补一个就会出现「。。」。 */
const impactToText = computed(() => String(impactPending.value?.to ?? '').replace(/[。；;]+$/, '') || '空')
const impactScenes = computed(() =>
  Array.from({ length: totalEpisodes.value }, (_, index) => index + 1).flatMap((no) =>
    readEpisodeScenes(content.value, no, allShots.value).map((scene) => ({ ep: no, scene })),
  ),
)
/** 正文里出现过、但还没有场景档案的地点：建档时直接把名字给出来，避免手打后对不上需求。 */
const pendingSceneNames = computed(() => {
  const known = new Set(locations.value.map((row) => String(row.name ?? '').trim()))
  const names = new Set<string>()
  for (const row of impactScenes.value) {
    const name = String(row.scene.location ?? '').trim()
    if (isUnfilled(name) || known.has(name)) continue
    names.add(name)
  }
  return [...names]
})
const impactReport = computed(() => {
  const pending = impactPending.value
  if (!pending) return null
  return buildImpactReport({
    object: String(pending.object),
    field: String(pending.field),
    from: String(pending.from ?? ''),
    to: String(pending.to ?? ''),
    characters: characters.value,
    props: projectProps.value,
    scenes: impactScenes.value,
    episodes: plannedEpisodes.value,
  })
})
const impactBrief = computed(() => {
  const report = impactReport.value
  if (!report) return ''
  const eps = new Set(report.items.filter((row) => row.ep > 0).map((row) => row.ep)).size
  const scenes = report.items.filter((row) => row.scene).length
  return `可能影响 ${eps} 集 ${scenes} 场`
})

interface ReviewPayload {
  scope: '全剧' | '单集'
  ep: number
  result: '通过' | '退回'
  note: string
  round: ReviewRound
}
/** 审核门禁只看内容与结构问题；审核覆盖本身由提交动作建立，不能反过来阻断第一次全剧审核。 */
const reviewGateIssues = computed(() =>
  buildReviewIssues({
    project: project.value,
    content: content.value,
    episodes: episodeRows.value,
    shots: allShots.value,
    states: episodeStates.value,
    reviews: reviews.value,
    characters: characters.value,
    totalEpisodes: totalEpisodes.value,
  }).filter((issue) => issue.id !== 'review-coverage'),
)
const chosenPlan = computed<Row | undefined>(() => creativePlans.value.find((row) => row.chosen))
const reviewGate = computed(() =>
  checkReviewGate({
    story: readStoryPlan(content.value),
    characterCount: characters.value.length,
    totalEpisodes: totalEpisodes.value,
    writtenCount: writtenEpisodeSet({ episodes: episodeRows.value, content: content.value }).length,
    issues: reviewGateIssues.value,
  }),
)
const storyGate = computed(() =>
  checkStoryGate({
    story: readStoryPlan(content.value),
    characterCount: characters.value.length,
    relationCount: readStoryRelations(content.value).filter((row) => row.from && row.to).length,
    eventCount: readStoryEvents(content.value.story?.events).length,
  }),
)
const episodeGate = computed(() =>
  checkEpisodePlanGate({
    items: plannedEpisodes.value,
    targetCount: Number(content.value['episode.board']?.targetCount ?? plannedEpisodes.value.length),
    storyMissing: missingStoryFields(readStoryPlan(content.value)),
  }),
)
const baseShots = computed(() => allShots.value.filter((shot) => activeSourceNos.value.includes(Number(shot.ep))))

/** 本地草稿叠加在服务端数据之上，保存前的勾子只影响这一层。 */
const visibleShots = computed<Row[]>(() =>
  baseShots.value.map((shot) => {
    const pending = draftEdits.value[String(shot.id)]
    const stored = savedEdits.value[String(shot.id)]
    const patch = { ...(stored ?? {}), ...(pending ?? {}) }
    return Object.keys(patch).length ? { ...shot, ...patch } : shot
  }),
)

const selectedShot = computed<Row | undefined>(() => visibleShots.value.find((shot) => String(shot.id) === selectedShotId.value))
const selectedCastRow = computed<Row | undefined>(() => characters.value.find((row) => String(row.id) === selectedCastId.value))
const selectedSceneRow = computed<Row | undefined>(() => locations.value.find((row) => String(row.id) === selectedSceneId.value))
const selectedLabel = computed(() => {
  if (stage.value === 'assets' && selectedCastRow.value) return String(selectedCastRow.value.name ?? '')
  if (stage.value === 'assets' && selectedSceneRow.value) return String(selectedSceneRow.value.name ?? '')
  if (selectedShot.value) return `${shotLabel(selectedShot.value)} · ${selectedShot.value.frame || '镜头'}`
  return '未选中对象'
})

/**
 * 生成任务取自任务台账接口，而不是项目汇总。
 *
 * 项目汇总从不返回 tasks 字段，早前这里读汇总里的 tasks，结果视频阶段的任务队列
 * 永远空着：即使后端已经排了生成任务，页面也只显示“还没有提交过生成任务”。
 */
const allTasks = ref<Row[]>([])
/** 任务台账读取失败的原因；空字符串表示读取正常。 */
const tasksError = ref('')
const allDialogues = computed<Row[]>(() => (workflow.value?.dialogues ?? []) as Row[])
const allSubtitles = computed<Row[]>(() => (workflow.value?.subtitles ?? []) as Row[])
const allAudio = computed<Row[]>(() => (workflow.value?.audioAssets ?? []) as Row[])
const allOutputs = ref<Row[]>([])

const epTasks = computed<Row[]>(() => allTasks.value.filter((task) => activeSourceNos.value.includes(Number(task.ep))))
const epDialogues = computed<Row[]>(() => allDialogues.value.filter((row) => activeSourceNos.value.includes(Number(row.ep))))
const voiceProfiles = computed<Row[]>(() => (workflow.value?.voiceProfiles ?? []) as Row[])
const epSubtitles = computed<Row[]>(() => allSubtitles.value.filter((row) => activeSourceNos.value.includes(Number(row.ep))).slice(0, 4))
const subtitle = computed<Row | undefined>(() => epSubtitles.value[0])
const epAudio = computed<Row[]>(() => allAudio.value.filter((row) => /配乐|音效/.test(String(row.type ?? ''))))
const timelines = computed<Row[]>(() => (workflow.value?.timelines ?? []) as Row[])
const timeline = computed<Row | undefined>(() => timelines.value.find((row) => activeSourceNos.value.includes(Number(row.ep))))
const shotClips = computed(() => buildShotClips(visibleShots.value))
/** 当前集最新成片记录：多个版本并存时取最新一版，旧版只留在台账里。 */
const currentOutput = computed<Row | undefined>(() => latestOutput(allOutputs.value, ep.value))
/** 当前集成片的档位：后端按项目画幅给出主片、适配与预览，未出片时为空。 */
const currentOutputVariants = computed<Row[]>(() =>
  Array.isArray(currentOutput.value?.variants) ? (currentOutput.value?.variants as Row[]) : [],
)
/** 导出队列只统计尚无成片的集，已有成片的集不再重复排队。 */
const exportCount = computed(() => {
  const plan = plannedEpisodes.value.length
    ? plannedEpisodes.value.map((row) => row.no)
    : Array.from({ length: Math.max(1, Number(project.value?.episodes ?? 1)) }, (_, i) => i + 1)
  return plan.filter((no) => !latestOutput(allOutputs.value, no)).length
})
const exporting = ref(false)
/** 导出结果与失败原因都留在这里，页面刷新前不被提示条吞掉。 */
const exportNotice = ref('')
/** 视频阶段聚合回执：逐镜候选、最近任务与失败原因。 */
const videoStage = ref<Row | null>(null)
/** 最近一次按集批量提交的结论：逐镜结果与失败清单。 */
const videoBatch = ref<Row | null>(null)
/** 小样试跑结论：逐镜状态与能否转正式。 */
const videoPilot = ref<Row | null>(null)
const videoBusy = ref(false)
/** 配音阶段聚合回执：逐句对白、配音档案、最近合成与字幕校对现状。 */
const voiceStage = ref<Row | null>(null)
/** 字幕与台词的逐句差异：只在用户主动比对时取，切集或切阶段即清空。 */
const subtitleDiff = ref<Row | null>(null)
const voiceBusy = ref(false)
/** 剪辑阶段聚合回执：时间线、片段、音频取源与字幕现状。 */
const cutStage = ref<Row | null>(null)
/** 出片前置缺口：后端 blockers 原样透出，剪辑与交付两页共用同一份判据。 */
const cutBlockers = computed<Row[]>(() => ((cutStage.value?.blockers ?? []) as Row[]))
/** 精剪卡：逐段变速、转场与调色，随剪辑阶段一起读取。 */
const finecutCard = ref<Row | null>(null)
const cutBusy = ref(false)
/** 试听当前播放的音频对象，切句或离开页面时统一释放。 */
let auditionAudio: HTMLAudioElement | null = null

const models = computed(() => {
  const list = new Set<string>()
  for (const task of allTasks.value) if (task.model) list.add(String(task.model))
  for (const shot of baseShots.value) if (shot.model) list.add(String(shot.model))
  return [...list].sort()
})

const dirty = computed(() => Object.keys(draftEdits.value).length > 0)
const totalSeconds = computed(() => shotClips.value.at(-1)?.end ?? 0)
const totalDurationText = computed(() => `${totalSeconds.value} 秒`)
/** 可交付看当前集成片与质检结论；字幕通过与否不代表成片可以交付。 */
const deliveryReady = computed(() => {
  const output = currentOutput.value
  if (!output) return false
  const text = `${String(output.qc ?? '')} ${String(project.value?.quality ?? '')}`
  if (text.includes('不通过')) return false
  return /通过|已交付/.test(text)
})
const qualityText = computed(() => String(project.value?.quality ?? ''))

const sceneCount = computed(() => new Set(baseShots.value.map((shot) => String(shot.scene ?? ''))).size)
const activeStage = computed(() => stageOf(stage.value))
const currentStep = computed(() => activeStage.value.steps.find((item) => item.key === step.value) ?? activeStage.value.steps[0])
const currentStepLabel = computed(() =>
  stage.value === 'script' ? scriptNavGroupOf(step.value).label : currentStep.value?.label,
)
const assistantName = computed(
  () =>
    ({
      script: 'AI 编剧助手',
      assets: 'AI 视觉助手',
      storyboard: 'AI 分镜助手',
      video: 'AI 生成助手',
      voice: 'AI 配音助手',
      cut: 'AI 剪辑助手',
      delivery: 'AI 交付助手',
    })[stage.value] ?? 'AI 助手',
)
const timelineVisible = computed(() => stage.value === 'cut' || stage.value === 'delivery')

const navItems = computed(() => {
  const counts: Record<StageKey, number | string> = {
    script: `${script.value?.scenes ?? sceneCount.value} 场`,
    assets: characters.value.length + locations.value.length,
    storyboard: visibleShots.value.length,
    video: epTasks.value.length,
    voice: epDialogues.value.length,
    cut: shotClips.value.length,
    delivery: deliveryReady.value ? '可交付' : '待校验',
  }
  return stages.map((item) => ({ ...item, count: counts[item.key] }))
})

/** 各阶段完成度按本阶段真实数据估算，左侧进度条只反映当前阶段。 */
const stagePercent = computed(() => {
  const total = visibleShots.value.length
  const passed = visibleShots.value.filter((shot) => statusTone(shot.status) === 'ok').length
  switch (stage.value) {
    case 'script':
      return statusTone(script.value?.status) === 'ok' ? 100 : 60
    case 'assets': {
      const cast = characters.value.filter((row) => statusTone(row.status) === 'ok').length
      return characters.value.length ? Math.round((cast / characters.value.length) * 100) : 0
    }
    case 'storyboard':
    case 'video':
      return total ? Math.round((passed / total) * 100) : 0
    case 'voice': {
      const done = epDialogues.value.filter((row) => statusTone(row.status) === 'ok').length
      return epDialogues.value.length ? Math.round((done / epDialogues.value.length) * 100) : 0
    }
    case 'cut':
      return timeline.value ? (Number(timeline.value.stale) ? 70 : 100) : 0
    default:
      return deliveryReady.value ? 100 : 40
  }
})

function loadJson<T>(key: string): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? '{}') as T
  } catch {
    return {} as T
  }
}

/** 一个项目只写一份工作区：入口、二级方式、结构化内容与版本列表同源。 */
function currentProjectId(): string {
  return String(project.value?.id ?? route.query.project ?? '')
}

/**
 * 本地工作区与版本的存储键：统一用路由里的项目参数（项目唯一编号）。
 * 此前写入用的是项目短码、读取用的是路由参数，刷新后本地内容会「看不见」，
 * 故事方案、人物补充与候选结果库都受影响，这里把读写键拉到同一口径。
 */
function workspaceKey(): string {
  return String(route.query.project ?? project.value?.id ?? '')
}

/** 传入 next 时写入的是尚未提交的新内容：写盘失败即抛出，调用方据此保留旧内容并让编辑区判定失败。 */
function persistWorkspace(next?: ContentStore, options: { push?: boolean; flush?: boolean } = {}) {
  const projectId = workspaceKey()
  if (!projectId) return
  saveWorkspace({
    projectId,
    entry: entry.value,
    choice: entryChoice.value,
    content: next ?? content.value,
  })
  versions.value = mergeVersions(loadVersions(projectId), readCloudVersions(next ?? content.value))
  // 从云端读回来的自动回填只落本机，不再推回云端：否则刚读到的内容会被当成用户改动写一遍，
  // 在「云端更晚」的场景下等于用本机旧稿把云端新稿盖掉。
  if (options.push !== false) {
    if (options.flush) {
      // 立即推送也要先标记「有改动待上传」；推迟到本轮同步代码结束再推，
      // 让调用方先把新内容写进内存，避免把上一版内容推上云端。
      cloudQueued = true
      queueMicrotask(() => {
        void flushCloudPush()
      })
    } else {
      scheduleCloudPush()
    }
  }
}

/** 云端镜像：打字时不必每一下都推，停手一会儿再整份上传。 */
let cloudTimer: number | undefined
let cloudQueued = false
function scheduleCloudPush() {
  cloudQueued = true
  if (cloudTimer) window.clearTimeout(cloudTimer)
  cloudTimer = window.setTimeout(() => {
    cloudTimer = undefined
    void flushCloudPush()
  }, 1500)
}

/**
 * 立即推送待上传的改动。
 * 「应用修改」、确认方案这类结构改动与离开页面都要用它：只排 1.5 秒延迟的话，
 * 用户点完就刷新或切项目，最后这一笔只会留在本机；换台机器打开就看不到。
 * 上传中不并发，改为稍后再推一次，避免把最新一版丢掉。
 */
async function flushCloudPush(): Promise<void> {
  if (cloudTimer) {
    window.clearTimeout(cloudTimer)
    cloudTimer = undefined
  }
  if (!cloudQueued) return
  if (cloud.value.state === 'syncing') {
    cloudTimer = window.setTimeout(() => {
      cloudTimer = undefined
      void flushCloudPush()
    }, 300)
    return
  }
  cloudQueued = false
  await pushCloud()
}

function nowLabel(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

/** 整份推云端；冲突时只提示不回滚，本机内容永远以用户刚写的为准。 */
async function pushCloud(): Promise<void> {
  const projectId = workspaceKey()
  if (!projectId || !Object.keys(content.value).length) return
  if (cloud.value.state === 'syncing') return
  // 云端有更晚的版本、用户还没决定时，本机这次改动不静默盖上去：
  // 一旦按最新版本号写回，云端那份就真丢了，先让用户选「载入云端」还是「覆盖云端」。
  if (cloud.value.state === 'newer') {
    cloud.value = { ...cloud.value, state: 'conflict' }
    ui.toast('云端有更晚的版本：本次改动只保存在本机，点徽标可用本机内容覆盖云端，刷新页面可改用云端版本', 'info')
    return
  }
  cloud.value = { ...cloud.value, state: 'syncing' }
  try {
    const saved = await workspaceApi.writeContent(projectId, {
      entry: entry.value,
      choice: entryChoice.value,
      payload: content.value,
      baseRevision: cloud.value.revision || null,
    })
    cloud.value = { state: 'synced', revision: saved.revision, at: nowLabel() }
  } catch (err) {
    const status = (err as { status?: number }).status
    if (status === 409) {
      cloud.value = { ...cloud.value, state: 'conflict' }
      ui.toast('云端已有更新的版本：本次改动只保存在本机', 'info')
      return
    }
    cloud.value = { ...cloud.value, state: 'failed' }
  }
}

/**
 * 把云端快照铺到本机：只在「本机没有内容」或「云端更晚且用户允许自动载入」时调用。
 * 铺完立刻落盘，避免刷新后又认为本机为空。
 */
function applyCloudSnapshot(projectId: string, snapshot: { content: Record<string, unknown> | null; entry?: string | null; choice?: string | null }) {
  content.value = (snapshot.content ?? {}) as ContentStore
  entry.value = normalizeEntryKey(snapshot.entry ?? undefined)
  entryChoice.value = normalizeChoiceKey(entry.value, snapshot.choice ?? undefined)
  // 云端内容晚于本机版本列表到达：这里补一次账本合并，换设备后版本区不会仍显示「本机没有快照」。
  versions.value = mergeVersions(versions.value, readCloudVersions(content.value))
  saveWorkspace({ projectId, entry: entry.value, choice: entryChoice.value, content: content.value })
}

/** 进场那一刻本机内容的写入时间：之后页面自己写回会刷新它，不能拿刷新后的值判断谁更新。 */
let bootLocalStamp = ''

/** 云端徽标点一下：云端更晚则载入，冲突则强制覆盖一次，其余情况重试推送。 */
function retryCloud() {
  if (cloud.value.state === 'newer') {
    void loadCloudNow()
    return
  }
  if (cloud.value.state === 'conflict') cloud.value = { ...cloud.value, revision: 0 }
  void pushCloud()
}

/** 手动载入云端那份：用户在徽标上点了「点此载入」，这一步允许覆盖本机。 */
async function loadCloudNow(): Promise<void> {
  const projectId = workspaceKey()
  if (!projectId) return
  try {
    const snapshot = await workspaceApi.readContent(projectId)
    if (!snapshot.revision || !snapshot.content || !Object.keys(snapshot.content).length) {
      ui.toast('云端没有可载入的内容', 'info')
      return
    }
    applyCloudSnapshot(projectId, snapshot)
    cloud.value = { state: 'synced', revision: snapshot.revision, at: clockLabel(snapshot.updatedAt) }
    ui.toast(`已载入云端版本（第 ${snapshot.revision} 版），本机原内容已被替换`, 'ok')
  } catch {
    ui.toast('云端读取失败，本机内容没有改动', 'info')
  }
}

/**
 * 进场时读云端快照。
 *
 * - 本机为空：直接载入（换设备或清缓存后的恢复路径）；
 * - 两边都有、云端更晚：开了「自动载入」就载入，没开只把徽标变成「云端较新 · 点此载入」；
 * - 本机更晚或时间读不出：不动本机，等用户下一次改动照常推送。
 */
async function hydrateCloud(projectId: string) {
  try {
    const snapshot = await workspaceApi.readContent(projectId)
    if (!snapshot.revision) return
    const local = loadWorkspace(projectId)
    const decision = hydrateDecision(content.value, snapshot, {
      autoLoad: cloudAutoLoad.value,
      localUpdatedAt: bootLocalStamp || local?.updatedAt || null,
    })
    cloud.value = {
      state: decision === 'newer' ? 'newer' : 'synced',
      revision: snapshot.revision,
      at: clockLabel(snapshot.updatedAt),
    }
    if (decision === 'skip') return
    const hadLocal = Object.keys(content.value).length > 0
    applyCloudSnapshot(projectId, snapshot)
    ui.toast(
      hadLocal
        ? `云端比本机晚，已自动载入（第 ${snapshot.revision} 版）`
        : '本机没有这份内容，已从云端恢复',
      'ok',
    )
  } catch {
    // 云端读不到不影响本地写作：徽标保持待同步，下一次改动会重试。
    cloud.value = { ...cloud.value, state: 'failed' }
  }
}

/** 剧本正文双写：本地工作区照旧即时落盘，同时把这一集整篇推到云端。 */
const episodeDeps = {
  readEpisodeScript: (episodeId: string) => workbenchApi.readEpisodeScript(episodeId),
  saveEpisodeScript: (episodeId: string, payload: Record<string, unknown>) =>
    workbenchApi.saveEpisodeScript(episodeId, payload),
}
/** 云端回填期间不再反向推送，避免刚读回来就被当成用户改动写一遍。 */
let hydratingScript = false
/** 云端快照尚未读完时，不要先去后端补正文：两边一撞就会把云端内容当成旧稿重写。 */
let cloudReady: Promise<void> = Promise.resolve()

function episodeIdOf(no: number): string {
  const row = episodeRows.value.find((item) => Number(item.no) === no)
  /** 摘要接口给的是 record_id，工作流接口给的是 id，两处都要认，否则正文永远推不上云端。 */
  return String(row?.record_id ?? row?.id ?? '')
}

/** 正文改动推云端：失败只提示，不回滚本地，用户写的字不丢。 */
async function pushEpisodeScript(no: number, doc: string) {
  const episodeId = episodeIdOf(no)
  if (!episodeId || hydratingScript) return
  const result = await saveEpisodeDoc(episodeDeps, episodeId, doc)
  if (!result.ok) {
    ui.toast(result.message, 'info')
    return
  }
  ui.toast(`第 ${no} 集正文已同步到云端（第 ${result.versionNumber ?? 1} 版）`, 'ok')
}

/** 本地没有这一集正文时向云端要一份，读到就铺进工作区。 */
async function pullEpisodeScript(no: number) {
  // 等云端快照落定：云端有正文时直接用它，不再把后端旧稿拉回来覆盖。
  await cloudReady
  if (content.value[`script.${no}`]?.doc) return
  const episodeId = episodeIdOf(no)
  if (!episodeId) return
  const result = await loadEpisodeDoc(episodeDeps, episodeId)
  if (!result.ok || !result.doc) return
  hydratingScript = true
  try {
    await applyContent({ scope: `script.${no}`, source: 'auto', values: { doc: result.doc } })
  } finally {
    hydratingScript = false
  }
}

/** 老项目的正文只存在浏览器里，这里把工作区里已有的分集正文搬到云端。 */
const migrating = ref(false)
const migratable = computed(
  () =>
    Boolean(project.value?.id) &&
    Object.entries(content.value).some(
      ([key, values]) => /^script\.\d+$/.test(key) && String(values?.doc ?? '').trim(),
    ),
)

/**
 * 迁移：先按指纹跳过云端已有的同一份正文，再写入空白集，搬完逐段比对。
 * 云端已有不同正文的集不擅自覆盖，交由用户确认后写成新版本；失败的集可重试且不会重复建版本。
 */
async function migrateLocalScripts() {
  const projectId = currentProjectId()
  if (!projectId) {
    ui.toast('先选定项目再迁移本地正文', 'bad')
    return
  }
  const bundle = buildBundle({
    projectId,
    content: content.value,
    episodeIds: Object.fromEntries(
      episodeRows.value.map((row) => [Number(row.no), String(row.id)]),
    ),
  })
  if (!bundle.episodes.length) {
    ui.toast('本地没有可迁移的分集正文', 'info')
    return
  }
  migrating.value = true
  try {
    let report = await runMigration(episodeDeps, bundle)
    const conflicts = report.results
      .filter((row) => row.outcome === 'conflict')
      .map((row) => row.ep)
    if (conflicts.length) {
      const ok = await ui.confirm(
        '云端已有不同正文',
        `第 ${conflicts.join('、')} 集云端已有不同版本。继续会把本地正文写成新版本，云端旧版本仍保留在历史里；选择取消则保持云端不动。`,
      )
      if (ok) report = await runMigration(episodeDeps, bundle, { force: conflicts })
    }
    const failed = retryTargets(report)
    if (failed.length) {
      const retry = await ui.confirm(
        '迁移未全部成功',
        `第 ${failed.join('、')} 集迁移失败。重试只补这些集，已成功的集不会重复建版本。`,
      )
      if (retry) report = await runMigration(episodeDeps, bundle, { onlyFailed: failed })
    }
    const remaining = retryTargets(report)
    ui.toast(
      remaining.length
        ? `${report.summary}；第 ${remaining.join('、')} 集仍未成功，可稍后再试`
        : report.summary,
      remaining.length || report.conflict ? 'info' : 'ok',
    )
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '本地正文迁移失败', 'bad')
  } finally {
    migrating.value = false
  }
}

function switchStage(key: StageKey) {
  if (stage.value !== key) lastSteps.value[stage.value] = step.value
  stage.value = key
  step.value = lastSteps.value[key] ?? stageOf(key).steps[0].key
  if (!stageOf(key).steps.some((item) => item.key === step.value)) step.value = stageOf(key).steps[0].key
  // 素材阶段看角色/场景档案，清掉镜头选择；其余阶段回到镜头上下文。
  if (key === 'assets') selectedShotId.value = ''
  else if (!selectedShotId.value) selectFirstShot()
  void router.replace({ query: { ...route.query, stage: key, step: step.value } })
}

function switchStep(key: string) {
  if (!activeStage.value.steps.some((item) => item.key === key)) return
  if (stage.value === 'script' && key === 'script' && episodePlanLocked.value) {
    step.value = 'episode'
    lastSteps.value[stage.value] = 'episode'
    void router.replace({ query: { ...route.query, stage: stage.value, step: 'episode' } })
    ui.toast('分集规划尚未确认，先完成确认再进入分集剧本', 'bad')
    return
  }
  step.value = key
  lastSteps.value[stage.value] = key
  void router.replace({ query: { ...route.query, stage: stage.value, step: key } })
}

/** 选择顶级入口：只切换入口，不清空已有内容；二级方式与入口一起按项目记住。 */
function openEntry(key: string) {
  if (!creationEntries.some((item) => item.key === key)) return
  const next = normalizeEntryKey(key)
  entry.value = next
  entryChoice.value = normalizeChoiceKey(next, entryChoice.value)
  persistWorkspace()
  switchStep('task')
  ui.toast(`已切到「${creationEntryOf(next).label}」，请选择下面的一种具体方式`, 'ok')
}

function pickEntryChoice(key: string) {
  const next = normalizeChoiceKey(entry.value, key)
  entryChoice.value = next
  persistWorkspace()
}

/** 从入口流程进入具体工作区；落点仍然在同一个六区主线内。 */
function startEntry(key: string) {
  const target = activeStage.value.steps.find((item) => item.key === key)
  if (!target) return
  switchStep(key)
  ui.toast(`已进入「${target.label}」`, 'ok')
}

/** 入口提交：按阶段执行写简报、生成方向、确认方案与进入工作区，不在生成方向时提前跳页。 */
async function submitEntry(payload: EntrySubmitPayload) {
  const projectId = String(project.value?.id ?? route.query.project ?? '')
  if (!projectId) return
  entry.value = payload.entry
  entryChoice.value = payload.choice
  saving.value = true
  const current: ContentStore = { ...content.value }
  const briefBase = {
    project: projectId,
    genre: String(project.value?.genre ?? '都市情感'),
    audience: String(project.value?.audience ?? '泛人群'),
    style: String(project.value?.style ?? '写实'),
    constraints: String(project.value?.constraints ?? '无额外限制'),
    duration: String(project.value?.duration ?? ''),
    ratio: String(project.value?.ratio ?? ''),
    language: String(project.value?.language ?? ''),
  }

  try {
    if (payload.action === 'generate-directions') {
      if (!payload.proposal) return
      current.idea = {
        ...(current.idea ?? {}),
        premise: payload.proposal.premise,
        selling: payload.proposal.selling,
        theme: payload.proposal.theme,
        hook: payload.proposal.hook,
      }
      content.value = current
      persistWorkspace()
      await workbenchApi.createBrief({
        ...briefBase,
        note: payload.proposal.premise,
        mode: payload.proposal.source,
        status: '已确认',
      })
      await workbenchApi.generateCreativePlans({ project: projectId, idea: payload.proposal.premise, count: 3 })
      await refreshWorkflow()
      ui.toast('三套故事方向已生成，请比较卖点与风险后选定一套', 'ok')
      return
    }

    if (payload.action === 'select-direction') {
      if (payload.planId) await workbenchApi.selectCreativePlan(payload.planId, projectId)
      await refreshWorkflow()
      ui.toast('故事方向已选定，下一步生成故事方案', 'ok')
      return
    }

    if (payload.action === 'apply-idea') {
      if (!payload.proposal || !payload.storyPlan) return
      if (payload.planId) await workbenchApi.selectCreativePlan(payload.planId, projectId)
      current.idea = {
        ...(current.idea ?? {}),
        premise: payload.proposal.premise,
        selling: payload.proposal.selling,
        theme: payload.proposal.theme,
        hook: payload.proposal.hook,
      }
      current.story = {
        ...(current.story ?? {}),
        ...payload.storyPlan,
        oneLine: payload.proposal.selling,
        synopsis: payload.proposal.premise,
        theme: payload.proposal.theme,
        style: String(project.value?.style ?? ''),
        selling: payload.proposal.selling,
        events: [
          `开场：${payload.proposal.hook}`,
          `升级：${payload.storyPlan.conflict}`,
          `收束：${payload.storyPlan.ending}`,
        ].join('\n'),
      }
      content.value = current
      persistWorkspace()
      await refreshWorkflow()
      switchStep('story')
      ui.toast('故事方案已写入，已进入故事创作', 'ok')
      return
    }

    if (payload.action !== 'apply-import') return
    const analysis = payload.analysis
    if (!analysis) return
    current.import = {
      ...(current.import ?? {}),
      summary: analysis.summary,
      target: analysis.target,
      label: analysis.label,
      score: String(analysis.score),
      fileName: payload.fileName ?? '',
      evidence: analysis.evidence.join('；'),
      excerpt: analysis.excerpt,
    }
    if (payload.storyPlan) {
      current.story = {
        ...(current.story ?? {}),
        ...payload.storyPlan,
        oneLine: analysis.summary,
        synopsis: analysis.excerpt,
        style: String(project.value?.style ?? ''),
        events: analysis.evidence.join('\n'),
      }
    }
    content.value = current
    persistWorkspace()

    await workbenchApi.createBrief({
      ...briefBase,
      note: `${analysis.summary} ${analysis.excerpt}`,
      mode: payload.choice === 'script' ? '导入剧本' : '导入故事',
      status: '已导入',
    })
    /** 导入正文按用户选的方式落：重排先清旧正文，合并只换同号集，仅存方案一集都不写。 */
    const importMode = (payload.importMode ?? 'replace') as ImportMode
    let importedEpisodes = 0
    if (analysis.target === 'script' && analysis.drafts.length && importMode !== 'plan-only') {
      const next: ContentStore = { ...content.value }
      if (importMode === 'replace') {
        for (const key of Object.keys(next)) {
          if (/^script\.\d+$/.test(key)) delete next[key]
        }
      }
      for (const draft of analysis.drafts) {
        next[`script.${draft.no}`] = {
          ...(importMode === 'merge' ? next[`script.${draft.no}`] ?? {} : {}),
          doc: draftToScriptDoc(draft),
        }
      }
      content.value = next
      persistWorkspace(next)
      importedEpisodes = analysis.drafts.length
      /** 只给还没有分集记录的集建稿，重复导入不会把同一集建出两套。 */
      for (const draft of analysis.drafts) {
        if (episodeRows.value.some((row) => Number(row.no) === draft.no)) continue
        await workbenchApi.createBlankScript({
          project: projectId,
          episode: draft.no,
          title: draft.title,
          note: `${payload.fileName || '粘贴内容'} · 系统识别 ${analysis.stats.episodes} 集 ${analysis.stats.scenes} 场 ${analysis.stats.lines} 条对白`,
          source: {
            kind: 'import',
            label: payload.choice === 'script' ? '导入剧本' : '导入故事',
            fileName: payload.fileName ?? '',
          },
        })
      }
    }
    await refreshWorkflow()
    /** 正文双写：本地工作区即时可用，同时推到云端，换个浏览器打开也还在。 */
    let syncedEpisodes = 0
    if (importedEpisodes) {
      for (const draft of analysis.drafts) {
        const episodeId = String(
          episodeRows.value.find((row) => Number(row.no) === draft.no)?.record_id
            ?? episodeRows.value.find((row) => Number(row.no) === draft.no)?.id
            ?? '',
        )
        if (!episodeId) continue
        const saved = await saveEpisodeDoc(episodeDeps, episodeId, draftToScriptDoc(draft)).catch(() => null)
        if (saved?.ok) syncedEpisodes += 1
      }
    }
    const stepKey = analysis.target === 'story' ? 'story' : analysis.target
    switchStep(stepKey)
    const importTail = analysis.target === 'script' && analysis.drafts.length
      ? importMode === 'plan-only'
        ? '，方案已存好，正文未落'
        : `，正文已落 ${importedEpisodes} 集${syncedEpisodes < importedEpisodes ? `（云端同步 ${syncedEpisodes} 集，其余留本地）` : ''}`
      : ''
    ui.toast(`已分析 ${payload.fileName || '粘贴内容'}，判定完整度 ${analysis.score}%，进入「${analysis.label}」${importTail}`, 'ok')
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '入口内容保存失败', 'bad')
  } finally {
    saving.value = false
  }
}

/** 保存手动编辑或智能草稿；故事构思同时写入创作简报，智能草稿再生成三套方案。 */
async function applyContent(payload: { scope: string; id?: string; source: 'manual' | 'ai' | 'auto'; values: Record<string, string> }) {
  const projectId = currentProjectId()
  if (!projectId) return
  const supportsId = ['cast', 'plot', 'episode', 'review.issue'].includes(payload.scope)
  const key = payload.id && supportsId ? `${payload.scope}.${payload.id}` : payload.scope
  const previousDoc = String(content.value[key]?.doc ?? '')
  const current: ContentStore = {
    ...content.value,
    [key]: { ...(content.value[key] ?? {}), ...payload.values },
  }
  /** 分集规划或单集大纲一旦改动，旧的确认立即失效；必须带新集序重新确认后才能写作。 */
  if ((payload.scope === 'episode.board' || payload.scope === 'episode') && current['episode.confirm']) {
    delete current['episode.confirm']
  }
  /** 单集编辑同时回写规划条目，避免列表与编辑区出现两套字段。 */
  if (payload.scope === 'episode' && payload.id && current['episode.board']?.items) {
    try {
      const rows = JSON.parse(String(current['episode.board'].items)) as Record<string, unknown>[]
      const patch = { ...payload.values }
      if (patch.outcome && !patch.result) patch.result = patch.outcome
      const next = rows.map((row) => (Number(row.no) === Number(payload.id) ? { ...row, ...patch, no: Number(row.no) } : row))
      current['episode.board'] = { ...current['episode.board'], items: JSON.stringify(next) }
    } catch {
      // 规划数据损坏时保留原值，等待重新生成。
    }
  }
  /**
   * 结构化关系是唯一写入源：人物关系页只提交结构，纯文本在这里按完整关系同步生成。
   * 以前两样都提交，文本反推会把刚新增的空行覆盖掉。
   */
  if (payload.scope === 'story.relationships') {
    try {
      const rows = JSON.parse(String(payload.values.items ?? '[]')) as unknown
      const list = (Array.isArray(rows) ? rows : [])
        .map((row) => row as Record<string, unknown>)
        .map((row) => ({
          id: String(row.id ?? ''),
          from: String(row.from ?? '').trim(),
          to: String(row.to ?? '').trim(),
          type: String(row.type ?? '').trim(),
          startEp: String(row.startEp ?? '').trim(),
          change: String(row.change ?? '').trim(),
        }))
        .filter((row) => row.from && row.to)
      current.story = { ...(current.story ?? {}), relations: relationSummary(list) }
    } catch {
      // 结构损坏时保持原文本，等下一次编辑覆盖。
    }
  }
  /**
   * 手动改写纯文本关系时，把结构化副本按新文本重建，而不是整张删掉：
   * 原来改一行就清空关系图，人物关系页随即变成空白，用户以为关系丢了。
   * 文本清空视为确实要清空关系图；文本非空却一行都认不出时保留原图并说明。
   */
  if (payload.source !== 'auto' && payload.scope === 'story' && 'relations' in payload.values) {
    const nextText = String(payload.values.relations ?? '')
    const previous = readStoryRelations(content.value)
    if (!nextText.trim()) {
      delete current['story.relationships']
    } else {
      const parsed = parseRelationText(nextText, previous).filter((row) => row.from && row.to)
      if (parsed.length) {
        current['story.relationships'] = { items: JSON.stringify(parsed) }
        const written = nextText.split('\n').filter((line) => line.trim()).length
        if (parsed.length < written) {
          ui.toast(`关系文本有 ${written - parsed.length} 行没写成「甲 → 乙：关系」，已跳过；关系图按认出的 ${parsed.length} 条更新`, 'info')
        }
      } else {
        ui.toast('关系文本没认出一行「甲 → 乙：关系」，关系图保持原样；要增删关系请用人物关系页', 'bad')
      }
    }
  }
  /** 上游修改影响：人物档案与故事主线的关键字段改动登记待分析，不自动弹窗打断编辑。 */
  const impactLabels: Record<string, string> = {
    identity: '身份',
    role: '职业',
    look: '外形',
    costume: '服装',
    mainline: '故事主线',
    conflict: '核心矛盾',
    ending: '结局方向',
  }
  let impactObject = ''
  let impactField = ''
  let impactFrom = ''
  if (payload.scope === 'cast' && payload.id) {
    const person = characters.value.find((row) => String(row.id) === String(payload.id))
    impactField = Object.keys(impactLabels).find((key) => key in payload.values) ?? ''
    if (impactField && ['identity', 'role', 'look', 'costume'].includes(impactField)) {
      impactObject = String(person?.name ?? payload.id)
      impactFrom = String(content.value[key]?.[impactField] ?? '')
    } else {
      impactField = ''
    }
  } else if (payload.scope === 'story') {
    impactField = ['mainline', 'conflict', 'ending'].find((key) => key in payload.values) ?? ''
    if (impactField) {
      impactObject = '故事方案'
      impactFrom = String(content.value.story?.[impactField] ?? '')
    }
  }
  if (impactObject && impactField && String(payload.values[impactField] ?? '') !== impactFrom) {
    current['impact.pending'] = {
      object: impactObject,
      field: impactLabels[impactField],
      from: impactFrom,
      to: String(payload.values[impactField] ?? ''),
      at: new Date().toLocaleString('zh-CN', { hour12: false }),
    }
  }
  /** 定稿后再改正文：只有正文真的变了才登记漂移；自动保存原样重写不应把定稿判成过期。 */
  if (
    payload.scope.startsWith('script.') &&
    payload.values.doc &&
    current['final.confirm']?.confirmed &&
    !hydratingScript &&
    String(payload.values.doc) !== previousDoc
  ) {
    current['final.drift'] = {
      at: new Date().toLocaleString('zh-CN', { hour12: false }),
      ep: payload.scope.split('.')[1] ?? '',
    }
  }
  /** 先写盘再提交内存：写不进去就保持旧正文，正文编辑器会停在“保存失败”并留一份本地草稿。 */
  try {
    // 自动保存也要排一次云同步：以前只落本机，关系、事件这类自动保存的改动
    // 要等到下一次手动操作才顺带推上去，换台机器就看不到。手动改动仍立即推。
    persistWorkspace(current, { push: true, flush: payload.source !== 'auto' })
  } catch {
    return
  }
  content.value = current
  savedAt.value = '刚刚'
  /** 正文改动双写：本地已落盘，紧接着推一份整篇到云端。 */
  if (payload.scope.startsWith('script.') && payload.values.doc) {
    void pushEpisodeScript(Number(payload.scope.split('.')[1] ?? 0), payload.values.doc)
  }

  if (payload.scope === 'idea' && payload.values.premise) {
    saving.value = true
    try {
      await workbenchApi.createBrief({
        project: projectId,
        note: payload.values.premise,
        mode: payload.source === 'ai' ? '智能构思' : '自由描述',
        status: payload.source === 'ai' ? '已采用' : '草稿',
        genre: String(project.value?.genre ?? '都市情感'),
        audience: String(project.value?.audience ?? '泛人群'),
        style: String(project.value?.style ?? '写实'),
        constraints: String(project.value?.constraints ?? '无额外限制'),
        duration: String(project.value?.duration ?? ''),
        ratio: String(project.value?.ratio ?? ''),
        language: String(project.value?.language ?? ''),
      })
      if (payload.source === 'ai') {
        await workbenchApi.generateCreativePlans({ project: projectId, idea: payload.values.premise, count: 3 })
      }
      await refreshWorkflow()
      ui.toast(payload.source === 'ai' ? '已生成创作简报与三套方向，请在创作首页手动选定一套' : '创作简报已写入项目', 'ok')
    } catch (err) {
      ui.toast(err instanceof Error ? err.message : '创作简报保存失败', 'bad')
    } finally {
      saving.value = false
    }
    return
  }

  if (payload.source !== 'auto') ui.toast(payload.source === 'ai' ? '模板草稿已应用，可继续手动修改' : '修改已应用', 'ok')
}

type GeneratedBlock = { type: ScriptBlock['type']; speaker: string; text: string }
type GeneratedScene = { title: string; summary: string; space: string; location: string; time: string; chars: string[] }

type GeneratedCast = { name: string; identity: string; personality: string; goal: string }

type GeneratedLine = { background: string; mainline: string; conflict: string; ending: string }

type GeneratedRelation = { from: string; to: string; type: string; startEp: string; change: string }

/** 一集大纲：与分集规划板的字段一一对应，写入后直接参与确认校验。 */
type GeneratedEpisodePlan = {
  no: number
  title: string
  stage: string
  goal: string
  conflict: string
  events: string
  characters: string
  development: string
  result: string
  hook: string
}

type GeneratedPlan = {
  targetEpisodes: string
  targetDuration: string
  pace: string
  castArc: string
  nodes: string
}

/** 生成面板采用：正文写进指定场次，场次清单追加到本集，故事与人物写进各自档案。 */
async function applyGenerated(payload: {
  kind: 'blocks' | 'scenes' | 'outline' | 'story' | 'storyline' | 'events' | 'relations' | 'plan' | 'episodePlans' | 'cast'
  task: string
  ep: number
  sceneId: string
  blocks: GeneratedBlock[]
  scenes: GeneratedScene[]
  summary: string
  beats: string[]
  story: { logline: string; synopsis: string; theme: string }
  line: GeneratedLine
  events: string[]
  relations: GeneratedRelation[]
  plan: GeneratedPlan
  episodePlans: GeneratedEpisodePlan[]
  cast: GeneratedCast[]
}) {
  if (payload.kind === 'story') {
    const values: Record<string, string> = {}
    if (payload.story.logline) values.oneLine = payload.story.logline
    if (payload.story.synopsis) values.synopsis = payload.story.synopsis
    if (payload.story.theme) values.theme = payload.story.theme
    if (!Object.keys(values).length) {
      ui.toast('这次没有可写入的故事字段，请改用复制原文', 'bad')
      return
    }
    await applyContent({ scope: 'story', source: 'auto', values })
    ui.toast(`已写入故事方案：${Object.keys(values).length} 项，正文未改`, 'ok')
    return
  }
  if (payload.kind === 'storyline') {
    const values: Record<string, string> = {}
    if (payload.line.background) values.background = payload.line.background
    if (payload.line.mainline) values.mainline = payload.line.mainline
    if (payload.line.conflict) values.conflict = payload.line.conflict
    if (payload.line.ending) values.ending = payload.line.ending
    if (!Object.keys(values).length) {
      ui.toast('这次没有可写入的主线字段，请改用复制原文', 'bad')
      return
    }
    await applyContent({ scope: 'story', source: 'auto', values })
    ui.toast(`已写入故事主线：${Object.keys(values).length} 项，故事方案与正文未改`, 'ok')
    return
  }
  if (payload.kind === 'events') {
    const rows = payload.events.map((row) => row.trim()).filter(Boolean)
    if (!rows.length) {
      ui.toast('这次没有可写入的关键事件，请改用复制原文', 'bad')
      return
    }
    await applyContent({ scope: 'story', source: 'auto', values: { events: rows.join('\n') } })
    ui.toast(`已写入 ${rows.length} 件关键事件，故事方案与正文未改`, 'ok')
    return
  }
  if (payload.kind === 'relations') {
    const rows = payload.relations
      .map((row, index) => ({
        id: `relation-${index + 1}`,
        from: row.from.trim(),
        to: row.to.trim(),
        type: row.type.trim(),
        startEp: row.startEp.trim(),
        change: row.change.trim(),
      }))
      .filter((row) => row.from && row.to && row.from !== row.to)
    if (!rows.length) {
      ui.toast('这次没有可写入的人物关系，请改用复制原文', 'bad')
      return
    }
    // 结构化关系给关系图与审核用，文本版给故事方案与页签判据用，两处都写、口径一致。
    const text = rows
      .map(
        (row) =>
          `${row.from} → ${row.to}：${row.type || '关系待补'}` +
          `${row.startEp ? `；第 ${row.startEp} 集起` : ''}${row.change ? `：${row.change}` : ''}`,
      )
      .join('\n')
    await applyContent({
      scope: 'story.relationships',
      source: 'auto',
      values: { items: JSON.stringify(rows) },
    })
    await applyContent({ scope: 'story', source: 'auto', values: { relations: text } })
    ui.toast(`已写入 ${rows.length} 条人物关系，人物档案与正文未改`, 'ok')
    return
  }
  if (payload.kind === 'plan') {
    const values: Record<string, string> = {}
    if (payload.plan.targetEpisodes) values.targetEpisodes = payload.plan.targetEpisodes
    if (payload.plan.targetDuration) values.targetDuration = payload.plan.targetDuration
    if (payload.plan.pace) values.pace = payload.plan.pace
    if (payload.plan.castArc) values.castArc = payload.plan.castArc
    if (payload.plan.nodes) values.nodes = payload.plan.nodes
    if (!Object.keys(values).length) {
      ui.toast('这次没有可写入的规划字段，请改用复制原文', 'bad')
      return
    }
    await applyContent({ scope: 'story', source: 'auto', values })
    const scale = payload.plan.targetEpisodes
      ? `${payload.plan.targetEpisodes} 集 · 单集 ${payload.plan.targetDuration || '时长待定'}`
      : `已写入 ${Object.keys(values).length} 项规划`
    ui.toast(`创作规划已写入：${scale}，正文未改`, 'ok')
    return
  }
  if (payload.kind === 'episodePlans') {
    const rows = payload.episodePlans.filter((row) => row.title || row.goal)
    if (!rows.length) {
      ui.toast('这次没有可写入的分集大纲，请改用复制原文', 'bad')
      return
    }
    const from = Math.min(...rows.map((row) => row.no))
    const to = Math.max(...rows.map((row) => row.no))
    // 目标集数取三处最大值：这次排到的集数、创作规划的目标集数、原规划目标，进度不被压低。
    const target = Math.max(
      to,
      Number(content.value['episode.board']?.targetCount ?? 0),
      Number(String(content.value.story?.targetEpisodes ?? '').replace(/[^\d]/g, '')) || 0,
    )
    // 先补到区间末尾再覆盖：中间空出来的集留成「待规划」，不重编已经写过的集号。
    const base = resizeEpisodePlan(plannedEpisodes.value, Math.max(plannedEpisodes.value.length, to)).items
    const byNo = new Map(rows.map((row) => [row.no, row]))
    const merged = base.map((row) => {
      const next = byNo.get(row.no)
      if (!next) return row
      return {
        ...row,
        title: next.title || row.title,
        // 阶段按全剧目标集数重算：只按已排的几集算，前几集会跳到中后段。
        stage: stageFor(row.no, target).label,
        goal: next.goal || row.goal,
        conflict: next.conflict || row.conflict,
        events: next.events || row.events,
        characters: next.characters || row.characters,
        development: next.development || row.development,
        result: next.result || row.result,
        hook: next.hook || row.hook,
        status: '待确认',
      }
    })
    await applyContent({
      scope: 'episode.board',
      source: 'auto',
      values: {
        items: JSON.stringify(merged),
        targetCount: String(target),
        updatedAt: new Date().toLocaleString('zh-CN', { hour12: false }),
      },
    })
    ui.toast(
      `已写入第 ${from}–${to} 集大纲，规划共 ${merged.length} 集（目标 ${target} 集），需在分集规划重新确认`,
      'ok',
    )
    return
  }
  if (payload.kind === 'cast') {
    const projectId = currentProjectId()
    if (!projectId) {
      ui.toast('还没有选定项目，无法写入人物档案', 'bad')
      return
    }
    let written = 0
    let built = 0
    let failed = 0
    for (const person of payload.cast) {
      const existing = characters.value.find((row) => String(row.name ?? '').trim() === person.name.trim())
      let castId = existing ? String(existing.id) : ''
      // 名字对不上时按小传先建档：人物体系为空恰恰是最需要这一步的时候，不让人回头手建。
      if (!castId) {
        try {
          const created = await workbenchApi.createCharacter({
            project: projectId,
            name: person.name,
            role: person.identity || '配角',
            goal: person.goal || '',
            status: '草稿',
            refs: 0,
            version: 'v1',
            reuse: '待定',
          })
          castId = String(created?.id ?? '')
          if (castId) built += 1
        } catch {
          failed += 1
          continue
        }
      }
      if (!castId) {
        failed += 1
        continue
      }
      const values: Record<string, string> = {}
      if (person.identity) values.identity = person.identity
      if (person.personality) values.personality = person.personality
      if (person.goal) values.goal = person.goal
      if (Object.keys(values).length) {
        await applyContent({ scope: 'cast', id: castId, source: 'auto', values })
      }
      written += 1
    }
    if (built) await refreshWorkflow()
    if (!written) {
      ui.toast('人物小传没有写进档案：建档失败，可改用复制原文', 'bad')
      return
    }
    const tail = [
      built ? `其中 ${built} 位是按小传新建的` : '',
      failed ? `${failed} 位建档失败` : '',
    ].filter(Boolean).join('，')
    ui.toast(`已写入 ${written} 位人物档案${tail ? `，${tail}` : ''}`, 'ok')
    return
  }
  const targetEp = Number(payload.ep) || ep.value
  const doc = readScriptDoc(content.value, targetEp)
  if (payload.kind === 'blocks') {
    const scene = doc.scenes.find((row) => row.id === payload.sceneId)
    if (!scene) {
      ui.toast('目标场次已不存在：请重新选择场次后再采用', 'bad')
      return
    }
    const offset = payload.task === 'continue_scene' ? scene.blocks.length : 0
    const built: ScriptBlock[] = payload.blocks.map((block, index) => ({
      id: `${targetEp}-S${scene.no}-B${offset + index + 1}`,
      type: block.type,
      speaker: block.speaker,
      tone: '',
      text: block.text,
    }))
    const blocks = payload.task === 'continue_scene' ? [...scene.blocks, ...built] : built
    const scenes = doc.scenes.map((row) => (row.id === scene.id ? { ...row, blocks } : row))
    await applyContent({
      scope: `script.${targetEp}`,
      source: 'auto',
      values: { doc: serializeScriptDoc({ ...doc, scenes }) },
    })
    ui.toast(
      payload.task === 'continue_scene'
        ? `已续写第 ${scene.no} 场：追加 ${built.length} 个内容块`
        : `已写入第 ${scene.no} 场：替换为 ${built.length} 个内容块`,
      'ok',
    )
  } else if (payload.kind === 'scenes') {
    const start = doc.scenes.length
    const added: ScriptScene[] = payload.scenes.map((row, index) => {
      const no = String(start + index + 1).padStart(2, '0')
      return {
        id: `${targetEp}-S${no}`,
        no,
        location: row.location || '地点待定',
        space: row.space || '内景',
        time: row.time || '夜',
        chars: row.chars ?? [],
        goal: row.summary || row.title || '场次目标待补',
        blocks: [],
      }
    })
    await applyContent({
      scope: `script.${targetEp}`,
      source: 'auto',
      values: { doc: serializeScriptDoc({ ...doc, scenes: [...doc.scenes, ...added] }) },
    })
    ui.toast(`已追加 ${added.length} 场：场次只有目标，正文可在「生成本场正文」里补`, 'ok')
  }
  if (targetEp !== ep.value) {
    ep.value = targetEp
    selectFirstShot()
  }
}

type AssistCandidate = { title: string; model: string; text: string; at: string }

/** 候选结果存在内容仓的 assist.recent 里，上限见候选库领域，正文不受影响。 */
function readCandidates(): AssistCandidate[] {
  const raw = content.value['assist.recent']?.items
  if (!raw) return []
  try {
    const rows = JSON.parse(String(raw)) as AssistCandidate[]
    return Array.isArray(rows) ? rows : []
  } catch {
    return []
  }
}

function writeCandidates(rows: AssistCandidate[], at: string) {
  content.value = {
    ...content.value,
    'assist.recent': {
      items: JSON.stringify(rows.slice(-CANDIDATE_LIMIT)),
      at,
    },
  }
  persistWorkspace()
}

/** 保留为候选：只记在作品数据里，正文不变，之后可在同一入口找回；满了会说明挤掉了哪条。 */
function keepGenerated(payload: AssistCandidate) {
  const result = appendCandidate(readCandidates(), payload)
  writeCandidates(result.rows, payload.at)
  if (result.dropped.length) {
    ui.toast(`已保留「${payload.title}」；候选库已满，挤掉了「${result.dropped[0].title}」，需要留存请先导出`, 'info')
    return
  }
  ui.toast(`已保留「${payload.title}」为候选，正文未改`, 'info')
}

/** 导出整库：下载一份可回读的文本，换设备或清缓存前先把候选留底。 */
function exportCandidates() {
  const rows = readCandidates()
  if (!rows.length) {
    ui.toast('候选库是空的，暂时没有可导出的内容', 'info')
    return
  }
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  const text = candidatesToJson(rows, {
    projectId: workspaceKey(),
    projectName: String(project.value?.name ?? ''),
    exportedAt: at,
  })
  const url = URL.createObjectURL(new Blob([text], { type: 'application/json;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = candidatesFileName(String(project.value?.code || project.value?.id || ''), exportStamp(new Date()))
  link.click()
  URL.revokeObjectURL(url)
  ui.toast(`已导出 ${rows.length} 条候选结果`, 'ok')
}

/** 导入候选文件：与现有候选合并，重复的不再入库，超上限仍挤掉最早的，并逐项说清结果。 */
async function importCandidates(file: File) {
  const at = new Date().toLocaleString('zh-CN', { hour12: false })
  let text = ''
  try {
    text = await file.text()
  } catch {
    ui.toast('读不出这个文件，请重新选择一份导出的候选文件', 'bad')
    return
  }
  const parsed = parseCandidateFile(text, at)
  if (parsed.reason) {
    ui.toast(parsed.reason, 'bad')
    return
  }
  const merged = mergeCandidates(readCandidates(), parsed.candidates)
  if (!merged.added) {
    ui.toast(`文件里的 ${parsed.candidates.length} 条候选都已在库中，没有新增`, 'info')
    return
  }
  writeCandidates(merged.rows, at)
  const detail = [
    merged.duplicate ? `${merged.duplicate} 条与现有重复` : '',
    parsed.invalid ? `${parsed.invalid} 条缺正文被跳过` : '',
    merged.dropped.length ? `挤掉最早的 ${merged.dropped.length} 条` : '',
  ].filter(Boolean)
  ui.toast(
    `已导入 ${merged.added} 条候选${detail.length ? `，${detail.join('，')}` : ''}`,
    merged.dropped.length ? 'info' : 'ok',
  )
}

/** 删除候选：按标题与保留时间定位，只动候选记录。 */
function dropGenerated(payload: { title: string; at: string }) {
  const rows = readCandidates().filter((row) => !(row.at === payload.at && row.title === payload.title))
  writeCandidates(rows, new Date().toLocaleString('zh-CN', { hour12: false }))
  ui.toast(`已删除候选「${payload.title}」`, 'info')
}

/** 影响报告确认：记录确认动作与原报告结论，下游内容保持原样，由用户逐项复核。 */
function confirmImpact() {
  const pending = impactPending.value
  const report = impactReport.value
  if (!pending || !report) return
  const next = { ...content.value }
  delete next['impact.pending']
  next['impact.confirm'] = {
    at: new Date().toLocaleString('zh-CN', { hour12: false }),
    object: String(pending.object),
    field: String(pending.field),
    from: String(pending.from ?? ''),
    to: String(pending.to ?? ''),
    counts: `${report.counts['直接冲突']} / ${report.counts['可能需要修改']} / ${report.counts['仅需复核']}`,
    note: '用户确认修改，已按报告复核下游内容',
  }
  content.value = next
  persistWorkspace()
  impactOpen.value = false
  ui.toast('影响报告已确认，下游正文保持原样，请按报告逐项复核', 'ok')
}

/** 暂不处理：清掉待分析记录，改动本身已经保存在作品数据里。 */
function deferImpact() {
  const next = { ...content.value }
  delete next['impact.pending']
  content.value = next
  persistWorkspace()
  impactOpen.value = false
  ui.toast('已暂不处理影响报告，修改已保存', 'info')
}

/** 故事方案确认：先过统一门禁，再留确认前快照与正式版本，避免覆盖上一版。 */
async function confirmStory() {
  const projectId = currentProjectId()
  if (!projectId) return
  const gate = storyGate.value
  if (!gate.ok) {
    switchStep('story')
    ui.toast(`故事方案未确认：${gate.blockers.slice(0, 3).join('；')}`, 'bad')
    return
  }
  const confirmed = await ui.confirm(
    '确认故事方案',
    `将通过 ${gate.checks.length} 项检查：${gate.checks.map((check) => check.label).join('、')}。确认后生成正式故事版本，后续修改会形成新版本。`,
  )
  if (!confirmed) return
  recordVersion('故事方案确认前快照', '确认故事方案前自动保存')
  content.value = {
    ...content.value,
    'story.confirm': {
      confirmed: new Date().toLocaleString('zh-CN', { hour12: false }),
      by: String(project.value?.owner ?? '当前用户'),
      note: gate.checks.map((check) => `${check.label}（${check.note}）`).join('；'),
    },
  }
  persistWorkspace(undefined, { flush: true })
  recordVersion('故事方案正式版本', '用户确认故事方案，生成可追溯的正式版本')
  ui.toast('故事方案已确认，并生成正式版本', 'ok')
}

/** 分集规划确认：先过门禁，再记确认前快照与正式分集大纲版本，并解除分集剧本锁。 */
async function confirmEpisodePlan() {
  const projectId = currentProjectId()
  if (!projectId || saving.value) return
  const gate = episodeGate.value
  const items = plannedEpisodes.value
  if (!gate.ok) {
    ui.toast(`分集规划未确认：${gate.blockers.slice(0, 3).join('；')}`, 'bad')
    return
  }
  const confirmedAt = new Date().toLocaleString('zh-CN', { hour12: false })
  recordVersion('分集大纲确认前快照', '确认分集规划前自动保存')
  content.value = {
    ...content.value,
    'episode.board': {
      ...(content.value['episode.board'] ?? {}),
      items: JSON.stringify(items),
      targetCount: String(items.length),
      updatedAt: confirmedAt,
    },
    'episode.confirm': {
      confirmed: confirmedAt,
      by: String(project.value?.owner ?? '当前用户'),
      total: String(items.length),
      version: `分集大纲 · ${items.length} 集 · ${confirmedAt}`,
      note: gate.checks.map((check) => `${check.label}（${check.note}）`).join('；'),
    },
  }
  persistWorkspace(undefined, { flush: true })
  recordVersion('分集大纲正式版本', '用户确认分集规划，生成可追溯的正式大纲')
  ui.toast(`分集规划已确认，共 ${items.length} 集，可以进入分集剧本`, 'ok')
}

/**
 * 新增道具或服装：分类决定它进定稿页的哪一类需求，归属人物用于交接时定位使用人；
 * 外观描述落到最新版本的「外观」字段，便于出图时直接引用。
 */
function openPropCreate() {
  const projectId = currentProjectId()
  if (!projectId) return
  ui.openDialog({
    title: '新增道具 / 服装',
    subtitle: '道具与服装共用一张台账，分类决定它进「道具」还是「服装」需求。',
    submitLabel: '加入台账',
    fields: [
      {
        key: 'kind',
        label: '分类',
        type: 'select',
        options: [
          { value: '道具', label: '道具' },
          { value: '服装', label: '服装' },
        ],
        value: '道具',
        required: true,
        hint: '服装会进入「服装」需求，其余进入「道具」。',
      },
      { key: 'name', label: '名称', required: true, placeholder: '例如 和田玉镯' },
      { key: 'owner', label: '归属人物', placeholder: '例如 苏晴，可留空' },
      {
        key: 'description',
        label: '外观与变化',
        type: 'textarea',
        rows: 3,
        placeholder: '材质、颜色、磨损痕迹，或跨集的变化。',
      },
      {
        key: 'state',
        label: '状态变化',
        type: 'textarea',
        rows: 2,
        placeholder: '例如 第二集起内侧裂开一道口子；没有变化可留空。',
        hint: '只写剧情里的物件变化，与外观版本的审核状态无关。',
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      if (!name) return false
      await workbenchApi.createProp(projectId, {
        kind: String(values.kind ?? '道具'),
        name,
        owner: String(values.owner ?? '').trim(),
        description: String(values.description ?? '').trim(),
        state: String(values.state ?? '').trim(),
      })
      await refreshWorkflow()
      ui.toast(`「${name}」已加入道具台账`, 'ok')
    },
  })
}

/** 编辑道具档案：分类填错、归属人换人、外观说明漏写，都在这一处改回。 */
function openPropEdit(row: Row) {
  const recordId = String(row.id ?? '')
  if (!recordId) return
  ui.openDialog({
    title: '编辑道具档案',
    subtitle: '整份保存：分类决定它进「道具」还是「服装」需求，说明与归属用于交接定位。',
    submitLabel: '保存档案',
    fields: [
      {
        key: 'kind',
        label: '分类',
        type: 'select',
        options: [
          { value: '道具', label: '道具' },
          { value: '服装', label: '服装' },
        ],
        value: String(row.type ?? '道具'),
        required: true,
        hint: '服装会进入「服装」需求，其余进入「道具」。',
      },
      { key: 'name', label: '名称', required: true, value: String(row.name ?? '') },
      { key: 'owner', label: '归属人物', value: String(row.owner ?? ''), placeholder: '例如 苏晴，可留空' },
      {
        key: 'description',
        label: '外观与变化',
        type: 'textarea',
        rows: 3,
        value: String(row.description ?? ''),
        placeholder: '材质、颜色、磨损痕迹，或跨集的变化。',
      },
      {
        key: 'state',
        label: '状态变化',
        type: 'textarea',
        rows: 2,
        value: String(row.state ?? ''),
        placeholder: '例如 第二集起内侧裂开一道口子；没有变化可留空。',
        hint: '只写剧情里的物件变化，与外观版本的审核状态无关。',
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      if (!name) return false
      await workbenchApi.updateProp(recordId, {
        kind: String(values.kind ?? '道具'),
        name,
        owner: String(values.owner ?? '').trim(),
        description: String(values.description ?? '').trim(),
        state: String(values.state ?? '').trim(),
      })
      await refreshWorkflow()
      ui.toast(`「${name}」档案已更新`, 'ok')
    },
  })
}

/**
 * 新增场景档案：名称与正文地点一致，定稿页的场景描述与状态变化才取得到这一份。
 * 内外景、布局、光线、色调、陈设一次写全，避免建完仍是一张空卡片。
 */
function openSceneCreate() {
  const projectId = currentProjectId()
  if (!projectId) return
  const pending = pendingSceneNames.value
  ui.openDialog({
    title: '新增场景档案',
    subtitle: '按正文里的地点名建档；与正文同名后，定稿页的场景描述与状态变化就取这一份。',
    submitLabel: '建立档案',
    fields: [
      {
        key: 'name',
        label: '地点名称',
        required: true,
        placeholder: '例如 金光观 · 偏殿',
        hint: pending.length
          ? `正文里还没建档的地点：${pending.slice(0, 4).join('、')}${pending.length > 4 ? ` 等 ${pending.length} 处` : ''}`
          : '与正文地点保持完全一致，含中间的分隔符。',
      },
      {
        key: 'scene_type',
        label: '内外景',
        type: 'select',
        options: [
          { value: '内景', label: '内景' },
          { value: '外景', label: '外景' },
          { value: '内外景', label: '内外景' },
        ],
        value: '内景',
        required: true,
        hint: '决定分镜与出图按室内还是室外组织光线。',
      },
      {
        key: 'layout',
        label: '空间与陈设',
        type: 'textarea',
        rows: 2,
        placeholder: '空间结构、出入口、固定家具与陈设。',
      },
      { key: 'lighting', label: '光线', placeholder: '例如 烛火从左侧打，梁上有漏光' },
      { key: 'color_tone', label: '色调', placeholder: '例如 冷青灰，木色偏暗' },
      {
        key: 'props_note',
        label: '可移动道具',
        type: 'textarea',
        rows: 2,
        placeholder: '本场会用到、需要跨集保持一致的道具。',
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      if (!name) return false
      await workbenchApi.createScene(projectId, {
        name,
        scene_type: String(values.scene_type ?? '内景'),
        layout: String(values.layout ?? '').trim(),
        lighting: String(values.lighting ?? '').trim(),
        color_tone: String(values.color_tone ?? '').trim(),
        props_note: String(values.props_note ?? '').trim(),
      })
      await refreshWorkflow()
      ui.toast(`场景档案「${name}」已建立`, 'ok')
    },
  })
}

/** 编辑场景档案：补录时漏掉的布局、光线、色调与陈设，保存后定稿页立即取新值。 */
function openSceneEdit(row: Row) {
  const recordId = String(row.record_id ?? '')
  if (!recordId) {
    ui.toast('这处场景缺少内部编号，请刷新页面后重试', 'bad')
    return
  }
  ui.openDialog({
    title: '编辑场景档案',
    subtitle: '整份保存：定稿页的场景描述取「空间与陈设」，状态变化取「光线」。',
    submitLabel: '保存档案',
    fields: [
      { key: 'name', label: '地点名称', required: true, value: String(row.name ?? '') },
      {
        key: 'scene_type',
        label: '内外景',
        type: 'select',
        options: [
          { value: '内景', label: '内景' },
          { value: '外景', label: '外景' },
          { value: '内外景', label: '内外景' },
        ],
        value: String(row.type ?? '内景'),
        required: true,
      },
      {
        key: 'layout',
        label: '空间与陈设',
        type: 'textarea',
        rows: 2,
        value: String(row.layout ?? ''),
        placeholder: '空间结构、出入口、固定家具与陈设。',
      },
      { key: 'lighting', label: '光线', value: String(row.light ?? ''), placeholder: '例如 烛火从左侧打，梁上有漏光' },
      { key: 'color_tone', label: '色调', value: String(row.color ?? ''), placeholder: '例如 冷青灰，木色偏暗' },
      {
        key: 'props_note',
        label: '可移动道具',
        type: 'textarea',
        rows: 2,
        value: String(row.props ?? ''),
        placeholder: '本场会用到、需要跨集保持一致的道具。',
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      if (!name) return false
      await workbenchApi.updateScene(recordId, {
        name,
        description: String(row.description ?? ''),
        scene_type: String(values.scene_type ?? '内景'),
        layout: String(values.layout ?? '').trim(),
        lighting: String(values.lighting ?? '').trim(),
        color_tone: String(values.color_tone ?? '').trim(),
        props_note: String(values.props_note ?? '').trim(),
      })
      await refreshWorkflow()
      ui.toast(`场景档案「${name}」已更新`, 'ok')
    },
  })
}

/** 新增人物走正式角色接口，创建后刷新工作区；身份、外观与服装字段同时写入人物档案。 */function openCastCreate() {
  const projectId = currentProjectId()
  if (!projectId) return
  ui.openDialog({
    title: '新增人物',
    subtitle: '先建立可被分集、场次与生产需求引用的人物档案。',
    submitLabel: '创建人物',
    fields: [
      { key: 'name', label: '姓名', required: true, placeholder: '例如 林默' },
      { key: 'role', label: '身份与角色定位', placeholder: '例如 主角 / 对手 / 关键配角' },
      { key: 'age', label: '年龄', placeholder: '例如 29' },
      { key: 'look', label: '外观与气质', type: 'textarea', rows: 3, placeholder: '脸型、身形、标志性细节。' },
      { key: 'costume', label: '服装与造型', type: 'textarea', rows: 2, placeholder: '默认服装、配饰与变化。' },
      { key: 'goal', label: '人物目标', type: 'textarea', rows: 2, placeholder: '这一季最想得到什么。' },
    ],
    onSubmit: async (values) => {
      await workbenchApi.createCharacter({
        project: projectId,
        name: String(values.name ?? '').trim(),
        role: String(values.role ?? '').trim() || '配角',
        age: String(values.age ?? '').trim(),
        look: String(values.look ?? '').trim(),
        costume: String(values.costume ?? '').trim(),
        goal: String(values.goal ?? '').trim(),
        status: '草稿',
        refs: 0,
        version: 'v1',
        reuse: '待定',
      })
      await refreshWorkflow()
      ui.toast(`人物「${String(values.name ?? '').trim()}」已建立`, 'ok')
    },
  })
}

/** 删除人物前提示影响范围，同时清掉该人物在本工作区的本地补充字段。 */
async function deleteCast(id: string) {
  const person = characters.value.find((row) => String(row.id) === id)
  if (!person) return
  const confirmed = await ui.confirm(
    '删除人物',
    `将删除「${String(person.name ?? '该人物')}」及其本地补充字段。已写的场次、台词与生产需求不会被自动改写，请后续复核。`,
    true,
  )
  if (!confirmed) return
  try {
    await workbenchApi.deleteCharacter(id)
    const next = { ...content.value }
    delete next[`cast.${id}`]
    content.value = next
    persistWorkspace()
    await refreshWorkflow()
    ui.toast(`人物「${String(person.name ?? '')}」已删除`, 'ok')
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '人物删除失败', 'bad')
  }
}

/**
 * 审核提交：顶部按钮走统一门禁与二次确认；审核工作区提交时按工作区自己的门禁结论记录，
 * 退回不要求问题清零，因此不再用全剧门禁拦截。
 */
async function runReview(payload?: ReviewPayload) {
  if (!script.value || saving.value) return
  const gate = reviewGate.value
  const scope = payload?.scope ?? '全剧'
  const reviewEp = payload?.ep ?? ep.value
  if (!payload && !gate.ok) {
    switchStep('review')
    ui.toast(`审核未发起：${gate.blockers.slice(0, 3).join('；')}`, 'bad')
    return
  }
  if (!payload) {
    const confirmed = await ui.confirm(
      '发起全剧审核',
      `将通过 ${gate.checks.length} 项检查：${gate.checks.map((check) => check.label).join('、')}。审核通过后剧本将锁定为正式版本。`,
    )
    if (!confirmed) return
  }
  const result = payload?.result ?? '通过'
  const note = payload?.note || `全剧审核门禁通过：${gate.checks.map((check) => `${check.label}（${check.note}）`).join('；')}`
  saving.value = true
  let syncNote = ''
  try {
    // 单集审核才回写后端：后端一次只认一个剧本版本，且要用记录编号而不是集业务编号。
    const target =
      scope === '单集'
        ? ((workflow.value?.scripts ?? []) as Row[]).find((row) => Number(row.ep) === reviewEp)
        : undefined
    if (target?.record_id) {
      try {
        await workbenchApi.reviewScript(String(target.record_id), { result, note })
      } catch (err) {
        // 项目不在待审核状态或该版本已审过时后端会拒绝；工作台轮次仍要落盘，不能丢掉本轮记录。
        syncNote = err instanceof Error ? err.message : '后端未同步'
      }
    }
    if (payload) await appendReviewRound(payload)
    await refreshWorkflow()
    const where = scope === '全剧' ? '全剧' : `第 ${reviewEp} 集`
    if (result === '退回') {
      ui.toast(`已退回返工并记录本轮${syncNote ? `；后端未同步：${syncNote}` : ''}`, 'info')
    } else {
      ui.toast(
        `${where}审核已通过${syncNote ? `（后端未同步：${syncNote}）` : '，正式版本已锁定'}`,
        syncNote ? 'info' : 'ok',
      )
    }
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '审核提交失败', 'bad')
  } finally {
    saving.value = false
  }
}

/** 审核轮次落在本地内容层，用于退回复审与记录追溯。 */
async function appendReviewRound(payload: ReviewPayload) {
  const local = readReviewRounds(content.value)
  let rows = [payload.round, ...local]
  let written = false
  /**
   * 轮次是追加记录，不能拿页面打开时那份旧云版本整份覆盖：
   * 连续给几集审核时，前一轮还没推上去，下一轮就会把云端抹回上一版。
   * 先读最新云端，把轮次按编号并起来再写，写成了就不再重复推送。
   */
  const projectId = currentProjectId()
  if (projectId) {
    try {
      const latest = await workspaceApi.readContent(projectId)
      if (latest.content) {
        const merged = new Map<string, ReviewRound>()
        for (const row of [...readReviewRounds(latest.content as ContentStore), ...rows]) {
          merged.set(row.id, row)
        }
        rows = [...merged.values()].sort((left, right) => right.round - left.round).slice(0, 20)
        const saved = await workspaceApi.writeContent(projectId, {
          entry: entry.value,
          choice: entryChoice.value,
          payload: { ...latest.content, 'review.round': { items: JSON.stringify(rows) } },
          baseRevision: latest.revision,
        })
        cloud.value = { state: 'synced', revision: saved.revision, at: nowLabel() }
        written = true
      }
    } catch {
      // 云端读不到时退回整份推送，轮次仍会落本机并排队上云。
    }
  }
  const next: ContentStore = {
    ...content.value,
    'review.round': { ...(content.value['review.round'] ?? {}), items: JSON.stringify(rows) },
  }
  persistWorkspace(next, { push: !written, flush: false })
  content.value = next
}

/** 审核问题定位：切到分集剧本并选中命中的场次与段落。 */
function locateReviewIssue(payload: { ep: number; scene?: string; block?: string }) {
  if (payload.ep) ep.value = payload.ep
  scriptFocus.value = { ep: payload.ep, scene: payload.scene, block: payload.block, at: Date.now() }
  switchStep('script')
}

/**
 * 定稿前检查的「去处理」：按落点带回对应页面。
 * 集或场次进写作区并定位；严重问题进审核；上游未确认进故事或分集规划。
 * 先切步骤再切集：切集会重写地址栏，反过来会把刚切好的步骤覆盖回原页。
 */
function goFinalCheck(target: FinalCheckTarget) {
  if (target.kind === 'episode') {
    switchStep('script')
    switchEpisode(target.ep)
    return
  }
  if (target.kind === 'scene') {
    locateReviewIssue({ ep: target.ep, scene: target.scene, block: target.block })
    return
  }
  switchStep(target.step)
}

/**
 * 需求字段「待补」的去处：字段在定稿页只能看，补要靠档案页。
 * 人物回故事创作的人物体系；场景、道具、服装都在素材页的场景与道具。
 */
function goNeedArchive(group: string) {
  if (group === '人物') {
    switchStage('assets')
    switchStep('cast')
    return
  }
  if (group === '场景' || group === '道具' || group === '服装') {
    switchStage('assets')
    switchStep('scene')
  }
}

function recordVersion(name: string, reason: string, source: ContentStore = content.value) {
  const projectId = workspaceKey()
  if (!projectId) return
  const total = Math.max(1, plannedEpisodes.value.length || Number(project.value?.episodes ?? 0))
  // 快照里不复制版本账本，否则每存一版都会把上一版的账本套进来。
  const clean = withoutVersionLedger(source)
  const record = createVersion({
    projectId,
    name,
    reason,
    by: String(project.value?.owner ?? '当前用户'),
    content: clean,
    episodes: writtenEpisodeSet({ episodes: episodeRows.value, content: clean }).length,
    reviewed: reviewedEpisodeSet(reviews.value, total, clean).length,
  })
  versions.value = [record, ...versions.value.filter((row) => row.id !== record.id)]
  // 最近几份随项目内容一起上云，换设备后版本清单与恢复能力不再只留在本机。
  content.value = withVersionLedger(content.value, versions.value)
  persistWorkspace()
  ui.toast(`已创建版本「${record.name}」`, 'ok')
}

function saveVersion(payload: { name: string; reason: string }) {
  recordVersion(payload.name || '手动版本', payload.reason || '用户主动保存')
}

/** 定稿确认：留定稿记录、写确认、清掉漂移标记，再生成正式版本快照（锁定为下游基准）。 */
function confirmFinal(payload: { at: string; record: FinalRecord }) {
  const record = payload.record
  const records = [record, ...readFinalRecords(content.value)].slice(0, 20)
  const next: ContentStore = {
    ...content.value,
    'final.record': { items: JSON.stringify(records) },
    'final.confirm': { confirmed: payload.at, version: record.version, by: record.by },
  }
  delete next['final.drift']
  content.value = next
  persistWorkspace()
  savedAt.value = '刚刚'
  recordVersion(
    `${record.version} 定稿版本`,
    `用户确认定稿：${record.episodes} 集、${record.scenes} 场，审核 ${record.reviewed} 集通过`,
  )
  ui.toast(`剧本已定稿：${record.version} 已锁定为下游基准，定稿记录已留档`, 'ok')
}

/** 生产交接：把六类需求明细存成快照，下游按快照排期；之后改剧本不会回头改这份快照，只在本页提示过期。 */
function confirmHandoff(payload: { at: string; note: string; snapshot?: { version: string; groups: Array<{ key: string; note: string; items: string[] }> } }) {
  content.value = {
    ...content.value,
    'final.handoff': {
      confirmed: payload.at,
      note: payload.note,
      by: String(project.value?.owner ?? '当前用户'),
      version: payload.snapshot?.version ?? String(script.value?.version ?? ''),
      groups: JSON.stringify(payload.snapshot?.groups ?? []),
    },
  }
  persistWorkspace()
  savedAt.value = '刚刚'
  ui.toast('生产需求已交接，六类需求明细已留快照，下游按此排期', 'ok')
}

/** 恢复历史版本前先给当前内容留一份快照，恢复动作也生成新版本。 */function restoreVersion(id: string) {
  const record = versions.value.find((row) => row.id === id)
  if (!record) return
  recordVersion(`恢复前快照 · ${new Date().toLocaleTimeString('zh-CN', { hour12: false })}`, `恢复「${record.name}」前自动保存`)
  content.value = JSON.parse(JSON.stringify(record.content)) as ContentStore
  persistWorkspace()
  recordVersion(`恢复自 ${record.name}`, `恢复历史版本：${record.reason}`)
}

/** 角色视觉基线：读概览；定基线取该角色的最新角色版本，挂载覆盖全剧各集。 */
async function loadBaselines() {
  const pid = String(project.value?.id ?? route.query.project ?? '')
  if (!pid) {
    baselines.value = {}
    return
  }
  try {
    baselines.value = await creationApi.visualBaselines(pid)
  } catch {
    baselines.value = {}
  }
}

async function makeBaseline(row: Row) {
  const pid = String(project.value?.id ?? '')
  const characterId = String(row?.characterId ?? '')
  if (!pid || !characterId) return
  try {
    const created = await creationApi.createVisualBaseline(pid, characterId, {})
    ui.toast(
      `${String(created.character_name ?? row.name)} 基线已定为 v${Number(created.baseline_version ?? 1)}`,
      'ok',
    )
    await loadBaselines()
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '定基线失败，先确认角色有参考版本', 'bad')
  }
}

async function applyBaseline(row: Row) {
  const pid = String(project.value?.id ?? '')
  const characterId = String(row?.characterId ?? '')
  if (!pid || !characterId) return
  try {
    const result = await creationApi.applyVisualBaseline(pid, characterId, [])
    ui.toast(baselineResultText(result.check as Row), 'ok')
    await loadBaselines()
  } catch (err) {
    ui.toast(err instanceof Error ? err.message : '挂载基线失败', 'bad')
  }
}

/** 生成任务台账：整项目一次取回，按集过滤交给视频阶段。 */
async function loadTaskRows(projectId: string) {
  if (!projectId) return
  try {
    // 后端单页上限 100 条，超出会直接 422；一集几十个镜头，取首屏够用。
    const page = await videoApi.tasks(projectId, 100)
    allTasks.value = page.rows
    tasksError.value = ''
  } catch (error) {
    allTasks.value = []
    tasksError.value = describeWorkbenchError(error).message
  }
}

/** 保留当前集与镜头选择地刷新项目数据。 */
async function refreshWorkflow() {
  const projectId = String(project.value?.id ?? route.query.project ?? '')
  if (!projectId) return
  const keepEp = ep.value
  const keepShot = selectedShotId.value
  const snapshot = await workbenchApi.load(projectId)
  workflow.value = snapshot.workflow
  allOutputs.value = snapshot.outputs
  if (snapshot.outputsError) exportNotice.value = snapshot.outputsError
  await Promise.all([
    loadTaskRows(projectId),
    loadVideoStage(),
    loadVoiceStage(),
    loadCutStage(),
    loadBaselines(),
  ])
  const total = Math.max(1, plannedEpisodes.value.length || Number(workflow.value.project?.episodes ?? keepEp))
  ep.value = Math.min(Math.max(1, keepEp), total)
  selectFirstShot()
  if (keepShot && visibleShots.value.some((row) => String(row.id) === keepShot)) selectedShotId.value = keepShot
}

function openCast(id: string) {
  selectCast(id)
  panelOpen.value = true
}

/** 素材页点「去补档案」：先切到人物体系，再让画布按请求打开对应人物的编辑面板。 */
function openCastFix(id: string) {
  selectCast(id)
  castFix.value = { id, at: Date.now() }
  switchStage('script')
  switchStep('cast')
}

function selectShot(id: string) {
  selectedShotId.value = id
  resourceTab.value = 'prop'
}

function selectCast(id: string) {
  selectedCastId.value = id
  selectedSceneId.value = ''
  resourceTab.value = 'prop'
}

function selectResource(payload: { kind: 'cast' | 'scene' | 'shot'; id: string }) {
  if (payload.kind === 'cast') {
    selectedCastId.value = payload.id
    selectedSceneId.value = ''
  } else if (payload.kind === 'scene') {
    selectedSceneId.value = payload.id
    selectedCastId.value = ''
  } else {
    selectedShotId.value = payload.id
  }
  resourceTab.value = 'prop'
}

function updateField(payload: { id: string; field: string; value: string }) {
  const current = { ...(draftEdits.value[payload.id] ?? {}) }
  current[payload.field] = payload.value
  draftEdits.value = { ...draftEdits.value, [payload.id]: current }
}

function updateAi(patch: Partial<AiParams>) {
  ai.value = { ...ai.value, ...patch }
  localStorage.setItem(AI_KEY, JSON.stringify(ai.value))
}

async function save() {
  if (!dirty.value) return
  saving.value = true
  await new Promise((resolve) => window.setTimeout(resolve, 260))
  savedEdits.value = { ...savedEdits.value, ...draftEdits.value }
  localStorage.setItem(EDIT_KEY, JSON.stringify(savedEdits.value))
  draftEdits.value = {}
  saving.value = false
  const now = new Date()
  savedAt.value = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
  ui.toast('改动已保存到本地草稿', 'ok')
}

/** 时间线渲染：按当前片段直接出片，失败原因原样回显。 */
function renderTimeline() {
  void exportEpisode()
}

/** 单集导出：走真实渲染，成功登记成片记录，失败把后端原因原样摆出来。 */
async function exportEpisode() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('尚未选中项目，无法导出', 'bad')
    return
  }
  const ok = await ui.confirm('导出本集', `按当前时间线渲染第 ${ep.value} 集成片，画幅取右侧 AI 参数。`)
  if (!ok) return
  if (exporting.value) return
  exporting.value = true
  exportNotice.value = ''
  try {
    const recordId = String(timeline.value?.record_id ?? '')
    const row = await workbenchApi.renderEpisode(projectId, String(ep.value), {
      timelineId: recordId || undefined,
    })
    exportNotice.value = renderSuccessText(row, ep.value)
    ui.toast(exportNotice.value, 'ok')
    await loadOutputs(projectId)
  } catch (error) {
    exportNotice.value = describeWorkbenchError(error).message
    ui.toast(exportNotice.value, 'bad')
  } finally {
    exporting.value = false
  }
}

/** 批量导出：只提交尚无成片的集，逐集回执失败原因，不因单集失败掩盖其余结果。 */
async function exportPendingEpisodes() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('尚未选中项目，无法批量导出', 'bad')
    return
  }
  const pending = plannedEpisodes.value.length
    ? plannedEpisodes.value.map((row) => row.no)
    : Array.from({ length: Math.max(1, Number(project.value?.episodes ?? 1)) }, (_, i) => i + 1)
  const targets = pending.filter((no) => !latestOutput(allOutputs.value, no))
  if (!targets.length) {
    ui.toast('当前没有待导出的集，已有成片的集不会重复排队', 'info')
    return
  }
  const ok = await ui.confirm('批量导出', `提交第 ${targets.join('、')} 集，后端按集配对时间线并逐集回执。`)
  if (!ok) return
  if (exporting.value) return
  exporting.value = true
  exportNotice.value = ''
  try {
    const report = await workbenchApi.batchOutput(projectId, targets.map(String), '工作台批量导出')
    const result = readBatchReport(report)
    const lines = failureLines(result.failures)
    exportNotice.value = lines.length ? `${result.summary}；${lines.join('；')}` : result.summary
    ui.toast(exportNotice.value, result.failures.length ? 'bad' : 'ok')
    await loadOutputs(projectId)
  } catch (error) {
    exportNotice.value = describeWorkbenchError(error).message
    ui.toast(exportNotice.value, 'bad')
  } finally {
    exporting.value = false
  }
}

/**
 * 人工成片上传：外部剪辑成品登记为成片，来源标记为人工上传。
 * 上传成功后立即刷新成片台账，页面据此提示还需完成单集独立质检。
 */
async function uploadManualOutput(file: File) {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('尚未选中项目，无法上传人工成片', 'bad')
    return
  }
  if (exporting.value) return
  exporting.value = true
  exportNotice.value = ''
  try {
    const row = await workbenchApi.uploadManualOutput(
      projectId,
      String(ep.value),
      file,
      '工作台人工上传成片',
    )
    exportNotice.value = manualUploadText(row, ep.value)
    ui.toast(exportNotice.value, 'ok')
    await loadOutputs(projectId)
  } catch (error) {
    exportNotice.value = describeWorkbenchError(error).message
    ui.toast(exportNotice.value, 'bad')
  } finally {
    exporting.value = false
  }
}

/** 视频阶段聚合读取：进入本阶段才取，避免每个阶段都拉一遍生成任务。 */
async function loadVideoStage() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId || stage.value !== 'video') return
  try {
    videoStage.value = await workbenchApi.videoStage(projectId, ep.value)
  } catch (error) {
    videoStage.value = null
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
  await loadVideoPilot()
}

/** 小样结论与阶段回执同时取：试跑完就能立刻看到逐镜结果，不用等下一次提交。 */
async function loadVideoPilot() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) return
  try {
    videoPilot.value = await workbenchApi.pilotReport(projectId, ep.value)
  } catch {
    // 试跑报告只是阶段内的辅助信息，取不到不挡视频阶段的主流程。
    videoPilot.value = null
  }
}

/** 视频阶段的四个真实动作共用一条执行通道：置忙、报错、成功即回读。 */
async function runVideoAction(run: () => Promise<unknown>, okText: string) {
  if (videoBusy.value) return
  videoBusy.value = true
  try {
    await run()
    ui.toast(okText, 'ok')
    await Promise.all([loadVideoStage(), refreshWorkflow()])
  } catch (error) {
    // 提交前门禁会一次给出全部不满足项，照原话逐条提示，不压成一句「提交失败」。
    const reasons = gateFailureReasons(error)
    ui.toast(reasons.length ? reasons.join('；') : describeWorkbenchError(error).message, 'bad')
  } finally {
    videoBusy.value = false
  }
}

function submitShotVideo(shotId: string) {
  const projectId = String(project.value?.id ?? '')
  const shot = visibleShots.value.find((row) => String(row.id) === shotId)
  if (!projectId || !shot) {
    ui.toast('未选中镜头，无法提交生成', 'bad')
    return
  }
  const prompt = shotPrompt(shot)
  runVideoAction(
    () =>
      workbenchApi.submitShotVideo(projectId, {
        shotId,
        prompt,
        episode: ep.value,
      }),
    '已提交生成任务，进队列后可在任务列表查看进度',
  )
}

function pauseVideoTask(taskId: string) {
  runVideoAction(() => workbenchApi.pauseTask(taskId), '已暂停该任务')
}

function retryVideoTask(taskId: string) {
  runVideoAction(() => workbenchApi.retryTask(taskId), '已重新入队，沿用原提示词与模型')
}

function pickVideoCandidate(shotId: string, taskId: string) {
  runVideoAction(
    () => workbenchApi.selectCandidate(shotId, taskId),
    '已选中该候选，后续剪辑只认这一条',
  )
}

/** 一键提交本集：逐镜结论由后端给出，失败项留在清单里可单独重提。 */
function submitEpisodeVideo() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('未加载项目，无法批量提交', 'bad')
    return
  }
  runVideoAction(async () => {
    videoBatch.value = await workbenchApi.submitEpisodeBatch(projectId, ep.value)
  }, '已按集提交，逐镜结论见上方清单')
}

/** 单项重提：只带这一镜，其他镜头与已提交任务都不动。 */
function retryBatchShot(shotId: string) {
  const projectId = String(project.value?.id ?? '')
  if (!projectId || !shotId) {
    ui.toast('未找到要重提的镜头', 'bad')
    return
  }
  runVideoAction(async () => {
    videoBatch.value = await workbenchApi.submitEpisodeBatch(projectId, ep.value, {
      shotIds: [shotId],
      retryFailed: true,
    })
  }, '已单独重提该镜，其余镜头不受影响')
}

/** 小样试跑：只跑前几镜、按小样档封顶，跑完再决定整集提交。 */
function submitVideoPilot() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('未加载项目，无法试跑', 'bad')
    return
  }
  runVideoAction(async () => {
    const result = await workbenchApi.submitPilot(projectId, ep.value)
    const limits = pilotLimitsText(result)
    videoPilot.value = await workbenchApi.pilotReport(projectId, ep.value)
    ui.toast(`已提交小样试跑${limits ? `（${limits}）` : ''}`, 'ok')
  }, '小样已提交，逐镜结果见上方试跑清单')
}

/** 导出批次包：清单、逐镜表与说明三件打包，下载后即可交付或留档。 */
async function exportVideoPackage() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('未加载项目，无法导出批次包', 'bad')
    return
  }
  try {
    const blob = await workbenchApi.exportBatchPackage(projectId, ep.value)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `第${ep.value}集批次包.zip`
    link.click()
    URL.revokeObjectURL(url)
    ui.toast('批次包已导出', 'ok')
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
}

/** 试收听音句是否已入台账：没有产物时按钮禁用，提示由判定模块给出。 */
async function loadVoiceStage() {
  const projectId = String(project.value?.id ?? '')
  if (!projectId || stage.value !== 'voice') return
  subtitleDiff.value = null
  try {
    voiceStage.value = await workbenchApi.voiceStage(projectId, ep.value)
  } catch (error) {
    voiceStage.value = null
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
}

/** 配音阶段的动作共用一条执行通道：置忙、报错、成功即回读。 */
async function runVoiceAction(run: () => Promise<unknown>, okText: string) {
  if (voiceBusy.value) return
  voiceBusy.value = true
  try {
    await run()
    ui.toast(okText, 'ok')
    await Promise.all([loadVoiceStage(), refreshWorkflow()])
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  } finally {
    voiceBusy.value = false
  }
}

/** 试听：换句先停掉上一条，播放失败如实提示，不留静默失败。 */
async function auditionDialogue(row: Row) {
  const assetId = String(row.auditionAssetId ?? '')
  if (!assetId) {
    ui.toast('这一句还没有合成产物，先重配生成', 'bad')
    return
  }
  try {
    const signed = await workbenchApi.auditionUrl(assetId)
    auditionAudio?.pause()
    auditionAudio = new Audio(signed.url)
    await auditionAudio.play()
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
}

/** 重配：按对白引用提交语音合成，产物回写台账后同一句即可试听。 */
function resynthDialogue(row: Row) {
  const projectId = String(project.value?.id ?? '')
  const profile = (row.profile ?? {}) as Row
  if (!projectId) {
    ui.toast('未解析到项目，无法提交重配', 'bad')
    return
  }
  runVoiceAction(
    () =>
      workbenchApi.resynthesizeDialogue(projectId, {
        dialogueRef: String(row.ref ?? ''),
        text: String(row.text ?? ''),
        voiceProfile: String(profile.code ?? ''),
        episode: ep.value,
      }),
    '已提交配音任务，合成完成即可试听',
  )
}

/** 配乐与音效生成：描述必填，两类能力各自路由，完成后自动进音频台账。 */
function generateAudio(kind: '配乐' | '音效', prompt: string) {
  const projectId = String(project.value?.id ?? '')
  if (!projectId) {
    ui.toast('未解析到项目，无法提交生成', 'bad')
    return
  }
  if (!prompt.trim()) {
    ui.toast(`先写下这一段${kind}的用途或氛围`, 'bad')
    return
  }
  runVoiceAction(
    () => workbenchApi.generateAudio(projectId, { kind, prompt: prompt.trim() }),
    `已提交${kind}生成，完成后自动写入音频台账`,
  )
}

/** 字幕逐句校对：改字与时间轴一起提交，出处由后端保留。 */
function saveSubtitleLine(payload: { line: Row; draft: Row }) {
  const trackId = String((voiceStage.value?.subtitle as Row | undefined)?.track_id ?? '')
  if (!trackId) {
    ui.toast('本集还没有字幕版本，先按台词生成一版', 'bad')
    return
  }
  const draft = payload.draft as Row
  runVoiceAction(
    () =>
      workbenchApi.saveSubtitleLine(trackId, Number(payload.line.line_number), {
        text: String(draft.text ?? ''),
        startMs: Number(draft.startMs ?? 0),
        endMs: Number(draft.endMs ?? 0),
      }),
    '本句已保存，出处保持不变',
  )
}

/** 字幕定稿：逐句改完另存新版本，旧版与其字条原样保留。 */
function snapshotSubtitle(trackId: string) {
  runVoiceAction(() => workbenchApi.snapshotSubtitle(trackId), '已另存新版本，旧版本原样保留')
}

/** 字幕与台词差异：逐句列出新增、删除与改写，供校对前先看清改了什么。 */
async function loadSubtitleDiff(trackId: string) {
  try {
    subtitleDiff.value = await workbenchApi.subtitleDiff(trackId)
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
}

/** 一键重生成：按当前台词新建一版字幕，旧版保留，时间轴按出处继承。 */
function regenerateSubtitle(trackId: string) {
  subtitleDiff.value = null
  runVoiceAction(
    () => workbenchApi.regenerateSubtitle(trackId),
    '已按当前台词重生成新版本，旧版本原样保留',
  )
}

/** 剪辑阶段聚合读取：进入本阶段才取，避免每阶段都拉时间线与音频判定。 */
async function loadCutStage() {
  // 与同页其它阶段同口径：项目还没进状态时用地址里的项目编号兜底，
  // 否则直链打开剪辑画布会静默跳过，精剪卡与逐段参数全空。
  // 交付阶段复用同一份出片前置：校验清单要按后端 blockers 标阻断项，不能自己另判一套。
  const projectId = String(project.value?.id ?? route.query.project ?? '')
  if (!projectId || (stage.value !== 'cut' && stage.value !== 'delivery')) return
  try {
    const stageRow = await workbenchApi.cutStage(projectId, ep.value)
    cutStage.value = stageRow
    // 精剪卡跟时间线走：没有时间线就没有可调的片段，清空避免显示上一集的参数。
    // 交付阶段也要这份聚合来判出片前置，但用不到精剪卡，不额外取。
    const ref = String((stageRow as Row)?.timeline?.version ?? '')
    finecutCard.value = ref && stage.value === 'cut' ? await workbenchApi.timelineFinecut(ref) : null
  } catch (error) {
    cutStage.value = null
    finecutCard.value = null
    ui.toast(describeWorkbenchError(error).message, 'bad')
  }
}

/** 剪辑阶段动作共用一条执行通道：置忙、报错、成功即回读聚合与汇总。 */
async function runCutAction(run: () => Promise<unknown>, okText: string) {
  if (cutBusy.value) return
  cutBusy.value = true
  try {
    await run()
    ui.toast(okText, 'ok')
    await Promise.all([loadCutStage(), refreshWorkflow()])
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  } finally {
    cutBusy.value = false
  }
}

/** 时间线编号：业务编号与内部标识后端都认，优先用业务编号便于排障。 */
function timelineRef(): string {
  return String(cutStage.value?.timeline?.version ?? timeline.value?.version ?? '')
}

function rebuildTimeline() {
  const ref = timelineRef()
  const projectId = String(project.value?.id ?? '')
  if (!ref || !projectId) {
    ui.toast('本集还没有时间线，先按镜头铺一版', 'bad')
    return
  }
  runCutAction(
    () => workbenchApi.rebuildTimeline(ref, projectId),
    '已按当前轨道重算片段、失效片段与校验和',
  )
}

function freezeTimeline() {
  const ref = timelineRef()
  if (!ref) {
    ui.toast('本集还没有时间线，先按镜头铺一版', 'bad')
    return
  }
  runCutAction(() => workbenchApi.freezeTimeline(ref), '时间线已冻结，出片只认这一版')
}

/** 对齐混音：按当前轨道重取音频取源，缺源与授权无效在这里点名。 */
async function alignMix() {
  const ref = timelineRef()
  if (!ref) {
    ui.toast('本集还没有时间线，先按镜头铺一版', 'bad')
    return
  }
  if (cutBusy.value) return
  cutBusy.value = true
  try {
    const report = await workbenchApi.timelineAudio(ref)
    const summary = (report.summary ?? {}) as Row
    const text = `音频轨 ${summary.tracks ?? 0} 条，可用 ${summary.availableTracks ?? 0} 条；缺源或授权无效 ${summary.blocked ?? 0} 个`
    ui.toast(text, Number(summary.blocked ?? 0) ? 'bad' : 'ok')
    await loadCutStage()
  } catch (error) {
    ui.toast(describeWorkbenchError(error).message, 'bad')
  } finally {
    cutBusy.value = false
  }
}

/** 保存精剪：整轨覆盖后回读精剪卡，时间线与校验和由后端按新节奏重算。 */
function saveFinecut(items: Row[]) {
  const ref = timelineRef()
  if (!ref) {
    ui.toast('本集还没有时间线，先按镜头铺一版', 'bad')
    return
  }
  runCutAction(async () => {
    finecutCard.value = await workbenchApi.saveTimelineFinecut(ref, items)
  }, '精剪已保存，出片将按新节奏渲染')
}

/** 成片记录单独取，项目摘要不背输出台账，避免每次刷新都拉大包。 */
async function loadOutputs(projectId: string) {  if (!projectId) return
  try {
    allOutputs.value = await workbenchApi.outputs(projectId)
  } catch {
    allOutputs.value = []
  }
}

/** 切集前先拦一次未保存正文；用户可以在弹窗里保存、放弃或留在本集。 */
async function switchEpisode(value: number) {
  if (value === ep.value) return
  if (scriptDraftDirty.value && step.value === 'script') {
    pendingEpisode.value = value
    return
  }
  ep.value = value
  selectFirstShot()
}

async function saveThenSwitch() {
  const target = pendingEpisode.value
  const flushed = await scriptCanvas.value?.flushScript?.()
  if (flushed === false) {
    ui.toast(`第 ${ep.value} 集正文保存失败，已留在本集`, 'bad')
    return
  }
  scriptDraftDirty.value = false
  pendingEpisode.value = null
  if (target === null) return
  ep.value = target
  selectFirstShot()
}

function discardThenSwitch() {
  const target = pendingEpisode.value
  scriptDraftDirty.value = false
  pendingEpisode.value = null
  if (target === null) return
  ep.value = target
  selectFirstShot()
}

/** 采用场次结构候选后记录版本，保证后续逐场生成有可比对的基线。 */
function recordScriptStructure() {
  recordVersion(`第 ${ep.value} 集场次结构版本`, '用户采用场次结构候选并确认结构')
}

function selectFirstShot() {
  const first = baseShots.value[0]
  selectedShotId.value = first ? String(first.id) : ''
}

function onWorkspaceKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    void save()
    return
  }
  if (event.key !== 'Escape') return
  if (pendingEpisode.value !== null) pendingEpisode.value = null
  else if (previewOpen.value) previewOpen.value = false
  else if (panelOpen.value) panelOpen.value = false
}

/** 关闭页面前拦一次：正文还有未保存修改时交给浏览器确认。 */
function onBeforeUnload(event: BeforeUnloadEvent) {
  if (!scriptDraftDirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

/** 页面隐藏或离开时把待上传的改动立即推一次，别让最后几笔只留在本机。 */
function onPageHide() {
  void flushCloudPush()
}

async function load(id: string) {
  // 顶栏的项目选择器读的是全局选中项目，工作台读的是路由里的项目参数；
  // 两边不同源时同屏会显示两个项目名，写稿时容易在错误项目上继续写，这里进场即对齐。
  if (id && projectStore.currentId !== id) projectStore.select(id)
  loading.value = true
  error.value = ''
  try {
    // 工作台需要剧本、镜头、角色、任务、时间线等全套数据，走适配层的聚合读取。
    const snapshot = await workbenchApi.load(id)
    workflow.value = snapshot.workflow
    allOutputs.value = snapshot.outputs
    if (snapshot.outputsError) exportNotice.value = snapshot.outputsError
    // 本地工作区按项目唯一编号读写；旧版曾按项目短码存过一份，读到就顺手迁到编号键下。
    const shortId = String(snapshot.workflow?.project?.id ?? '')
    let saved = loadWorkspace(id)
    if (!saved && shortId && shortId !== id) {
      const legacy = loadWorkspace(shortId)
      if (legacy) {
        saveWorkspace({ projectId: id, entry: legacy.entry, choice: legacy.choice, content: legacy.content })
        saved = loadWorkspace(id)
      }
    }
    // 进场读对的写入时间，供云端更新判断使用；页面随后自己写回会刷新记录里的时间。
    bootLocalStamp = saved?.updatedAt ?? ''
    entry.value = normalizeEntryKey(saved?.entry)
    entryChoice.value = normalizeChoiceKey(entry.value, saved?.choice)
    content.value = saved?.content ?? {}
    versions.value = mergeVersions(loadVersions(id), readCloudVersions(content.value))
    clearLegacyKeys()
    // 始终读一次云端：本地为空时用来恢复内容，本地有内容时只为拿到云端版本号，
    // 否则第一次推送会带着 null 基准，直接把别人写的内容盖掉。
    cloudReady = hydrateCloud(id)
    void cloudReady
    const states = (workflow.value.episodeStates ?? []) as Row[]
    const focus = states.find((row) => !/已交付|已完成/.test(String(row.status))) ?? states[0]
    const total = Math.max(1, plannedEpisodes.value.length || Number(workflow.value.project?.episodes ?? 0))
    const fromQuery = Number(route.query.ep)
    ep.value = fromQuery && fromQuery <= total ? fromQuery : Number(focus?.no ?? 1)
    selectFirstShot()
    const firstCast = characters.value[0]
    selectedCastId.value = firstCast ? String(firstCast.id) : ''
    const firstScene = locations.value[0]
    selectedSceneId.value = firstScene ? String(firstScene.id) : ''
    void loadBaselines()
    void loadTaskRows(id)
    // 带阶段参数直链打开时不会触发阶段切换的 watcher，
    // 这里按当前阶段补一次聚合读取，否则视频、配音、剪辑三页都是空的且没有提示。
    if (stage.value === 'video') void loadVideoStage()
    if (stage.value === 'voice') void loadVoiceStage()
    // 剪辑与交付同读一份出片前置：交付页的校验清单要靠它标阻断项。
    if (stage.value === 'cut' || stage.value === 'delivery') void loadCutStage()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '未知错误'
  } finally {
    loading.value = false
  }
}

watch(
  () => route.query.project,
  () => {
    const id = String(route.query.project ?? projectStore.currentId)
    if (id) void load(id)
  },
)
watch(
  () => route.query.stage,
  (value) => {
    const next = stageFromQuery(value)
    if (next === stage.value) return
    lastSteps.value[stage.value] = step.value
    stage.value = next
    if (next === 'video') void loadVideoStage()
    if (next === 'voice') void loadVoiceStage()
    if (next === 'cut' || next === 'delivery') void loadCutStage()
    step.value = lastSteps.value[next] ?? stageOf(next).steps[0].key
  },
)
watch(
  () => route.query.step,
  (value) => {
    const next = typeof value === 'string' ? value : ''
    if (next && activeStage.value.steps.some((item) => item.key === next)) step.value = next
  },
)
watch(ep, () => {
  selectFirstShot()
  // 换集后上一批的逐镜结论不再适用，先清掉再取新集。
  videoBatch.value = null
  videoPilot.value = null
  void pullEpisodeScript(ep.value)
  void loadVideoStage()
  void loadVoiceStage()
  void loadCutStage()
  // 换集只改集号：地址里的阶段与步骤取当前值，否则会把刚跳过去的页面覆盖回旧步骤。
  void router.replace({ query: { ...route.query, stage: stage.value, step: step.value, ep: String(ep.value) } })
})

/** 集列表就绪后补一次云端正文回填：本地没有正文的旧项目由此接上云端内容。 */
watch(episodeRows, () => void pullEpisodeScript(ep.value))

onMounted(() => {
  window.addEventListener('keydown', onWorkspaceKeydown)
  window.addEventListener('beforeunload', onBeforeUnload)
  window.addEventListener('pagehide', onPageHide)
  document.addEventListener('visibilitychange', onPageHide)
  const id = String(route.query.project ?? projectStore.currentId)
  if (!projectStore.projects.length) void projectStore.load()
  void load(id)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onWorkspaceKeydown)
  window.removeEventListener('beforeunload', onBeforeUnload)
  window.removeEventListener('pagehide', onPageHide)
  document.removeEventListener('visibilitychange', onPageHide)
  // 停手还没来得及推的那一份，离开时补一次，别把最后几笔改动留在本机。
  void flushCloudPush()
})
</script>

<style scoped>
.create-page {
  display: flex; flex-direction: column; height: calc(100vh - var(--topbar-h));
  min-height: 0; overflow: hidden; background: var(--ds-bg);
}
.create-body {
  position: relative; flex: 1; min-height: 0;
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr) 320px;
  grid-template-rows: auto minmax(0, 1fr) 32px;
}
.create-body.is-script { grid-template-columns: 264px minmax(0, 1fr) 320px; }
/* 助手收起时右列只留一条 44 像素的操作条，画布列自动吃掉这部分宽度。 */
.create-body.is-assistant-closed { grid-template-columns: 200px minmax(0, 1fr) 44px; }
.create-body.is-script.is-assistant-closed { grid-template-columns: 264px minmax(0, 1fr) 44px; }
.create-body.is-story-mode.is-assistant-closed { grid-template-columns: minmax(0, 1fr) 44px; }
.assistant-rail { grid-column: 3; grid-row: 2; display: flex; justify-content: center; padding-top: 12px; background: var(--ds-surface-1); border-left: 1px solid var(--ds-border); }
.create-body.is-story-mode .assistant-rail { grid-column: 2; grid-row: 3; }
.assistant-rail-btn { align-self: flex-start; width: 26px; padding: 12px 0; font-size: 11.5px; color: var(--ds-text-secondary); letter-spacing: 2px; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; writing-mode: vertical-rl; }
.assistant-rail-btn:hover { color: var(--ds-text-primary); border-color: var(--ds-interactive-line); }
/* 故事创作的三栏：六区导航收为顶部横条，左七项目录、中央编辑、右侧助手。 */
.create-body.is-story-mode { grid-template-columns: minmax(0, 1fr) 320px; grid-template-rows: auto auto minmax(0, 1fr) 32px; }
.create-body.is-story-mode .work-nav { display: block; grid-column: 1 / -1; grid-row: 2; }
.create-body.is-story-mode .canvas-area { grid-column: 1; grid-row: 3; }
.create-body.is-story-mode .stage-assistant,
.create-body.is-story-mode .resource-panel { grid-column: 2; grid-row: 3; }
.create-body.is-story-mode .stage-status { grid-column: 1 / -1; grid-row: 4; }
.create-body.is-story-mode :deep(.script-flow-nav) { flex-direction: row; align-items: center; gap: 10px; height: auto; padding: 5px 10px; border-right: 0; border-bottom: 1px solid var(--ds-border); }
.create-body.is-story-mode :deep(.sf-head),
.create-body.is-story-mode :deep(.sf-progress),
.create-body.is-story-mode :deep(.sf-foot) { display: none; }
.create-body.is-story-mode :deep(.sf-flow-scroll) { flex: 1; min-height: 0; margin: 0; padding: 0; overflow-x: auto; overflow-y: hidden; }
.create-body.is-story-mode :deep(.sf-flow-main) { flex-direction: row; gap: 4px; }
.create-body.is-story-mode :deep(.sf-flow-main > li) { flex: 1; min-width: 120px; }
.create-body.is-story-mode :deep(.sf-step-btn) { grid-template-columns: auto minmax(0, 1fr) auto; padding: 4px 8px; }
.create-body.is-story-mode :deep(.sf-text small) { display: none; }
.work-topbar { grid-column: 1 / -1; grid-row: 1; }
.work-nav { grid-column: 1; grid-row: 2; }
.stage-assistant, .resource-panel { grid-column: 3; grid-row: 2; }
.stage-status { grid-column: 1 / -1; grid-row: 3; }
.stage-status {
  display: flex; align-items: center; gap: 7px;
  min-width: 0; padding: 0 12px;
  font-size: 11px; color: var(--ds-text-muted);
  background: var(--ds-surface-1);
  border-top: 1px solid var(--ds-border);
  white-space: nowrap; overflow: hidden;
}
.stage-status .ss-state { display: inline-flex; align-items: center; gap: 4px; flex: none; }
.stage-status .ss-state i { width: 5px; height: 5px; border-radius: 50%; background: var(--ds-success); }
.stage-status .ss-state.is-dirty i { background: var(--ds-warning); }
.stage-status .ss-state.is-dirty { color: var(--ds-warning); }
.stage-status .ss-sep { color: var(--ds-border-strong); }
.stage-status .ss-cloud {
  flex: none; padding: 0; font: inherit; font-size: 10.5px; color: var(--ds-text-muted);
  background: none; border: 0; cursor: pointer; text-align: left;
}
.stage-status .ss-cloud:hover { color: var(--ds-text-secondary); text-decoration: underline; text-underline-offset: 2px; }
.stage-status .ss-cloud:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; border-radius: 3px; }
.stage-status .ss-cloud.is-synced { color: var(--ds-text-secondary); }
.stage-status .ss-cloud.is-syncing { color: var(--ds-interactive); }
.stage-status .ss-cloud.is-failed,
.stage-status .ss-cloud.is-conflict,
.stage-status .ss-cloud.is-newer { color: var(--ds-warning); }
.stage-status .ss-cloud-auto {
  flex: none; display: inline-flex; align-items: center; gap: 4px;
  margin-left: 4px; padding: 1px 8px; font: inherit; font-size: 10px; line-height: 16px;
  color: var(--ds-text-muted); background: none; border: 1px solid var(--ds-border);
  border-radius: 999px; cursor: pointer;
}
.stage-status .ss-cloud-auto:hover { color: var(--ds-text-secondary); }
.stage-status .ss-cloud-auto:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; }
.stage-status .ss-cloud-auto .ss-auto-dot {
  width: 6px; height: 6px; border-radius: 50%; background: var(--ds-text-muted);
}
.stage-status .ss-cloud-auto.is-on { color: var(--ds-warning); border-color: var(--ds-warning); }
.stage-status .ss-cloud-auto.is-on .ss-auto-dot { background: var(--ds-warning); }
.stage-status .ss-muted { color: var(--ds-text-muted); }
.stage-status .ss-selection { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--ds-text-secondary); }
.stage-status .ss-spacer { flex: 1; }
.stage-status .ss-ai {
  display: inline-flex; align-items: center; gap: 4px; flex: none;
  padding: 2px 6px; cursor: pointer;
  font-size: 10.5px; color: var(--ds-success);
  background: transparent; border: 0; border-radius: 4px;
}
.stage-status .ss-ai:hover { background: var(--ds-surface-2); }
.stage-status .ss-ai i { width: 5px; height: 5px; border-radius: 50%; background: var(--ds-success); }
.stage-status .ss-hint { flex: none; padding-left: 8px; border-left: 1px solid var(--ds-border); color: var(--ds-text-muted); }
.canvas-area {
  grid-column: 2; grid-row: 2;
  display: flex; flex-direction: column; min-width: 0; min-height: 0;
  background: var(--ds-bg);
}
.canvas-scroll { flex: 1; min-height: 0; overflow: auto; padding: var(--space-3) var(--space-3) var(--space-4); }
.canvas-loading { margin: var(--space-3) 0; font-size: 12.5px; color: var(--ds-text-muted); }
.impact-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  margin-bottom: var(--space-2);
  padding: 8px 10px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--ds-text-secondary);
  background: var(--ds-warning-soft, var(--ds-surface-2));
  border: 1px solid var(--ds-warning, var(--ds-border));
  border-radius: var(--radius-m);
}
.impact-banner b { margin-right: 6px; color: var(--ds-text-primary); }
.impact-banner-actions { display: flex; gap: 6px; }
.impact-banner-actions button {
  height: 24px;
  padding: 0 10px;
  font-size: 10px;
  color: var(--ds-text-secondary);
  cursor: pointer;
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border);
  border-radius: 5px;
}
.impact-banner-actions button.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; }
.draft-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  margin-bottom: var(--space-2);
  padding: 8px 10px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--ds-text-secondary);
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-left: 3px solid var(--ds-interactive);
  border-radius: var(--radius-m);
}
.draft-banner b { margin-right: 6px; color: var(--ds-text-primary); }
.draft-banner .btn.primary:disabled { cursor: not-allowed; }
/* 草稿提示落在画布列内，只挤压正文，不再压住左侧流程导航的最后两项。 */
.canvas-area > .draft-banner { flex: none; margin: var(--space-2) var(--space-3) 0; }
.canvas-area :deep(.edit-timeline) { height: 176px; border-top: 1px solid var(--ds-border); }
.canvas-area :deep(.edit-timeline.is-collapsed) { height: 44px; }
.panel-backdrop { display: none; }

.preview-mask {
  position: fixed; inset: 0; z-index: 50; display: grid; place-items: center;
  padding: var(--space-3); background: var(--ds-overlay); backdrop-filter: blur(3px);
}
.preview-frame {
  display: flex; flex-direction: column; gap: 8px; width: min(340px, 86vw); margin: 0;
  padding: var(--space-2); background: var(--ds-surface-1);
  border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: var(--shadow-3);
}
.preview-frame header { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ds-text-secondary); }
.preview-frame header button {
  width: 22px; height: 22px; cursor: pointer; color: var(--ds-text-muted);
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.preview-stage {
  display: flex; flex-direction: column; justify-content: flex-end; gap: 8px;
  padding: 14px; border-radius: var(--radius-m); border: 1px solid var(--ds-border);
  background: linear-gradient(160deg, #1a2029, #0d1016);
}
.preview-line { margin: 0; font-size: 14px; line-height: 1.7; color: var(--ds-text-primary); }
.preview-tag { font-family: var(--mono); font-size: 10.5px; color: var(--ds-interactive); }
.preview-frame footer { display: flex; justify-content: space-between; font-size: 11px; color: var(--ds-text-muted); }

.preview-fade-enter-active, .preview-fade-leave-active { transition: opacity var(--motion-fast) var(--ease-out); }
.preview-fade-enter-from, .preview-fade-leave-to { opacity: 0; }

.guard-mask {
  position: fixed; inset: 0; z-index: 140; display: grid; place-items: center;
  padding: var(--space-3); background: rgba(9, 13, 20, 0.3); backdrop-filter: blur(1px);
}
.guard {
  display: flex; flex-direction: column; gap: 10px; width: min(420px, 88vw);
  padding: 14px 16px; background: var(--ds-surface-1);
  border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: var(--shadow-3);
}
.guard header b { font-size: 13.5px; color: var(--ds-text-primary); }
.guard p { margin: 0; font-size: 11.5px; line-height: 1.65; color: var(--ds-text-muted); }
.guard footer { display: flex; justify-content: flex-end; gap: 7px; }
.guard-btn {
  height: 28px; padding: 0 11px; font-size: 11px; color: var(--ds-text-secondary); cursor: pointer;
  background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.guard-btn.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }

@media (max-width: 1100px) {
  .create-body,
  .create-body.is-script {
    grid-template-columns: 176px minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) 28px;
  }
  /* 剧本十步在中等宽度改为整行横向，避免 176 像素窄栏把中文竖排。 */
  .create-body.is-script {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto minmax(0, 1fr) 28px;
  }
  .create-body.is-script .work-nav { grid-column: 1; grid-row: 2; }
  .create-body.is-script .canvas-area { grid-column: 1; grid-row: 3; }
  .create-body.is-script .stage-status { grid-column: 1; grid-row: 4; }
  .work-topbar { grid-column: 1 / -1; grid-row: 1; }
  .work-nav { grid-column: 1; grid-row: 2; }
  .canvas-area { grid-column: 2; grid-row: 2; }
  .stage-status { grid-column: 1 / -1; grid-row: 3; }
  .stage-status .ss-selection, .stage-status .ss-hint { display: none; }
  .stage-status .ss-ai { display: none; }
  .panel-backdrop { display: block; position: absolute; inset: 0; z-index: 19; background: var(--ds-overlay); }
  .create-body.is-story-mode {
    grid-template-columns: minmax(0, 1fr) 320px;
    grid-template-rows: auto auto minmax(0, 1fr) 28px;
  }
  .create-body.is-story-mode .work-nav { grid-column: 1 / -1; grid-row: 2; }
  .create-body.is-story-mode .canvas-area { grid-column: 1; grid-row: 3; }
  .create-body.is-story-mode .stage-assistant { grid-column: 2; grid-row: 3; }
  .create-body.is-story-mode .stage-status { grid-column: 1 / -1; grid-row: 4; }
}

@media (max-width: 860px) {
  .create-body,
  .create-body.is-script {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto minmax(0, 1fr) 28px;
  }
  .work-topbar { grid-column: 1; grid-row: 1; }
  .work-nav { grid-column: 1; grid-row: 2; }
  .canvas-area { grid-column: 1; grid-row: 3; }
  .stage-status { grid-column: 1; grid-row: 4; }
  .stage-status .ss-stage,
  .stage-status .ss-step,
  .stage-status .ss-muted,
  .stage-status .ss-sep,
  .stage-status .ss-selection,
  .stage-status .ss-hint { display: none; }
  .stage-status .ss-cloud { max-width: 42vw; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .canvas-area :deep(.edit-timeline) { height: 156px; }
  .create-body.is-story-mode {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto minmax(0, 1fr) 28px;
  }
  .create-body.is-story-mode .work-nav { grid-column: 1; grid-row: 2; }
  .create-body.is-story-mode .canvas-area { grid-column: 1; grid-row: 3; }
  .create-body.is-story-mode .stage-status { grid-column: 1; grid-row: 4; }
}

@media (max-width: 720px) {
  .canvas-scroll { padding: var(--space-1) var(--space-1) var(--space-2); }
  .canvas-area :deep(.edit-timeline) { height: 148px; }
}
</style>

