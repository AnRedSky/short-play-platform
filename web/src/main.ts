import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import pinia from './stores'
import { ApiError, configureApiMock, isMockMode } from './api'
import './styles/studio/base.css'
import './styles/studio/components.css'
import './styles/studio/studio.css'
import './styles/app.css'
// 结构基线在前（保留业务页的栅格、状态条、素材卡等布局），
// 暗色令牌与配色覆盖在后：全站只有一个颜色来源，布局不受影响。
import './styles/studio/theme-light.css'
import './styles/theme.dark.css'

/**
 * 演示传输层只在端到端出包（`vite build --mode e2e`）里按需加载：
 * 生产构建走真实后端，动态导入不进入首屏产物，演示数据不随包下发。
 */
if (isMockMode) {
  configureApiMock(async (path, init) => {
    // 首次请求时才加载演示层，端口与数据都留在 e2e 包里。
    const { handleMock, MockHttpError } = await import('./mock/server')
    try {
      return await handleMock(path, init)
    } catch (error) {
      if (error instanceof MockHttpError) {
        throw new ApiError(error.status, { error: { code: error.code, message: error.message } })
      }
      throw error
    }
  })
}

const app = createApp(App)
app.use(pinia)
app.use(router).mount('#app')
