import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import {
  autoTagsForModel,
  modelTagKey,
  useModelTagsStore,
} from '../../src/stores/modelTags'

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

const fresh = () => {
  setActivePinia(createPinia())
  return useModelTagsStore()
}

describe('模型标签自动识别', () => {
  it('按能力映射基础标签，并从模型名识别多模态', () => {
    expect(autoTagsForModel({ provider: 'P1', model: 'qwen-vl-max', capability: 'text_generation' })).toEqual([
      'multimodal',
      'text',
    ])
    expect(autoTagsForModel({ provider: 'P1', model: 'flux-image', capability: 'image_generation' })).toEqual(['image'])
    expect(autoTagsForModel({ provider: 'P1', model: 'video-gen-1', capability: 'video_generation' })).toEqual(['video'])
    expect(autoTagsForModel({ provider: 'P1', model: 'bge-m3', capability: 'embedding' })).toEqual(['embedding'])
  })

  it('模型能力缺失时回退供应商能力，并在两类真实模态时补多模态', () => {
    expect(
      autoTagsForModel({
        provider: 'P1',
        model: 'unknown-model',
        providerCapabilities: ['text_generation', 'image_generation', 'tts'],
      }),
    ).toEqual(['multimodal', 'text', 'image'])
  })
})

describe('模型标签持久化', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', memoryStorage())
  })

  it('默认使用自动识别，设置手动标签后按模型键持久化', () => {
    const store = fresh()
    const key = modelTagKey({ provider: 'PRV-01', model: 'qwen-vl-max' })
    expect(store.modeFor(key)).toBe('auto')

    store.addCustomTag('重点')
    store.setManual(key, ['text', 'custom:重点', 'text'])
    expect(store.modeFor(key)).toBe('manual')
    expect(store.tagsFor({ provider: 'PRV-01', model: 'qwen-vl-max', capability: 'text_generation' })).toEqual([
      'text',
      'custom:重点',
    ])

    const restarted = fresh()
    expect(restarted.modeFor(key)).toBe('manual')
    expect(restarted.tagsFor({ provider: 'PRV-01', model: 'qwen-vl-max', capability: 'text_generation' })).toEqual([
      'text',
      'custom:重点',
    ])
  })

  it('切回自动识别会删除手动记录，重新按特征计算', () => {
    const store = fresh()
    const key = modelTagKey({ provider: 'PRV-01', model: 'flux-image' })
    store.setManual(key, ['video'])
    expect(store.tagsFor({ provider: 'PRV-01', model: 'flux-image', capability: 'image_generation' })).toEqual(['video'])
    store.useAuto(key)
    expect(store.modeFor(key)).toBe('auto')
    expect(store.tagsFor({ provider: 'PRV-01', model: 'flux-image', capability: 'image_generation' })).toEqual(['image'])
  })

  it('自定义标签支持新增、重命名和删除，删除会清理模型绑定', () => {
    const store = fresh()
    const tag = store.addCustomTag('高并发')
    const key = modelTagKey({ provider: 'P1', model: 'm1' })
    store.setManual(key, [tag.key])
    expect(store.customTags.map((item) => item.label)).toEqual(['高并发'])

    store.renameCustomTag(tag.key, '高吞吐')
    expect(store.definition(tag.key)?.label).toBe('高吞吐')
    expect(store.tagsFor({ provider: 'P1', model: 'm1' })).toEqual([tag.key])

    store.removeCustomTag(tag.key)
    expect(store.customTags).toHaveLength(0)
    expect(store.recordFor(key)?.tags).toEqual([])
  })

  it('拒绝空标签、超长标签与同名标签', () => {
    const store = fresh()
    expect(() => store.addCustomTag('  ')).toThrow('请输入标签名称')
    expect(() => store.addCustomTag('一二三四五六七八九十一二三')).toThrow('不能超过')
    store.addCustomTag('重点')
    expect(() => store.addCustomTag('重点')).toThrow('同名标签')
  })
})
