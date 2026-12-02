import type { Row } from '../types.ts'

/**
 * 素材域的真实后端投影。
 *
 * 后端以 `kind`、英文状态码与字节数描述素材，页面按“分类/规格/中文状态/放行口径”
 * 消费数据。差异只在这一层收敛，mock 分支仍直接返回种子行。
 */
const KIND_CATEGORY: Record<string, string> = {
  image: '图片资产',
  video: '成片与交付资产',
  audio: '音频资产',
  subtitle: '字幕资产',
  document: '文档资产',
  character: '角色资产',
  scene: '场景资产',
  prop: '道具资产',
}

const SOURCE_TEXT: Record<string, string> = {
  upload: '人工上传',
  direct_upload: '直传上传',
  render: '渲染产出',
}

const STATUS_TEXT: Record<string, string> = {
  registered: '待检',
  qc_passed: '已质检',
  rejected: '阻断',
  formal: '正式',
}

/** 质检结论沿用页面的 PASS / FAIL 口径，保证放行判断不因翻译而失效。 */
const QC_TEXT: Record<string, string> = {
  pending: '待检',
  passed: 'PASS',
  failed: 'FAIL（合规）',
}

/** 授权口径决定能否进入生产：待授权、受限都会触发页面阻断。 */
function toRights(scope: string, status: string): string {
  const detail = scope.trim()
  if (status === 'cleared') return detail ? `已授权 · ${detail}` : '已授权'
  if (status === 'restricted') return detail ? `授权受限 · ${detail}` : '授权受限'
  return detail ? `待授权 · ${detail}` : '待授权'
}

function humanSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '—'
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`
  return `${bytes} B`
}

function toSpec(raw: Row): string {
  const width = Number(raw.width ?? 0)
  const height = Number(raw.height ?? 0)
  const mime = String(raw.mime_type ?? '')
  const format = mime.includes('/') ? mime.split('/')[1]?.toUpperCase() ?? '' : ''
  const size = humanSize(Number(raw.size_bytes ?? 0))
  // 图片与视频给像素规格，其余类型只给文件体积，不编造分辨率。
  const pixels = width > 0 && height > 0 ? `${width}×${height}` : ''
  return [pixels, format, size].filter(Boolean).join(' · ')
}

export function toAssetRow(raw: Row, kindLabels: Record<string, string> = KIND_CATEGORY): Row {
  const status = String(raw.status ?? '')
  return {
    /** 页面跳转与引用查询用内部标识；展示编号另走 `code`。 */
    id: String(raw.id ?? ''),
    /** 业务编号：真实后端下发（如 素材-000123），演示行沿用原编号。 */
    code: String(raw.code ?? raw.id ?? ''),
    project: String(raw.project_id ?? ''),
    /** 后端素材种类：成片输出只能挂视频类素材，页面据它筛选。 */
    kind: String(raw.kind ?? ''),
    /** 归属分集：0 表示未绑定分集，成片输出只会优先匹配本集与未归属素材。 */
    ep: Number(raw.episode_number ?? 0) || 0,
    name: String(raw.title ?? ''),
    cat: kindLabels[String(raw.kind ?? '')] ?? String(raw.kind ?? '未分类'),
    type: String(raw.mime_type ?? ''),
    size: toSpec(raw),
    origin: SOURCE_TEXT[String(raw.source ?? '')] ?? String(raw.source ?? ''),
    // 后端只存日期时间，页面按日期比较到期；为空表示长期有效。
    rightsExpiry: String(raw.authorization_expires_at ?? '').slice(0, 10),
    rights: toRights(String(raw.authorization_scope ?? ''), String(raw.authorization_status ?? '')),
    qc: QC_TEXT[String(raw.qc_status ?? '')] ?? String(raw.qc_status ?? '待检'),
    status: STATUS_TEXT[status] ?? status,
    version: raw.formal_version_id ? '正式版' : '草稿',
    versions: Number(raw.version_count ?? 0) > 0 ? String(raw.version_count) : '—',
    refs: Number(raw.reference_count ?? 0),
    checksum: String(raw.checksum ?? ''),
    note: String(raw.qc_note ?? ''),
    formal: Boolean(raw.formal_version_id),
  }
}

/** 引用关系：真实后端把引用装在 `items` 里，且只回传类型与对象编号。 */
const REF_TYPE_TEXT: Record<string, string> = {
  episode_output: '单集输出',
  export_job: '导出任务',
  project_reuse: '跨项目复用',
}

export function toAssetReferenceRow(raw: Row): Row {
  const type = String(raw.ref_type ?? '')
  const refId = String(raw.ref_id ?? '')
  const label = String(raw.ref_type_label ?? '') || REF_TYPE_TEXT[type] || type
  return {
    project: String(raw.project_code ?? raw.project_id ?? ''),
    projectName: String(raw.project_name ?? '') || '本项目',
    // 对象描述由后端按引用对象回溯后给出，页面不再拼编号片段。
    object: String(raw.object_label ?? '') || `${label} ${refId.slice(0, 8)}`,
    kind: label,
    detail: String(raw.note ?? '') || refId,
    status: String(raw.reference_status ?? '') || '已引用',
    refId,
  }
}

/**
 * 跨项目检索结果：在素材行之上补归属项目、收藏与复用次数，
 * 页面不必再按项目逐次回表拼出处。
 */
export function toCrossAssetRow(
  raw: Row,
  kindLabels: Record<string, string> = KIND_CATEGORY,
): Row {
  const base = toAssetRow(raw, kindLabels)
  const owner = (raw.owner_project ?? {}) as Row
  return {
    ...base,
    projectId: String(owner.id ?? raw.project_id ?? ''),
    ownerCode: String(owner.code ?? ''),
    ownerName: String(owner.name ?? '') || '未归属项目',
    favorited: Boolean(raw.favorited),
    reuseCount: Number(raw.reuse_count ?? 0),
  }
}

/** 分类字典：真实后端下发中文标签；演示模式退回内置表。 */
export function toKindLabels(catalog: Row | null | undefined): Record<string, string> {
  const kinds = Array.isArray(catalog?.kinds) ? (catalog?.kinds as Row[]) : []
  const entries = kinds
    .map((item) => [String(item.value ?? ''), String(item.label ?? '')] as const)
    .filter(([value, label]) => Boolean(value && label))
  return entries.length ? Object.fromEntries(entries) : KIND_CATEGORY
}
