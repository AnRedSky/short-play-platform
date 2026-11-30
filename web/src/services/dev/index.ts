import { isMockMode } from '../../api'
import { http } from '../../api/client'
import type { Row } from '../../mock/db'

/**
 * 开发态专用：把本地演示数据恢复到种子状态。
 *
 * 只有 mock 传输层提供 `/mock/reset`，真实后端没有对应接口，因此在真实模式下
 * 直接拒绝，避免页面把一次静默 404 当成重置成功。
 */
export const devApi = {
  resetMock: () => {
    if (!isMockMode) {
      throw new Error('真实模式下不提供演示数据重置')
    }
    return http.post<Row>('/mock/reset')
  },
}
