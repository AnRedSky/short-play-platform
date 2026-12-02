import { http } from '../../api/client'
import type { Row } from '../types.ts'

/** 企业域：企业信息、部门、成员与离职台账 */
export const orgApi = {
  enterprise: () => http.get<Row>('/orgs/enterprise'),
  /** 部门挂在组织子资源下，与用户、角色同属组织域。 */
  departments: () => http.list<Row>('/organizations/departments'),
  users: () => http.list<Row>('/users'),
  /** 离职移交：停用账号并同步回收角色、项目授权与会话；在管项目必须指定接手人。 */
  offboard: (userId: string, payload: { handover_to_user_id?: string; note?: string }) =>
    http.post<Row>(`/organizations/members/${userId}/offboard`, payload),
  /** 离职台账：每次离职的实际回收结果，只追加不改写。 */
  offboarding: () => http.list<Row>('/organizations/offboarding'),
}
