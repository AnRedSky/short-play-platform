import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'
import {
  toAudioAssetBody,
  toAudioAssetRow,
  toSubtitleRow,
  toVoiceProfileBody,
  toVoiceProfileRow,
  type AudioAssetDto,
  type SubtitleDto,
  type VoiceProfileDto,
} from './contract'

export const audioApi = {
  voiceProfiles: async (project: string, limit = 200) => {
    const result = await http.list<VoiceProfileDto>('/voice-profiles', {
      project: projectRef(project),
      limit,
    })
    return { ...result, rows: result.rows.map(toVoiceProfileRow) }
  },
  /** 新建音色档案：后端只收授权依据与到期日，业务编号由后端生成。 */
  createVoiceProfile: async (payload: Record<string, unknown>) => {
    const created = await http.post<VoiceProfileDto>('/voice-profiles', toVoiceProfileBody(payload))
    return toVoiceProfileRow(created)
  },
  updateVoiceProfile: async (code: string, payload: Record<string, unknown>) => {
    const body: Record<string, unknown> = {}
    if (payload.rights !== undefined) body.rights_note = String(payload.rights)
    if (payload.validUntil !== undefined) body.rights_expires_on = String(payload.validUntil)
    if (payload.status !== undefined) body.status = String(payload.status)
    const updated = await http.patch<VoiceProfileDto>(
      `/voice-profiles/${encodeURIComponent(code)}`,
      body,
    )
    return toVoiceProfileRow(updated)
  },
  audioAssets: async (project: string, limit = 200) => {
    const result = await http.list<AudioAssetDto>('/audio-assets', {
      project: projectRef(project),
      limit,
    })
    return { ...result, rows: result.rows.map(toAudioAssetRow) }
  },
  createAudioAsset: async (payload: Record<string, unknown>) => {
    const created = await http.post<AudioAssetDto>('/audio-assets', toAudioAssetBody(payload))
    return toAudioAssetRow(created)
  },
  updateAudioAsset: async (code: string, payload: Record<string, unknown>) => {
    const body: Record<string, unknown> = {}
    if (payload.rights !== undefined) body.rights_note = String(payload.rights)
    if (payload.validUntil !== undefined) body.rights_expires_on = String(payload.validUntil)
    if (payload.status !== undefined) body.status = String(payload.status)
    const updated = await http.patch<AudioAssetDto>(
      `/audio-assets/${encodeURIComponent(code)}`,
      body,
    )
    return toAudioAssetRow(updated)
  },
  subtitles: async (project: string, limit = 40) => {
    const result = await http.list<SubtitleDto>('/subtitles', {
      project: projectRef(project),
      limit,
    })
    return { ...result, rows: result.rows.map(toSubtitleRow) }
  },
  /** 配音阶段聚合：逐句对白、配音档案、最近合成与字幕校对现状一次取回。 */
  voiceStage: (project: string, episode: number) =>
    http.get<Row>(`/projects/${projectRef(project)}/episodes/${episode}/voice-stage`),
  /** 逐句重配：按对白引用提交语音合成，产物回写音频台账后可试听。 */
  resynthesize: async (
    project: string,
    payload: { dialogueRef: string; text: string; voiceProfile?: string; episode?: number },
  ) => {
    const task = await http.post<Row>(`/projects/${projectRef(project)}/generation/tasks`, {
      capability: 'tts',
      prompt: payload.text,
      parameters: {
        dialogue_ref: payload.dialogueRef,
        episode_number: payload.episode ?? 0,
        voice_profile: payload.voiceProfile ?? '',
      },
      model_code: '',
      provider_code: '',
      max_attempts: 3,
    })
    return task
  },
  /** 配乐与音效生成：两类能力各自路由，参数按类别收口，生成后写入音频台账。 */
  generate: (
    project: string,
    payload: {
      kind: '配乐' | '音效'
      prompt: string
      durationSeconds?: number
      options?: Record<string, unknown>
    },
  ) => {
    const parameters: Record<string, unknown> = { ...(payload.options ?? {}) }
    if (payload.durationSeconds) parameters.duration_seconds = payload.durationSeconds
    return http.post<Row>(`/projects/${projectRef(project)}/audio-generations`, {
      kind: payload.kind,
      prompt: payload.prompt,
      parameters,
      model_code: '',
      provider_code: '',
      max_attempts: 3,
    })
  },
  /** 字幕轨明细：字条、出处与过期判定由后端算，页面不再自己比版本。 */
  subtitleTrack: (trackId: string) => http.get<Row>(`/subtitle-tracks/${encodeURIComponent(trackId)}`),
  updateSubtitleLine: (
    trackId: string,
    lineNumber: number,
    payload: { text?: string; startMs?: number; endMs?: number },
  ) => {
    const body: Record<string, unknown> = {}
    if (payload.text !== undefined) body.text = payload.text
    if (payload.startMs !== undefined) body.start_ms = payload.startMs
    if (payload.endMs !== undefined) body.end_ms = payload.endMs
    return http.patch<Row>(
      `/subtitle-tracks/${encodeURIComponent(trackId)}/lines/${lineNumber}`,
      body,
    )
  },
  snapshotSubtitle: (trackId: string) =>
    http.post<Row>(`/subtitle-tracks/${encodeURIComponent(trackId)}/versions`, {}),
  /** 字幕与台词逐句差异：新增、删除、改写与一致由后端按台词序列对齐后给出。 */
  subtitleDiff: (trackId: string) =>
    http.get<Row>(`/subtitle-tracks/${encodeURIComponent(trackId)}/diff`),
  /** 一键重生成：按当前台词新建一版字幕，旧版保留，已有时间轴按出处继承。 */
  regenerateSubtitle: (trackId: string) =>
    http.post<Row>(`/subtitle-tracks/${encodeURIComponent(trackId)}/regenerate`, {}),
  /** 按集口型校验单：提交号倒序，最近一条即当前结论，未通过会带出阻断原因。 */
  lipSyncChecks: async (project: string, episode: number) => {
    const result = await http.withMeta<
      Row[],
      { latest?: Row | null; blocking?: string; total?: number }
    >(`/projects/${projectRef(project)}/episodes/${episode}/lip-sync-checks`)
    return {
      rows: result.data ?? [],
      latest: result.meta.latest ?? null,
      blocking: String(result.meta.blocking ?? ''),
    }
  },
  /** 提交口型校验：字幕版本由后端锁定，缺失或过期会被拒。 */
  submitLipSync: (project: string, episode: number, note = '') =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/${episode}/lip-sync-checks`, {
      note,
    }),
  /** 音频字幕阶段门禁：不传集号即整项目逐集校验，逐项带所属集与对象。 */
  audioGate: (project: string, episode?: number) =>
    http.get<Row>(`/projects/${projectRef(project)}/audio-gate`, { episode }),
  /** 登记结论：未通过必须点名失败镜头，否则无法定位要重做的镜头。 */  concludeLipSync: (
    checkId: string,
    payload: { passed: boolean; offsetMs?: number; failedShots?: string[]; detail?: string },
  ) =>
    http.post<Row>(`/lip-sync-checks/${encodeURIComponent(checkId)}/conclusion`, {
      passed: payload.passed,
      offset_ms: payload.offsetMs ?? 0,
      failed_shots: payload.failedShots ?? [],
      detail: payload.detail ?? '',
      source: '人工回执',
    }),
}

/** 试听取链：由后端签发限时地址，播放器不再携带登录态。 */
export const audioPlaybackApi = {
  signedUrl: (assetId: string) =>
    http.get<{ url: string; expires_at?: number }>(
      `/assets/${encodeURIComponent(assetId)}/signed-url`,
    ),
  pendingFile: (project: string) =>
    http.get<{ items?: Row[] } | Row[]>(`/audio-assets/pending-file?project=${encodeURIComponent(project)}`),
}
