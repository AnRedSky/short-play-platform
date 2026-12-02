import { describe, expect, it, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { useActionGuard } from '../../src/composables/useActionGuard'
import { useUiStore } from '../../src/stores/ui'

function source(path: string) {
  return readFileSync(resolve(__dirname, '../..', path), 'utf-8')
}

/** 取函数体：从 `function 名字` 到下一个顶层 `}`，用于只对该动作断言。 */
function functionBody(text: string, name: string) {
  const start = text.indexOf(`function ${name}`)
  if (start < 0) return ''
  const end = text.indexOf('\n}', start)
  return text.slice(start, end < 0 ? undefined : end)
}

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('提交类动作的统一护栏', () => {
  it('同一时刻只放一个动作在飞，连点不会重复提交', async () => {
    const guard = useActionGuard()
    let calls = 0
    const task = () => {
      calls += 1
      return new Promise<void>((resolve) => setTimeout(resolve, 20))
    }
    const first = guard.run('提交', task)
    const second = guard.run('提交', task)
    await Promise.all([first, second])
    expect(calls).toBe(1)
    expect(guard.busy.value).toBe('')
  })

  it('失败时把后端原话放进提示，且提示是失败语气', async () => {
    const guard = useActionGuard()
    const ui = useUiStore()
    await guard.run('提交', () => Promise.reject(new Error('时间线尚未冻结，不能输出成片')))
    const last = ui.toasts.at(-1)
    expect(last?.text).toContain('时间线尚未冻结')
    expect(last?.tone).toBe('bad')
  })

  it('失败后仍然释放忙碌位，用户可以重新提交', async () => {
    const guard = useActionGuard()
    await guard.run('提交', () => Promise.reject(new Error('服务暂时不可用')))
    expect(guard.busy.value).toBe('')
    let retried = false
    await guard.run('提交', () => {
      retried = true
      return Promise.resolve()
    })
    expect(retried).toBe(true)
  })

  it('只有成功才回读并给出成功提示，失败不刷列表', async () => {
    const guard = useActionGuard()
    const ui = useUiStore()
    let reloaded = 0
    await guard.run('提交', () => Promise.reject(new Error('预算已用尽')), { after: () => { reloaded += 1 } })
    expect(reloaded).toBe(0)
    await guard.run('提交', () => Promise.resolve(), { after: () => { reloaded += 1 }, success: '已提交质检' })
    expect(reloaded).toBe(1)
    expect(ui.toasts.at(-1)?.text).toBe('已提交质检')
  })

  it('确认框里选取消不会发起提交', async () => {
    const guard = useActionGuard()
    const ui = useUiStore()
    let submitted = false
    const pending = guard.confirmThen('取消任务', '取消后需重新提交', () => {
      submitted = true
      return Promise.resolve()
    })
    await Promise.resolve()
    ui.settleConfirm(false)
    await pending
    expect(submitted).toBe(false)
  })
})

describe('页面提交反馈的一致性', () => {
  it('规格页的动作失败必须落到提示里，不能被 Promise 吞掉', () => {
    const text = source('src/views/SpecPage.vue')
    expect(text).toContain('useActionGuard')
    expect(text).toContain('result instanceof Promise')
    expect(text).toContain("guarded(action.label")
    expect(text).toContain('describeError(error)')
    expect(text).not.toContain('ui.confirm(action.confirm.title, action.confirm.message, action.confirm.danger).then')
  })

  it('规格页的头部与行内动作在飞时禁用并显示处理中', () => {
    const text = source('src/views/SpecPage.vue')
    expect(text).toContain('Boolean(busy) || actionDenied(action)')
    expect(text).toContain("busy === action.label ? '处理中…' : action.label")
  })

  it('规格页空态不再写「调整筛选条件」这种新项目做不到的指引', () => {
    const text = source('src/views/SpecPage.vue')
    expect(text).toContain(':empty-title="spec.emptyTitle"')
    expect(text).not.toContain('调整筛选条件或先创建一条记录')
  })

  it.each([
    ['src/views/post/index.vue', ['submitQc', 'rebuild']],
    ['src/views/video/index.vue', ['cancel', 'advance']],
    ['src/views/director/index.vue', ['submitOne', 'batchSubmit']],
  ])('%s 的提交动作统一走护栏', (file, names) => {
    const text = source(file)
    expect(text).toContain('useActionGuard()')
    for (const name of names) {
      const body = functionBody(text, name)
      expect(body, `${name} 未找到函数体`).not.toBe('')
      expect(body).toMatch(/actions\.(run|confirmThen)\(/)
      // 提交动作里不允许再出现「裸 await 提交接口 + 直接提示成功」的写法。
      expect(body).not.toMatch(/await \w+Api\.\w+\([\s\S]*\)\s*\n\s*ui\.toast\(/)
    }
  })

  it('批量提交中途失败要说清已建几条、断在第几条', () => {
    const text = source('src/views/director/index.vue')
    expect(text).toContain('已提交 ${created} 个、共 ${targets.length} 个')
    expect(text).toContain('第 ${created + 1} 个')
  })
})
