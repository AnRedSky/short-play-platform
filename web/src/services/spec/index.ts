import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { toAudioAssetRow, toSubtitleRow, toVoiceProfileRow } from '../audio/contract'
import { toRightRow } from '../compliance/contract'
import { toUserRow, toDepartmentRows, toMemberRow } from '../orgs/contract'
import { orgApi } from '../orgs'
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
  '/organizations/members': toMemberRow,
}

/**
 * 少数页面要看的名字不在本接口里（部门只回负责人编号），取完主表再补一次辅助表。
 * 辅助表读失败不影响主表：名称位置写明读不到，而不是把整页打成失败。
 */
const ROW_ENRICHERS: Record<string, (rows: Row[]) => Promise<Row[]>> = {
  '/departments': async (rows) => {
    let users: Row[] | null = null
    try {
      users = (await orgApi.users()).rows.map(toUserRow)
    } catch {
      users = null
    }
    return toDepartmentRows(rows, users)
  },
  /**
   * 角色列表只回编号、编码与名称，权限项在角色详情里。
   * 角色页要显示数量与清单，就逐个回读一次；读不到的行保留原样，页面退到前端映射。
   */
  '/roles': async (rows) => {
    const detailed = await Promise.all(rows.map(async (row) => {
      try {
        const detail = await http.get<Row>(`/roles/${String(row.id)}`)
        const permissions = Array.isArray(detail.permissions) ? detail.permissions.map((item) => String(item)) : []
        return { ...row, permissions, permCount: permissions.length }
      } catch {
        return row
      }
    }))
    return detailed
  },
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
      const rest = { ...params }
      delete rest.project
      return http.list<Row>(scoped.replace('{project}', projectRef(project)), rest)
    }
    const result = await http.list<Row>(RENAMED_ENDPOINTS[endpoint] ?? endpoint, params)
    const shaped = shape(endpoint, result)
    const enrich = ROW_ENRICHERS[endpoint]
    if (!enrich) return shaped
    // 辅助表出问题不能把主表打成失败：退回原行，名称位置仍由页面显示为缺省。
    try {
      return { ...shaped, rows: await enrich(shaped.rows) }
    } catch {
      return shaped
    }
  },
}
