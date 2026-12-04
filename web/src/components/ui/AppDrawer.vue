<template>
  <div v-if="open" class="modal-backdrop drawer-backdrop" @click.self="emitClose">
    <aside
      ref="drawerRef"
      class="drawer"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      tabindex="-1"
    >
      <header class="drawer-head">
        <div class="drawer-heading">
          <h3 :id="titleId" class="drawer-title">{{ title }}</h3>
          <p v-if="subtitle" class="drawer-sub">{{ subtitle }}</p>
        </div>
        <button ref="closeButton" type="button" class="icon-btn drawer-close" aria-label="关闭抽屉" @click="emitClose">
          <AppIcon name="close" :size="18" />
        </button>
      </header>
      <div class="drawer-body"><slot /></div>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import AppIcon from '../ds/AppIcon.vue'

const props = defineProps<{ open: boolean; title: string; subtitle?: string }>()
const emit = defineEmits<{ (event: 'close'): void }>()

const titleId = `drawer-title-${useId()}`
const drawerRef = ref<HTMLElement | null>(null)
const closeButton = ref<HTMLButtonElement | null>(null)
let previousFocus: HTMLElement | null = null
let previousBodyOverflow = ''

function emitClose() {
  emit('close')
}

/** 抽屉上层已有 L2 弹窗时，Esc 先交给弹窗处理，避免一次按键连关两层。 */
function hasHigherOverlay() {
  return Boolean(document.querySelector('.modal-backdrop:not(.drawer-backdrop)'))
}

/** 抽屉同样声明了 aria-modal：Tab 只能在抽屉内循环，不能跑到被遮住的列表上。 */
function focusables(container: HTMLElement): HTMLElement[] {
  const selector =
    'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  return Array.from(container.querySelectorAll<HTMLElement>(selector)).filter(
    (el) => el.getClientRects().length > 0,
  )
}

function onKeydown(event: KeyboardEvent) {
  if (hasHigherOverlay()) return
  if (event.key === 'Escape') {
    event.preventDefault()
    emitClose()
    return
  }
  if (event.key !== 'Tab' || !drawerRef.value) return
  const items = focusables(drawerRef.value)
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  const active = document.activeElement as HTMLElement | null
  if (!active || !drawerRef.value.contains(active)) {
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
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = previousBodyOverflow
  if (previousFocus?.isConnected) previousFocus.focus()
  previousFocus = null
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
      previousBodyOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      window.addEventListener('keydown', onKeydown)
      await nextTick()
      closeButton.value?.focus()
      return
    }
    release()
  },
  { immediate: true },
)

onBeforeUnmount(release)
</script>

<style scoped>
.drawer {
  width: min(460px, 94vw);
}

.drawer-head {
  flex: none;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-2);
  padding: var(--space-3) var(--space-3) var(--space-2);
  padding-left: var(--space-4);
  border-bottom: 1px solid var(--ds-border);
}

.drawer-heading {
  min-width: 0;
}

.drawer-title {
  margin: 0;
  font-size: 16px;
  font-weight: 650;
  letter-spacing: -0.01em;
  color: var(--ds-text-primary);
  line-height: 1.4;
}

.drawer-sub {
  margin: 4px 0 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.drawer-close {
  flex: none;
  margin-top: -2px;
}

.drawer-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: grid;
  gap: var(--space-2);
  align-content: start;
  padding: var(--space-3) var(--space-4) var(--space-4);
}
</style>
