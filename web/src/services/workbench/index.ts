/**
 * S4·WSP-02：创作工作台接口适配层。
 *
 * 工作台页面只认这一层：读用它、写也用它，不再各自去拼服务端入口。
 * 三件事在这里统一：
 * 1. 聚合读取 —— 项目汇总与成片台账一次取回，页面不再分别发起；
 * 2. 写操作封装 —— 剧本、素材、出片三类写动作固定入口，载荷细节不外泄；
 * 3. 错误口径 —— 同一个失败码在提示条、阶段面板、弹窗里说同一句话，并给出可做的事，
 *    对网络抖动这类临时失败自动重试一次，重试仍失败才交给页面。
 */
import type { Row } from '../types.ts'
import { ApiError } from '../../api'
import { errorCode } from '../../api/errors'
import { projectApi } from '../projects'
import { creationApi } from '../creation'
import { postApi } from '../post'
import { audioApi, audioPlaybackApi } from '../audio'
import { videoApi } from '../video'

/** 可自动重试一次的失败码：服务端瞬时状态，重发一次通常就过去了。 */
const RETRYABLE_CODES = new Set(['STATE_CONFLICT', 'PROVIDER_UNAVAILABLE', 'TIMEOUT'])

/** 失败码对应的「下一步去哪儿」，与后端的错误说明拼成一句可直接照做的话。 */
const NEXT_STEP: Record<string, string> = {
  TIMELINE_NOT_FROZEN: '剪辑与合成：先冻结这一集的时间线，再回来导出',
  TIMELINE_SUPERSEDED: '剪辑与合成：改用最新一版时间线',
  TIMELINE_CHECKSUM_MISMATCH: '剪辑与合成：重建时间线索引后重新冻结',
  TIMELINE_NO_CLIP: '镜头清单：先给该镜选中一个已生成的产物',
  TIMELINE_SOURCE_STALE: '剧本或分镜已改：先在剪辑阶段重建片段索引',
  MEDIA_RENDER_FAILED: '剪辑与合成：核对片段素材是否可播放，或调小画幅后重试',
  OUTPUT_ALREADY_EXISTS: '预览与导出：该集这一版时间线已出过片，需要重出先出新版本',
  ASSET_FILE_MISSING: '素材库：该素材文件已不在存储里，重新上传或重新生成',
  SCRIPT_BLOCK_CONFLICT: '分集剧本：按提示的段号手工合并后再保存',
  SCRIPT_VERSION_LOCKED: '剧本审核：该版本已有结论，改用新版本继续改',
  SCRIPT_PENDING_ITEMS: '剧本审核：先处理待处理项清单里的三类问题',
  PROVIDER_NOT_CONFIGURED: '模型资源：登记供应商并完成连通性验证',
  PROVIDER_NOT_VERIFIED: '模型资源：对该供应商执行一次连通性验证',
  PROVIDER_DISABLED: '模型资源：重新启用该供应商',
  MODEL_NOT_REGISTERED: '模型资源：在该供应商下登记要用的模型',
  MODEL_NOT_ROUTABLE: '模型资源：把可用模型配成该能力的主模型',
  CAPABILITY_NOT_INTEGRATED: '模型资源：该能力尚未接入，先换用已接入的能力',
  DEMO_ARTIFACT_FORBIDDEN: '模型资源：改用企业已登记的供应商与模型',
}

export interface WorkbenchError {
  /** 后端失败码；网络层失败为空串。 */
  code: string
  /** 给人看的一句话，已含下一步。 */
  message: string
  /** 后端原文，便于对照日志；与 message 相同时为空串。 */
  raw: string
  /** 重发一次是否可能成功。 */
  retryable: boolean
}

function isRetryable(error: unknown): boolean {
  if (error instanceof ApiError) {
    if (error.status >= 500) return true
    return RETRYABLE_CODES.has(error.code ?? '')
  }
  // 不是接口回执的失败（断网、请求被中止）按临时故障处理，允许重试一次。
  return true
}

/** 把任意异常整理成页面直接可用的失败描述，不在页面里另写一套话术。 */
export function describeWorkbenchError(error: unknown): WorkbenchError {
  const code = errorCode(error)
  const raw = error instanceof Error ? error.message : String(error ?? '')
  const step = NEXT_STEP[code]
  const base = raw || '操作失败，请稍后重试'
  const message = step && !base.includes(step) ? `${base}。下一步：${step}` : base
  return { code, message, raw: message === base ? '' : base, retryable: isRetryable(error) }
}

/** 提交前门禁的逐条原因：后端一次给全，页面照原话列出，不压成一句笼统提示。 */
export function gateFailureReasons(error: unknown): string[] {
  if (!(error instanceof ApiError)) return []
  const details = error.details as { checks?: unknown } | null | undefined
  const checks = Array.isArray(details?.checks) ? details.checks : []
  const reasons: string[] = []
  for (const item of checks) {
    const row = item as { ok?: boolean; message?: string }
    if (row?.ok === false && row.message) reasons.push(String(row.message))
  }
  return reasons
}

