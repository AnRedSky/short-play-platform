<template>
  <div class="table-wrap" :class="{ 'has-x': wide }">
    <table class="table">
      <thead>
        <tr>
          <th v-for="col in columns" :key="col.key" :style="col.width ? { width: col.width } : undefined">{{ col.label }}</th>
          <th v-if="$slots.actions" style="width: 1%"></th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td :colspan="columns.length + 1"><EmptyState title="正在读取数据…" desc="接口返回后本表自动刷新。" icon="…" /></td>
        </tr>
        <!-- 读取失败必须与「没有数据」分开：把故障显示成空表，用户会以为数据被清空了。 -->
        <tr v-else-if="error">
          <td :colspan="columns.length + 1">
            <EmptyState title="数据没有读取成功" :desc="error" icon="!">
              <button class="btn ghost" type="button" @click="$emit('retry')">重新读取</button>
            </EmptyState>
          </td>
        </tr>
        <tr v-else-if="!rows.length">
          <td :colspan="columns.length + 1">
            <!-- 筛选后为空与本就没有数据是两件事：前者要教人清条件，后者才教人建数据。 -->
            <EmptyState :title="shownEmptyTitle" :desc="shownEmptyHint" icon="∅" />
          </td>
        </tr>
        <template v-else>
          <tr
            v-for="(row, index) in rows"
            :key="rowKey ? String(row[rowKey]) : index"
            :class="{ 'row-click': clickable }"
            :tabindex="clickable ? 0 : undefined"
            @click="clickable && $emit('row-click', row)"
            @keydown="onRowKeydown($event, row)"
          >
            <td v-for="col in columns" :key="col.key" :class="{ 'mono-cell': col.mono, 'nowrap-cell': col.nowrap, 'wrap-cell': col.wrap }">
              <StatusPill v-if="col.pill" :status="value(row, col)" />
              <span v-else>{{ value(row, col) }}</span>
            </td>
            <td v-if="$slots.actions" @click.stop>
              <slot name="actions" :row="row" />
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import StatusPill from './StatusPill.vue'
import EmptyState from './EmptyState.vue'
import type { Row } from '../../services/types.ts'

export interface Column {
  key: string
  label: string
  width?: string
  mono?: boolean
  pill?: boolean
  nowrap?: boolean
  /** 整句话的列（含义、进入条件、说明）才折行；标识、数字、时间一律不折。 */
  wrap?: boolean
  format?: (row: Row) => string | number
}

const props = withDefaults(defineProps<{
  columns: Column[]
  rows: Row[]
  rowKey?: string
  loading?: boolean
  clickable?: boolean
  wide?: boolean
  emptyTitle?: string
  emptyHint?: string
  /** 读取失败的说明；有值时优先于空态展示，并给出重新读取入口。 */
  error?: string
  /** 当前搜索或筛选是否生效：生效时为空要说「清条件」，不能说「去新建」。 */
  filtered?: boolean
}>(), {
  loading: false,
  clickable: false,
  wide: false,
  emptyTitle: '这里还没有数据',
  // 默认文案要能在「有新建入口」和「只有只读表」两类页面上都说得通：
  // 写成「按本页说明创建第一条记录」时，运维总览这类没有创建动作的表格会指向一个不存在的入口。
  emptyHint: '这一页暂时没有记录；需要新增时用页头的新建入口，或先清空搜索与筛选再看。',
  error: '',
  filtered: false,
})
void props

const shownEmptyTitle = computed(() => (props.filtered ? '当前条件下没有记录' : props.emptyTitle))
const shownEmptyHint = computed(() =>
  props.filtered
    ? '这一页的数据还在，只是不在当前搜索或筛选条件里；清空搜索框、把筛选切回「全部」就能看到。'
    : props.emptyHint,
)

const emit = defineEmits<{ (event: 'row-click', row: Row): void; (event: 'retry'): void }>()

/**
 * 整行可点时，键盘要能激活它。
 * 回车与空格在这里显式判定，而不是挂在按键修饰符上：修饰符只认它自己编译出的
 * 键码组合，实际键盘上回车会先被浏览器当成「激活焦点元素」处理，行收不到回调。
 */
function onRowKeydown(event: KeyboardEvent, row: Row) {
  if (!props.clickable) return
  if (event.key !== 'Enter' && event.key !== ' ' && event.key !== 'Spacebar') return
  event.preventDefault()
  emit('row-click', row)
}

function value(row: Row, col: Column): string | number {
  if (col.format) return col.format(row)
  const raw = row[col.key]
  if (raw === undefined || raw === null || raw === '') return '—'
  if (Array.isArray(raw)) return raw.length ? raw.map((item) => (typeof item === 'object' ? item.label ?? item.name ?? '' : item)).join(' / ') : '—'
  if (typeof raw === 'object') return JSON.stringify(raw)
  return raw as string | number
}
</script>
