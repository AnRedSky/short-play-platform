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
  description: string
}

export const PROVIDER_CATEGORIES: readonly ProviderCategory[] = [
  {
    key: 'multimodal',
    label: '多模态',
    description: '同时覆盖文本、图像、音频中的两类以上',
  },
  {
    key: 'text',
    label: '文本',
    description: '剧本、推理与结构化文本',
  },
  {
    key: 'image',
    label: '图像',
    description: '人物、场景、分镜与局部重绘',
  },
  {
    key: 'video',
    label: '视频',
    description: '镜头动态与成片片段',
  },
  {
    key: 'audio',
    label: '音频',
    description: '配音、旁白与音色',
  },
  {
    key: 'embedding',
    label: '嵌入式',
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
