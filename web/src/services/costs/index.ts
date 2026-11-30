import { http } from '../../api/client'
import { projectRef } from '../projects/registry'

export const costsApi = {
  /** 预算调整落到项目级接口：企业合计由项目预算汇总，不允许单独改。 */
  updateProjectBudget: async (project: string, payload: { total: number; reason: string }) =>
    http.patch(`/projects/${projectRef(project)}/budget`, payload),
}
