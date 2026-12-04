import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { isAuthFailure, useSessionStore } from '../stores/session'
import routeMeta from '../config/routes.json'

/**
 * 页面按需加载：47 条业务路由与原型 routes.json 一一对应；合并/弹窗化后的旧地址保留重定向。
 * 约定：每个业务页是独立目录，主入口统一为 views/<domain>/<page>/index.vue；
 * 规格驱动的页面共用 views/SpecPage.vue。
 */
const pages = import.meta.glob('../views/**/*.vue')

function view(path: string) {
  const loader = pages[`../views/${path}/index.vue`] ?? pages[`../views/${path}.vue`]
  if (!loader) throw new Error(`缺少页面组件：${path}`)
  return loader as () => Promise<unknown>
}

const SCRIPT_STEPS = ['task', 'idea', 'story', 'cast', 'plot', 'state', 'episode', 'script', 'review', 'deliver'] as const

/** 旧剧本工作台地址统一落到项目工作台的剧本阶段，模块名转成内部内容步骤；外部只暴露六个工作区。 */
function studioRedirect(query: Record<string, unknown>, moduleOrStep: string) {
  const step = moduleOrStep === 'manage' ? 'deliver' : moduleOrStep
  const next: Record<string, string> = {}
  for (const [key, value] of Object.entries(query)) {
    if (typeof value === 'string' && key !== 'module') next[key] = value
  }
  next.stage = 'script'
  next.step = (SCRIPT_STEPS as readonly string[]).includes(step) ? step : 'task'
  return { path: '/workspace/create', query: next }
}

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/home' },
  { path: '/no-access', name: 'no-access', component: view('no-access') },
  // 真实后端用账号口令换令牌；登录页不需要权限，也不进菜单。
  { path: '/login', name: 'login', component: view('login') },
  // 模型标签管理不依赖登录：目录来自上次同步快照或本机手动添加，标签只写本地浏览器。
  { path: '/model-tags', name: 'model-tags', component: view('model-tags'), meta: { public: true } },

  // 四个一级入口：首页 / 工作台 / 素材库 / 插件市场；设置由账号菜单与顶栏头像的全局浮层承载。
  { path: '/home', name: 'shell-home', component: view('home') },
  { path: '/plugins', name: 'shell-plugins', component: view('plugins') },
  // 设置统一由全局浮层承载；旧地址保留深链，落到首页并带上分区参数。
  {
    path: '/settings',
    name: 'shell-settings',
    redirect: (to) => ({
      path: '/home',
      query: {
        ...to.query,
        settings: typeof to.query.settings === 'string' ? to.query.settings : 'profile',
      },
    }),
  },

  // 旧入口兼容：工作台与项目列表已合并，待办与通知、新建项目改为居中弹窗；
  // 旧项目驾驶舱已下线，详情与流水线地址统一转到创作工作台，并保留原有查询参数。
  { path: '/projects/list', redirect: '/workspace/home' },
  { path: '/notify/inbox', redirect: '/workspace/home' },
  { path: '/projects/new', redirect: '/workspace/home' },
  { path: '/projects/detail', redirect: (to) => ({ path: '/workspace/create', query: to.query }) },

  { path: '/workspace/home', name: 'workspace-home', component: view('workspace') },
  { path: '/workspace/create', name: 'workspace-create', component: view('workspace/create') },
  { path: '/workspace/assistant', name: 'workspace-assistant', component: view('workspace/assistant') },

  { path: '/projects/workflow', redirect: (to) => ({ path: '/workspace/create', query: to.query }) },
  { path: '/projects/lifecycle', name: 'projects-lifecycle', component: view('projects/lifecycle') },
  // 重建版项目概览已并入工作台与创作工作台，旧地址保留跳转。
  { path: '/studio/projects', redirect: (to) => ({ path: '/workspace/home', query: to.query }) },

  // 剧本创作已并入项目工作台：旧创作地址跳到 /workspace/create 的剧本阶段对应步骤，不再单独成页。
  { path: '/creation/brief', redirect: (to) => studioRedirect(to.query, 'idea') },
  { path: '/creation/studio', redirect: (to) => studioRedirect(to.query, typeof to.query.module === 'string' ? to.query.module : 'task') },
  { path: '/creation/plan', redirect: (to) => studioRedirect(to.query, 'story') },
  { path: '/creation/script', redirect: (to) => studioRedirect(to.query, 'deliver') },
  { path: '/creation/review', redirect: (to) => studioRedirect(to.query, 'review') },
  { path: '/creation/breakdown', redirect: (to) => studioRedirect(to.query, 'deliver') },

  { path: '/director/plan', name: 'director-plan', component: view('SpecPage') },
  { path: '/director/cast', name: 'director-cast', component: view('SpecPage') },
  { path: '/director/world', name: 'director-world', component: view('SpecPage') },
  { path: '/director/shots', name: 'director-shots', component: view('director') },

  { path: '/video/production', name: 'video-production', component: view('video') },
  { path: '/video/preview', name: 'video-preview', component: view('SpecPage') },

  { path: '/audio/dialogue', name: 'audio-dialogue', component: view('SpecPage') },
  { path: '/audio/voice', name: 'audio-voice', component: view('SpecPage') },
  { path: '/audio/bgm', name: 'audio-bgm', component: view('SpecPage') },
  { path: '/audio/subtitle', name: 'audio-subtitle', component: view('SpecPage') },

  { path: '/post/timeline', name: 'post-timeline', component: view('post') },
  { path: '/post/episodes', name: 'post-episodes', component: view('post/episodes') },
  { path: '/post/review', name: 'post-review', component: view('post/review') },
  { path: '/post/delivery', name: 'post-delivery', component: view('post/delivery') },
  { path: '/post/versions', name: 'post-versions', component: view('SpecPage') },

  { path: '/quality/reports', name: 'quality-reports', component: view('quality') },
  { path: '/quality/rework', name: 'quality-rework', component: view('SpecPage') },

  { path: '/tasks/list', name: 'tasks-list', component: view('SpecPage') },
  { path: '/tasks/queue', name: 'tasks-queue', component: view('SpecPage') },
  { path: '/tasks/attempt', name: 'tasks-attempt', component: view('SpecPage') },

  { path: '/assets/library', name: 'assets-library', component: view('assets') },

  { path: '/models/config', name: 'models-config', component: view('SpecPage') },
  { path: '/models/providers', name: 'models-providers', component: view('SpecPage') },
  { path: '/models/routing', name: 'models-routing', component: view('SpecPage') },

  { path: '/cost/ledger', name: 'cost-ledger', component: view('SpecPage') },
  { path: '/cost/budget', name: 'cost-budget', component: view('SpecPage') },

  { path: '/analytics/enterprise', name: 'analytics-enterprise', component: view('analytics') },
  { path: '/analytics/me', name: 'analytics-me', component: view('analytics') },

  { path: '/compliance/rights', name: 'compliance-rights', component: view('SpecPage') },
  { path: '/compliance/risks', name: 'compliance-risks', component: view('SpecPage') },
  { path: '/compliance/audit', name: 'compliance-audit', component: view('SpecPage') },

  { path: '/ops/overview', name: 'ops-overview', component: view('ops') },
  { path: '/ops/capabilities', name: 'ops-capabilities', component: view('SpecPage') },
  { path: '/ops/queue', name: 'ops-queue', component: view('SpecPage') },
  { path: '/ops/logs', name: 'ops-logs', component: view('SpecPage') },
  { path: '/ops/config', name: 'ops-config', component: view('ops/config') },

  { path: '/orgs/enterprise', name: 'orgs-enterprise', component: view('orgs') },
  { path: '/orgs/departments', name: 'orgs-departments', component: view('SpecPage') },
  { path: '/orgs/members', name: 'orgs-members', component: view('SpecPage') },
  { path: '/orgs/member', name: 'orgs-member', component: view('SpecPage') },
  { path: '/orgs/roles', name: 'orgs-roles', component: view('SpecPage') },
  { path: '/orgs/grants', name: 'orgs-grants', component: view('SpecPage') },
  { path: '/orgs/handover', name: 'orgs-handover', component: view('SpecPage') },

  { path: '/:pathMatch(.*)*', name: 'not-found', component: view('not-found') },
]

