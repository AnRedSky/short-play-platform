import type { Row } from '../../mock/db'

/**
 * 后期域的真实后端投影。
 *
 * 页面按“集/集数/中文状态”消费数据，后端按 `episode_number` 与英文状态码落库，
 * 差异只在这一层收敛；mock 分支仍直接返回种子行，两者对页面保持同一形状。
 */
export function toEpisodeRow(raw: Row): Row {
  const status = String(raw.status ?? '')
  return {
    id: String(raw.id ?? ''),
    no: Number(raw.episode_number ?? 0),
    title: String(raw.title ?? ''),
    synopsis: String(raw.synopsis ?? ''),
    // 后端暂不返回场次、镜头与时长统计，缺失时留空而不是伪造数字。
    scenes: raw.scenes ?? '—',
    shots: raw.shots ?? '—',
    duration: raw.duration ?? '—',
    timeline: String(raw.timeline ?? ''),
    // 分集本身不带质检结论，未取到报告时按“未开始”处理，避免误放行输出。
    qc: String(raw.qc ?? '未开始'),
    status: status === 'draft' ? '筹备中' : status,
  }
}

/** 终审请求只接受结论与说明，项目维度由路径承载。 */
export function toFinalReviewBody(payload: Row): Record<string, unknown> {
  return {
    result: String(payload.result ?? '通过'),
    note: String(payload.note ?? '').trim() || '企业终审确认',
  }
}

/** 交付包由后端按项目聚合，前端只提交接收方与说明。 */
export function toDeliveryBody(payload: Row): Record<string, unknown> {
  return {
    receiver: String(payload.receiver ?? '企业内容库'),
    note: String(payload.note ?? ''),
  }
}
