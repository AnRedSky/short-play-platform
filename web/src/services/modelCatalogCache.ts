import type { ModelProfileRow, ProviderRow } from './models'

export interface CachedCatalogProvider {
  code: string
  name: string
  status: string
  verifyStatus: string
  capabilityCodes: string[]
}

export interface CachedCatalogModel {
  id: string
  provider: string
  providerName: string
  model: string
  capability: string
  cap: string
  status: string
  updatedAt: string
}

export interface CachedModelCatalog {
  version: 1
  savedAt: string
  providers: CachedCatalogProvider[]
  profiles: CachedCatalogModel[]
}

export interface LocalCatalogModel {
  id: string
  provider: string
  providerName: string
  model: string
  capability: string
  cap: string
  status: string
  updatedAt: string
}

const CATALOG_KEY = 'sp_model_catalog_v1'
const LOCAL_KEY = 'sp_local_models_v1'

function readJson<T>(key: string): T | null {
  if (typeof localStorage === 'undefined') return null
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : null
  } catch {
    return null
  }
}

function writeJson(key: string, value: unknown) {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // 缓存失败不影响在线模型管理，只影响未登录时能否看到上次同步的目录。
  }
}

/** 只缓存公开字段；端点、密钥、认证方式与超时都不落到本地目录。 */
export function cacheModelCatalog(providers: readonly ProviderRow[], profiles: readonly ModelProfileRow[]): void {
  const catalog: CachedModelCatalog = {
    version: 1,
    savedAt: new Date().toISOString(),
    providers: providers.map((provider) => ({
      code: provider.code,
      name: provider.name,
      status: provider.status,
      verifyStatus: provider.verifyStatus,
      capabilityCodes: [...(provider.capabilityCodes || [])],
    })),
    profiles: profiles.map((profile) => ({
      id: profile.id,
      provider: profile.provider,
      providerName: profile.providerName,
      model: profile.model,
      capability: profile.capability,
      cap: profile.cap,
      status: profile.status,
      updatedAt: profile.updatedAt,
    })),
  }
  writeJson(CATALOG_KEY, catalog)
}

export function readModelCatalog(): CachedModelCatalog {
  const parsed = readJson<Partial<CachedModelCatalog>>(CATALOG_KEY)
  if (!parsed || parsed.version !== 1 || !Array.isArray(parsed.providers) || !Array.isArray(parsed.profiles)) {
    return { version: 1, savedAt: '', providers: [], profiles: [] }
  }
  return {
    version: 1,
    savedAt: typeof parsed.savedAt === 'string' ? parsed.savedAt : '',
    providers: parsed.providers.filter((item) => Boolean(item?.code && item?.name)).map((item) => ({
      code: item.code,
      name: item.name,
      status: item.status || '启用',
      verifyStatus: item.verifyStatus || '未验证',
      capabilityCodes: Array.isArray(item.capabilityCodes) ? [...item.capabilityCodes] : [],
    })),
    profiles: parsed.profiles.filter((item) => Boolean(item?.id && item?.provider && item?.model)).map((item) => ({
      id: item.id,
      provider: item.provider,
      providerName: item.providerName || item.provider,
      model: item.model,
      capability: item.capability || '',
      cap: item.cap || '',
      status: item.status || '启用',
      updatedAt: item.updatedAt || '',
    })),
  }
}

function supplierCode(name: string): string {
  let hash = 0
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) % 1_000_000_007
  return `LOCAL-${hash.toString(36).toUpperCase()}`
}

export function localModels(): LocalCatalogModel[] {
  const parsed = readJson<LocalCatalogModel[]>(LOCAL_KEY)
  return Array.isArray(parsed)
    ? parsed.filter((item) => Boolean(item?.id && item?.provider && item?.model))
    : []
}

export function addLocalModel(input: { providerName: string; model: string; capability: string; cap: string }): LocalCatalogModel {
  const providerName = input.providerName.trim()
  const model = input.model.trim()
  if (!providerName) throw new Error('请填写供应商名称')
  if (!model) throw new Error('请填写模型标识')
  const provider = supplierCode(providerName)
  const existing = localModels()
  if (existing.some((item) => item.provider === provider && item.model === model)) {
    throw new Error('该供应商下已存在同名模型')
  }
  const row: LocalCatalogModel = {
    id: `local:${provider}:${model}`,
    provider,
    providerName,
    model,
    capability: input.capability,
    cap: input.cap,
    status: '本地',
    updatedAt: new Date().toISOString().slice(0, 10),
  }
  writeJson(LOCAL_KEY, [...existing, row])
  return row
}

export function removeLocalModel(id: string): void {
  const next = localModels().filter((item) => item.id !== id)
  writeJson(LOCAL_KEY, next)
}

export function mergeCatalog(
  cached: CachedModelCatalog,
  local: readonly LocalCatalogModel[],
): { providers: CachedCatalogProvider[]; profiles: CachedCatalogModel[] } {
  const providers = [...cached.providers]
  const profiles = [...cached.profiles]
  for (const row of local) {
    if (!providers.some((item) => item.code === row.provider)) {
      providers.push({
        code: row.provider,
        name: row.providerName,
        status: '本地',
        verifyStatus: '仅本机',
        capabilityCodes: row.capability ? [row.capability] : [],
      })
    }
    if (!profiles.some((item) => item.id === row.id)) profiles.push(row)
  }
  return { providers, profiles }
}
