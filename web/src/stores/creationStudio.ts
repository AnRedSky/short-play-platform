/**
 * 剧本创作工作台的页面状态：一份创作文档、当前模块、当前集与场、智能候选、抽屉开关。
 * 文档改动即标脏，三十秒自动保存由页面定时器触发；业务判断全部调用领域层。
 */
import { computed, reactive, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import type { Candidate, EntryKey, EpisodePlan, LogEntry, ModuleKey, ReviewRecord, Scene, StudioDoc } from '../domain/creation/types'
import { ENTRIES, MODULE_LABEL } from '../domain/creation/types'
import {
  buildReview,
  episodeReview,
  finalizeGate,
  nextActions,
  overallPercent,
  pendingItems,
  scenesOfEpisode,
  seriesReview,
  stageProgress,
} from '../domain/creation/progress'
import { studioApi } from '../services/creation/studio'
import { candidateForSkill, initialCandidates, type CandidateContext } from '../mock/creationCandidates'

export const AI_SKILLS = [
  '创作引导',
  '创意拓展',
  '故事构建',
  '人物创作',
  '剧情创作',
  '分集创作',
  '剧本创作',
  '剧本分析',
  '连续性检查',
  '变更影响分析',
] as const

export type AiSkill = (typeof AI_SKILLS)[number]

function nowText(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

function clockText(): string {
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
}

let logSeq = 0
let suspendWatch = false
function logId(): string {
  logSeq += 1
  return `LG-${String(Date.now()).slice(-6)}${logSeq}`
}

export const useCreationStudioStore = defineStore('creationStudio', () => {
  const doc = ref<StudioDoc>(studioApi.load())
  const moduleKey = ref<ModuleKey>('task')
  const episodeNo = ref(3)
  const sceneId = ref('E03-S02')
  const skill = ref<AiSkill>('分集创作')
  const prompt = ref('')

  const dirty = ref(false)
  const saving = ref(false)
  const savedAt = ref('10:12')
  const autoSavedAt = ref('09:52')
  const autoSeconds = ref(30)

  const candidates = ref<Candidate[]>(initialCandidates())
  const aiOpen = ref(true)
  const drawers = reactive({ entry: false, progress: false, version: false, review: false, finalize: false })
  const reviewScope = ref<'episode' | 'series'>('episode')
  const reviewEpisode = ref(3)

  const stages = computed(() => stageProgress(doc.value))
  const overall = computed(() => overallPercent(doc.value))
  const currentStage = computed(() => stages.value.find((stage) => stage.percent < 100) ?? stages.value[stages.value.length - 1])
  const pending = computed(() => pendingItems(doc.value))
  const nextSteps = computed(() => nextActions(doc.value))
  const gate = computed(() => finalizeGate(doc.value))
  const series = computed(() => seriesReview(doc.value))
  const versions = computed(() => doc.value.versions)
  const currentVersion = computed(() => doc.value.versions.find((version) => version.current) ?? doc.value.versions[0])
  const activeEpisode = computed<EpisodePlan | undefined>(() => doc.value.episodes.find((episode) => episode.no === episodeNo.value))
  const activeScenes = computed(() => scenesOfEpisode(doc.value, episodeNo.value))
  const activeScene = computed<Scene | undefined>(
    () => doc.value.scenes.find((scene) => scene.id === sceneId.value) ?? activeScenes.value[0],
  )
  const castNames = computed(() => doc.value.cast.map((member) => member.name))

  function modulePercent(key: ModuleKey): number {
    if (key === 'task') return overall.value
    if (key === 'manage') return 100
    return stages.value.find((stage) => stage.module === key)?.percent ?? 0
  }

  function moduleNote(key: ModuleKey): string {
    if (key === 'task') return `${pending.value.length} 项待完成`
    if (key === 'manage') return `${doc.value.versions.length} 个版本 · ${doc.value.logs.length} 条记录`
    return stages.value.find((stage) => stage.module === key)?.note ?? ''
  }

  function touch() {
    dirty.value = true
    autoSeconds.value = 30
  }

  function addLog(kind: LogEntry['kind'], target: string, summary: string, actor = '林知远') {
    doc.value.logs.unshift({ id: logId(), at: nowText(), kind, actor, target, summary })
    if (doc.value.logs.length > 60) doc.value.logs.length = 60
  }

  async function save(kind: 'manual' | 'auto' = 'manual') {
    saving.value = true
    suspendWatch = true
    await studioApi.save(doc.value)
    saving.value = false
    dirty.value = false
    const time = clockText()
    if (kind === 'manual') {
      savedAt.value = time
      addLog('编辑', doc.value.work.title, '手动保存当前创作内容。')
    } else {
      autoSavedAt.value = time
      savedAt.value = time
    }
    doc.value.work.updatedAt = nowText()
    suspendWatch = false
  }

  function autoSave() {
    autoSeconds.value = 30
    if (!dirty.value || saving.value) return
    void save('auto')
  }

  function tickAuto() {
    autoSeconds.value = autoSeconds.value > 0 ? autoSeconds.value - 1 : 30
  }

  async function createVersion(note: string) {
    const id = `VR-${String(Date.now()).slice(-6)}`
    for (const version of doc.value.versions) version.current = false
    doc.value.versions.unshift({
      id,
      label: note || '手动保存版本',
      at: nowText(),
      by: '林知远',
      kind: '手动保存',
      note: note || '手动保存版本。',
      size: `${Math.max(1, Math.round(JSON.stringify(doc.value).length / 1024))} 千字节`,
      current: true,
      snapshot: studioApi.snapshot(doc.value),
    })
    if (doc.value.versions.length > 12) doc.value.versions.length = 12
    addLog('版本', note || '手动版本', `创建版本 ${id}。`)
    await save('manual')
    return id
  }

  async function restoreVersion(id: string): Promise<boolean> {
    const version = doc.value.versions.find((item) => item.id === id)
    if (!version?.snapshot) return false
    doc.value = studioApi.restore(doc.value, version.snapshot)
    addLog('恢复', version.label, `从版本 ${version.id} 恢复内容，工作身份与版本台账保留。`)
    dirty.value = true
    await save('auto')
    return true
  }

  function setEntry(key: EntryKey): boolean {
    const def = ENTRIES.find((entry) => entry.key === key)
    if (!def || doc.value.work.entry === key) return false
    doc.value.work.entry = key
    doc.value.work.entryLabel = def.label
    addLog('编辑', '创作入口', `创作入口切换为「${def.label}」，已有内容保留。`)
    touch()
    return true
  }

  function updateTitle(title: string) {
    const next = title.trim()
    if (!next || next === doc.value.work.title) return
    doc.value.work.title = next
    addLog('编辑', '作品名称', `作品名称改为《${next}》。`)
    touch()
  }

  function selectModule(key: ModuleKey) {
    moduleKey.value = key
    if (key === 'script' && !activeScene.value) {
      selectEpisode(episodeNo.value || 1)
    }
  }

  function selectEpisode(no: number) {
    episodeNo.value = no
    const first = scenesOfEpisode(doc.value, no)[0]
    sceneId.value = first?.id ?? ''
    if (keyNeedsEpisode()) reviewEpisode.value = no
  }

  function keyNeedsEpisode(): boolean {
    return moduleKey.value === 'script' || moduleKey.value === 'review' || moduleKey.value === 'state'
  }

  function selectScene(id: string) {
    sceneId.value = id
    const scene = doc.value.scenes.find((item) => item.id === id)
    if (scene) episodeNo.value = scene.ep
  }

  function createScene() {
    const ep = episodeNo.value
    const no = Math.max(0, ...scenesOfEpisode(doc.value, ep).map((scene) => scene.no)) + 1
    const scene: Scene = {
      id: `E${String(ep).padStart(2, '0')}-S${String(no).padStart(2, '0')}`,
      ep,
      no,
      slug: '新场次',
      location: '待设定',
      time: '日 / 内 / 待设定',
      cast: [],
      states: [],
      action: '',
      lines: [],
      transition: '',
      ending: '',
      status: '草稿',
      duration: 30,
    }
    doc.value.scenes.push(scene)
    sceneId.value = scene.id
    addLog('编辑', `第 ${ep} 集`, `新增第 ${no} 场，等待填写场景与对白。`)
    touch()
  }

  function addLine(sceneIdValue: string, who = '顾迟') {
    const scene = doc.value.scenes.find((item) => item.id === sceneIdValue)
    if (!scene) return
    scene.lines.push({ id: `LN-${Date.now().toString().slice(-5)}`, who, line: '', emotion: '平' })
    touch()
  }

  function removeLine(sceneIdValue: string, lineId: string) {
    const scene = doc.value.scenes.find((item) => item.id === sceneIdValue)
    if (!scene) return
    scene.lines = scene.lines.filter((line) => line.id !== lineId)
    touch()
  }

  function toggleCast(sceneIdValue: string, name: string) {
    const scene = doc.value.scenes.find((item) => item.id === sceneIdValue)
    if (!scene) return
    scene.cast = scene.cast.includes(name) ? scene.cast.filter((item) => item !== name) : [...scene.cast, name]
    touch()
  }

  function contextForCandidate(): CandidateContext {
    const scene = activeScene.value
    const episode = activeEpisode.value
    return {
      ep: episodeNo.value,
      episodeTitle: episode?.title ?? '',
      sceneId: scene?.id ?? '',
      sceneSlug: scene ? `S${String(scene.no).padStart(2, '0')} ${scene.slug}` : '',
      sceneAction: scene?.action ?? '',
      sellingPoint: doc.value.idea.sellingPoint,
      synopsis: doc.value.story.synopsis,
      risk: doc.value.statuses.find((state) => state.risk)?.risk ?? '',
    }
  }

  function generateCandidate() {
    const next = candidateForSkill(skill.value, contextForCandidate())
    next.ep = episodeNo.value
    next.sceneId = activeScene.value?.id
    const request = prompt.value.trim()
    if (request) {
      next.title = request.length > 26 ? `${request.slice(0, 26)}…` : request
      next.content = `按你的要求：「${request}」\n\n${next.content}`
    }
    candidates.value = [next, ...candidates.value].slice(0, 8)
    prompt.value = ''
    return next
  }

  function regenerateCandidate(id: string) {
    const index = candidates.value.findIndex((item) => item.id === id)
    if (index < 0) return
    const old = candidates.value[index]
    const next = candidateForSkill(old.skill, contextForCandidate())
    next.ep = old.ep ?? episodeNo.value
    next.sceneId = old.sceneId ?? activeScene.value?.id
    candidates.value.splice(index, 1, next)
  }

  function updateCandidate(id: string, content: string) {
    const candidate = candidates.value.find((item) => item.id === id)
    if (!candidate) return
    candidate.content = content
  }

  function rejectCandidate(id: string) {
    const candidate = candidates.value.find((item) => item.id === id)
    if (!candidate) return
    candidate.status = '已驳回'
    addLog('智能生成', candidate.target, `驳回候选「${candidate.title}」，正式内容未改动。`, '智能编剧助手')
  }

  function applyCandidate(id: string): boolean {
    if (doc.value.work.locked) return false
    const candidate = candidates.value.find((item) => item.id === id)
    if (!candidate || candidate.status !== '待处理') return false

    const value = candidate.applyValue ?? candidate.content
    switch (candidate.applyField) {
      case 'episode.cliffhanger': {
        const episode = doc.value.episodes.find((item) => item.no === (candidate.ep ?? episodeNo.value))
        if (episode) episode.cliffhanger = value
        break
      }
      case 'scene.action': {
        const scene = doc.value.scenes.find((item) => item.id === candidate.sceneId) ?? activeScene.value
        if (scene) scene.action = value
        break
      }
      case 'idea.sellingPoint':
        doc.value.idea.sellingPoint = value
        break
      case 'story.synopsis':
        doc.value.story.synopsis = value
        break
      default:
        break
    }

    candidate.status = '已采纳'
    doc.value.aiRecords.unshift({
      id: `AI-${String(Date.now()).slice(-5)}`,
      at: nowText(),
      skill: candidate.skill,
      prompt: candidate.title,
      target: candidate.target,
      adopted: true,
      summary: candidate.suggestion,
    })
    addLog('智能生成', candidate.target, `采纳候选「${candidate.title}」并写入正式内容。`, '智能编剧助手')
    touch()
    return true
  }

  function runReview(scope: 'episode' | 'series') {
    const record: ReviewRecord = buildReview(doc.value, scope, scope === 'episode' ? reviewEpisode.value : undefined)
    const index = doc.value.reviews.findIndex(
      (item) => item.scope === scope && (scope === 'series' || item.ep === reviewEpisode.value),
    )
    if (index >= 0) doc.value.reviews.splice(index, 1, record)
    else doc.value.reviews.push(record)
    addLog(
      '审核',
      scope === 'series' ? '全剧' : `第 ${reviewEpisode.value} 集`,
      `${scope === 'series' ? '全剧' : '单集'}审核完成，综合 ${record.score} 分，${record.issues.length} 项意见。`,
      '审核助手',
    )
    touch()
    return record
  }

  async function finalizeScript(): Promise<boolean> {
    if (!gate.value.ready) return false
    doc.value.work.locked = true
    doc.value.work.handoff = '待交接'
    const id = `VR-${String(Date.now()).slice(-6)}`
    for (const version of doc.value.versions) version.current = false
    doc.value.versions.unshift({
      id,
      label: '正式剧本版本',
      at: nowText(),
      by: '林知远',
      kind: '定稿锁定',
      note: '全剧审核通过，锁定为正式剧本版本，进入生产需求提取。',
      size: `${Math.max(1, Math.round(JSON.stringify(doc.value).length / 1024))} 千字节`,
      current: true,
      snapshot: studioApi.snapshot(doc.value),
    })
    addLog('版本', '正式剧本版本', '定稿锁定，版本进入只读状态。')
    await save('manual')
    return true
  }

  async function handoff() {
    if (!doc.value.work.locked) return
    doc.value.work.handoff = '已交接'
    addLog('版本', '生产交接', '正式剧本与生产需求已交接至素材资产生产工作台。')
    await save('manual')
  }

  function updateEpisode(no: number, patch: Partial<EpisodePlan>) {
    const episode = doc.value.episodes.find((item) => item.no === no)
    if (!episode) return
    Object.assign(episode, patch)
    touch()
  }

  function addEpisode() {
    const no = Math.max(0, ...doc.value.episodes.map((item) => item.no)) + 1
    doc.value.episodes.push({
      no,
      title: `第 ${no} 集`,
      goal: '',
      conflict: '',
      events: [],
      change: '',
      cliffhanger: '',
      hookType: '待设定',
      status: '未开始',
    })
    doc.value.work.episodeCount = no
    episodeNo.value = no
    addLog('编辑', `第 ${no} 集`, '新增分集，等待填写剧情目标。')
    touch()
  }

  function resolveState(id: string) {
    const state = doc.value.statuses.find((item) => item.id === id)
    if (!state?.risk) return
    addLog('编辑', `第 ${state.ep} 集 ${state.scene}`, `标记「${state.target}」状态冲突已解决：${state.risk}`)
    delete state.risk
    touch()
  }

  function addState() {
    const ep = episodeNo.value
    doc.value.statuses.push({
      id: `ST-${String(Date.now()).slice(-4)}`,
      target: '待设定',
      targetType: '人物',
      change: '新状态',
      from: '',
      to: '',
      ep,
      scene: activeScene.value ? `S${String(activeScene.value.no).padStart(2, '0')} ${activeScene.value.slug}` : '待关联场次',
      note: '',
    })
    addLog('编辑', `第 ${ep} 集`, '新增剧情状态，等待关联集次与场次。')
    touch()
  }

  function applyNextStep(module: ModuleKey, key: string) {
    selectModule(module)
    if (key === 'fix-review' || key === 'fix-state') {
      reviewEpisode.value = episodeNo.value
    }
  }

  async function resetAll() {
    doc.value = studioApi.reset()
    moduleKey.value = 'task'
    episodeNo.value = 3
    sceneId.value = 'E03-S02'
    candidates.value = initialCandidates()
    dirty.value = false
    await save('auto')
  }

  watch(
    doc,
    () => {
      if (!suspendWatch) touch()
    },
    { deep: true, flush: 'sync' },
  )

  return {
    doc,
    moduleKey,
    episodeNo,
    sceneId,
    skill,
    prompt,
    dirty,
    saving,
    savedAt,
    autoSavedAt,
    autoSeconds,
    candidates,
    aiOpen,
    drawers,
    reviewScope,
    reviewEpisode,
    stages,
    overall,
    currentStage,
    pending,
    nextSteps,
    gate,
    series,
    versions,
    currentVersion,
    activeEpisode,
    activeScenes,
    activeScene,
    castNames,
    modulePercent,
    moduleNote,
    moduleLabel: (key: ModuleKey) => MODULE_LABEL[key],
    episodeReview: (ep: number) => episodeReview(doc.value, ep),
    selectModule,
    selectEpisode,
    selectScene,
    createScene,
    addLine,
    removeLine,
    toggleCast,
    generateCandidate,
    regenerateCandidate,
    updateCandidate,
    rejectCandidate,
    applyCandidate,
    runReview,
    finalizeScript,
    handoff,
    updateEpisode,
    addEpisode,
    addState,
    resolveState,
    updateTitle,
    applyNextStep,
    setEntry,
    createVersion,
    restoreVersion,
    resetAll,
    save,
    autoSave,
    tickAuto,
    contextForCandidate,
  }
})

export type CreationStudioStore = ReturnType<typeof useCreationStudioStore>
