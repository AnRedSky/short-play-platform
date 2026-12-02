import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import pinia from './stores'
import { configureApiTokenProvider, configureApiTokenRefresher } from './api'
import { renewAccessToken } from './stores/session'
import './styles/studio/base.css'
import './styles/studio/components.css'
import './styles/studio/studio.css'
import './styles/app.css'
// 结构基线在前（保留业务页的栅格、状态条、素材卡等布局），
// 暗色令牌与配色覆盖在后：全站只有一个颜色来源，布局不受影响。
import './styles/studio/theme-light.css'
import './styles/theme.dark.css'

// 访问令牌由登录页写入本地存储，请求层按需取用；无令牌时请求不带 Authorization。
configureApiTokenProvider(() => localStorage.getItem('sp_studio_access'))
// 令牌 15 分钟到期后由请求层自动续期一次，避免长时间剪辑在保存时被 401 打断。
configureApiTokenRefresher(renewAccessToken)

const app = createApp(App)
app.use(pinia)
app.use(router).mount('#app')
