import { http } from '../../api/client'
import { apiDownload } from '../../api'
import { describeError } from '../../api/errors'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'
import { qualityApi } from '../quality'
import { toDeliveryBody, toEpisodeRow, toFinalReviewBody } from './contract'

/** 后期域：时间线、单集输出、终审、交付 */
export const postApi = {
  timelines: (project: string, limit = 40) =>
    http.list<Row>(`/projects/${projectRef(project)}/timelines`, { page_size: limit }),
  /** 新建时间线版本：未冻结的草稿会被同集新版本替代，冻结版本永不被覆盖。 */
  createTimeline: (
    project: string,
    payload: { episode: number; timebase: number; durationMs: number; tracks: Row[]; note?: string },
  ) =>
    http.post<Row>(`/projects/${projectRef(project)}/timelines`, {
      episode_number: Number(payload.episode),
      timebase: Number(payload.timebase),
      duration_ms: Number(payload.durationMs),
      tracks: payload.tracks,
      note: payload.note ?? '',
    }),
  /** 冻结时间线：出片前置，冻结后同版本不可再编辑。 */
  freezeTimeline: (timelineId: string) =>
    http.post<Row>(`/timelines/${encodeURIComponent(timelineId)}/freeze`, {}),
  /** 按冻结时间线真实渲染成片：后端拼接视频轨、保留原声、内嵌字幕并登记集输出。
   *
   * 不传 `profileCodes` 时按项目画幅出满档位矩阵（主片、横竖适配、预览）；
   * 只出指定档位时后端仍会把主片排在最前，保证主片永远由时间线直出。
   */
  renderEpisode: (
    project: string,
    no: string,
    payload: {
      timelineId?: string
      width?: number
      height?: number
      fps?: number
      note?: string
      profileCodes?: string[]
    } = {},
  ) =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/${no}/render`, {
      timeline_version_id: payload.timelineId || null,
      width: Number(payload.width ?? 1080),
      height: Number(payload.height ?? 1920),
      fps: Number(payload.fps ?? 25),
      note: payload.note ?? '',
      profile_codes: payload.profileCodes && payload.profileCodes.length ? payload.profileCodes : null,
    }),
  /** 交付包下载：走受保护二进制下载，不解析为 JSON。 */
  downloadDelivery: (deliveryId: string, signal?: AbortSignal) =>
    apiDownload(`/deliveries/${encodeURIComponent(deliveryId)}/download`, { signal }),
  tracks: () => http.list<Row>('/tracks'),
  episodes: async (project: string, limit = 40) => {
    const page = await http.list<Row>(`/projects/${projectRef(project)}/episodes`, { page_size: limit })
    return { ...page, rows: page.rows.map(toEpisodeRow) }
  },
  /** 逐集制作状态：七步进度与集状态由真实对象派生，判断「还能不能继续做」要看这份。 */
  episodeStates: (project: string) =>
    http.list<Row>(`/projects/${projectRef(project)}/episode-states`),
  /** 改片名与简介：只提交要改的字段，集号与状态不在这一层改。 */
  updateEpisode: (episodeId: string, payload: { title?: string; synopsis?: string }) => {
    const body: Record<string, unknown> = {}
    if (payload.title !== undefined) body.title = payload.title
    if (payload.synopsis !== undefined) body.synopsis = payload.synopsis
    return http.patch<Row>(`/episodes/${encodeURIComponent(episodeId)}`, body)
  },
  outputEpisode: (project: string, no: string, refs?: { timelineId: string; assetId: string; note?: string }) => {
    if (!refs) throw new Error('输出成片必须绑定时间线记录与成片素材')
    return http.post(`/projects/${projectRef(project)}/episodes/${no}/outputs`, {
      timeline_version_id: refs.timelineId,
      asset_id: refs.assetId,
      note: refs.note ?? '',
    })
  },
  /** 成片记录：按集号升序、同集新在前，页面据此判断某集是否已有真实成片。 */
  outputs: (project: string, limit = 60) =>
    http.list<Row>(`/projects/${projectRef(project)}/episode-outputs`, { page_size: limit }),
  /** 人工成片上传：外部剪辑成品登记为成片，来源标记为人工上传。 */
  uploadManualOutput: (project: string, no: string, file: File, note = '') => {
    const form = new FormData()
    form.append('file', file)
    form.append('title', file.name)
    form.append('note', note)
    return http.postForm<Row>(`/projects/${projectRef(project)}/episodes/${no}/outputs/manual`, form)
  },
  /** 人工成片独立质检：未通过的成片参与交付会被后端拦下。 */
  runManualOutputQuality: (outputId: string, status: 'PASS' | 'FAIL' = 'PASS') =>
    http.post<Row>(`/episode-outputs/${encodeURIComponent(outputId)}/quality`, {
      checks: [
        { rule_code: 'Q-E01', status },
        { rule_code: 'Q-E03', status },
      ],
      note: '人工成片独立质检',
    }),
  /** 批量输出：一次提交多集，由后端按集配对时间线与成片素材并逐集回执。 */
  outputEpisodes: (project: string, episodes: string[], note = '') =>
    http.post<Row>(`/projects/${projectRef(project)}/episodes/outputs/batch`, {
      items: episodes.map((no) => ({ episode_number: Number(no) })),
      note,
    }),
  rebuildTimeline: (version: string, project: string) => http.post(`/timelines/${encodeURIComponent(version)}/rebuild`, { project }),
  /** 剪辑阶段聚合：时间线、片段、音频取源与字幕现状一次取回。 */
  cutStage: (project: string, episode: number) =>
    http.get<Row>(`/projects/${projectRef(project)}/episodes/${episode}/cut-stage`),
  /** 时间线音频取源报告：逐轨可用性与缺源原因，与出片混音共用同一套判定。 */
  timelineAudio: (ref: string) => http.get<Row>(`/timelines/${encodeURIComponent(ref)}/audio-tracks`),
  /** 精剪卡：逐段变速、转场与调色参数，以及按效果时长重排后的时间轴。 */
  timelineFinecut: (ref: string) => http.get<Row>(`/timelines/${encodeURIComponent(ref)}/finecut`),
  /** 保存精剪参数：只有编辑中的版本可改，冻结后需出新版本。 */
  saveTimelineFinecut: (ref: string, items: Row[]) =>
    http.putJson<Row>(`/timelines/${encodeURIComponent(ref)}/finecut`, {
      items: items.map((item) => ({
        asset: String(item.asset ?? ''),
        speed: Number(item.speed ?? 1),
        transition: item.transition ?? null,
        color: item.color ?? null,
      })),
    }),
  /** 质检执行统一走质检域，避免同一能力出现两份请求口径。 */
  runQuality: (payload: Record<string, unknown>) => qualityApi.run(payload),
  /** 终审记录按项目归属，避免跨项目读到别人的审核。 */
  reviews: (project: string) => http.list<Row>(`/projects/${projectRef(project)}/reviews`),
  createReview: (payload: Row) =>
    http.post<Row>(`/projects/${projectRef(String(payload.project ?? ''))}/reviews`, toFinalReviewBody(payload)),
  deliveries: (project?: string) => http.list<Row>('/deliveries', project ? { project } : {}),
  /** 交付清单由后端按项目实时计算，前端不再本地拼装检查项。 */
  deliveryChecklist: (project: string) =>
    http.list<Row>(`/projects/${projectRef(project)}/delivery-checklist`),
  /** 交付前一致性：逐集返回成片、时间线与终审快照的差异，交付前必须先清零。 */
  deliveryConsistency: (project: string) =>
    http.list<Row>(`/projects/${projectRef(project)}/delivery-consistency`),
  /** 封面与宣传图：按集或整剧从最新成片抽帧出竖版、横版与方图，已生成的档位复用。 */
  generateCovers: (
    project: string,
    payload: { scope?: 'episode' | 'project'; episode?: number; layouts?: string[] } = {},
  ) =>
    http.post<Row>(`/projects/${projectRef(project)}/covers`, {
      scope: payload.scope ?? 'episode',
      episode_number: payload.episode ?? null,
      layouts: payload.layouts && payload.layouts.length ? payload.layouts : null,
    }),
  /** 本项目已生成的封面清单：按用途排序，页面据此判断哪些档位可直接投放。 */
  covers: (project: string) => http.list<Row>(`/projects/${projectRef(project)}/covers`),
  /** 跨对象一致性巡检：按项目跑一轮，返回差异清单与汇总。 */
  runConsistencyAudit: (project: string) =>
    http.post<Row[]>(`/consistency-audits?project=${encodeURIComponent(projectRef(project))}`, {}),
  /** 差异清单导出：表格文件，走受保护下载，不解析为正文。 */
  exportConsistencyAudit: (project: string, signal?: AbortSignal) =>
    apiDownload(
      `/consistency-audits/export?project=${encodeURIComponent(projectRef(project))}`,
      { signal },
    ),
  /** 追溯索引：逐集成片回到剧本、计划、时间线与报告，链上断开与漂移都直接点名。 */
  deliveryTrace: (project: string) =>
    http.list<Row>(`/projects/${projectRef(project)}/delivery-trace`),
  /** 按已冻结的交付包回放追溯链：包内每集都能展开，成片查不到时点名断点。 */
  packageTrace: (deliveryId: string) =>
    http.list<Row>(`/deliveries/${encodeURIComponent(deliveryId)}/trace`),
  createDelivery: (payload: Row) =>
    http.post<Row>(`/projects/${projectRef(String(payload.project ?? ''))}/deliveries`, toDeliveryBody(payload)),
}

/** 导出失败提示：后端原文加「下一步去哪儿」，不在页面里另写一套话术。 */
export function exportFailureReason(error: unknown): string {
  return describeError(error)
}
