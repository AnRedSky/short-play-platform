import { ApiError } from './index'

/**
 * 已知失败码对应的下一步动作。
 *
 * 后端的 message 已经是给人看的中文，这里只补「去哪儿改」：同一个错误码在
 * 列表、弹窗、顶栏三处展示时口径一致，用户不用猜是配置问题还是操作顺序问题。
 */
const NEXT_STEP: Record<string, string> = {
  PROVIDER_NOT_CONFIGURED: '模型资源 · 供应商与模型：登记供应商并完成连通性验证，再把它配成该能力的主模型',
  PROVIDER_NOT_VERIFIED: '模型资源 · 供应商与模型：对该供应商执行一次连通性验证',
  PROVIDER_DISABLED: '模型资源 · 供应商与模型：重新启用该供应商',
  MODEL_NOT_REGISTERED: '模型资源 · 供应商与模型：在该供应商下登记要用的模型',
  MODEL_NOT_ROUTABLE: '模型资源 · 能力与路由：把可用模型配成主模型',
  plan_not_frozen: '分镜设计：先固化计划版本，再派发镜头',
  TIMELINE_NOT_FROZEN: '剪辑与合成：先冻结时间线，再输出成片',
  TIMELINE_SUPERSEDED: '剪辑与合成：改用最新时间线版本',
  TIMELINE_CHECKSUM_MISMATCH: '剪辑与合成：重建时间线索引后重新冻结',
  TIMELINE_NO_CLIP: '镜头清单：选中该镜头的产物，让片段带上素材编号后再渲染',
  ASSET_FILE_MISSING: '素材库：该素材文件已不在存储里，重新上传或重新生成',
  MEDIA_RENDER_FAILED: '剪辑与合成：核对片段素材是否可播放，或调小画幅后重试',
  ILLEGAL_TRANSITION: '项目工作台：刷新后按当前阶段给出的动作继续',
  STATE_CONFLICT: '项目工作台：刷新页面后重试',
  DELIVERY_CHECKLIST_INCOMPLETE: '交付：按交付清单补齐缺失项',
  REVIEW_OUTDATED: '最终成片审核：成片已换版，重新提交终审后再交付',
  TIMELINE_SOURCE_STALE: '时间线：剧本或分镜已变更，先重建片段索引再冻结',
  QUALITY_ISSUES_OPEN: '质检：先关闭阻断项再确认结论',
  REVIEW_ALREADY_DECIDED: '剧本审核：该版本已有结论，不可重复提交',
}

/** 取失败码：后端错误体里的 code，以及部分场景落在 details.code 上的细分码。 */
export function errorCode(error: unknown): string {
  if (error instanceof ApiError) {
    const details = error.details as { code?: unknown } | undefined
    const nested = typeof details?.code === 'string' ? details.code : ''
    return nested || error.code || ''
  }
  return ''
}

/** 把未知异常归一成一到两句可直接展示的中文。 */
export function describeError(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error || '')
  const code = errorCode(error)
  const step = NEXT_STEP[code]
  if (step && !message.includes(step)) {
    return message ? `${message}。下一步：${step}` : `操作失败。下一步：${step}`
  }
  return message || '操作失败，请稍后重试'
}
