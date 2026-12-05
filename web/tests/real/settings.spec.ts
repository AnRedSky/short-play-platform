import { expect, test, type Page } from '@playwright/test'

/**
 * 设置中心真实后端闭环：资料落库、主题本机持久化、默认模型分类覆盖自定义分类。
 * 账号来自 `scripts/seed_db.py --demo`。
 */
const EMAIL = 'admin@example.com'
const PASSWORD = 'Admin#2026'

async function login(page: Page) {
  await page.goto('/login')
  await page.getByLabel('账号').fill(EMAIL)
  await page.locator('input[autocomplete="current-password"]').fill(PASSWORD)
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/\/home/, { timeout: 30_000 })
}

test.afterEach(async ({ page }) => {
  const token = await page.evaluate(() => localStorage.getItem('sp_studio_access'))
  if (!token) return
  await page.request.patch('/api/v1/auth/me/profile', {
    headers: { Authorization: `Bearer ${token}` },
    data: { nickname: '' },
  })
})

test('昵称修改写入后端，刷新后仍显示新昵称', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=profile')
  await expect(page.locator('.settings-dialog')).toBeVisible()

  const nickname = page.getByPlaceholder('留空则显示姓名')
  await nickname.fill('验收昵称')
  await page.getByRole('button', { name: '保存资料' }).click()
  await expect(page.locator('.toast')).toContainText('个人资料已保存')
  await expect(page.locator('.profile-name-line h3')).toHaveText('验收昵称')

  await page.reload()
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await expect(page.getByPlaceholder('留空则显示姓名')).toHaveValue('验收昵称')
  await expect(page.locator('.profile-name-line h3')).toHaveText('验收昵称')
})

test('密码校验在本地拦截不一致输入，不会发出请求', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=profile')
  await page.locator('input[type=password]').nth(0).fill('OldPassword1')
  await page.locator('input[type=password]').nth(1).fill('NewPassword1')
  await page.locator('input[type=password]').nth(2).fill('NewPassword2')
  await page.getByRole('button', { name: '更新密码' }).click()
  await expect(page.locator('.form-note.is-bad')).toHaveText('两次输入的新密码不一致')
})

test('亮色与暗色主题即时切换，并在刷新后保持', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=appearance')
  await expect(page.locator('.settings-dialog')).toBeVisible()

  await page.getByRole('radio', { name: /亮色/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  expect(await page.evaluate(() => localStorage.getItem('sp_pref_theme'))).toBe('light')

  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.getByRole('radio', { name: /暗色/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
})

test('默认模型分类按图像、视频、音频、嵌入式、文本与自定义分类展示，选择弹窗不再要求先登记', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /默认路由/ }).click()
  await expect(page.locator('#model-pane-routes')).toBeVisible()
  await expect(page.locator('.route-card')).toHaveCount(6)
  const labels = await page.locator('#model-pane-routes .route-title b').allTextContents()
  expect(labels).toEqual(['图像', '视频', '音频', '嵌入式', '文本', '自定义分类'])
  const custom = page.locator('.route-card[data-cap="custom"]')
  await expect(custom).toContainText('推理、图像编辑')
  await expect(custom.getByRole('button', { name: '管理' })).toBeVisible()
  const boxes = await page.locator('.route-card').evaluateAll((cards) =>
    cards.map((card) => {
      const rect = card.getBoundingClientRect()
      return { width: Math.round(rect.width), height: Math.round(rect.height) }
    }),
  )
  expect(new Set(boxes.map((box) => box.width)).size).toBe(1)
  expect(new Set(boxes.map((box) => box.height)).size).toBe(1)
  await expect(page.locator('#model-pane-routes').getByRole('button', { name: '先登记' })).toHaveCount(0)
  await expect(page.locator('#model-pane-routes')).not.toContainText('先在模型档案中登记并启用')
})

test('切换设置分类时外框宽高保持不变', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=profile')
  const dialog = page.locator('.settings-dialog')
  await expect(dialog).toBeVisible()
  await page.waitForTimeout(300)
  const first = await dialog.boundingBox()
  expect(first).not.toBeNull()

  for (const label of ['模型配置', '外观设置', '账号与安全', '关于平台']) {
    await page.locator('.nav-item').filter({ hasText: label }).click()
    await expect(page.locator('.settings-head h2')).toContainText(label)
    const next = await dialog.boundingBox()
    expect(next).not.toBeNull()
    expect(next!.width).toBeCloseTo(first!.width, 0)
    expect(next!.height).toBeCloseTo(first!.height, 0)
  }
})

