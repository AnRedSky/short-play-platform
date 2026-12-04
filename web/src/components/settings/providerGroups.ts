/** 供应商分类：与默认模型能力保持同一套业务口径，避免页面各写一份标签。 */
export type ProviderCategoryKey =
  | 'multimodal'
  | 'text'
  | 'image'
  | 'video'
  | 'audio'
  | 'embedding'

export interface ProviderCategory {
  key: ProviderCategoryKey
  label: string
  /** 新建供应商时按分类登记的能力集合；多模态取兼容适配器可执行的全集。 */
  capabilities: readonly string[]
  description: string
}

export const PROVIDER_CATEGORIES: readonly ProviderCategory[] = [
  {
    key: 'multimodal',
    label: '多模态',
    capabilities: [
      'text_generation',
      'reasoning',
      'image_generation',
      'image_edit',
      'tts',
      'embedding',
    ],
    description: '同时覆盖文本、图像、音频与嵌入式中的两类以上',
  },
  {
    key: 'text',
    label: '文本',
    capabilities: ['text_generation', 'reasoning'],
    description: '剧本、推理与结构化文本',
  },
  {
    key: 'image',
    label: '图像',
    capabilities: ['image_generation', 'image_edit'],
    description: '人物、场景、分镜与局部重绘',
  },
  {
    key: 'video',
    label: '视频',
    capabilities: ['video_generation'],
    description: '镜头动态与成片片段',
  },
  {
    key: 'audio',
    label: '音频',
    capabilities: ['tts'],
    description: '配音、旁白与音色',
  },
  {
    key: 'embedding',
    label: '嵌入式',
    capabilities: ['embedding'],
    description: '语义检索与知识库向量',
  },
]

const CAPABILITY_FAMILY: Record<string, ProviderCategoryKey> = {
  text_generation: 'text',
  reasoning: 'text',
  image_generation: 'image',
  image_edit: 'image',
  video_generation: 'video',
  tts: 'audio',
  asr: 'audio',
  music_generation: 'audio',
  sound_effect: 'audio',
  embedding: 'embedding',
}

/** 多模态只看真正的模态，不把嵌入式算作第二种模态。 */
const MODALITY_KEYS: ReadonlySet<ProviderCategoryKey> = new Set(['text', 'image', 'video', 'audio'])

export function providerFamilies(capabilities: readonly string[] | undefined): Set<ProviderCategoryKey> {
  const families = new Set<ProviderCategoryKey>()
  for (const code of capabilities ?? []) {
    const family = CAPABILITY_FAMILY[code]
    if (family) families.add(family)
  }
  return families
}

export function providerMatchesCategory(
  capabilities: readonly string[] | undefined,
  category: ProviderCategoryKey,
): boolean {
  const families = providerFamilies(capabilities)
  if (category === 'multimodal') {
    return [...families].filter((family) => MODALITY_KEYS.has(family)).length >= 2
  }
  return families.has(category)
}

export function filterProvidersByCategory<T extends { capabilityCodes?: readonly string[] }>(
  providers: readonly T[],
  category: ProviderCategoryKey,
): T[] {
  return providers.filter((provider) => providerMatchesCategory(provider.capabilityCodes, category))
}

/** 建供应商时按分类选择能力；多模态不能把视频塞进兼容适配器，视频走独立适配器。 */
export function capabilitiesForCategory(category: ProviderCategoryKey): string[] {
  return [...(PROVIDER_CATEGORIES.find((item) => item.key === category)?.capabilities ?? [])]
}
