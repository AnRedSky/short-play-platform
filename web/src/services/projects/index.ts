import { http } from '../../api/client'
import type { Row } from '../types.ts'
import {
  toCreateDto,
  toProjectRow,
  toProjectSummary,
  toTransitionResult,
  toUpdateDto,
  type ProjectDto,
} from './contract'
import { projectRef, rememberProject, rememberProjects } from './registry'

/** 项目域：列表、创建、流水线、状态迁移。字段差异全部在 contract 层收敛。 */
export const projectApi = {
  list: async (params: Record<string, unknown> = { limit: 100 }) => {
    const result = await http.list<ProjectDto>('/projects', params)
    rememberProjects(result.rows)
    return { ...result, rows: result.rows.map(toProjectRow) }
  },
  create: async (payload: Record<string, unknown>) => {
    const body = toCreateDto(payload)
    const dto = await http.post<ProjectDto>('/projects', body)
    rememberProject(dto)
    return toProjectRow(dto)
  },
  update: async (id: string, patch: Record<string, unknown>) => {
    const body = toUpdateDto(patch)
    const dto = await http.patch<ProjectDto>(`/projects/${projectRef(id)}`, body)
    rememberProject(dto)
    return toProjectRow(dto)
  },
  /** 回收站：只列已删除项目，页面按删除时间与剩余天数展示。 */
  trash: async (params: Record<string, unknown> = { limit: 100 }) => {
    const result = await http.list<ProjectDto>('/projects/trash', params)
    return { ...result, rows: result.rows.map(toProjectRow) }
  },
  /** 删除预览：能删不能删、会带走多少关联对象，都在确认弹窗里先给用户看。 */
  deletionPreview: (id: string) =>
    http.get<Record<string, unknown>>(`/projects/${projectRef(id)}/deletion-preview`),
  /** 移入回收站：编号确认与原因走查询串，成功回空体。 */
  remove: (id: string, confirm: string, reason = '') => {
    const query = new URLSearchParams({ confirm, reason })
    return http.del<void>(`/projects/${projectRef(id)}?${query.toString()}`)
  },
  restore: async (id: string) => {
    const dto = await http.post<ProjectDto>(`/projects/${projectRef(id)}/restore`)
    rememberProject(dto)
    return toProjectRow(dto)
  },
  /** 彻底删除：只对回收站里的项目开放，仍要再输一次编号。 */
  purge: (id: string, confirm: string) => {
    const query = new URLSearchParams({ confirm })
    return http.del<void>(`/projects/${projectRef(id)}/purge?${query.toString()}`)
  },
  summary: async (id: string) =>
    toProjectSummary(await http.get<Record<string, unknown>>(`/projects/${projectRef(id)}/summary`)),
  /** 画像分布：题材、受众、风格、时长的项目数分布，与列表筛选同一可见范围。 */
  profileStats: async (dimension?: string) => {
    const data = await http.get<{ dimensions?: Row[] }>('/projects/profile-stats', {
      dimension,
    })
    return (data?.dimensions ?? []) as Row[]
  },
  /** 画像回填覆盖率：逐维度给出已标注与未标注，并附待人工补齐的项目清单。 */
  profileCoverage: async () => {
    const data = await http.get<Row>('/projects/profile-coverage')
    return data as Row
  },
  workflow: (id: string) => http.get<Row>(`/projects/${projectRef(id)}/workflow`),
  transition: async (id: string, action: string, reason?: string, expectedState?: string) => {
    const body: Record<string, unknown> = { action }
    if (reason) body.reason = reason
    if (expectedState) body.expected_state = expectedState
    return toTransitionResult(
      await http.post<Record<string, unknown>>(
        `/projects/${projectRef(id)}/transitions`,
        body,
      ),
    )
  },
  departments: () => http.list<Row>('/organizations/departments'),
  users: () => http.list<Row>('/users'),
}