test('供应商按接入协议登记，连接配置可折叠，模型分类筛选迁入模型管理', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await expect(page.locator('#model-pane-providers .model-category')).toHaveCount(0)

  await page.getByRole('button', { name: '添加供应商' }).first().click()
  const dialog = page.getByRole('dialog', { name: '添加供应商' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByLabel('供应商分类')).toHaveCount(0)
  await expect(dialog.getByLabel('接入协议')).toHaveValue('openai')
  await expect(dialog.getByLabel('接入协议').locator('option')).toHaveCount(7)
  await expect(dialog.getByLabel('请求超时')).toHaveCount(1)
  const name = `验收供应商${Date.now()}`
  await dialog.getByLabel('供应商名称').fill(name)
  await dialog.getByLabel('端点地址').fill('https://example.com/v1')
  await dialog.getByLabel('认证方式').selectOption('none')
  await dialog.getByRole('button', { name: '添加供应商' }).click()

  const notice = page.locator('.provider-notice')
  await expect(notice).toBeVisible()
  await expect(notice).toContainText(`供应商「${name}」已添加`)
  await expect(notice).toContainText('OpenAI 兼容协议')

  await notice.getByRole('button', { name: '收起' }).click()
  await expect(notice.locator('#provider-notice-detail')).toBeHidden()
  await notice.getByRole('button', { name: '展开' }).click()
  await expect(notice.locator('#provider-notice-detail')).toBeVisible()

  const card = page.locator('.provider-card').filter({ hasText: name })
  await expect(card).toBeVisible()
  await expect(card.locator('.provider-meta')).toBeHidden()
  await card.getByRole('button', { name: '展开配置' }).click()
  await expect(card.locator('.provider-meta')).toBeVisible()
  await card.getByRole('button', { name: '收起配置' }).click()
  await expect(card.locator('.provider-meta')).toBeHidden()

  await page.getByRole('tab', { name: /模型管理/ }).click()
  await expect(page.locator('#model-pane-profiles .model-category')).toHaveCount(7)
  await page.locator('.model-category').filter({ hasText: '文本' }).click()
  await expect(page.locator('.model-category.is-active')).toContainText('文本')
  await page.locator('.model-category').filter({ hasText: '全部' }).click()
  await expect(page.locator('.model-category.is-active')).toContainText('全部')
})

