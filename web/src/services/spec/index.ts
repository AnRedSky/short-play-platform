import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'
import { toAudioAssetRow, toSubtitleRow, toVoiceProfileRow } from '../audio/contract'
import { toRightRow } from '../compliance/contract'
import { projectRef } from '../projects/registry'
import endpoints from './demo-endpoints.json'

/**
 * 规格页通用取数：`endpoint` 由 `views/specs.ts` 声明。
 *
 * 规格页早期是高保真样例，取数路径直接写演示数据集合。这里把三类情况收口：
 * 1. 后端已有同义接口但需要项目路径参数的，改写成真实项目级路径（`scoped`）；
 * 2. 后端路径前缀不同的，直接改写（`renamed`）；
 * 3. 后端尚未建的数据源集中登记在 `demo-endpoints.json`，真实模式给出可读提示，不再静默 404。
 */
type DemoEndpoint = { method: string; path: string; note?: string }
const REGISTRY = endpoints as {
  demo: DemoEndpoint[]
  scoped: Record<string, string>
  renamed: Record<string, string>
}

export const SPEC_DEMO_ENDPOINTS: readonly string[] = REGISTRY.demo
  .filter((item) => item.method === 'GET')
  .map((item) => item.path)
const SCOPED_ENDPOINTS: Record<string, string> = REGISTRY.scoped
const RENAMED_ENDPOINTS: Record<string, string> = REGISTRY.renamed

/** 真实回执与页面列名不同构的接口，取数后投影成页面行字段。 */
const ROW_MAPPERS: Record<string, (row: unknown) => Row> = {
  '/voice-profiles': toVoiceProfileRow,
  '/audio-assets': toAudioAssetRow,
  '/subtitles': toSubtitleRow,
  '/rights': toRightRow,
}

function shape<T extends { rows: Row[] }>(endpoint: string, result: T): T {
  const mapper = ROW_MAPPERS[endpoint]
  if (!mapper) return result
  return { ...result, rows: result.rows.map((row) => mapper(row)) }
}

export const specApi = {
  list: async (endpoint: string, params: Record<string, unknown> = {}) => {
    if (SPEC_DEMO_ENDPOINTS.includes(endpoint) && !isMockMode) {
      throw new Error(`该页面数据源尚未接入后端：${endpoint}`)
    }
    const scoped = SCOPED_ENDPOINTS[endpoint]
    if (scoped) {
      const project = String(params.project ?? '')
      if (!project) return { rows: [] as Row[], total: 0, page: 1, page_size: 0 }
      const { project: _project, ...rest } = params
      return http.list<Row>(scoped.replace('{project}', projectRef(project)), rest)
    }
    const result = await http.list<Row>(RENAMED_ENDPOINTS[endpoint] ?? endpoint, params)
    return shape(endpoint, result)
  },
}
