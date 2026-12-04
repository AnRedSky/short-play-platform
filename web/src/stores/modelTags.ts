import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

export type ModelTagMode = 'auto' | 'manual'
export type ModelTagTone = 'multi' | 'text' | 'image' | 'video' | 'audio' | 'embedding' | 'custom'

export interface ModelTagDefinition {
  key: string
  label: string
  builtin: boolean
  tone: ModelTagTone
}

export interface ModelTagRecord {
  mode: ModelTagMode
  tags: string[]
  updatedAt: string
}

export interface ModelTagState {
  version: 1
  records: Record<string, ModelTagRecord>
  customTags: ModelTagDefinition[]
}

export interface TagModelInput {
  provider: string
  providerName?: string
  model: string
  capability?: string
  providerCapabilities?: readonly string[]
}

export interface TagProvider {
  code: string
  name: string
  status?: string
  verifyStatus?: string
  capabilityCodes?: readonly string[]
}

export interface TagProfile extends TagModelInput {
  id: string
  providerName: string
  model: string
  capability: string
  cap?: string
  status?: string
  updatedAt?: string
}

const STORAGE_KEY = 'sp_model_tags_v1'
const CUSTOM_LABEL_MAX = 12

export const BUILTIN_MODEL_TAGS: readonly ModelTagDefinition[] = [
  { key: 'multimodal', label: '多模态', builtin: true, tone: 'multi' },
  { key: 'text', label: '文本', builtin: true, tone: 'text' },
  { key: 'image', label: '图像', builtin: true, tone: 'image' },
  { key: 'video', label: '视频', builtin: true, tone: 'video' },
  { key: 'audio', label: '音频', builtin: true, tone: 'audio' },
  { key: 'embedding', label: '嵌入式', builtin: true, tone: 'embedding' },
]

const CAPABILITY_TAGS: Record<string, string> = {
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

const NAME_RULES: Array<[RegExp, string]> = [
  [/(?:^|[-_/])(?:vl|vision|omni|multimodal)(?:$|[-_/])/, 'multimodal'],
  [/embed|bge-|text-embedding|gte-|e5-/, 'embedding'],
  [/flux|sdxl|stable-diffusion|dall-e|midjourney|kolors|seedream/, 'image'],
  [/sora|veo|kling|runway|hunyuanvideo|wan2|video-gen|video/, 'video'],
  [/tts|voice|audio|music|sound|whisper|asr|crisp/, 'audio'],
]

export function modelTagKey(model: Pick<TagModelInput, 'provider' | 'model'>): string {
  return `${model.provider}::${model.model}`
}

/** 自动识别：优先看模型能力，再看模型名中的稳定特征；命中两类真实模态时补多模态。 */
export function autoTagsForModel(model: TagModelInput): string[] {
  const tags = new Set<string>()
  const capabilityTags = model.capability ? CAPABILITY_TAGS[model.capability] : undefined
  if (capabilityTags) tags.add(capabilityTags)
  if (!tags.size && model.providerCapabilities?.length) {
    for (const capability of model.providerCapabilities) {
      const mapped = CAPABILITY_TAGS[capability]
      if (mapped) tags.add(mapped)
      if (tags.size >= 2) break
    }
  }
  const name = model.model.toLowerCase()
  for (const [pattern, tag] of NAME_RULES) {
    if (pattern.test(name)) tags.add(tag)
  }
  const modalities = ['text', 'image', 'video', 'audio'].filter((tag) => tags.has(tag))
  if (modalities.length >= 2) tags.add('multimodal')
  return BUILTIN_MODEL_TAGS.filter((tag) => tags.has(tag.key)).map((tag) => tag.key)
}

function emptyState(): ModelTagState {
  return { version: 1, records: {}, customTags: [] }
}

function readState(): ModelTagState {
  if (typeof localStorage === 'undefined') return emptyState()
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return emptyState()
    const parsed = JSON.parse(raw) as Partial<ModelTagState> | null
    if (!parsed || parsed.version !== 1 || typeof parsed.records !== 'object') return emptyState()
    const customTags = Array.isArray(parsed.customTags)
      ? parsed.customTags
          .filter((tag): tag is ModelTagDefinition => Boolean(tag && typeof tag.key === 'string' && typeof tag.label === 'string'))
          .map((tag) => ({
            key: tag.key,
            label: tag.label.slice(0, CUSTOM_LABEL_MAX),
            builtin: false,
            tone: 'custom' as const,
          }))
      : []
    const records: Record<string, ModelTagRecord> = {}
    for (const [key, value] of Object.entries(parsed.records)) {
      if (!value || (value.mode !== 'auto' && value.mode !== 'manual')) continue
      records[key] = {
        mode: value.mode,
        tags: Array.isArray(value.tags) ? value.tags.filter((tag) => typeof tag === 'string') : [],
        updatedAt: typeof value.updatedAt === 'string' ? value.updatedAt : '',
      }
    }
    return { version: 1, records, customTags }
  } catch {
    return emptyState()
  }
}

