import { providerMatchesCategory, type ProviderCategoryKey } from './providerGroups'

export interface ProviderGroupSource {
  code: string
  name: string
  status?: string
  verifyStatus?: string
  capabilityCodes?: readonly string[]
}

export interface ProfileGroupSource {
  provider: string
  providerName?: string
  capability?: string
}

export interface ModelGroup<T extends ProfileGroupSource, P extends ProviderGroupSource> {
  providerCode: string
  providerName: string
  provider?: P
  models: T[]
}

export function filterProfilesByProviderCategory<T extends ProfileGroupSource, P extends ProviderGroupSource>(
  profiles: readonly T[],
  providers: readonly P[],
  category: 'all' | ProviderCategoryKey,
): T[] {
  if (category === 'all') return [...profiles]
  const providerByCode = new Map(providers.map((provider) => [provider.code, provider]))
  return profiles.filter((profile) => {
    const provider = providerByCode.get(profile.provider)
    const capabilities = provider?.capabilityCodes ?? (profile.capability ? [profile.capability] : [])
    return providerMatchesCategory(capabilities, category)
  })
}

/** 模型按供应商分组；分组顺序跟随后端供应商顺序，未知供应商追加到末尾。 */
export function groupProfilesByProvider<T extends ProfileGroupSource, P extends ProviderGroupSource>(
  profiles: readonly T[],
  providers: readonly P[],
): Array<ModelGroup<T, P>> {
  const providerByCode = new Map(providers.map((provider) => [provider.code, provider]))
  const order = new Map(providers.map((provider, index) => [provider.code, index]))
  const groups = new Map<string, ModelGroup<T, P>>()

  for (const profile of profiles) {
    const provider = providerByCode.get(profile.provider)
    const existing = groups.get(profile.provider)
    if (existing) {
      existing.models.push(profile)
      continue
    }
    groups.set(profile.provider, {
      providerCode: profile.provider,
      providerName: provider?.name ?? profile.providerName ?? '未关联供应商',
      provider,
      models: [profile],
    })
  }

  return [...groups.values()].sort((a, b) => {
    const left = order.get(a.providerCode) ?? Number.MAX_SAFE_INTEGER
    const right = order.get(b.providerCode) ?? Number.MAX_SAFE_INTEGER
    return left - right
  })
}
