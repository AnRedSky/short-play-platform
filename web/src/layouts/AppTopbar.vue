<template>
  <header class="app-topbar">
    <div class="tb-left">
      <button
        v-if="compact"
        type="button"
        class="tb-toggle"
        aria-label="打开主导航"
        title="打开主导航"
        @click="emit('open-nav')"
      >
        <AppIcon name="menu" :size="20" />
      </button>

      <div class="crumb">
        <template v-if="groupLabel !== pageTitle">
          <span>{{ groupLabel }}</span>
          <span class="sep" aria-hidden="true">/</span>
        </template>
        <b>{{ pageTitle }}</b>
      </div>

      <label class="tb-project">
        <span>当前项目</span>
        <select :value="activeProjectId" @change="selectProject">
          <option v-for="option in project.options" :key="option.value" :value="option.value">{{ option.label }}</option>
        </select>
      </label>
    </div>

    <div class="tb-right">
      <button type="button" class="tb-index" aria-label="全部功能入口" title="全部功能入口" @click="emit('open-index')">
        <AppIcon name="index" :size="16" />
        <span>功能索引</span>
      </button>

      <span class="mode-hint" :title="modeTitle"><i class="mode-dot" aria-hidden="true" />{{ modeTitle }}</span>

      <button type="button" class="btn tb-bell" @click="inbox.openInbox()">
        <AppIcon name="bell" :size="16" />
        <span>通知</span>
        <span v-if="inbox.unread" class="dot-badge">{{ inbox.unread }}</span>
      </button>

      <span v-if="readOnly" class="read-only-pill" :title="READ_ONLY_HINT">只读身份</span>

      <button
        type="button"
        class="tb-account"
        aria-label="打开设置"
        :title="`${session.name} · ${session.roleName} · 打开设置`"
        aria-haspopup="dialog"
        @click="emit('open-settings')"
      >
        <span class="tb-avatar" aria-hidden="true">{{ (session.identity?.avatar || session.shortName).slice(0, 1) }}</span>
        <span class="tb-name">{{ session.shortName }}</span>
      </button>
      <button type="button" class="btn ghost tb-signout" @click="signOut">退出</button>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/ds/AppIcon.vue'
import routesMeta from '../config/routes.json'
import { useInboxStore } from '../stores/inbox'
import { useProjectStore } from '../stores/project'
import { projectCodeOf, projectRef } from '../services/projects/registry'
import { useSessionStore } from '../stores/session'
import { isReadOnlyPermissions } from '../config/permissions'
import { activeNavKey, navLabel } from './navigation'

defineProps<{ compact: boolean }>()
const emit = defineEmits<{ (event: 'open-nav'): void; (event: 'open-index'): void; (event: 'open-settings'): void }>()

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const project = useProjectStore()
const inbox = useInboxStore()

const meta = routesMeta as Array<{ group: string; path: string; title: string }>

/** 外壳自有页面不在业务路由表里，标题在这里补；业务页沿用路由表标题。 */
const shellTitles: Record<string, string> = {
  '/home': '首页',
  '/plugins': '插件市场',
}

const pageTitle = computed(
  () =>
    shellTitles[route.path] ||
    (meta.find((item) => `/${item.path}` === route.path)?.title ?? '短剧智能生产').split(' · ')[0],
)

const groupLabel = computed(() => navLabel(activeNavKey(route.path)))

const modeTitle = '真实后端数据'

/** 只读身份：一个写入类权限都没有。说清楚比让人到处点灰按钮强。 */
const READ_ONLY_HINT = '当前角色没有任何写入权限：可以查看与导出，改动类按钮会保持可见但不可点；需要写入请联系管理员在「组织与成员 · 角色与权限」里授予'
const readOnly = computed(() => session.ready && isReadOnlyPermissions(session.permissions))

/**
 * 工作台把项目放在地址里，顶栏却只认本地记住的那个：
 * 同一个页面会显示成两个项目，甚至因为本地编号不在列表里而空白。
 * 有地址时以地址为准；没有地址的页面才退回本地记住的项目。
 */
const routedProjectId = computed(() => {
  const value = route.query.project
  return typeof value === 'string' && value ? value : ''
})
const activeProjectId = computed(() => (routedProjectId.value ? projectCodeOf(routedProjectId.value) : project.currentId))

