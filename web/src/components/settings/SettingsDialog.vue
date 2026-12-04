<template>
  <Teleport to="body">
    <Transition name="settings-fade">
      <div
        v-if="open"
        class="settings-backdrop"
        :inert="ui.dialog?.open || undefined"
        @mousedown.self="emit('close')"
      >
        <div
          ref="dialogRef"
          class="settings-dialog"
          role="dialog"
          aria-modal="true"
          aria-label="设置"
          tabindex="-1"
          @keydown="onKeydown"
        >
          <SettingsPanel :initial-section="section" @close="emit('close')" @navigate="onNavigate" />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import SettingsPanel from './SettingsPanel.vue'
import type { SettingsSection } from './sections'
import { useUiStore } from '../../stores/ui'

const props = withDefaults(defineProps<{ open: boolean; section?: SettingsSection }>(), {
  section: 'profile',
})
const emit = defineEmits<{ close: [] }>()

const router = useRouter()
const ui = useUiStore()
const dialogRef = ref<HTMLElement | null>(null)
let previousFocus: HTMLElement | null = null
let previousOverflow = ''
const inertBackground = new Map<HTMLElement, boolean>()

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * 只冻结设置浮层背后的外壳，不冻结 #app。
 * 自定义模型等二级弹窗由 DialogHost 渲染，仍在 #app 内；整棵 #app 设 inert
 * 会把二级弹窗一起冻住，表现为“弹窗能看见但不能输入”。
 */
function setBackgroundInert(inert: boolean) {
  const targets = Array.from(
    document.querySelectorAll<HTMLElement>('.app-sidebar, .app-main, .nav-backdrop'),
  )
  for (const element of targets) {
    if (inert) {
      inertBackground.set(element, element.hasAttribute('inert'))
      element.setAttribute('inert', '')
    } else {
      if (!inertBackground.get(element)) element.removeAttribute('inert')
      inertBackground.delete(element)
    }
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      previousFocus = document.activeElement as HTMLElement | null
      previousOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      setBackgroundInert(true)
      await nextTick()
      dialogRef.value?.focus()
    } else {
      document.body.style.overflow = previousOverflow
      setBackgroundInert(false)
      previousFocus?.focus?.()
    }
  },
)

onBeforeUnmount(() => {
  document.body.style.overflow = previousOverflow
  setBackgroundInert(false)
})

/** 焦点陷阱：Tab 在弹窗内循环，Esc 关闭；上层再开编辑弹窗时让位给弹窗自己处理。 */
function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    if (document.querySelector('.modal-backdrop')) return
    event.stopPropagation()
    emit('close')
    return
  }
  if (event.key !== 'Tab') return
  const nodes = Array.from(dialogRef.value?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])
  if (!nodes.length) {
    event.preventDefault()
    dialogRef.value?.focus()
    return
  }
  const first = nodes[0]
  const last = nodes[nodes.length - 1]
  if (event.shiftKey && (document.activeElement === first || document.activeElement === dialogRef.value)) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

/** 设置里的跳转会先收起浮层，避免弹窗压在目标页面上。 */
function onNavigate(path: string) {
  emit('close')
  void router.push(path)
}
</script>

<style scoped>
.settings-backdrop {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: grid;
  place-items: center;
  padding: 24px;
  background: rgba(4, 6, 10, 0.64);
  backdrop-filter: blur(6px);
}

.settings-dialog {
  display: flex;
  flex-direction: column;
  width: min(1000px, 100%);
  height: auto;
  min-height: 520px;
  max-height: min(760px, calc(100vh - 48px));
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
  box-shadow: 0 40px 110px rgba(0, 0, 0, 0.62);
  overflow: hidden;
  outline: none;
}

/* 面板随内容收缩，超过上限才内部滚动：短内容不留大片空白。 */
.settings-dialog :deep(.settings-shell) {
  width: 100%;
  height: auto;
  max-height: min(760px, calc(100vh - 48px));
}

.settings-fade-enter-active,
.settings-fade-leave-active {
  transition: opacity var(--motion-base) var(--ease-out);
}

.settings-fade-enter-active .settings-dialog,
.settings-fade-leave-active .settings-dialog {
  transition: transform var(--motion-base) var(--ease-out);
}

.settings-fade-enter-from,
.settings-fade-leave-to {
  opacity: 0;
}

.settings-fade-enter-from .settings-dialog,
.settings-fade-leave-to .settings-dialog {
  transform: translateY(10px) scale(0.988);
}

@media (max-width: 900px) {
  .settings-backdrop {
    padding: 16px;
  }

  .settings-dialog {
    height: 100%;
    max-height: none;
  }

  .settings-dialog :deep(.settings-shell) {
    height: 100%;
    max-height: none;
  }
}

@media (max-width: 640px) {
  .settings-backdrop {
    padding: 8px;
  }

  .settings-dialog {
    border-radius: var(--radius-m);
  }
}

@media (prefers-reduced-motion: reduce) {
  .settings-fade-enter-active,
  .settings-fade-leave-active,
  .settings-fade-enter-active .settings-dialog,
  .settings-fade-leave-active .settings-dialog {
    transition: none;
  }
}
</style>
