import type { ProviderCreatePayload } from '../../services/models'

/**
 * 供应商接入协议模板：对齐主流开源网关（One API、New API、LiteLLM）的做法，
 * 以 OpenAI 兼容协议作为通用标准，保留帧序列与音频网关等专用适配器。
 */
export type ProviderProtocolKey =
  | 'openai'
  | 'azure'
  | 'ollama'
  | 'vllm'
  | 'frame_sequence'
  | 'audio_gateway'
  | 'custom'

export interface ProviderProtocolPreset {
  key: ProviderProtocolKey
  label: string
  description: string
  adapter: ProviderCreatePayload['adapter']
  authType: ProviderCreatePayload['auth_type']
  authHeader: string
  authScheme: string
  capabilities: readonly string[]
  endpointHint: string
}

const OPENAI_CAPABILITIES = [
  'text_generation',
  'reasoning',
  'image_generation',
  'image_edit',
  'tts',
  'embedding',
] as const

export const PROVIDER_PROTOCOL_PRESETS: readonly ProviderProtocolPreset[] = [
  {
    key: 'openai',
    label: 'OpenAI 兼容协议',
    description: '通用标准，覆盖多数厂商及聚合网关',
    adapter: 'openai_compatible',
    authType: 'bearer',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: OPENAI_CAPABILITIES,
    endpointHint:
      '示例：OpenAI https://api.openai.com/v1；深度求索 https://api.deepseek.com/v1；通义千问 https://dashscope.aliyuncs.com/compatible-mode/v1；智谱 https://open.bigmodel.cn/api/paas/v4；月之暗面 https://api.moonshot.cn/v1；硅基流动 https://api.siliconflow.cn/v1；开放路由 https://openrouter.ai/api/v1',
  },
  {
    key: 'azure',
    label: 'Azure OpenAI 协议',
    description: '使用 api-key 请求头与部署级端点',
    adapter: 'openai_compatible',
    authType: 'header',
    authHeader: 'api-key',
    authScheme: '',
    capabilities: OPENAI_CAPABILITIES,
    endpointHint: '示例：https://<资源名>.openai.azure.com/openai/deployments/<部署名>',
  },
  {
    key: 'ollama',
    label: 'Ollama 本地协议',
    description: '本地模型服务，默认无需认证',
    adapter: 'openai_compatible',
    authType: 'none',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: OPENAI_CAPABILITIES,
    endpointHint: '示例：http://127.0.0.1:11434/v1',
  },
  {
    key: 'vllm',
    label: 'vLLM / LocalAI 自托管',
    description: '兼容 OpenAI 协议的自托管推理服务',
    adapter: 'openai_compatible',
    authType: 'bearer',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: OPENAI_CAPABILITIES,
    endpointHint: '示例：vLLM http://127.0.0.1:8000/v1；LocalAI http://127.0.0.1:8080/v1',
  },
  {
    key: 'frame_sequence',
    label: '视频帧序列协议',
    description: '关键帧生成与本地合帧，适合视频模型',
    adapter: 'frame_sequence',
    authType: 'none',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: ['video_generation', 'image_generation'],
    endpointHint: '填写视频模型服务的兼容端点；无认证时密钥可留空',
  },
  {
    key: 'audio_gateway',
    label: '音频网关协议',
    description: '配乐与音效专用网关',
    adapter: 'audio_gateway',
    authType: 'bearer',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: ['music_generation', 'sound_effect'],
    endpointHint: '填写音频网关地址，通常以 /v1 结尾',
  },
  {
    key: 'custom',
    label: '自定义兼容协议',
    description: '自定义认证头与前缀，适配私有网关',
    adapter: 'openai_compatible',
    authType: 'bearer',
    authHeader: 'Authorization',
    authScheme: 'Bearer',
    capabilities: OPENAI_CAPABILITIES,
    endpointHint: '填写私有网关的兼容端点，并按网关要求填写认证方式、请求头与前缀',
  },
]

export function providerProtocol(key: string): ProviderProtocolPreset {
  return PROVIDER_PROTOCOL_PRESETS.find((item) => item.key === key) ?? PROVIDER_PROTOCOL_PRESETS[0]
}
