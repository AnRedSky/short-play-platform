<template>
  <div class="account-wrap">
    <button
      ref="triggerRef"
      type="button"
      class="account-trigger"
      :class="{ 'is-open': open, 'is-collapsed': collapsed }"
      aria-haspopup="menu"
      :aria-expanded="open"
      :title="`${session.name} · ${session.roleName} · 账号菜单`"
      @click="toggle"
    >
      <span class="account-avatar" aria-hidden="true">{{ session.identity?.avatar || session.shortName.slice(0, 1) }}</span>
      <span class="account-text">
        <b>{{ session.shortName }}</b>
        <small>{{ session.roleName }}</small>
      </span>
      <AppIcon class="account-chevron" name="arrow" :size="14" />
      <span class="account-gear" aria-hidden="true"><AppIcon name="settings" :size="15" /></span>
    </button>

    <Teleport to="body">
      <Transition name="account-menu">
        <div
          v-if="open"
          ref="menuRef"
          class="account-menu"
          role="menu"
          aria-label="账号菜单"
          :style="menuStyle"
          @keydown="onKeydown"
        >
          <button type="button" class="menu-item" role="menuitem" @click="choose('profile')">
            <AppIcon name="settings" :size="16" />
            <span>设置</span>
          </button>
          <button type="button" class="menu-item" role="menuitem" @click="choose('appearance')">
            <AppIcon name="spark" :size="16" />
            <span>外观设置</span>
            <AppIcon class="menu-chevron" name="arrow" :size="14" />
          </button>
          <button type="button" class="menu-item" role="menuitem" @click="choose('security')">
            <AppIcon name="lock" :size="16" />
            <span>账号与安全</span>
            <AppIcon class="menu-chevron" name="arrow" :size="14" />
          </button>

          <div class="menu-divider" role="separator" />

          <button type="button" class="menu-item" role="menuitem" @click="choose('about')">
            <AppIcon name="layers" :size="16" />
            <span>关于与版本</span>
            <span class="menu-value">v{{ version }}</span>
          </button>
          <button type="button" class="menu-item" role="menuitem" @click="openIndex">
            <AppIcon name="index" :size="16" />
            <span>功能索引</span>
            <AppIcon class="menu-chevron" name="arrow" :size="14" />
          </button>

          <div class="menu-divider" role="separator" />

          <button type="button" class="menu-item is-danger" role="menuitem" @click="signOut">
            <AppIcon name="logout" :size="16" />
            <span>退出登录</span>
          </button>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '../ds/AppIcon.vue'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import type { SettingsSection } from '../settings/sections'
import pkg from '../../../package.json'

withDefaults(defineProps<{ collapsed?: boolean }>(), { collapsed: false })

const emit = defineEmits<{
  settings: [section: SettingsSection]
  index: []
  'sign-out': []
}>()

const session = useSessionStore()
const ui = useUiStore()
const version = pkg.version

const open = ref(false)
const triggerRef = ref<HTMLButtonElement | null>(null)
const menuRef = ref<HTMLElement | null>(null)
const menuStyle = ref<Record<string, string>>({})

function syncPosition() {
  const rect = triggerRef.value?.getBoundingClientRect()
  if (!rect) return
  const width = 264
  const left = Math.min(Math.max(8, rect.left), Math.max(8, window.innerWidth - width - 8))
  menuStyle.value = {
    left: `${left}px`,
    bottom: `${window.innerHeight - rect.top + 8}px`,
    width: `${width}px`,
  }
}

function focusFirst() {
  menuRef.value?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus()
}

function close(restoreFocus = false) {
  open.value = false
  if (restoreFocus) triggerRef.value?.focus()
}

function toggle() {
  if (open.value) {
    close(true)
    return
  }
  syncPosition()
  open.value = true
  void nextTick(focusFirst)
}

function choose(section: SettingsSection) {
  close()
  emit('settings', section)
}

function openIndex() {
  close()
  emit('index')
}

async function signOut() {
  const ok = await ui.confirm('退出登录', '将撤销当前会话并返回登录页，未保存的编辑内容会丢失。', true)
  if (!ok) return
  close()
  emit('sign-out')
}

