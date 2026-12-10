import { http } from '../../api/client'

/** 供应商：密钥只回显掩码，明文不进入浏览器。 */
export interface ProviderRow {
  code: string
  name: string
  adapter: string
  kind: string
  endpoint: string
  auth: string
  masked: string
  capabilities: string
  capabilityCodes: string[]
  models: number
  test: string
  verifyStatus: string
  status: string
  timeoutSeconds: number
  updatedAt: string
  lastError: string
  pendingAdd: number
  pendingRemove: number
  upstreamCheckedAt: string
  upstreamHint: string
}

/** 能力行：models 为已登记档案数，routePrimary 为空即「未配置」。 */
export interface CapabilityRow {
  cap: string
  code: string
  use: string
  io: string
  unit: string
  models: number
  implemented: boolean
  submit_hint: string
  routePrimary: string
  routePrimaryId: string
  routeBackup: string
  routeBackupId: string
  routeFallback: string
  routeMode: string
  routeUpdatedAt: string
}

export interface ModelProfileRow {
  id: string
  provider: string
  providerName: string
  model: string
  cap: string
  capability: string
  status: string
  updatedAt: string
}

export interface ProviderPatch {
  base_url?: string
  api_key?: string
  status?: '启用' | '停用'
  timeout_seconds?: number
}

/** 新建供应商：能力范围与分类由设置页按业务分组换算后提交。 */
export interface ProviderCreatePayload {
  name: string
  adapter: 'openai_compatible' | 'litellm' | 'frame_sequence' | 'audio_gateway' | 'mock'
  base_url: string
  auth_type: 'bearer' | 'header' | 'none'
  auth_header?: string
  auth_scheme?: string
  api_key?: string
  capabilities?: string[]
  region?: string
  quota?: string
  timeout_seconds?: number
  /** LiteLLM 统一接入专用：厂商适配规则标识。 */
  vendor?: string
  /** LiteLLM 统一接入专用：接口版本（Azure 需要）。 */
  api_version?: string
  /** LiteLLM 统一接入专用：部署名（按部署寻址的厂商需要）。 */
  deployment?: string
  /** 供应商扩展配置：LiteLLM 的厂商、部署名与接口版本都放这里。 */
  extra_config?: Record<string, string>
}

export interface ProviderTestResult {
  provider: ProviderRow
  healthy: boolean
  detail: string
}

export interface ProfileCreate {
  provider: string
  model: string
  status?: '启用' | '待验证' | '停用'
  note?: string
}

export interface AutoRouteResult {
  filled?: Array<{ capability?: string }>
  skipped?: Array<{ capability?: string; reason?: string }>
}

/** 上游清单比对：只预览，不写库；保存时才把选中的模型登记成档案。 */
export interface ProviderModelPreview {
  provider: string
  endpoint: string
  upstream: string[]
  known: string[]
  new: string[]
  missing: string[]
}

export interface ProviderModelSyncResult {
  created: ModelProfileRow[]
  skipped: string[]
  routes: string[]
}

/** 能力路由变更前的任务影响：只统计执行中的任务，避免误判切换风险。 */
export interface CapabilityImpact {
  capability: string
  count: number
  tasks: Array<{ id: string; status: string }>
}

export interface CapabilityRouteUpdate {
  primary_id: string
  backup_id?: string
  fallback: string
  reason: string
}

/** 模型域：供应商、能力路由与模型档案，口径与后端模型注册表一致。 */
export const modelApi = {
  providers: () => http.get<ProviderRow[]>('/providers'),
  createProvider: (payload: ProviderCreatePayload) => http.post<ProviderRow>('/providers', payload),
  profiles: () => http.get<ModelProfileRow[]>('/model-profiles'),
  capabilities: () => http.get<CapabilityRow[]>('/capabilities'),
  updateProvider: (code: string, patch: ProviderPatch) =>
    http.patch<ProviderRow>(`/providers/${encodeURIComponent(code)}`, patch),
  testProvider: (code: string) =>
    http.post<ProviderTestResult>(`/providers/${encodeURIComponent(code)}/test`, {}),
  createProfile: (payload: ProfileCreate) => http.post<ModelProfileRow>('/model-profiles', payload),
  updateProfile: (id: string, patch: { status?: '启用' | '待验证' | '停用' }) =>
    http.patch<ModelProfileRow>(`/model-profiles/${encodeURIComponent(id)}`, patch),
  previewProviderModels: (code: string) =>
    http.get<ProviderModelPreview>(`/providers/${encodeURIComponent(code)}/model-preview`),
  syncProviderModels: (code: string, payload: { models: string[]; auto_route: boolean }) =>
    http.post<ProviderModelSyncResult>(`/providers/${encodeURIComponent(code)}/sync-models`, payload),
  capabilityImpact: (capability: string) =>
    http.get<CapabilityImpact>(`/capabilities/${encodeURIComponent(capability)}/impact`),
  updateRoute: (capability: string, payload: CapabilityRouteUpdate) =>
    http.post<CapabilityRow>(`/capabilities/${encodeURIComponent(capability)}/route`, payload),
  autoRoute: () => http.post<AutoRouteResult>('/capabilities/auto-route', {}),
}
