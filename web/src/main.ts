import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import pinia from './stores'
import { configureApiTokenProvider, configureApiTokenRefresher } from './api'
import { renewAccessToken } from './stores/session'
// 层次：令牌与结构基线 → 通用组件 → 业务版式 → 页面工具类 → 暗色令牌收口。
// 组件层必须排在结构基线之后，否则 pages 上的旧尺寸会盖掉组件规范。
import './styles/studio/base.css'
import './styles/studio/theme-light.css'
import './styles/studio/components.css'
import './styles/studio/studio.css'
import './styles/app.css'
// 暗色令牌与配色覆盖在最后：全站只有一个颜色来源，布局不受影响。
import './styles/theme.dark.css'
// 亮色是同一套令牌的替换层，只在根元素标记 data-theme="light" 时生效。
import './styles/theme.light.css'

// 访问令牌由登录页写入本地存储，请求层按需取用；无令牌时请求不带 Authorization。
configureApiTokenProvider(() => localStorage.getItem('sp_studio_access'))
// 令牌 15 分钟到期后由请求层自动续期一次，避免长时间剪辑在保存时被 401 打断。
configureApiTokenRefresher(renewAccessToken)

const app = createApp(App)
app.use(pinia)
app.use(router).mount('#app')
