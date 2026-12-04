import { describe, expect, it } from 'vitest'
import {
  PROVIDER_CATEGORIES,
  providerFamilies,
  providerMatchesCategory,
} from '../../src/components/settings/providerGroups'

describe('模型管理分类口径', () => {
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
    expect(providerMatchesCategory(['asr'], 'audio')).toBe(true)
    expect(providerMatchesCategory(['embedding'], 'embedding')).toBe(true)
  })

  it('预设六类分组，顺序固定', () => {
    expect(PROVIDER_CATEGORIES.map((item) => item.label)).toEqual([
      '多模态',
      '文本',
      '图像',
      '视频',
      '音频',
      '嵌入式',
    ])
  })
})