export interface RetryOptions {
  /** 额外重试次数，默认 1 次；设为 0 表示不重试。 */
  retries?: number
  /** 每次重试前的等待毫秒数，默认 300。 */
  delayMs?: number
  /** 由调用方决定这次失败值不值得重试。 */
  shouldRetry?: (error: unknown) => boolean
}

/** 只对判定为临时的失败重发，参数校验、权限、状态冲突类错误一律不重试。 */
export async function runWithRetry<T>(run: () => Promise<T>, options: RetryOptions = {}): Promise<T> {
  const retries = options.retries ?? 1
  const delayMs = options.delayMs ?? 300
  const shouldRetry = options.shouldRetry ?? isRetryable
  let attempt = 0
  for (;;) {
    try {
      return await run()
    } catch (error) {
      if (attempt >= retries || !shouldRetry(error)) throw error
      attempt += 1
      if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs))
    }
  }
}

export interface WorkbenchSnapshot {
  project: Row
  workflow: Row
  /** 成片台账取不到时不阻断页面渲染，退化为空清单。 */
  outputs: Row[]
  /** 成片台账的失败说明；为空表示读取正常。 */
  outputsError: string
}

export const workbenchApi = {
  /** 聚合读取：项目汇总与成片台账一次取回，汇总失败才算整体失败。 */
  async load(projectId: string): Promise<WorkbenchSnapshot> {
    const workflow = await runWithRetry(() => projectApi.summary(projectId))
    let outputs: Row[] = []
    let outputsError = ''
    try {
      outputs = await workbenchApi.outputs(projectId)
    } catch (error) {
      outputsError = describeWorkbenchError(error).message
    }
    return { project: (workflow.project ?? {}) as Row, workflow, outputs, outputsError }
  },

  outputs: async (projectId: string): Promise<Row[]> => {
    const page = await postApi.outputs(projectId)
    return page.rows
  },
  /** 封面与宣传图：按集或整剧出图，已生成的档位复用，结果直接进素材库。 */
  generateCovers: (projectId: string, payload: Row) => postApi.generateCovers(projectId, payload),
  covers: async (projectId: string): Promise<Row[]> => {
    const page = await postApi.covers(projectId)
    return page.rows
  },

  // --- 剧本 -------------------------------------------------------------------
  readEpisodeScript: (episodeId: string) => creationApi.readEpisodeScript(episodeId),
  saveEpisodeScript: (episodeId: string, payload: Row) =>
    creationApi.saveEpisodeScript(episodeId, payload),
  createBrief: (payload: Row) => creationApi.createBrief(payload),
  generateCreativePlans: (payload: Row) => creationApi.generateCreativePlans(payload),
  selectCreativePlan: (id: string, project: string) => creationApi.selectCreativePlan(id, project),
  createBlankScript: (payload: Row) => creationApi.createBlankScript(payload),
  reviewScript: (scriptId: string, payload: Row) => creationApi.reviewScript(scriptId, payload),

  // --- 素材 -------------------------------------------------------------------
  createCharacter: (payload: Row) => creationApi.createCharacter(payload),
  deleteCharacter: (id: string) => creationApi.deleteCharacter(id),
  /** 道具台账：分类（道具/服装）、归属人物与外观描述，建完由工作台重取汇总。 */
  createProp: (projectId: string, payload: Row) => creationApi.createProp(projectId, payload),
  /** 场景档案：内外景、布局、光线、色调与陈设一起写，建完由工作台重取汇总。 */
  createScene: (projectId: string, payload: Row) => creationApi.createScene(projectId, payload),
  /** 编辑档案：整份提交，改分类、归属、光线与陈设都走这一处。 */
  updateProp: (id: string, payload: Row) => creationApi.updateProp(id, payload),
  updateScene: (id: string, payload: Row) => creationApi.updateScene(id, payload),

  // --- 视频阶段 ---------------------------------------------------------------
  /** 视频阶段一次读完：分镜版本、逐镜候选、最近任务与失败原因。 */
  videoStage: (projectId: string, episode: number) => videoApi.stage(projectId, episode),
  /** 按镜头提交生成，返回已转成页面行的任务。 */
  submitShotVideo: (projectId: string, payload: { shotId: string; prompt: string; episode: number }) =>
    videoApi.submitForShot(projectId, payload),
  /** 按集批量提交：一集一次说完，逐镜结论由后端给出。 */
  submitEpisodeBatch: (
    projectId: string,
    episode: number,
    options: { shotIds?: string[]; retryFailed?: boolean; maxConcurrency?: number } = {},
  ) => videoApi.submitEpisodeBatch(projectId, episode, options),
  pauseTask: (taskId: string) => videoApi.pause(taskId),
  retryTask: (taskId: string) => videoApi.retry(taskId),
  selectCandidate: (shotId: string, taskId: string) => videoApi.selectCandidate(shotId, taskId),
  /** 小样试跑：先跑少量镜头验证输入与出片质量，再整集提交。 */
  submitPilot: (
    projectId: string,
    episode: number,
    options: { shotLimit?: number; shotIds?: string[] } = {},
  ) => videoApi.submitPilot(projectId, episode, options),
  /** 小样结论：逐镜试跑状态与能否转正式。 */
  pilotReport: (projectId: string, episode: number) => videoApi.pilotReport(projectId, episode),
  /** 批次包：按集导出，交给交付方或留档。 */
  exportBatchPackage: (projectId: string, episode: number, includePilot = false) =>
    videoApi.batchPackage(projectId, episode, includePilot),
  /** 配乐与音效生成：两类能力分开提交，生成后自动进音频台账。 */
  generateAudio: (
    projectId: string,
    payload: {
      kind: '配乐' | '音效'
      prompt: string
      durationSeconds?: number
      options?: Record<string, unknown>
    },
  ) => audioApi.generate(projectId, payload),

  // --- 配音阶段 ---------------------------------------------------------------
  /** 配音阶段一次读完：逐句对白、音色档案、最近合成与字幕校对现状。 */
  voiceStage: (projectId: string, episode: number) => audioApi.voiceStage(projectId, episode),
  /** 逐句重配：按对白引用提交语音合成，产物回写台账后可试听。 */
  resynthesizeDialogue: (
    projectId: string,
    payload: { dialogueRef: string; text: string; voiceProfile?: string; episode: number },
  ) => audioApi.resynthesize(projectId, payload),
  /** 试听取链：后端签发限时地址，播放器不带登录态。 */
  auditionUrl: (assetId: string) => audioPlaybackApi.signedUrl(assetId),
  saveSubtitleLine: (
    trackId: string,
    lineNumber: number,
    payload: { text?: string; startMs?: number; endMs?: number },
  ) => audioApi.updateSubtitleLine(trackId, lineNumber, payload),
  snapshotSubtitle: (trackId: string) => audioApi.snapshotSubtitle(trackId),
  /** 字幕与台词差异：逐句给出新增、删除、改写与一致。 */
  subtitleDiff: (trackId: string) => audioApi.subtitleDiff(trackId),
  /** 一键重生成：按当前台词新建一版，旧版保留。 */
  regenerateSubtitle: (trackId: string) => audioApi.regenerateSubtitle(trackId),
  /** 音频字幕阶段门禁：对白齐备、授权有效、字幕挂轨一次校验。 */
  audioGate: (projectId: string, episode?: number) => audioApi.audioGate(projectId, episode),
  /** 按集口型校验单：最近一条即当前结论，未通过带阻断原因。 */  lipSyncChecks: (projectId: string, episode: number) =>
    audioApi.lipSyncChecks(projectId, episode),
  /** 提交口型校验：字幕版本由后端锁定。 */
  submitLipSync: (projectId: string, episode: number, note = '') =>
    audioApi.submitLipSync(projectId, episode, note),
  /** 登记口型校验结论。 */
  concludeLipSync: (
    checkId: string,
    payload: { passed: boolean; offsetMs?: number; failedShots?: string[]; detail?: string },
  ) => audioApi.concludeLipSync(checkId, payload),

  // --- 剪辑阶段 ---------------------------------------------------------------
  /** 剪辑阶段一次读完：时间线、片段、音频取源与字幕现状。 */
  cutStage: (projectId: string, episode: number) => postApi.cutStage(projectId, episode),
  /** 重建时间线索引：片段数、失效片段与校验和由后端按轨道内容重算。 */
  rebuildTimeline: (timelineRef: string, projectId: string) =>
    postApi.rebuildTimeline(timelineRef, projectId),
  freezeTimeline: (timelineRef: string) => postApi.freezeTimeline(timelineRef),
  /** 音频取源：只在重建或对齐混音后按当前轨道重取，判定与出片一致。 */
  timelineAudio: (timelineRef: string) => postApi.timelineAudio(timelineRef),
  /** 精剪卡：逐段变速、转场与调色，以及按效果时长重排后的时间轴。 */
  timelineFinecut: (timelineRef: string) => postApi.timelineFinecut(timelineRef),
  /** 保存精剪：整轨覆盖，返回重排后的逐段卡与汇总。 */
  saveTimelineFinecut: (timelineRef: string, items: Row[]) =>
    postApi.saveTimelineFinecut(timelineRef, items),

  // --- 出片 -------------------------------------------------------------------
  renderEpisode: (
    projectId: string,
    episode: string,
    payload: { timelineId?: string; width?: number; height?: number; fps?: number; note?: string } = {},
  ) => postApi.renderEpisode(projectId, episode, payload),
  batchOutput: (projectId: string, episodes: string[], note = '') =>
    postApi.outputEpisodes(projectId, episodes, note),
  /** 人工成片：外部剪辑成品走上传登记，来源标记为人工上传，需单独质检。 */
  uploadManualOutput: (projectId: string, episode: string, file: File, note = '') =>
    postApi.uploadManualOutput(projectId, episode, file, note),
  /** 人工成片独立质检：结论直接绑到该条成片，未通过不参与交付。 */
  runManualOutputQuality: (outputId: string, status: 'PASS' | 'FAIL' = 'PASS') =>
    postApi.runManualOutputQuality(outputId, status),
}
