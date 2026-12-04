import type { Row } from '../types.ts'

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
    // 场次与镜头由接口按最新剧本、最新分镜给出；时长仍由页面按时间线统计，缺了就留空不造数。
    scenes: raw.scenes ?? '—',
    shots: raw.shots ?? '—',
    duration: raw.duration ?? '—',
    timeline: String(raw.timeline ?? ''),
    // 质检结论由接口回该集最新一份单集级报告；从没跑过质检时才落到“未开始”，不是拿缺省值充数。
    qc: String(raw.qc ?? '未开始'),
    qcAt: String(raw.qcAt ?? ''),
    // draft 是内容审核状态，不是制作进度；此前译成「筹备中」，已交付项目的分集也显示筹备中。
    // 页面上的制作状态由分集派生接口（七步进度）给出，这里只保留内容状态。
    status,
    contentStatus: status === 'draft' ? '草稿' : status,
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
