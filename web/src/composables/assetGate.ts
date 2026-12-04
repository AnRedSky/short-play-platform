import type { Row } from '../services/types.ts'

/** 资产进入生产与交付前的统一授权口径。 */
const INCOMPLETE_RIGHTS = ['授权不明确', '待补', '待授权', '未授权', '待替换']

function localToday(): string {
  const date = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/**
 * 资产详情与生产入口共用的放行判断。授权优先于质检：
 * 即使画面已通过，授权不明确或已到期也不能进入正式生产。
 */
export function assetRightsBlockReason(asset: Row | null | undefined, today = localToday()): string {
  if (!asset) return '未找到资产，无法判断授权状态'
  const rights = String(asset.rights ?? '').trim()
  if (!rights) return '资产未登记授权标记，不能进入生产或交付'
  if (rights.includes('待替换')) return '素材标记为“待替换”，替换或重新生成后才能进入生产'
  if (rights.includes('授权不明确')) return '授权不明确，需补授权范围、依据与到期日后放行'
  if (INCOMPLETE_RIGHTS.some((token) => rights.includes(token))) {
    return '授权待补，补录授权依据与到期日后才能进入生产'
  }

  const expiry = String(asset.rightsExpiry ?? '').trim()
  if (expiry && expiry < today) {
    return `授权已于 ${expiry} 到期，请续期并更新授权标记后再使用`
  }
  const qc = String(asset.qc ?? '')
  // 素材质检结论在展示层已是中文，这里同时认历史英文码，避免旧数据漏判。
  if (qc.includes('未通过') || qc.includes('FAIL')) {
    return `资产质检未通过（${qc}），完成整改并重新质检后才能进入正式生产`
  }
  if (String(asset.status ?? '').includes('阻断')) {
    return `资产状态为“${asset.status}”，完成整改后才能进入生产`
  }
  return ''
}
