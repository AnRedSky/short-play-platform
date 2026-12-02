import { http } from '../../api/client'
import { FALLBACK_POLICY, uploadBlockReason, type UploadPolicy } from '../../composables/uploadGuard'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'
import { toAssetReferenceRow, toAssetRow, toCrossAssetRow, toKindLabels } from './contract'

/** 素材分类字典一年内不会变，取一次缓存；失败时退回内置标签，不阻断列表。 */
let kindLabelsCache: Promise<Record<string, string>> | null = null

/** 上传白名单与体积上限：与后端同一份口径，取一次缓存，失败退回内置清单。 */
let uploadPolicyCache: Promise<UploadPolicy> | null = null

/** 资产域：素材分类字典、项目素材库、引用关系与入库登记 */
export const assetApi = {
  /** 分类字典：种类、来源、状态、质检与授权口径由后端下发。 */
  catalog: () => http.get<Row>('/assets/catalog'),
  /** 上传白名单与上限：失败时退回内置清单，保证界面仍能给出提示。 */
  uploadPolicy: (): Promise<UploadPolicy> => {
    if (!uploadPolicyCache) {
      uploadPolicyCache = http
        .get<UploadPolicy>('/assets/upload-policy')
        .then((policy) => ({ ...FALLBACK_POLICY, ...policy }))
        .catch(() => FALLBACK_POLICY)
    }
    return uploadPolicyCache
  },
  list: async (project: string, limit = 100) => {
    const page = await http.list<Row>(`/projects/${projectRef(project)}/assets`, { page_size: limit })
    if (!kindLabelsCache) {
      kindLabelsCache = assetApi
        .catalog()
        .then((catalog) => toKindLabels(catalog))
        .catch(() => toKindLabels(null))
    }
    const labels = await kindLabelsCache
    return { ...page, rows: page.rows.map((row) => toAssetRow(row, labels)) }
  },
  references: async (id: string) => {
    const data = await http.get<Row[] | { items?: Row[] }>(`/assets/${encodeURIComponent(id)}/references`)
    const rows = Array.isArray(data) ? data : data.items ?? []
    return rows.map(toAssetReferenceRow)
  },
  /**
   * 跨项目检索：只在本人可见项目内查，按标题或编号匹配，可只看收藏。
   * 结果带归属项目与复用次数，页面据此判断能不能直接复用。
   */
  search: async (
    params: { q?: string; kind?: string; favorites?: boolean; projectId?: string; pageSize?: number } = {},
  ) => {
    const query: Record<string, string | number | boolean> = { page_size: params.pageSize ?? 50 }
    if (params.q) query.q = params.q
    if (params.kind) query.kind = params.kind
    if (params.favorites) query.favorites = true
    if (params.projectId) query.project_id = params.projectId
    const data = await http.get<Row>('/assets/search', query)
    if (!kindLabelsCache) {
      kindLabelsCache = assetApi
        .catalog()
        .then((catalog) => toKindLabels(catalog))
        .catch(() => toKindLabels(null))
    }
    const labels = await kindLabelsCache
    const items = Array.isArray(data?.items) ? (data.items as Row[]) : []
    return {
      rows: items.map((row) => toCrossAssetRow(row, labels)),
      total: Number(data?.total ?? items.length),
      scopeProjectCount: Number(data?.scope_project_count ?? 0),
      favoritesOnly: Boolean(data?.favorites_only),
    }
  },
  /** 收藏是个人的常用标记：只影响本人检索，不改素材归属。 */
  setFavorite: (id: string, favorited: boolean) =>
    favorited
      ? http.post<Row>(`/assets/${encodeURIComponent(id)}/favorite`, {})
      : http.del<Row>(`/assets/${encodeURIComponent(id)}/favorite`),
  /** 复用的本项目清单：只列引用，不含复制出来的副本。 */
  reuseList: (project: string) => http.get<Row>(`/projects/${projectRef(project)}/asset-reuse`),
  /** 建立复用：只提交源素材标识，后端只加引用、不复制文件。 */
  reuse: (project: string, assetId: string, note = '') =>
    http.post<Row>(`/projects/${projectRef(project)}/asset-reuse`, { asset_id: assetId, note }),
  /** 解除复用：只删引用，源素材文件与版本原样保留。 */
  unreuse: (project: string, referenceId: string) =>
    http.del<Row>(`/projects/${projectRef(project)}/asset-reuse/${encodeURIComponent(referenceId)}`),
  /**
   * 素材入库走三段式直传：签发会话 → 上传字节 → 完成登记。
   * 会话带单次上限与过期时间，完成登记后由后端探测尺寸与时长并写校验和，
   * 因此大文件不必挤在一次请求里，也能对上传结果做一致性校验。
   */
  upload: async (project: string, file: File, options: { title?: string; episodeNumber?: number } = {}) => {
    const ref = projectRef(project)
    // 提交前先按后端口径拦一次：类型不对不该等传完才被拒。
    const policy = await assetApi.uploadPolicy()
    const blocked = uploadBlockReason(file, policy)
    if (blocked) throw new Error(blocked)
    const session = await http.post<Row>(`/projects/${ref}/asset-uploads`, {
      filename: file.name,
      mime_type: file.type || 'application/octet-stream',
      title: options.title ?? '',
      episode_number: options.episodeNumber ?? null,
      max_bytes: file.size,
    })
    const uploadId = String(session.upload_id ?? '')
    if (!uploadId) throw new Error('上传会话未返回编号，请重试')
    const limit = Number(session.max_bytes ?? 0)
    if (limit > 0 && file.size > limit) {
      throw new Error(`文件超过本环境单次上传上限（${Math.round(limit / 1024 / 1024)} 兆），请先在本地压缩`)
    }
    const token = String(session.upload_url ?? '').split('token=')[1] ?? ''
    if (!token) throw new Error('上传会话未返回直传凭证，请重试')
    await http.put(`/asset-uploads/${uploadId}/content?token=${encodeURIComponent(token)}`, file, file.type || 'application/octet-stream')
    const checksum = await sha256Hex(file)
    return http.post<Row>(`/projects/${ref}/asset-uploads/${uploadId}/complete`, {
      ...(checksum ? { checksum } : {}),
      ...(options.title ? { title: options.title } : {}),
    })
  },
}

/**
 * 完成登记时的校验和：后端按同一算法比对，避免上传被截断。
 * 非安全上下文取不到摘要能力时返回空，登记仍可完成（由后端记录自身校验和）。
 */
async function sha256Hex(file: File): Promise<string | null> {
  if (!globalThis.crypto?.subtle) return null
  const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
  return Array.from(new Uint8Array(digest)).map((byte) => byte.toString(16).padStart(2, '0')).join('')
}

