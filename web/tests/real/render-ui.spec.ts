import { readFileSync } from 'node:fs'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { Api, login } from './support/api'
import { EPISODE_TITLE, projectInPost } from './support/post-stage'

/**
 * 渲染成片的界面闭环：冻结时间线 → 点「渲染成片」→ 后端真实拼接出 MP4 并生成集输出。
 *
 * 这条用例守的是主链最后一段：以前页面只能「输出」一条已有素材，时间线本身不出片，
 * 用户必须先去素材库手工找片。现在按钮直接触发 ffmpeg 合成，成片自动登记并建输出。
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
  filename: string,
): Promise<string> {
  const upload = await api.post<{ upload_id: string; upload_url: string }>(
    `/projects/${projectId}/asset-uploads`,
    { filename, mime_type: 'video/mp4', title: filename, episode_number: 1 },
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
    { title: filename },
  )
  expect(asset.code).toBeTruthy()
  return asset.code
}

/** 时间线的视频片段必须绑到素材编号，渲染才有片可拼。 */
async function frozenTimeline(
  api: Api,
  projectId: string,
  codes: string[],
): Promise<{ record_id: string; id: string }> {
  const timeline = await api.post<{ record_id: string; id: string }>(
    `/projects/${projectId}/timelines`,
    {
      episode_number: 1,
      tracks: [
        {
          kind: 'video',
          name: '视频轨',
          items: codes.map((code, index) => ({
            id: `V${index + 1}`,
            label: `镜头${index + 1}`,
            shot: index + 1,
            asset: code,
            selected: true,
            start: index * 1000,
            end: (index + 1) * 1000,
          })),
        },
        {
          kind: 'subtitle',
          name: '字幕轨',
          items: [
            { id: 'S1', label: '字幕', text: '这封信不是我写的。', start: 0, end: 900 },
          ],
        },
      ],
      timebase: 25,
      duration_ms: codes.length * 1000,
      note: '渲染界面验收',
    },
  )
  await api.post(`/timelines/${timeline.id}/freeze`)
  return timeline
}

function watchServerErrors(page: Page) {
  const failures: string[] = []
  page.on('response', (response) => {
    if (response.url().includes('/api/v1') && response.status() >= 500) {
      failures.push(`${response.status()} ${response.request().method()} ${response.url()}`)
    }
  })
  return failures
}

test('分集成片：页面点渲染即出片，并自动生成该集输出', async ({ page, request }) => {
  const api = new Api(request, await login(request))
  const { projectId, code } = await projectInPost(api)
  const codes = [
    await uploadClip(api, request, projectId, 'CLIP-A.mp4'),
    await uploadClip(api, request, projectId, 'CLIP-B.mp4'),
  ]
  await frozenTimeline(api, projectId, codes)

  const failures = watchServerErrors(page)
  await loginByPage(page)
  await page.goto('/post/episodes')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await page.locator('.tb-project select').selectOption(code)
  await expect(page.locator('tbody tr').filter({ hasText: EPISODE_TITLE })).toHaveCount(1)

  await page.locator('tbody tr').filter({ hasText: EPISODE_TITLE }).getByRole('button', { name: '渲染成片' }).click()
  await page.locator('.modal-backdrop').getByRole('button', { name: '确认' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已渲染' })).toBeVisible({ timeout: 60_000 })

  const outputs = await api.get<Array<{ no: number; timeline: string }>>(
    `/projects/${projectId}/episode-outputs`,
  )
  expect(outputs.length).toBe(1)
  expect(Number(outputs[0].no)).toBe(1)
  expect(outputs[0].timeline).toContain('TL-')
  expect(failures).toEqual([])
})

test('时间线：冻结版本在抽屉里给出渲染入口', async ({ page, request }) => {
  const api = new Api(request, await login(request))
  const { projectId, code } = await projectInPost(api)
  const codes = [await uploadClip(api, request, projectId, 'CLIP-C.mp4')]
  await frozenTimeline(api, projectId, codes)

  await loginByPage(page)
  await page.goto('/post/timeline')
  await expect(page.locator('.app-topbar')).toBeVisible()
  await page.locator('.tb-project select').selectOption(code)
  await expect(page.locator('.toolbar select option').filter({ hasText: EPISODE_TITLE })).toHaveCount(1)

  const firstRow = page.locator('tbody tr').first()
  await expect(firstRow).toContainText('已冻结')
  await firstRow.click()
  const drawer = page.locator('.drawer').first()
  await expect(drawer).toBeVisible()
  await drawer.getByRole('button', { name: '渲染成片' }).click()
  await page.locator('.modal-backdrop').getByRole('button', { name: '确认' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已渲染' })).toBeVisible({ timeout: 60_000 })
})