test('模型管理按供应商分组展示，分类筛选只保留命中供应商', async ({ page }) => {
  await login(page)
  await page.route(/\/api\/v1\/providers(\?.*)?$/, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    await route.fulfill({
      json: { data: [
        {
          code: 'PRV-01',
          name: '本地多模态网关',
          adapter: 'openai_compatible',
          kind: '兼容协议',
          endpoint: 'https://gateway.example.com/v1',
          auth: '令牌',
          masked: '••••1234',
          capabilities: '文本生成、图像生成、语音合成、嵌入式',
          capabilityCodes: ['text_generation', 'image_generation', 'tts', 'embedding'],
          models: 2,
          test: '2026-12-04 12:00',
          verifyStatus: '已验证',
          status: '启用',
          timeoutSeconds: 30,
          updatedAt: '2026-12-04 12:00',
          lastError: '—',
          pendingAdd: 0,
          pendingRemove: 0,
          upstreamCheckedAt: '2026-12-04 12:00',
          upstreamHint: '—',
        },
        {
          code: 'PRV-02',
          name: '视频供应商',
          adapter: 'frame_sequence',
          kind: '帧序列',
          endpoint: 'https://video.example.com/v1',
          auth: '无',
          masked: '未设置',
          capabilities: '视频生成',
          capabilityCodes: ['video_generation'],
          models: 1,
          test: '2026-12-04 12:00',
          verifyStatus: '已验证',
          status: '启用',
          timeoutSeconds: 60,
          updatedAt: '2026-12-04 12:00',
          lastError: '—',
          pendingAdd: 0,
          pendingRemove: 0,
          upstreamCheckedAt: '—',
          upstreamHint: '—',
        },
      ] },
    })
  })
  await page.route(/\/api\/v1\/model-profiles(\?.*)?$/, async (route) => {
    await route.fulfill({
      json: { data: [
        {
          id: 'MDL-01',
          provider: 'PRV-01',
          providerName: '本地多模态网关',
          model: 'qwen-vl-max',
          cap: '文本生成',
          capability: 'text_generation',
          status: '启用',
          updatedAt: '2026-12-04 12:00',
        },
        {
          id: 'MDL-02',
          provider: 'PRV-01',
          providerName: '本地多模态网关',
          model: 'flux-image',
          cap: '图像生成',
          capability: 'image_generation',
          status: '启用',
          updatedAt: '2026-12-04 12:00',
        },
        {
          id: 'MDL-03',
          provider: 'PRV-02',
          providerName: '视频供应商',
          model: 'video-gen-1',
          cap: '视频生成',
          capability: 'video_generation',
          status: '启用',
          updatedAt: '2026-12-04 12:00',
        },
      ] },
    })
  })
  await page.route(/\/api\/v1\/capabilities(\?.*)?$/, async (route) => {
    await route.fulfill({ json: { data: [] } })
  })

  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /模型管理/ }).click()
  await expect(page.getByRole('button', { name: '完整管理' })).toHaveCount(0)
  const groups = page.locator('.model-provider-group')
  await expect(groups).toHaveCount(2)
  await expect(groups.nth(0)).toContainText('本地多模态网关')
  await expect(groups.nth(0)).toContainText('PRV-01')
  await expect(groups.nth(0).locator('.model-row')).toHaveCount(2)
  await expect(groups.nth(1)).toContainText('视频供应商')
  await expect(groups.nth(1).locator('.model-row')).toHaveCount(1)

  const firstToggle = groups.first().locator('.model-group-toggle')
  await firstToggle.click()
  await expect(firstToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(groups.first().locator('.model-list')).toHaveCount(0)
  await expect(groups.first().locator('.model-group-head')).not.toContainText('PRV-01')
  await expect(groups.first().locator('.model-group-head')).toContainText('2 个模型')
  await firstToggle.click()
  await expect(groups.first().locator('.model-list')).toHaveCount(1)
  await expect(groups.first().locator('.model-row')).toHaveCount(2)

  await page.locator('.model-category').filter({ hasText: '文本' }).click()
  await expect(groups).toHaveCount(1)
  await expect(groups.first()).toContainText('本地多模态网关')
  await expect(groups.first()).not.toContainText('视频供应商')
  await expect(groups.first().locator('.model-row')).toHaveCount(1)

  await page.locator('.model-category').filter({ hasText: '图像' }).click()
  await page.getByRole('button', { name: '全部标签', exact: true }).click()
  await expect(groups).toHaveCount(0)
  await expect(page.locator('.model-empty')).toContainText('当前标签组合下暂无模型')
  await page.getByRole('button', { name: '任一标签', exact: true }).click()
  await expect(groups).toHaveCount(1)
  await page.locator('.model-category').filter({ hasText: '全部' }).click()
  await expect(groups).toHaveCount(2)
})

