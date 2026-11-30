import { http } from '../../api/client'
import type { Row } from '../types.ts'

/** 企业域：企业信息、部门与成员 */
export const orgApi = {
  enterprise: () => http.get<Row>('/orgs/enterprise'),
  /** 部门挂在组织子资源下，与用户、角色同属组织域。 */
  departments: () => http.list<Row>('/organizations/departments'),
  users: () => http.list<Row>('/users'),
}
