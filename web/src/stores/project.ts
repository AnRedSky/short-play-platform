import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { Row } from '../services/types.ts'
import { projectApi } from '../services/projects'
import { markProjectRefsReady, rememberProject } from '../services/projects/registry'

const STORAGE_KEY = 'sp_studio_project'

export const useProjectStore = defineStore('project', () => {
  const projects = ref<Row[]>([])
  const currentId = ref<string>(localStorage.getItem(STORAGE_KEY) ?? '')
  const loading = ref(false)

  const current = computed(() => projects.value.find((row) => row.id === currentId.value) ?? projects.value[0])
  const options = computed(() => projects.value.map((row) => ({ value: String(row.id), label: `${row.name} · ${row.status}` })))

  let inflight: Promise<void> | null = null

  async function load() {
    loading.value = true
    try {
      const result = await projectApi.list({ limit: 100 })
      projects.value = result.rows
      if (!projects.value.some((row) => row.id === currentId.value) && projects.value[0]) {
        select(String(projects.value[0].id))
      }
    } finally {
      loading.value = false
      // 无论列表是否取到都放行：页面后续请求最多等一次，不会被外壳启动卡住。
      markProjectRefsReady()
    }
  }

  /**
   * 页面首屏直接用当前项目取数时先调它：外壳的列表请求可能还在路上，
   * 此时当前项目编号还是空的，直接发请求只会换回一个看不懂的 422。
   * 与外壳共用同一次请求，不重复拉列表。
   */
  async function ensureReady() {
    if (currentId.value) return
    if (!inflight) {
      inflight = load().finally(() => {
        inflight = null
      })
    }
    await inflight
  }

  /** 切项目时同步登记业务编号到内部编号的映射。
   *
   * 页面普遍用业务编号取数，后端路径参数却只认内部编号；如果只依赖列表加载时
   * 登记，切项目瞬间发出的请求可能还没建立映射，会被后端按 422 拒掉、整页空白。
   */
  function select(id: string) {
    const row = projects.value.find((item) => item.id === id)
    if (row) rememberProject(row)
    currentId.value = id
    localStorage.setItem(STORAGE_KEY, id)
  }

  /** 项目被删除或不再可见时，当前选择不能继续指向它；由页面决定下一个选中项。 */
  function forget(id: string) {
    projects.value = projects.value.filter((row) => String(row.id) !== String(id))
    if (String(currentId.value) !== String(id)) return
    currentId.value = ''
    localStorage.removeItem(STORAGE_KEY)
  }

  return { projects, currentId, current, options, loading, load, ensureReady, select, forget }
})