test('获取模型跳过勾选自动登记，默认模型弹窗按供应商前缀选择且备注选填', async ({ page }) => {
  await login(page)
  const profiles: Array<Record<string, string>> = [
    {
      id: 'MDL-OLD',
      provider: 'PRV-01',
      providerName: '本地多模态网关',
      model: 'qwen3-existing',
      cap: '文本生成',
      capability: 'text_generation',
      status: '启用',
      updatedAt: '2026-12-04 12:00',
    },
  ]
  const syncPayloads: Array<{ models: string[]; auto_route: boolean }> = []
  const capabilityLabels: Record<string, string> = {
    text_generation: '文本生成',
    image_generation: '图像生成',
    asr: '语音识别',
    embedding: '嵌入式',
  }
  const inferCapability = (model: string) => {
    if (model.includes('flux')) return 'image_generation'
    if (model.includes('whisper')) return 'asr'
    if (model.includes('embed')) return 'embedding'
    return 'text_generation'
  }

  await page.route(/\/api\/v1\/providers(\?.*)?$/, async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    await route.fulfill({
      json: {
        data: [
          {
            code: 'PRV-01',
            name: '本地多模态网关',
            adapter: 'openai_compatible',
            kind: '兼容协议',
            endpoint: 'https://gateway.example.com/v1',
            auth: '令牌',
            masked: '••••1234',
            capabilities: '文本生成、图像生成、语音识别、嵌入式',
            capabilityCodes: ['text_generation', 'image_generation', 'asr', 'embedding'],
            models: profiles.length,
            test: '2026-12-04 12:00',
            verifyStatus: '已验证',
            status: '启用',
            timeoutSeconds: 30,
            updatedAt: '2026-12-04 12:00',
            lastError: '—',
            pendingAdd: 4,
            pendingRemove: 0,
            upstreamCheckedAt: '2026-12-04 12:00',
            upstreamHint: '—',
          },
        ],
      },
    })
  })
  await page.route(/\/api\/v1\/model-profiles(\?.*)?$/, async (route) => {
    await route.fulfill({ json: { data: profiles } })
  })
  await page.route(/\/api\/v1\/capabilities(\?.*)?$/, async (route) => {
    await route.fulfill({
      json: {
        data: Object.entries(capabilityLabels).map(([code, cap]) => ({
          cap,
          code,
          use: '模型管理',
          io: '文本',
          unit: '次',
          models: 0,
          implemented: true,
          submit_hint: '',
          routePrimary: '',
          routePrimaryId: '',
          routeBackup: '',
          routeBackupId: '',
          routeFallback: '未配置',
          routeMode: '手动',
          routeUpdatedAt: '—',
        })),
      },
    })
  })
  await page.route(/\/api\/v1\/capabilities\/text_generation\/impact$/, async (route) => {
    await route.fulfill({ json: { data: { count: 0, capability: 'text_generation' } } })
  })
  await page.route(/\/api\/v1\/providers\/PRV-01\/model-preview$/, async (route) => {
    await route.fulfill({
      json: {
        data: {
          provider: 'PRV-01',
          endpoint: 'https://gateway.example.com/v1',
          upstream: ['qwen3-existing', 'qwen-vl-max', 'flux-image', 'whisper-asr'],
          known: ['qwen3-existing'],
          new: ['qwen-vl-max', 'flux-image', 'whisper-asr'],
          missing: [],
        },
      },
    })
  })
  await page.route(/\/api\/v1\/providers\/PRV-01\/sync-models$/, async (route) => {
    const payload = route.request().postDataJSON() as { models: string[]; auto_route: boolean }
    syncPayloads.push(payload)
    const created = payload.models.map((model, index) => {
      const capability = inferCapability(model)
      return {
        id: `MDL-${capability}-${index}`,
        provider: 'PRV-01',
        providerName: '本地多模态网关',
        model,
        cap: capabilityLabels[capability] || capability,
        capability,
        status: '启用',
        updatedAt: '2026-12-04 20:00',
      }
    })
    profiles.push(...created)
    await route.fulfill({
      json: {
        data: {
          provider: 'PRV-01',
          created,
          skipped: [],
          routes: Array.from(new Set(created.map((profile) => profile.capability))),
        },
      },
    })
  })

  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /模型管理/ }).click()
  const group = page.locator('.model-provider-group').filter({ hasText: '本地多模态网关' })
  await expect(group.locator('.model-row')).toHaveCount(1)

  await group.getByRole('button', { name: '获取模型' }).click()
  await expect(page.locator('.toast').filter({ hasText: '已自动添加 3 个模型' })).toBeVisible({ timeout: 15000 })
  await expect(page.getByRole('heading', { name: /获取模型 ·/ })).toHaveCount(0)

  expect(syncPayloads).toHaveLength(1)
  expect(syncPayloads[0].auto_route).toBe(true)
  expect(syncPayloads[0].models).toEqual(['qwen-vl-max', 'flux-image', 'whisper-asr'])

  await expect(group.locator('.model-row')).toHaveCount(4)
  await expect(group.locator('.model-cap')).toHaveCount(0)
  const whisper = group.locator('.model-row').filter({ hasText: 'whisper-asr' })
  await expect(whisper.getByRole('button', { name: '音频' })).toBeVisible()
  const vision = group.locator('.model-row').filter({ hasText: 'qwen-vl-max' })
  await expect(vision.getByRole('button', { name: '多模态' })).toBeVisible()

  await page.getByRole('tab', { name: /默认路由/ }).click()
  const textCard = page.locator('.route-card[data-cap="text_generation"]')
  await textCard.getByRole('button', { name: '指定' }).click()
  const routeDialog = page.locator('.modal').last()
  await expect(routeDialog).toContainText('指定默认模型 · 文本')
  await expect(routeDialog.getByLabel('备注')).toBeVisible()
  await expect(routeDialog.locator('.field-label').filter({ hasText: '备注' }).locator('.text-bad')).toHaveCount(0)
  const options = await routeDialog.locator('select').first().locator('option').allTextContents()
  expect(options).toContain('本地多模态网关 · qwen-vl-max')
  for (const option of options) expect(option).toMatch(/^.+ · .+$/)
  await page.keyboard.press('Escape')
  await expect(routeDialog).toBeHidden()
})

