import { readFileSync } from 'node:fs'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { Api, login } from './support/api'
import { projectInPost } from './support/post-stage'

/**
 * 终审界面闭环：渲染出片 → 单集质检 → 页面点「终审通过」→ 项目进入已完成。
 *
 * 前置一律用真实接口准备（出片必须先有真实 MP4），最后一步走浏览器，守住
 * 「页面能提交终审」这条此前只有接口覆盖的入口。
 */
const OWNER = { email: 'owner@example.com', password: 'Owner#2026' }

async function loginByPage(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(OWNER.email)
  await page.getByLabel('口令').fill(OWNER.password)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

async function uploadClip(
  api: Api,
  request: APIRequestContext,
  projectId: string,
): Promise<string> {
  const upload = await api.post<{ upload_id: string; upload_url: string }>(
    `/projects/${projectId}/asset-uploads`,
    { filename: 'REVIEW.mp4', mime_type: 'video/mp4', title: '终审镜头', episode_number: 1 },
  )
  const token = new URL(upload.upload_url).searchParams.get('token') ?? ''
  const put = await request.put(
    `/api/v1/asset-uploads/${upload.upload_id}/content?token=${token}`,
    {
      headers: { 'Content-Type': 'video/mp4' },
      data: readFileSync(new URL('./fixtures/clip.mp4', import.meta.url)),
    },
  )
  expect(put.status(), await put.text()).toBeLessThan(300)
  const asset = await api.post<{ code: string }>(
    `/projects/${projectId}/asset-uploads/${upload.upload_id}/complete`,
    { title: '终审镜头' },
  )
  return asset.code
}

test('最终成片审核：页面提交终审通过，项目进入已完成', async ({ page, request }) => {
  const api = new Api(request, await login(request))
  const { projectId, code } = await projectInPost(api)
  const assetCode = await uploadClip(api, request, projectId)

  const timeline = await api.post<{ record_id: string }>(`/projects/${projectId}/timelines`, {
    episode_number: 1,
    tracks: [
      {
        kind: 'video',
        name: '视频轨',
        items: [
          {
            id: 'V1',
            label: '镜头1',
            shot: 1,
            asset: assetCode,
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
    note: '终审界面验收',
  })
  await api.post(`/timelines/${timeline.record_id}/freeze`)
  await api.post(`/projects/${projectId}/episodes/1/render`, {})

  await api.transition(projectId, 'submitQc')
  await api.post(`/projects/${projectId}/quality/runs`, {
    level: '单集级',
    version: 'v1',
    object: '第 1 集',
    checks: [],
    note: '终审界面验收',
  })
  await api.transition(projectId, 'passQc')

  await loginByPage(page)
  await page.goto('/post/review')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await page.locator('.tb-project select').selectOption(code)
  const approve = page.getByRole('button', { name: '终审通过' })
  await expect(approve).toBeVisible()

  await approve.click()
  const dialog = page.locator('.modal').first()
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('终审意见').fill('全集画面、字幕与授权均已核对')
  await dialog.getByLabel('核对确认').selectOption('已核对')
  await dialog.getByRole('button', { name: '确认通过' }).click()
  await expect(page.locator('.toast').filter({ hasText: '终审已通过' })).toBeVisible()

  const project = await api.get<{ status: string }>(`/projects/${projectId}`)
  expect(project.status).toBe('已完成')
})
