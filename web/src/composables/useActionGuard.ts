import { ref } from 'vue'
import { describeError } from '../api/errors'
import { useUiStore } from '../stores/ui'

export interface ActionRunOptions {
  /** 成功后的一句话，写清「做完了什么」，不写「操作成功」。 */
  success?: string
  /** 成功后的回读，例如把列表重新拉一遍。 */
  after?: () => unknown
}

/**
 * 提交类动作的统一护栏。
 *
 * 三件事必须一起成立，否则用户看到的是「点了没反应」：
 * 一、同一时刻只放一个动作在飞，连点或多页并点都不会重复提交；
 * 二、失败必须把后端原话放到提示里，不能让异常只在控制台里消失；
 * 三、成功了才回读，避免失败时把列表刷成空、让人以为数据被删了。
 */
export function useActionGuard() {
  const ui = useUiStore()
  const busy = ref('')

  async function run<T>(key: string, task: () => Promise<T>, options: ActionRunOptions = {}): Promise<T | undefined> {
    if (busy.value) return undefined
    busy.value = key
    try {
      const result = await task()
      if (options.after) await options.after()
      if (options.success) ui.toast(options.success, 'ok')
      return result
    } catch (error) {
      ui.toast(describeError(error), 'bad')
      return undefined
    } finally {
      busy.value = ''
    }
  }

  /** 确认弹窗 + 提交：确认框本身不占用忙碌位，提交阶段才占。 */
  async function confirmThen(title: string, message: string, task: () => Promise<unknown>, options: ActionRunOptions & { danger?: boolean } = {}) {
    const yes = await ui.confirm(title, message, Boolean(options.danger))
    if (!yes) return undefined
    return run(title, task, options)
  }

  return { busy, run, confirmThen }
}
