import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { Api, createProject, login } from './support/api'

/**
 * 深度端到端：一个真实项目从立项走到交付包冻结，每一步只看接口回执。
 * 不依赖任何预置数据，项目编号按时间生成，重复跑不会撞号。
 */
test.describe('真实后端流水线', () => {
  test('立项 → 剧本 → 分镜固化 → 派发 → 后期 → 质检 → 终审 → 交付', async ({ request }) => {
    const token = await login(request)
    const api = new Api(request, token)
    const code = `E2E-${Date.now().toString(36).toUpperCase()}`
    const { projectId, code: projectCode } = await createProject(api, code)
    const key = (suffix: string) => `${code}-${suffix}`

    let episodeId = ''
    let versionId = ''
    let storyboardId = ''
    let shotId = ''
    let timelineId = ''

    await test.step('分集与剧本：提交审核并由审核结论推进阶段', async () => {
      const episode = await api.post<{ id: string }>(`/projects/${projectId}/episodes`, {
        episode_number: 1,
        title: '第 1 集 雨夜来信',
        synopsis: '林晚在邮局收到一封写给自己的旧信。',
      })
      episodeId = episode.id
      const script = await api.post<{ id: string }>(`/episodes/${episodeId}/scripts`, {
        title: '第 1 集 雨夜来信',
      })
      const version = await api.post<{ id: string }>(`/scripts/${script.id}/versions`, {
        content: '内景 邮局 夜\n林晚：这封信不是我写的。\n周屿：可它写的是你的名字。',
      })
      versionId = version.id

      await api.transition(projectId, 'submitScript')
      expect(await api.projectStatus(projectId)).toBe('待剧本审核')

      const reviewed = await api.post<{ review: { decision: string }; transition: { message: string } }>(
        `/script-versions/${versionId}/reviews`,
        { decision: 'approve', reason: '结构完整，可进入生产准备' },
      )
      expect(reviewed.review.decision).toBe('approve')
      expect(reviewed.transition.message).toContain('生产准备中')
      expect(await api.projectStatus(projectId)).toBe('生产准备中')
    })

    await test.step('分镜与镜头：契约不全不能固化，固化后计划才可派发', async () => {
      const storyboard = await api.post<{ id: string }>(
        `/episodes/${episodeId}/storyboards`,
        { version_number: 1 },
      )
      storyboardId = storyboard.id

      const shot = await api.post<{ id: string }>(`/storyboards/${storyboardId}/shots`, {
        shot_number: 1,
        shot_size: 'wide',
        description: '雨夜邮局外景',
        duration_seconds: 6,
        camera_angle: '平视',
        camera_move: '固定',
      })
      shotId = shot.id

      const emptyFreeze = await api.fails(`/storyboards/${storyboardId}/freeze`)
      expect(emptyFreeze.status).toBe(422)
      expect(emptyFreeze.code).toBe('shot_contract_incomplete')

      const earlyDispatch = await api.fails(
        `/projects/${projectId}/generation/tasks`,
        { capability: 'video_generation', prompt: '未固化计划不得投产', shot_id: shotId },
        { key: key('early-dispatch') },
      )
      expect(earlyDispatch.status).toBe(409)
      expect(earlyDispatch.code).toBe('plan_not_frozen')

      await api.post(`/shots/${shotId}/contracts`, { payload: { size: 'wide', duration: 6 } })
      const frozen = await api.post<{ status?: string; frozen?: string }>(
        `/storyboards/${storyboardId}/freeze`,
      )
      expect(frozen.status ?? '').toBe('已固化')

      await api.transition(projectId, 'confirmPlan', { key: key('confirm-plan') })
      expect(await api.projectStatus(projectId)).toBe('生产中')

      const replay = await api.transition(projectId, 'confirmPlan', { key: key('confirm-plan') })
      expect(await api.projectStatus(projectId)).toBe('生产中')
      expect(JSON.stringify(replay)).toContain('生产中')
    })

    await test.step('派发：供应商未配置时回执可操作的配置缺失', async () => {
      const receipt = await api.fails(
        `/projects/${projectId}/generation/tasks`,
        { capability: 'video_generation', prompt: '雨夜邮局外景，霓虹在积水里散开', shot_id: shotId },
        { key: key('dispatch') },
      )
      expect(receipt.status).toBe(409)
      expect(receipt.code).toBe('PROVIDER_NOT_CONFIGURED')
      expect(receipt.message).toContain('验证')
      expect((receipt.details as { actions?: string[] }).actions?.length).toBeGreaterThan(0)
    })

    await test.step('后期：时间线未冻结不能出片，冻结后按时间线渲染成片且不可重复', async () => {
      await api.transition(projectId, 'toPost')
      expect(await api.projectStatus(projectId)).toBe('后期制作中')

      const upload = await api.post<{ upload_id: string; upload_url: string }>(
        `/projects/${projectId}/asset-uploads`,
        { filename: 'EP01.mp4', mime_type: 'video/mp4', title: '第 1 集镜头', episode_number: 1 },
      )
      const uploadToken = new URL(upload.upload_url).searchParams.get('token') ?? ''
      // 用真实的 1 秒视频：渲染要跑 ffmpeg，假字节过不去。
      const clip = readFileSync(new URL('./fixtures/clip.mp4', import.meta.url))
      const put = await request.put(
        `/api/v1/asset-uploads/${upload.upload_id}/content?token=${uploadToken}`,
        { headers: { 'Content-Type': 'video/mp4' }, data: clip },
      )
      expect(put.status(), await put.text()).toBeLessThan(300)
      const asset = await api.post<{ code: string }>(
        `/projects/${projectId}/asset-uploads/${upload.upload_id}/complete`,
        { title: '第 1 集镜头' },
      )
      expect(asset.code).toBeTruthy()

      const timeline = await api.post<{ record_id: string; id: string }>(
        `/projects/${projectId}/timelines`,
        {
          episode_number: 1,
          tracks: [
            {
              kind: 'video',
              name: '视频轨',
              items: [
                {
                  id: 'C1',
                  label: '镜头1',
                  shot: 1,
                  asset: asset.code,
                  selected: true,
                  start: 0,
                  end: 1000,
                },
              ],
            },
            {
              kind: 'subtitle',
              name: '字幕轨',
              items: [{ id: 'S1', label: '字幕', text: '这封信不是我写的。', start: 0, end: 900 }],
            },
          ],
          timebase: 25,
          duration_ms: 1000,
          note: '端到端验收时间线',
        },
      )
      timelineId = timeline.record_id

      const earlyOutput = await api.fails(`/projects/${projectId}/episodes/1/render`, {})
      expect(earlyOutput.status).toBe(409)

      await api.post(`/timelines/${timelineId}/freeze`)
      const rendered = await api.post<{
        id: string
        timelineChecksum: string
        render: { durationMs: number; hasAudio: boolean; hasSubtitle: boolean }
      }>(`/projects/${projectId}/episodes/1/render`, { width: 540, height: 960 })
      expect(rendered.id).toContain('EO-')
      expect(rendered.timelineChecksum).not.toBe('')
      expect(rendered.render.hasAudio).toBe(true)
      expect(rendered.render.hasSubtitle).toBe(true)
      expect(rendered.render.durationMs).toBeGreaterThan(500)

      const duplicated = await api.fails(`/projects/${projectId}/episodes/1/render`, {})
      expect(duplicated.status).toBe(409)
      expect(duplicated.code).toBe('OUTPUT_ALREADY_EXISTS')
    })

    await test.step('质检：全项通过的报告推进到待终审', async () => {
      await api.transition(projectId, 'submitQc')
      expect(await api.projectStatus(projectId)).toBe('质量检测中')

      const report = await api.post<{ id: string; result: string }>(
        `/projects/${projectId}/quality/runs`,
        { level: '单集级', version: 'v1', object: '第 1 集', checks: [], note: '端到端验收' },
      )
      expect(report.result).toBe('PASS')

      await api.transition(projectId, 'passQc')
      expect(await api.projectStatus(projectId)).toBe('待最终审核')
    })

    await test.step('终审与交付：清单就绪后生成可下载的交付包', async () => {
      const review = await api.post<{ result: string }>(`/projects/${projectId}/reviews`, {
        result: '通过',
        note: '画面、声音与字幕均达标',
      })
      expect(review.result).toBe('通过')
      expect(await api.projectStatus(projectId)).toBe('已完成')

      const checklist = await api.get<Array<{ item: string; required: boolean; status: string }>>(
        `/projects/${projectId}/delivery-checklist`,
      )
      const blocking = checklist.filter((row) => row.required && row.status !== '已就绪')
      expect(blocking, JSON.stringify(blocking)).toHaveLength(0)

      const delivery = await api.post<{ record_id: string; id: string; files: number }>(
        `/projects/${projectId}/deliveries`,
        { receiver: '企业内容库', note: '端到端验收交付' },
      )
      expect(delivery.id).toContain('DP-')
      expect(delivery.files).toBeGreaterThan(0)
      expect(await api.projectStatus(projectId)).toBe('已交付')

      const download = await request.get(
        `/api/v1/deliveries/${delivery.record_id}/download`,
        { headers: { Authorization: `Bearer ${token}` } },
      )
      expect(download.status()).toBe(200)
      expect((await download.body()).byteLength).toBeGreaterThan(0)

      const again = await api.fails(`/projects/${projectId}/deliveries`, { receiver: '企业内容库' })
      expect(again.status).toBe(409)
      expect(again.code).toBe('DELIVERY_ALREADY_FROZEN')
    })

    expect(projectCode).toBe(code)
  })
})