function persist(state: ModelTagState) {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch {
    // 隐私模式或容量满时只影响本地标签，不应阻断标签编辑本身。
  }
}

function normalizedLabel(value: string): string {
  return value.trim().replace(/\s+/g, ' ')
}

export const useModelTagsStore = defineStore('modelTags', () => {
  const state = ref<ModelTagState>(readState())
  const customTags = computed(() => state.value.customTags)
  const allTags = computed<ModelTagDefinition[]>(() => [...BUILTIN_MODEL_TAGS, ...state.value.customTags])

  function definition(key: string): ModelTagDefinition | undefined {
    return allTags.value.find((tag) => tag.key === key)
  }

  function recordFor(key: string): ModelTagRecord | null {
    return state.value.records[key] ?? null
  }

  function modeFor(key: string): ModelTagMode {
    return state.value.records[key]?.mode ?? 'auto'
  }

  function tagsFor(model: TagModelInput): string[] {
    const key = modelTagKey(model)
    const record = state.value.records[key]
    if (record?.mode === 'manual') {
      return record.tags.filter((tag) => Boolean(definition(tag)))
    }
    return autoTagsForModel(model)
  }

  function setManual(key: string, tags: readonly string[]) {
    const valid = [...new Set(tags.filter((tag) => Boolean(definition(tag))))]
    state.value.records[key] = {
      mode: 'manual',
      tags: valid,
      updatedAt: new Date().toISOString(),
    }
    persist(state.value)
  }

  function useAuto(key: string) {
    delete state.value.records[key]
    persist(state.value)
  }

  function addCustomTag(label: string): ModelTagDefinition {
    const next = normalizedLabel(label)
    if (!next) throw new Error('请输入标签名称')
    if (next.length > CUSTOM_LABEL_MAX) throw new Error(`标签名称不能超过 ${CUSTOM_LABEL_MAX} 个字符`)
    if (allTags.value.some((tag) => tag.label === next)) throw new Error('已存在同名标签')
    const tag: ModelTagDefinition = {
      key: `custom:${next}`,
      label: next,
      builtin: false,
      tone: 'custom',
    }
    state.value.customTags.push(tag)
    persist(state.value)
    return tag
  }

  function renameCustomTag(key: string, label: string) {
    const tag = state.value.customTags.find((item) => item.key === key)
    if (!tag) throw new Error('自定义标签不存在')
    const next = normalizedLabel(label)
    if (!next) throw new Error('请输入标签名称')
    if (next.length > CUSTOM_LABEL_MAX) throw new Error(`标签名称不能超过 ${CUSTOM_LABEL_MAX} 个字符`)
    if (allTags.value.some((item) => item.key !== key && item.label === next)) {
      throw new Error('已存在同名标签')
    }
    tag.label = next
    persist(state.value)
  }

  function removeCustomTag(key: string) {
    const index = state.value.customTags.findIndex((item) => item.key === key)
    if (index < 0) return
    state.value.customTags.splice(index, 1)
    for (const record of Object.values(state.value.records)) {
      record.tags = record.tags.filter((tag) => tag !== key)
    }
    persist(state.value)
  }

  return {
    state,
    customTags,
    allTags,
    definition,
    recordFor,
    modeFor,
    tagsFor,
    setManual,
    useAuto,
    addCustomTag,
    renameCustomTag,
    removeCustomTag,
  }
})

export const MODEL_TAG_STORAGE_KEY = STORAGE_KEY
