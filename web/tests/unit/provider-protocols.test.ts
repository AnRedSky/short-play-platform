import { describe, expect, it } from 'vitest'
import {
  PROVIDER_PROTOCOL_PRESETS,
  providerProtocol,
} from '../../src/components/settings/providerProtocols'

describe('供应商接入协议模板', () => {
  it('协议列表覆盖主流兼容接入与专用适配器', () => {
    expect(PROVIDER_PROTOCOL_PRESETS.map((item) => item.key)).toEqual([
      'openai',
      'azure',
      'ollama',
      'vllm',
      'frame_sequence',
      'audio_gateway',
      'custom',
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
})
