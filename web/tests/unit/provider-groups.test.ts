import { describe, expect, it } from 'vitest'
import {
  PROVIDER_CATEGORIES,
  capabilitiesForCategory,
  filterProvidersByCategory,
  providerFamilies,
  providerMatchesCategory,
} from '../../src/components/settings/providerGroups'

describe('供应商能力分类', () => {
  it('文本与推理归入文本分类，图像生成与编辑归入图像分类', () => {
    expect(providerFamilies(['text_generation', 'reasoning'])).toEqual(new Set(['text']))
    expect(providerFamilies(['image_generation', 'image_edit'])).toEqual(new Set(['image']))
  })

  it('覆盖两类以上真实模态时归入多模态，嵌入式不计入模态数量', () => {
    expect(providerMatchesCategory(['text_generation', 'image_generation'], 'multimodal')).toBe(true)
    expect(providerMatchesCategory(['text_generation', 'embedding'], 'multimodal')).toBe(false)
  })

  it('视频、音频与嵌入式各自独立匹配', () => {
    expect(providerMatchesCategory(['video_generation'], 'video')).toBe(true)
    expect(providerMatchesCategory(['tts', 'sound_effect'], 'audio')).toBe(true)
    expect(providerMatchesCategory(['embedding'], 'embedding')).toBe(true)
  })

  it('按分类筛选时保留原顺序，并允许一个供应商命中多个分类', () => {
    const providers = [
      { code: 'A', capabilityCodes: ['text_generation', 'image_generation'] },
      { code: 'B', capabilityCodes: ['video_generation'] },
      { code: 'C', capabilityCodes: ['text_generation'] },
    ]
    expect(filterProvidersByCategory(providers, 'text').map((item) => item.code)).toEqual(['A', 'C'])
    expect(filterProvidersByCategory(providers, 'image').map((item) => item.code)).toEqual(['A'])
    expect(filterProvidersByCategory(providers, 'multimodal').map((item) => item.code)).toEqual(['A'])
  })

  it('预设六类分组，新增供应商时按分类得到合法能力集合', () => {
    expect(PROVIDER_CATEGORIES.map((item) => item.label)).toEqual([
      '多模态',
      '文本',
      '图像',
      '视频',
      '音频',
      '嵌入式',
    ])
    expect(capabilitiesForCategory('video')).toEqual(['video_generation'])
    expect(capabilitiesForCategory('embedding')).toEqual(['embedding'])
    expect(capabilitiesForCategory('audio')).toEqual(['tts'])
    expect(providerMatchesCategory(['asr'], 'audio')).toBe(true)
    expect(capabilitiesForCategory('multimodal')).toContain('text_generation')
    expect(capabilitiesForCategory('multimodal')).toContain('embedding')
  })
})
