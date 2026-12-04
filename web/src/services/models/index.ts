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

export interface ProviderTestResult {
  provider: ProviderRow
  healthy: boolean
  detail: string
}

export interface ProfileCreate {
  provider: string
  model: string
  cap: string
  status?: '启用' | '待验证' | '停用'
  note?: string
}

export interface AutoRouteResult {
  filled?: Array<{ capability?: string }>
  skipped?: Array<{ capability?: string; reason?: string }>
}

/** 模型域：供应商、能力路由与模型档案，口径与后端模型注册表一致。 */
export const modelApi = {
  providers: () => http.get<ProviderRow[]>('/providers'),
  profiles: () => http.get<ModelProfileRow[]>('/model-profiles'),
  capabilities: () => http.get<CapabilityRow[]>('/capabilities'),
  updateProvider: (code: string, patch: ProviderPatch) =>
    http.patch<ProviderRow>(`/providers/${encodeURIComponent(code)}`, patch),
  testProvider: (code: string) =>
    http.post<ProviderTestResult>(`/providers/${encodeURIComponent(code)}/test`, {}),
  createProfile: (payload: ProfileCreate) => http.post<ModelProfileRow>('/model-profiles', payload),
  autoRoute: () => http.post<AutoRouteResult>('/capabilities/auto-route', {}),
}
