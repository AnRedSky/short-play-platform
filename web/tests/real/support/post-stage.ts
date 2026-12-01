import { Api } from './api'

/**
 * 把自建项目推进到「后期制作中」：时间线只允许在这个阶段建，种子项目停在
 * 「生产中」，直接进后期页会被阶段守卫拦住。这里按真实状态机走一遍前置步骤。
 */
export async function projectInPost(api: Api): Promise<{ projectId: string; code: string }> {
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
    title: '第 1 集 雨夜来信',
  })
  const script = await api.post<{ id: string }>(`/episodes/${episode.id}/scripts`, {
    title: '第 1 集 雨夜来信',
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
  await api.transition(projectId, 'toPost')
  return { projectId, code: project.id }
}
