import { computed, reactive, ref, type Ref } from 'vue'
import type { Row } from '../services/types.ts'

interface TableQueryOptions<T extends Row> {
  search?: (row: T) => string
  filter?: (row: T, filters: Record<string, string>) => boolean
}

/** 列表查询统一入口：搜索、筛选、可见结果与重置，替代各页复制的 computed 过滤链。 */
export function useTableQuery<T extends Row>(source: Ref<T[]>, options: TableQueryOptions<T> = {}) {
  const search = ref('')
  const filters = reactive<Record<string, string>>({})

  const visible = computed(() => source.value.filter((row) => {
    if (search.value && !(options.search?.(row) ?? '').includes(search.value)) return false
    if (options.filter && !options.filter(row, filters)) return false
    return true
  }))

  function reset() {
    search.value = ''
    for (const key of Object.keys(filters)) delete filters[key]
  }

  /** 是否收窄过条件：空表时要分清「本来就没有」与「筛选没命中」，两种空态该给的动作不一样。 */
  const narrowed = computed(() => Boolean(search.value) || Object.values(filters).some((value) => Boolean(value)))

  return { search, filters, visible, narrowed, reset }
}
