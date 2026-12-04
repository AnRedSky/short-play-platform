import fs from 'node:fs'

const routes = JSON.parse(fs.readFileSync('src/config/routes.json', 'utf8')).map((r) => r.path)
const router = fs.readFileSync('src/router/index.ts', 'utf8')
const defined = [...router.matchAll(/path: '(\/[^']+)'/g)].map((m) => m[1].slice(1))

/** 旧地址重定向：页面合并或弹窗化后保留，允许出现在 router 而不在 routes.json。 */
const legacyRedirects = [
  'projects/list',
  'notify/inbox',
  'projects/new',
  'projects/detail',
  'projects/workflow',
  'studio/projects',
  'creation/brief',
  'creation/studio',
  'creation/plan',
  'creation/script',
  'creation/review',
  'creation/breakdown',
]

/** 工作台化之后新增的入口，尚未回填到原型 routes.json。 */
const workspaceRoutes = ['home', 'plugins', 'settings']

/** 真实后端登录页：不属于业务路由，没有权限要求，也不进菜单。 */
const authRoutes = ['login']
/** 无需登录的本地工具页：不进入权限矩阵与菜单。 */
const publicRoutes = ['model-tags']

const known = new Set([...routes, ...legacyRedirects, ...workspaceRoutes, ...authRoutes, ...publicRoutes, 'no-access'])
const missing = routes.filter((path) => !defined.includes(path))
const extra = [...new Set(defined.filter((path) => path && !known.has(path) && !path.includes(':')))]

console.log('routes', routes.length, 'defined', new Set(defined).size)
console.log('missing:', missing)
console.log('extra:', extra)

if (missing.length || extra.length) {
  console.error('路由检查失败：routes.json 与 router 不一致，请同步或显式登记白名单。')
  process.exit(1)
}