/** 把原型 routes.json 里的权限要求挂到对应路由：页面可见性与菜单锁标记使用同一份权限口径。 */
const permissionByPath = new Map<string, string | string[]>(
  (routeMeta as Array<{ path: string; permission?: string | string[] }>).map((item) => [`/${item.path}`, item.permission ?? '']),
)
for (const record of routes) {
  const permission = permissionByPath.get(record.path)
  if (permission) record.meta = { ...(record.meta || {}), permission }
}

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: (to, from, saved) => {
    if (saved) return saved
    // 同路径的抽屉/筛选 query 变化不回到顶部，避免打开详情后丢失列表浏览位置。
    if (to.path === from.path) return false
    return { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const session = useSessionStore()
  const isLogin = to.name === 'login'
  const isPublic = to.meta.public === true
  if (!session.ready) {
    if (session.hasCredentials) {
      try {
        await session.refresh()
      } catch (cause) {
        // 只有会话真的失效才回登录页。连不上服务时若也往登录页跳，目标本身就是登录页
        // 的那一次导航会再进这个分支、再跳同一个地址，路由原地打转，页面只剩一屏空白。
        if (isAuthFailure(cause) && !isPublic) return { name: 'login', query: { redirect: to.fullPath } }
        return true
      }
    } else if (!isLogin && !isPublic) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }
  }
  if (isLogin) return session.ready ? { path: '/home' } : true
  if (isPublic) return true
  // 身份没读到时权限集合是空的，任何权限判定都会失败并把人送去「无权限」；
  // 此时放行到页面，由外壳给出「连不上服务」的说明与重试入口。
  if (!session.ready) return true
  if (to.name === 'no-access') return true
  const permission = to.meta.permission
  if (!permission) return true
  const list = Array.isArray(permission) ? permission : [permission]
  if (list.some((item) => session.can(item))) return true
  return { name: 'no-access', query: { from: to.fullPath, need: list[0] } }
})

export default router
