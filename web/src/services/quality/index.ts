import { http } from '../../api/client'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'

const LEVEL_OBJECT: Record<string, string> = {
  资产级: '角色、场景、道具与成片资产',
  镜头级: '单镜头首帧、口型与安全区',
  单集级: '单集成片完整性、音画与字幕',
  整剧级: '跨集连续性、总规格与合规终审',
}

/** 质检域：页面走“质检执行”，两个数据源共用项目子资源路径。 */
export const qualityApi = {
  reports: (limit = 60) => http.list<Row>('/quality-reports', { page: 1, page_size: limit }),
  issues: () => http.list<Row>('/quality-issues', { page: 1, page_size: 100 }),
  levels: () => http.list<Row>('/quality-levels'),
  /** 规则库：默认只取启用规则，`all` 为真时连停用规则一起取。 */
  rules: (level?: string, all = false) =>
    http.list<Row>('/quality/rules', { level, all: all ? true : undefined }),
  /** 调整规则即生成新版本，历史报告按各自快照复现。 */
  updateRule: (code: string, payload: Record<string, unknown>) =>
    http.patch<Row>(`/quality/rules/${encodeURIComponent(code)}`, {
      severity: payload.severity ?? undefined,
      description: payload.description ?? undefined,
      action: payload.action ?? undefined,
      auto_fix: typeof payload.auto_fix === 'boolean' ? payload.auto_fix : undefined,
      enabled: typeof payload.enabled === 'boolean' ? payload.enabled : undefined,
      params: payload.params ?? undefined,
      scope: payload.scope ?? undefined,
      note: payload.note ? String(payload.note) : undefined,
    }),
  ruleVersions: (code: string) =>
    http.list<Row>(`/quality/rules/${encodeURIComponent(code)}/versions`),
  /** 整剧级报告：逐集最新结论、规则按集命中、同角色跨集问题归并。 */
  seriesReport: (project: string) =>
    http.get<Row>(`/projects/${projectRef(project)}/quality/series-report`),
  run: (payload: Record<string, unknown>) => {
    const level = String(payload.level ?? '单集级')
    return http.post(
      `/projects/${projectRef(String(payload.project ?? ''))}/quality/runs`,
      {
        level,
        version: String(payload.version ?? 'v1'),
        object: String(payload.object ?? LEVEL_OBJECT[level] ?? ''),
        checks: [],
        note: payload.note ? String(payload.note) : undefined,
      },
    )
  },
  /** 人工确认报告结论：只有高风险项关闭后才允许通过。 */
  acceptReport: (id: string, payload: Record<string, unknown>) => http.post(
    `/quality-reports/${encodeURIComponent(id)}/accept`,
    { note: payload.note ? String(payload.note) : undefined },
  ),
  /** 返工单由服务端计算轮次与成本，避免前端重复计数。 */
  createRework: (payload: Record<string, unknown>) => http.post(
    `/projects/${projectRef(String(payload.project ?? ''))}/quality/reworks`,
    {
      target: String(payload.target ?? ''),
      type: String(payload.type ?? ''),
      report: payload.report ? String(payload.report) : undefined,
      note: payload.note ? String(payload.note) : undefined,
    },
  ),
}
