import type { Row } from '../services/types.ts'

export type OutputVariantRow = {
  code: string
  label: string
  roleText: string
  resolution: string
  bitrate: string
  size: string
  text: string
}

const ROLE_TEXT: Record<string, string> = {
  master: '主片',
  variant: '适配档',
  preview: '预览档',
}

/** 档位用途：主片是时间线直出，适配档换画幅，预览档用于快速过片。 */
export function variantRoleText(role: string): string {
  return ROLE_TEXT[role] ?? role
}

export function formatVariantSize(bytes: number): string {
  const value = Number(bytes) || 0
  if (value <= 0) return ''
  if (value >= 1024 * 1024 * 1024) return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`
  if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(Math.round(value / 1024), 1)} KB`
}

/** 一条成片的多规格清单：页面只按后端返回的档位排布，不在前端拼档位规则。 */
export function toVariantRows(variants?: Row[] | null): OutputVariantRow[] {
  return (variants ?? [])
    .filter((item) => item && String(item.profile_code ?? '').trim())
    .map((item) => {
      const width = Number(item.width ?? 0)
      const height = Number(item.height ?? 0)
      const bitrate = Number(item.bitrate_kbps ?? 0)
      const resolution = width > 0 && height > 0 ? `${width}×${height}` : ''
      const label = String(item.label ?? item.profile_code ?? '')
      return {
        code: String(item.profile_code ?? ''),
        label,
        roleText: variantRoleText(String(item.role ?? '')),
        resolution,
        bitrate: bitrate > 0 ? `${Math.round(bitrate / 1000)} 兆比特每秒` : '',
        size: formatVariantSize(Number(item.size_bytes ?? 0)),
        text: [label, resolution, variantRoleText(String(item.role ?? ''))]
          .filter(Boolean)
          .join(' · '),
      }
    })
}

/** 渲染完成提示里的档位摘要：档位数与逐档名称、分辨率一次说清。 */
export function variantsSummary(variants?: Row[] | null): string {
  const rows = toVariantRows(variants)
  if (!rows.length) return ''
  const detail = rows.map((row) => (row.resolution ? `${row.label}（${row.resolution}）` : row.label))
  return `共 ${rows.length} 档：${detail.join('、')}`
}

/** 仅主片时也给出说明：让用户知道这条成片没有适配档，而不是以为展示漏了。 */
export function variantsHint(variants?: Row[] | null): string {
  const rows = toVariantRows(variants)
  if (!rows.length) return '该成片暂无规格记录，重新渲染后会按项目画幅补齐档位'
  if (rows.length === 1) return '该成片只有主片一档，如需横竖适配请在渲染时选择多规格'
  return variantsSummary(variants)
}