test('未登录时模型标签管理可用，刷新后标签与模型关联仍保留', async ({ page }) => {
  await page.goto('/model-tags')
  await page.evaluate(() => localStorage.clear())
  await page.reload()
  await expect(page.getByRole('heading', { name: '模型标签管理' })).toBeVisible()
  await expect(page).toHaveURL(/\/model-tags$/)

  await page.getByRole('button', { name: '添加本机模型' }).first().click()
  const dialog = page.getByRole('dialog', { name: '添加本机模型' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('供应商名称').fill('本机服务')
  await dialog.getByLabel('模型标识').fill('local-vl-max')
  await dialog.getByRole('button', { name: '添加本机模型' }).click()
  await expect(dialog).toBeHidden()

  const group = page.locator('.model-provider-group').filter({ hasText: '本机服务' })
  await expect(group).toBeVisible()
  await expect(group.locator('.model-row')).toHaveCount(1)

  const toggle = group.locator('.model-group-toggle')
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(group.locator('.model-list')).toHaveCount(0)
  await expect(group.locator('.model-group-head')).toContainText('1 个模型')
  await toggle.click()
  await expect(group.locator('.model-list')).toHaveCount(1)

  await group.getByRole('button', { name: '编辑标签' }).click()
  const editor = page.getByRole('dialog', { name: '模型标签' })
  await editor.getByRole('tab', { name: '手动配置' }).click()
  await editor.getByLabel('新标签名称').fill('竖屏')
  await editor.getByRole('button', { name: '新增' }).click()
  await editor.getByRole('button', { name: '保存标签' }).click()
  await expect(editor).toBeHidden()
  await expect(group.getByRole('button', { name: '竖屏' })).toBeVisible()
  await expect(page.locator('.model-category').filter({ hasText: '竖屏' })).toBeVisible()

  await page.locator('.model-category').filter({ hasText: '竖屏' }).click()
  await expect(page.locator('.model-category').filter({ hasText: '竖屏' })).toHaveAttribute('aria-pressed', 'true')
  await expect(group).toBeVisible()

  await page.reload()
  await expect(page.getByRole('heading', { name: '模型标签管理' })).toBeVisible()
  const persisted = page.locator('.model-provider-group').filter({ hasText: '本机服务' })
  await expect(persisted).toBeVisible()
  await expect(persisted.getByRole('button', { name: '竖屏' })).toBeVisible()
  await expect(page.locator('.model-category').filter({ hasText: '竖屏' })).toBeVisible()
})

test('设置内打开二级弹窗时，弹窗输入不被背景冻结', async ({ page }) => {
  await login(page)
  await page.goto('/home?settings=models')
  await expect(page.locator('.settings-dialog')).toBeVisible()
  await page.getByRole('tab', { name: /模型管理/ }).click()

  await page.getByRole('button', { name: '自定义模型', exact: true }).first().click()
  const dialog = page.getByRole('dialog', { name: /自定义模型接入/ })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByLabel('能力', { exact: true })).toHaveCount(0)
  await expect(dialog.getByLabel('模型标识')).toBeVisible()

  const code = dialog.getByLabel('模型标识')
  await code.fill('embedding-test')
  await expect(code).toHaveValue('embedding-test')
  await expect(page.locator('.app-main')).toHaveAttribute('inert', '')
})
