import { describe, expect, it } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { SPEC_GROUPS } from '../../src/views/spec-groups'
import { SPECS } from '../../src/views/specs'
import { primaryNav, settingsNav } from '../../src/layouts/navigation'

/**
 * 空态是页面的一部分：没有数据时必须说清「数据从哪来、下一步做什么」。
 * 派生型列表（审计、台账、任务）尤其不能写「点右上角新建」，因为页面上根本没有这个按钮。
 */
describe('规格页空态说明', () => {
  const entries = Object.entries(SPECS).filter(([key]) => key !== '/fallback')

  it('每个规格页都写了空态标题与下一步说明', () => {
    const missing = entries
      .filter(([, spec]) => !String(spec.emptyTitle ?? '').trim() || !String(spec.emptyHint ?? '').trim())
      .map(([key]) => key)
    expect(missing).toEqual([])
  })

  it('没有新建动作的页面，说明里不承诺新建按钮', () => {
    const offenders = entries
      .filter(([, spec]) => !(spec.actions ?? []).length)
      .filter(([, spec]) => /点右上角|新建一条|新建第一条/.test(String(spec.emptyHint ?? '')))
      .map(([key]) => key)
    expect(offenders).toEqual([])
  })

  it('派生型列表的空态指向真实的上游动作', () => {
    expect(SPECS['/cost/ledger'].emptyHint).toContain('自动记账')
    expect(SPECS['/compliance/audit'].emptyHint).toContain('只追加')
    expect(SPECS['/tasks/list'].emptyHint).toContain('工作台的实际执行')
    expect(SPECS['/orgs/grants'].emptyHint).toContain('到项目里邀请成员')
  })

  // 空态里点名的位置和按钮必须真的存在：界面上的页面标题、页签、一级导航、本页动作。
  const knownLabels = new Set<string>([
    ...primaryNav.map((item) => item.label),
    settingsNav.label,
    ...entries.flatMap(([, spec]) => [spec.title, ...(spec.actions ?? []).map((action) => action.label)]),
    ...SPEC_GROUPS.flatMap((group) => group.tabs.map((tab) => tab.label)),
  ])

  it('空态点名的位置与按钮都能在界面上找到', () => {
    const unknown: string[] = []
    for (const [key, spec] of entries) {
      for (const match of String(spec.emptyHint ?? '').matchAll(/「([^」]+)」/g)) {
        if (!knownLabels.has(match[1])) unknown.push(`${key} → ${match[1]}`)
      }
    }
    expect(unknown).toEqual([])
  })

  it('不用「模块 · 页面」这种界面上不存在的复合地址', () => {
    const offenders = entries.filter(([, spec]) => String(spec.emptyHint ?? '').includes(' · ')).map(([key]) => key)
    expect(offenders).toEqual([])
  })
})

describe('筛选后为空不说成「还没有数据」', () => {
  const page = readFileSync(resolve(__dirname, '../../src/views/SpecPage.vue'), 'utf8')
  const table = readFileSync(resolve(__dirname, '../../src/components/ui/DataTable.vue'), 'utf8')

  it('规格页把「搜索或筛选是否生效」传给表格', () => {
    expect(page).toContain(':filtered="hasActiveFilter"')
    expect(page).toContain('Object.values(filterValues).some((value) => Boolean(value))')
    expect(table).toContain('filtered?: boolean')
  })

  it('生效时改为教人清条件，而不是教人新建', () => {
    expect(table).toContain("'当前条件下没有记录'")
    expect(table).toContain('清空搜索框、把筛选切回「全部」就能看到')
    expect(table).toContain('props.filtered ? ')
  })

  it('离职台账可按人找、按时间段收窄', () => {
    const spec = SPECS['/orgs/handover']
    expect(spec.table.search).toBe(true)
    const filter = (spec.table.filters ?? []).find((item) => item.key === 'days')
    expect(filter?.options).toEqual(['近 7 天', '近 30 天', '近 90 天'])
    expect(filter?.values).toEqual({ '近 7 天': '7', '近 30 天': '30', '近 90 天': '90' })
  })
})


describe('自有页面的筛选空态一致', () => {
  const viewsRoot = resolve(__dirname, '../../src/views')
  const files = readdirSync(viewsRoot, { recursive: true, encoding: 'utf8' })
    .filter((name) => name.endsWith('.vue'))
    .map((name) => ({ name, path: join(viewsRoot, name) }))
  const withTable = files.filter((file) => readFileSync(file.path, 'utf8').includes('<DataTable'))

  it('用表格且带本地收窄的页面，都说明「筛选后为空」与「本来就没有」', () => {
    const offenders = withTable
      .filter((file) => {
        const text = readFileSync(file.path, 'utf8')
        const narrowed = ['class="search"', 'v-model="level"'].some((token) => text.includes(token)) ||
          /visible = computed/.test(text)
        if (!narrowed) return false
        // 要么把筛选态交给表格，要么自己算出会变的空态文案，两种都算说清了。
        return !text.includes(':filtered=') && !text.includes('onlyNarrowed')
      })
      .map((file) => file.name)
    expect(offenders).toEqual([])
  })

  it('质检页的级别筛选交给表格判断空态', () => {
    const text = readFileSync(join(viewsRoot, 'quality/index.vue'), 'utf8')
    expect(text).toContain(':filtered="Boolean(level)"')
  })
})



describe('质检页级别筛选', () => {
  it('级别选项取业务定义的四级，不只列已有报告的级别', () => {
    const text = readFileSync(resolve(__dirname, '../../src/views/quality/index.vue'), 'utf8')
    expect(text).toContain('levelRows.value.map((row) => String(row.level))')
    // 级别接口失败时退回按已有报告归集，不让筛选整块消失。
    expect(text).toContain('return [...new Set(reports.value.map((row) => String(row.level)))]')
  })
})