/** 菜单内的方向键循环，符合桌面端账号菜单的键盘习惯。 */
function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    close(true)
    return
  }
  if (event.key === 'Tab') {
    close()
    return
  }
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return
  const items = Array.from(menuRef.value?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])
  if (!items.length) return
  event.preventDefault()
  const current = items.indexOf(document.activeElement as HTMLButtonElement)
  let next = current
  if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = items.length - 1
  else if (event.key === 'ArrowDown') next = current < 0 ? 0 : (current + 1) % items.length
  else next = current < 0 ? items.length - 1 : (current - 1 + items.length) % items.length
  items[next].focus()
}

function onPointerDown(event: PointerEvent) {
  const target = event.target as Node | null
  if (!target) return
  if (menuRef.value?.contains(target) || triggerRef.value?.contains(target)) return
  close()
}

function onViewportChange() {
  close()
}

watch(open, (value) => {
  if (value) {
    document.addEventListener('pointerdown', onPointerDown)
    window.addEventListener('resize', onViewportChange)
    window.addEventListener('scroll', onViewportChange, true)
    return
  }
  document.removeEventListener('pointerdown', onPointerDown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})
</script>

<style scoped>
.account-wrap {
  position: relative;
  width: 100%;
}

.account-trigger {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  height: 46px;
  padding: 5px 7px;
  border: 1px solid transparent;
  border-radius: var(--radius-m);
  background: transparent;
  color: var(--sidebar-dim);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.account-trigger:hover,
.account-trigger.is-open {
  border-color: var(--ds-border);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
}

.account-trigger:focus-visible {
  outline: none;
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.account-avatar {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  color: var(--accent-ink);
  font-size: 12px;
  font-weight: 700;
}

.account-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  flex: 1;
  overflow: hidden;
}

.account-text b {
  overflow: hidden;
  color: var(--ds-text-secondary);
  font-size: 12.5px;
  font-weight: 640;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-text small {
  margin-top: 2px;
  overflow: hidden;
  color: var(--sidebar-dim);
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.account-chevron {
  flex: none;
  color: var(--ds-text-muted);
  transform: rotate(-90deg);
  transition: transform var(--motion-fast) var(--ease-out);
}

.account-trigger.is-open .account-chevron {
  transform: rotate(90deg);
}

.account-gear {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  flex: none;
  border-radius: var(--radius-s);
  color: var(--ds-text-muted);
}

.account-trigger:hover .account-gear {
  color: var(--ds-text-secondary);
}

.account-trigger.is-collapsed {
  width: 40px;
  height: 40px;
  justify-content: center;
  padding: 0;
}

.account-trigger.is-collapsed .account-text,
.account-trigger.is-collapsed .account-chevron,
.account-trigger.is-collapsed .account-gear {
  display: none;
}

.account-menu {
  position: fixed;
  z-index: 65;
  display: flex;
  flex-direction: column;
  gap: 2px;
  max-height: calc(100vh - 24px);
  padding: 6px;
  overflow-y: auto;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
  box-shadow: 0 22px 60px rgba(0, 0, 0, 0.58);
}

.menu-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 38px;
  padding: 0 10px;
  border: 0;
  border-radius: var(--radius-m);
  background: transparent;
  color: var(--ds-text-primary);
  font-family: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.menu-item > span:not(.menu-value) {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.menu-item > :first-child {
  flex: none;
  color: var(--ds-text-secondary);
}

.menu-item:hover {
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
}

.menu-item:focus-visible {
  outline: none;
  background: var(--ds-surface-2);
  box-shadow: inset 0 0 0 1px var(--ds-interactive);
}

.menu-item.is-danger {
  color: var(--ds-danger);
}

.menu-item.is-danger > :first-child {
  color: var(--ds-danger);
}

.menu-item.is-danger:hover {
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}

.menu-chevron {
  flex: none;
  color: var(--ds-text-muted);
}

.menu-value {
  flex: none;
  color: var(--ds-text-muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.menu-divider {
  height: 1px;
  margin: 5px 6px;
  background: var(--ds-border);
}

.account-menu-enter-active,
.account-menu-leave-active {
  transition:
    opacity var(--motion-fast) var(--ease-out),
    transform var(--motion-fast) var(--ease-out);
}

.account-menu-enter-from,
.account-menu-leave-to {
  opacity: 0;
  transform: translateY(6px) scale(0.986);
}

@media (prefers-reduced-motion: reduce) {
  .account-trigger,
  .account-chevron,
  .menu-item,
  .account-menu-enter-active,
  .account-menu-leave-active {
    transition: none;
  }
}
</style>
