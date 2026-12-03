import type { Row } from '../services/types.ts'

export interface ChecklistNote {
  ready: number
  total: number
  /** 折叠态那一句话：必需项齐备不等于每一项都齐备，说法要跟着实际缺口走。 */
  text: string
}

const READY = '已就绪'

/**
 * 交付清单折叠态说明：先把必需项与缺口分开说，再点名还缺哪几项。
 * 已经交付过的项目不能再说「可以放行交付」，那一版已经冻结，说法要落在既成事实上。
 */
export function checklistNote(items: Row[], options: { delivered?: boolean } = {}): ChecklistNote {
  const total = items.length
  const ready = items.filter((item) => item.status === READY).length
  const pending = items.filter((item) => item.status !== READY)
  const delivered = Boolean(options.delivered)
  if (!total) {
    return { ready, total, text: '交付清单还没有生成' }
  }
  const names = pending.map((item) => String(item.item)).join('、')
  if (delivered) {
    return {
      ready,
      total,
      text: pending.length
        ? `这一版交付包已冻结；另有 ${pending.length} 项当时未纳入（${names}），不影响已完成的交付。展开明细可核对。`
        : `${total} 项交付物全部就绪，已随交付包冻结。展开明细可核对。`,
    }
  }
  if (!pending.length) {
    return { ready, total, text: `${total} 项交付物均已就绪；展开明细可核对交付物与必需标记。` }
  }
  return {
    ready,
    total,
    text: `必需项已齐备，可以放行交付；另有 ${pending.length} 项待补充（${names}），不阻断交付，但这一版交付包里不会有它们。展开明细可核对。`,
  }
}
