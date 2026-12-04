import { describe, expect, it } from 'vitest'
import {
  filterProfilesByProviderCategory,
  groupProfilesByProvider,
} from '../../src/components/settings/modelGroups'

const providers = [
  {
    code: 'PRV-01',
    name: '本地多模态网关',
    status: '启用',
    verifyStatus: '已验证',
    capabilityCodes: ['text_generation', 'image_generation', 'tts'],
  },
  {
    code: 'PRV-02',
    name: '视频供应商',
    status: '启用',
    verifyStatus: '已验证',
    capabilityCodes: ['video_generation'],
  },
]

const profiles = [
  { id: 'm1', provider: 'PRV-01', providerName: '本地多模态网关', capability: 'text_generation' },
  { id: 'm2', provider: 'PRV-02', providerName: '视频供应商', capability: 'video_generation' },
  { id: 'm3', provider: 'PRV-01', providerName: '本地多模态网关', capability: 'image_generation' },
]

describe('模型按供应商分组', () => {
  it('按供应商聚合并保持供应商顺序', () => {
    const groups = groupProfilesByProvider(profiles, providers)
    expect(groups.map((group) => group.providerCode)).toEqual(['PRV-01', 'PRV-02'])
    expect(groups[0].models.map((model) => model.id)).toEqual(['m1', 'm3'])
    expect(groups[1].models.map((model) => model.id)).toEqual(['m2'])
    expect(groups[0].providerName).toBe('本地多模态网关')
  })

  it('未知供应商追加到末尾，并使用模型档案里的供应商名', () => {
    const groups = groupProfilesByProvider(
      [...profiles, { id: 'm4', provider: 'PRV-99', providerName: '历史供应商', capability: 'tts' }],
      providers,
    )
    expect(groups.at(-1)?.providerCode).toBe('PRV-99')
    expect(groups.at(-1)?.providerName).toBe('历史供应商')
  })
})

describe('模型管理分类筛选', () => {
  it('按供应商能力分类筛选模型：同一供应商的模型整体归入其能力分类', () => {
    expect(filterProfilesByProviderCategory(profiles, providers, 'text').map((item) => item.id)).toEqual(['m1', 'm3'])
    expect(filterProfilesByProviderCategory(profiles, providers, 'image').map((item) => item.id)).toEqual(['m1', 'm3'])
    expect(filterProfilesByProviderCategory(profiles, providers, 'video').map((item) => item.id)).toEqual(['m2'])
    expect(filterProfilesByProviderCategory(profiles, providers, 'multimodal').map((item) => item.id)).toEqual([
      'm1',
      'm3',
    ])
  })

  it('全部不改变模型集合', () => {
    expect(filterProfilesByProviderCategory(profiles, providers, 'all')).toHaveLength(3)
  })

  it('供应商缺失时按模型自身能力兜底，无法命中多模态', () => {
    const orphan = [{ id: 'm4', provider: 'PRV-99', providerName: '历史供应商', capability: 'embedding' }]
    expect(filterProfilesByProviderCategory(orphan, providers, 'embedding')).toHaveLength(1)
    expect(filterProfilesByProviderCategory(orphan, providers, 'multimodal')).toHaveLength(0)
  })
})
