import { http } from '../../api/client'
import { apiDownload } from '../../api'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'

export const costsApi = {
  /** 预算调整落到项目级接口：企业合计由项目预算汇总，不允许单独改。 */
  updateProjectBudget: async (project: string, payload: { total: number; reason: string }) =>
    http.patch(`/projects/${projectRef(project)}/budget`, payload),
  /** 账单口径：按能力汇总数量与金额，失败与对账状态分列，单位不一致单独点名。 */
  statement: (project?: string, cap?: string) =>
    http.get<Row>('/costs/statement', {
      ...(project ? { project: projectRef(project) } : {}),
      ...(cap ? { cap } : {}),
    }),
  /** 台账自检：按单位折算复算，点出与账面不符的行；只读，不改金额。 */
  ledgerCheck: (project?: string) =>
    http.get<Row>('/costs/ledger-check', {
      ...(project ? { project: projectRef(project) } : {}),
    }),
  /** 台账回填：预演只算不写；执行后重算项目累计并把改动写进审计，可重复调用。 */
  ledgerRepair: (dryRun: boolean) =>
    http.post<Row>('/costs/ledger-repair', { dryRun }),
  /** 账单导出：表格文件，走受保护下载，不解析为正文。 */
  exportStatement: (project?: string, signal?: AbortSignal) =>
    apiDownload(
      `/costs/statement/export${project ? `?project=${encodeURIComponent(projectRef(project))}` : ''}`,
      { signal },
    ),
}
