import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { toAudioAssetRow, toSubtitleRow, toVoiceProfileRow } from '../audio/contract'
import { toRightRow } from '../compliance/contract'
import { toUserRow } from '../orgs/contract'
import { projectRef } from '../projects/registry'
import endpoints from './spec-endpoints.json'

/**
 * 规格页通用取数：`endpoint` 由 `views/specs.ts` 声明，全部指向后端真实路由。
 *
 * 只有两类改写：
 * 1. 后端路径需要项目参数的，改写成项目级路径（`scoped`）；
 * 2. 后端路径前缀不同的，直接改写（`renamed`）。
 */
const REGISTRY = endpoints as {
  scoped: Record<string, string>
  renamed: Record<string, string>
}

const SCOPED_ENDPOINTS: Record<string, string> = REGISTRY.scoped
const RENAMED_ENDPOINTS: Record<string, string> = REGISTRY.renamed

/** 真实回执与页面列名不同构的接口，取数后投影成页面行字段。 */
const ROW_MAPPERS: Record<string, (row: unknown) => Row> = {
  '/voice-profiles': toVoiceProfileRow,
  '/audio-assets': toAudioAssetRow,
  '/subtitles': toSubtitleRow,
  '/rights': toRightRow,
  '/users': toUserRow,
}

function shape<T extends { rows: Row[] }>(endpoint: string, result: T): T {
  const mapper = ROW_MAPPERS[endpoint]
  if (!mapper) return result
  return { ...result, rows: result.rows.map((row) => mapper(row)) }
}

export const specApi = {
  list: async (endpoint: string, params: Record<string, unknown> = {}) => {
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