function selectProject(event: Event) {
  const id = (event.target as HTMLSelectElement).value
  project.select(id)
  if (!routedProjectId.value || id === activeProjectId.value) return
  // 工作台跟着地址走：换项目就换地址，集号回到第 1 集，阶段与步骤保持不变。
  void router.replace({ query: { ...route.query, project: projectRef(id), ep: '1' } })
}

/** 退出：撤销刷新令牌并清空本地令牌，回到登录页。 */
async function signOut() {
  await session.logout()
  router.push('/login')
}
</script>

<style scoped>
.app-topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  height: var(--topbar-h);
  padding: 0 var(--page-gutter);
  background: rgba(11, 14, 19, 0.86);
  backdrop-filter: blur(16px) saturate(140%);
  border-bottom: 1px solid var(--ds-border);
}

.tb-left,
.tb-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.tb-toggle {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: none;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  cursor: pointer;
}

.tb-toggle:hover {
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.crumb {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  min-width: 0;
  font-size: 12.5px;
  color: var(--ds-text-muted);
  white-space: nowrap;
}

.crumb .sep {
  color: var(--ds-text-muted);
}

.crumb b {
  color: var(--ds-text-primary);
  font-weight: 640;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tb-project {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  font-size: 12px;
  color: var(--ds-text-muted);
  white-space: nowrap;
}

.tb-project select {
  height: 32px;
  max-width: 220px;
  padding: 0 var(--space-1);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
  font-size: 12.5px;
}

.tb-right {
  flex: none;
  gap: var(--space-1);
}

.tb-index {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-m);
  background: transparent;
  color: var(--ds-text-muted);
  font-size: 12.5px;
  cursor: pointer;
  transition:
    color var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    background var(--motion-fast) var(--ease-out);
}

.tb-index:hover {
  border-color: var(--ds-border);
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
}

.mode-hint {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 8px;
  height: 24px;
  border-radius: var(--radius-pill);
  background: transparent;
  border: 1px solid var(--ds-border);
  font-size: 11px;
  letter-spacing: 0.02em;
  color: var(--ds-text-muted);
  white-space: nowrap;
}

.mode-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ds-ok);
  flex: none;
}

.tb-bell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 10px;
  border-color: transparent;
  background: transparent;
}

.tb-bell:hover {
  border-color: var(--ds-border);
  background: var(--ds-surface-2);
}

.dot-badge {
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: var(--radius-pill);
  background: var(--ds-danger);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

.tb-identity {
  height: 32px;
  max-width: 170px;
  padding: 0 var(--space-1);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  font-size: 12.5px;
}

.tb-account {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  height: 32px;
  padding: 0 8px 0 4px;
  border: 1px solid transparent;
  border-radius: var(--radius-pill);
  max-width: 180px;
  background: transparent;
  color: var(--ds-text-secondary);
  font-family: inherit;
  font-size: 12.5px;
  white-space: nowrap;
  cursor: pointer;
}

.tb-account:hover {
  border-color: var(--ds-border);
  background: var(--ds-surface-2);
}

.tb-account:focus-visible {
  outline: none;
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.tb-avatar {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  flex: none;
  border-radius: 50%;
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  color: var(--accent-ink, #f4c48d);
  font-size: 11px;
  font-weight: 700;
}

.tb-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* 只读身份要看得见但不能抢眼：一小枚描边标签，指针悬停给出完整说明。 */
.read-only-pill {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 var(--space-1);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-s, 6px);
  color: var(--ds-text-secondary);
  font-size: 12px;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.tb-signout {
  height: 32px;
  padding: 0 var(--space-2);
  font-size: 12.5px;
}

@media (max-width: 1024px) {
.app-topbar {
    padding: 0 var(--space-2);
    gap: var(--space-2);
  }

  .tb-project,
  .mode-hint,
  .tb-index span {
    display: none;
  }

  .tb-index {
    padding: 0 6px;
  }
}

@media (max-width: 720px) {
.crumb span {
    display: none;
  }

  /* 手机上顶栏只留图标入口，避免右侧按钮压住左侧抽屉开关。 */
  .tb-name,
  .tb-bell > span:not(.dot-badge) {
    display: none;
  }

  .tb-account {
    padding: 0 4px;
  }

  .tb-bell {
    padding: 0 6px;
  }

  .tb-identity {
    max-width: 120px;
  }
}
</style>
