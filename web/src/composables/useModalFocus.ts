/**
 * 弹层焦点管理：移入、限制在弹层内、Esc 关闭、关闭后归还焦点。
 *
 * 六个业务弹层原来只有遮罩点击关闭，键盘用户打开后焦点仍留在背景页面，
 * 读屏软件也读不到「这是一个弹层」。这里统一一份实现，避免每个弹层各写一遍。
 */
import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue'

interface ModalFocusOptions {
  /** 弹层是否打开。 */
  open: Ref<boolean>
  /** 弹层根元素，需要带 tabindex="-1" 才能在无表单控件时接住焦点。 */
  panel: Ref<HTMLElement | null>
  /** Esc 时执行的关闭动作。 */
  onClose: () => void
  /** 打开时优先聚焦的选择器，缺省落到第一个可聚焦元素。 */
  initial?: string
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function useModalFocus({ open, panel, onClose, initial }: ModalFocusOptions) {
  let previous: HTMLElement | null = null

  function focusables(): HTMLElement[] {
    if (!panel.value) return []
    return Array.from(panel.value.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.getClientRects().length > 0)
  }

  /** 捕获阶段处理：先于页面级 Esc 逻辑执行，弹层开着时 Esc 只关弹层。 */
  function onKeydown(event: KeyboardEvent) {
    if (!open.value) return
    if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
      onClose()
      return
    }
    if (event.key !== 'Tab') return
    const list = focusables()
    if (!list.length) return
    const first = list[0]
    const last = list[list.length - 1]
    const active = document.activeElement as HTMLElement | null
    if (!active || !panel.value?.contains(active)) {
      event.preventDefault()
      first.focus()
      return
    }
    if (!event.shiftKey && active === last) {
      event.preventDefault()
      first.focus()
      return
    }
    if (event.shiftKey && active === first) {
      event.preventDefault()
      last.focus()
    }
  }

  function release() {
    window.removeEventListener('keydown', onKeydown, true)
    if (previous?.isConnected) previous.focus()
    previous = null
  }

  watch(
    open,
    async (value) => {
      if (value) {
        previous = document.activeElement instanceof HTMLElement ? document.activeElement : null
        await nextTick()
        const preferred = initial ? panel.value?.querySelector<HTMLElement>(initial) : null
        const target = preferred ?? focusables()[0] ?? panel.value
        target?.focus()
        window.addEventListener('keydown', onKeydown, true)
        return
      }
      release()
    },
    // 有些弹层由父级用 v-if 控制，组件挂载时就已经是打开状态，必须立即接一次。
    { immediate: true },
  )

  onBeforeUnmount(release)
}
