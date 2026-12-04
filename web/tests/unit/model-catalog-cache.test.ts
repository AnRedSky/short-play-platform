import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  addLocalModel,
  cacheModelCatalog,
  localModels,
  mergeCatalog,
  readModelCatalog,
  removeLocalModel,
} from '../../src/services/modelCatalogCache'
import type { ModelProfileRow, ProviderRow } from '../../src/services/models'

function memoryStorage(): Storage {
  const values = new Map<string, string>()
  return {
    get length() {
      return values.size
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => [...values.keys()][index] ?? null,
    removeItem: (key) => void values.delete(key),
    setItem: (key, value) => void values.set(key, value),
  }
}

const provider = {
  code: 'PRV-01',
  name: '本地网关',
  adapter: 'openai_compatible',
  kind: '兼容协议',
  endpoint: 'https://secret.example.com/v1',
  auth: '令牌',
  masked: '••••1234',
  capabilities: '文本',
  capabilityCodes: ['text_generation'],
  models: 1,
  test: '2026-12-04',
  verifyStatus: '已验证',
  status: '启用',
  timeoutSeconds: 30,
  updatedAt: '2026-12-04',
  lastError: '',
  pendingAdd: 0,
  pendingRemove: 0,
  upstreamCheckedAt: '',
  upstreamHint: '',
} satisfies ProviderRow

const profile = {
  id: 'MDL-01',
  provider: 'PRV-01',
  providerName: '本地网关',
  model: 'qwen-vl-max',
  cap: '文本生成',
  capability: 'text_generation',
  status: '启用',
  updatedAt: '2026-12-04',
} satisfies ModelProfileRow

describe('模型目录本地快照', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage())
  })

  it('缓存时只保留公开目录字段，不落端点与密钥', () => {
    cacheModelCatalog([provider], [profile])
    const raw = localStorage.getItem('sp_model_catalog_v1') || ''
    expect(raw).not.toContain('secret.example.com')
    expect(raw).not.toContain('••••1234')
    const catalog = readModelCatalog()
    expect(catalog.providers[0]).toMatchObject({ code: 'PRV-01', name: '本地网关', capabilityCodes: ['text_generation'] })
    expect(catalog.profiles[0]).toMatchObject({ model: 'qwen-vl-max', providerName: '本地网关' })
  })

  it('本机模型可添加、合并到供应商分组并移除', () => {
    const row = addLocalModel({ providerName: '本机服务', model: 'local-vl', capability: 'text_generation', cap: '文本生成' })
    expect(localModels()).toHaveLength(1)
    expect(() => addLocalModel({ providerName: '本机服务', model: 'local-vl', capability: 'text_generation', cap: '文本生成' })).toThrow(
      '同名模型',
    )

    const merged = mergeCatalog(readModelCatalog(), localModels())
    expect(merged.providers.some((item) => item.name === '本机服务' && item.status === '本地')).toBe(true)
    expect(merged.profiles.some((item) => item.id === row.id)).toBe(true)

    removeLocalModel(row.id)
    expect(localModels()).toHaveLength(0)
  })
})
