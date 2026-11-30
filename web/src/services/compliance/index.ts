import { http } from '../../api/client'
import { toRightBody, toRightRow, type RightRecordDto } from './contract'

export const complianceApi = {
  /** 登记授权：编号与到期判定都在后端，页面只提交授权事实。 */
  createRight: async (payload: Record<string, unknown>) => {
    const created = await http.post<RightRecordDto>('/rights', toRightBody(payload))
    return toRightRow(created)
  },
}
