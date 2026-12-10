import { describe, expect, it } from 'vitest'
import {
  PROVIDER_PROTOCOL_PRESETS,
  providerProtocol,
} from '../../src/components/settings/providerProtocols'

describe('供应商接入协议模板', () => {
  it('协议列表覆盖主流兼容接入、专用适配器与 LiteLLM 统一接入', () => {
    expect(PROVIDER_PROTOCOL_PRESETS.map((item) => item.key)).toEqual([
      'openai',
      'azure',
      'ollama',
      'vllm',
      'frame_sequence',
      'audio_gateway',
      'custom',
      'litellm_anthropic',
      'litellm_azure',
      'litellm_dashscope',
      'litellm_wenxin',
    ])
  })

  it('OpenAI 兼容模板使用通用能力集合与令牌认证', () => {
    const preset = providerProtocol('openai')
    expect(preset.adapter).toBe('openai_compatible')
    expect(preset.authType).toBe('bearer')
    expect(preset.authHeader).toBe('Authorization')
    expect(preset.capabilities).toContain('text_generation')
    expect(preset.capabilities).toContain('embedding')
  })

  it('Azure 使用 api-key 请求头，Ollama 默认无需认证', () => {
    expect(providerProtocol('azure')).toMatchObject({
      adapter: 'openai_compatible',
      authType: 'header',
      authHeader: 'api-key',
    })
    expect(providerProtocol('ollama')).toMatchObject({
      adapter: 'openai_compatible',
      authType: 'none',
    })
  })

  it('视频与音频走专用适配器，自定义协议保留自定义认证能力', () => {
    expect(providerProtocol('frame_sequence').capabilities).toEqual(['video_generation', 'image_generation'])
    expect(providerProtocol('audio_gateway').capabilities).toEqual(['music_generation', 'sound_effect'])
    expect(providerProtocol('custom').adapter).toBe('openai_compatible')
  })

  it('未知协议回退到通用兼容模板', () => {
    expect(providerProtocol('unknown').key).toBe('openai')
  })

  it('LiteLLM 模板带厂商标识与文本能力', () => {
    const preset = providerProtocol('litellm_anthropic')
    expect(preset.adapter).toBe('litellm')
    expect(preset.vendor).toBe('anthropic')
    expect(preset.capabilities).toEqual(['text_generation', 'reasoning'])
    expect(providerProtocol('litellm_azure').apiVersion).toBeTruthy()
    expect(providerProtocol('litellm_dashscope').vendor).toBe('dashscope')
    expect(providerProtocol('litellm_wenxin').vendor).toBe('wenxin')
  })
})
