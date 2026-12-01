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
