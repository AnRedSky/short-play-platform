import { expect, type APIRequestContext } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { Api } from './api'

/** 自建项目的分集标题：与种子项目区分，界面断言只看这一条。 */
export const EPISODE_TITLE = '第 1 集 界面验收来信'

/**
 * 把自建项目推进到「后期制作中」：时间线只允许在这个阶段建，种子项目停在
 * 「生产中」，直接进后期页会被阶段守卫拦住。这里按真实状态机走一遍前置步骤。
 */
export async function projectInPost(api: Api): Promise<{ projectId: string; code: string }> {
  const stage = await projectInProduction(api)
  await api.transition(stage.projectId, 'toPost')
  return { projectId: stage.projectId, code: stage.code }
}

/** 停在「生产中」：分镜已固化、镜头与契约齐备，可派发生成任务。 */
export async function projectInProduction(api: Api): Promise<{
  projectId: string
  code: string
  shotId: string
}> {
  const code = `POST-${Date.now().toString(36).toUpperCase()}`
  const project = await api.post<{ record_id: string; id: string }>('/projects', {
    code,
    title: `后期界面验收 · ${code}`,
    summary: '界面端到端用例自建项目，只为把时间线建在真实后期阶段上。',
    episodes: 1,
    budget: 1200,
    genre: '都市悬疑',
  })
  const projectId = project.record_id

  await api.transition(projectId, 'start')
  await api.transition(projectId, 'confirmBrief')

  const episode = await api.post<{ id: string }>(`/projects/${projectId}/episodes`, {
    episode_number: 1,
    title: EPISODE_TITLE,
  })
  const script = await api.post<{ id: string }>(`/episodes/${episode.id}/scripts`, {
    title: EPISODE_TITLE,
  })
  const version = await api.post<{ id: string }>(`/scripts/${script.id}/versions`, {
    content: '内景 邮局 夜\n林晚：这封信不是我写的。\n周屿：可它写的是你的名字。',
  })
  await api.transition(projectId, 'submitScript')
  await api.post(`/script-versions/${version.id}/reviews`, {
    decision: 'approve',
    reason: '界面端到端：结构完整',
  })

  const storyboard = await api.post<{ id: string }>(`/episodes/${episode.id}/storyboards`, {
    version_number: 1,
  })
  const shot = await api.post<{ id: string }>(`/storyboards/${storyboard.id}/shots`, {
    shot_number: 1,
    shot_size: 'wide',
    description: '雨夜邮局外景',
    duration_seconds: 6,
    camera_angle: '平视',
    camera_move: '固定',
  })
  await api.post(`/shots/${shot.id}/contracts`, { payload: { size: 'wide', duration: 6 } })
  await api.post(`/storyboards/${storyboard.id}/freeze`)
  await api.transition(projectId, 'confirmPlan', { key: `${code}-plan` })
  return { projectId, code: project.id, shotId: shot.id }
}

/**
 * 从后期阶段一路做到交付包冻结：建时间线、上传真实成片、出片、质检、终审、交付。
 * 交付包下载要用真实压缩包，素材必须是后端能 ffprobe 的真实视频。
 */
export async function deliverProject(
  api: Api,
  request: APIRequestContext,
  projectId: string,
): Promise<{ packageId: string; packageCode: string; checksum: string }> {
  const timeline = await api.post<{ record_id: string; id: string }>(
    `/projects/${projectId}/timelines`,
    {
      episode_number: 1,
      tracks: [
        { kind: 'video', name: 'V1', items: [{ id: 'C1', label: '第 1 集画面', start: 0, end: 1200 }] },
        { kind: 'dialogue', name: 'A1', items: [{ id: 'C2', label: '第 1 集对白', start: 0, end: 1200 }] },
        { kind: 'subtitle', name: 'S1', items: [{ id: 'C3', label: '简体中文字幕', start: 0, end: 1200 }] },
      ],
      timebase: 25,
      duration_ms: 12_000,
      note: '交付界面验收时间线',
    },
  )

  const upload = await api.post<{ upload_id: string; upload_url: string }>(
    `/projects/${projectId}/asset-uploads`,
    { filename: 'EP01.mp4', mime_type: 'video/mp4', title: '第 1 集成片', episode_number: 1 },
  )
  const uploadToken = new URL(upload.upload_url).searchParams.get('token') ?? ''
  const clip = readFileSync(new URL('../fixtures/clip.mp4', import.meta.url))
  const put = await request.put(
    `/api/v1/asset-uploads/${upload.upload_id}/content?token=${uploadToken}`,
    { headers: { 'Content-Type': 'video/mp4' }, data: clip },
  )
  expect(put.status(), await put.text()).toBeLessThan(300)
  const asset = await api.post<{ asset_id?: string; id?: string }>(
    `/projects/${projectId}/asset-uploads/${upload.upload_id}/complete`,
    { title: '第 1 集成片' },
  )
  const assetId = asset.asset_id ?? asset.id ?? ''

  // 冻结走界面下发的业务编号，顺带守住引用解析的兼容口径。
  await api.post(`/timelines/${timeline.id}/freeze`)
  await api.post(`/projects/${projectId}/episodes/1/outputs`, {
    timeline_version_id: timeline.record_id,
    asset_id: assetId,
  })

  await api.transition(projectId, 'submitQc')
  await api.post(`/projects/${projectId}/quality/runs`, {
    level: '单集级',
    version: 'v1',
    object: '第 1 集',
    checks: [],
    note: '交付界面验收',
  })
  await api.transition(projectId, 'passQc')
  await api.post(`/projects/${projectId}/reviews`, { result: '通过', note: '画面与声音均达标' })

  const delivered = await api.post<{ record_id: string; id: string; checksum: string }>(
    `/projects/${projectId}/deliveries`,
    { receiver: '企业内容库', note: '交付界面验收' },
  )
  return {
    packageId: delivered.record_id,
    packageCode: delivered.id,
    checksum: delivered.checksum,
  }
}
