import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'

/** 企业域：企业信息、部门与成员 */
export const orgApi = {
  enterprise: () => http.get<Row>('/orgs/enterprise'),
  /** 真实后端的部门挂在组织子资源下，与用户、角色同属组织域。 */
  departments: () => http.list<Row>(isMockMode ? '/departments' : '/organizations/departments'),
  users: () => http.list<Row>('/users'),
}
