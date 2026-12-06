const codeToRecord = new Map<string, string>()
const recordToCode = new Map<string, string>()
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
/** 只匹配项目下的子资源路径：`/projects/{编号}/...`，不含项目列表本身。 */
const PROJECT_PATH_RE = /\/projects\/([^/?#]+)(?=\/)/g

export interface ProjectRefSource {
  id?: unknown
  code?: unknown
  record_id?: unknown
}

let releaseReady: (() => void) | null = null
let ready = false
const readyPromise = new Promise<void>((resolve) => {
  releaseReady = resolve
})

/** Cache the service-layer mapping; pages keep using their business code. */
export function rememberProject(row: ProjectRefSource) {
  const code = String(row.id ?? row.code ?? '')
  const recordId = String(row.record_id ?? '')
  if (code && recordId) {
    codeToRecord.set(code, recordId)
    recordToCode.set(recordId, code)
  }
}

export function rememberProjects(rows: ProjectRefSource[]) {
  rows.forEach(rememberProject)
}

/** 外壳项目列表已取过一次：此后业务编号一律可解析，等待方可以放行。 */
export function markProjectRefsReady() {
  if (ready) return
  ready = true
  releaseReady?.()
}

/** 等一次项目列表就绪，最多 3 秒；页面在启动竞态窗口里取数时先调这个。 */
export function whenProjectRefsReady(): Promise<void> {
  if (ready) return Promise.resolve()
  return Promise.race([
    readyPromise,
    new Promise<void>((resolve) => {
      setTimeout(resolve, 3000)
    }),
  ])
}

/** Real APIs address projects by UUID; pages keep using their business code. */
export function projectRef(value: string): string {
  if (UUID_RE.test(value)) return value
  return codeToRecord.get(value) ?? value
}

/** 反查：地址里放的是内部编号时，下拉框要拿它对应的业务编号才能对上选项。 */
export function projectCodeOf(value: string): string {
  return recordToCode.get(value) ?? value
}

/**
 * 请求发出前把路径里的项目业务编号换成内部编号。
 *
 * 页面普遍按业务编号拼路径，而后端路径参数只认内部编号；页面首次取数可能早于
 * 外壳项目列表返回，映射还没建立就被后端按 422 拒掉、整页空白。这里等一次列表
 * 就绪（最多 3 秒）再解析，属于外壳与页面启动顺序的兜底。
 */
export async function resolveProjectPath(path: string): Promise<string> {
  if (!path.includes('/projects/')) return path
  if (!codeToRecord.size) {
    await Promise.race([
      readyPromise,
      new Promise<void>((resolve) => {
        setTimeout(resolve, 3000)
      }),
    ])
  }
  // 路径里的项目段是空的（还没选过项目就刷新了页面）：发出去只会换回
  // 一个看不懂的 422，这里直接说明缺什么、去哪儿选。
  if (path.includes('/projects//')) {
    throw new Error('还没有选定项目：请先在项目列表里选择一个项目，再回到这一页')
  }
  return path.replace(PROJECT_PATH_RE, (match, value: string) => {
    if (UUID_RE.test(value)) return match
    const recordId = codeToRecord.get(value)
    return recordId ? `/projects/${recordId}` : match
  })
}

export function clearProjectRefs() {
  codeToRecord.clear()
  recordToCode.clear()
}
