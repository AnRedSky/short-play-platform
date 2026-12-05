<template>
  <!-- 登录页是独立全屏页：只有会话就绪后才渲染外壳，避免未登录时先拉一轮必然 401 的数据。 -->
  <RouterView v-if="!showShell && !bootFailed" />
  <!-- 启动时身份读不到（服务没起、网络断了）不能留一屏黑：给出原因与重试入口。 -->
  <div v-else-if="bootFailed" class="boot-fail">
    <div class="boot-card" role="alert" aria-live="assertive">
      <div class="boot-mark" aria-hidden="true">!</div>
      <h1 class="boot-title">工作区没能打开</h1>
      <p class="boot-reason">{{ session.bootError }}</p>
      <p class="boot-hint">
        启动时要先确认身份与权限，这一步没有成功，所以页面没有加载出内容；项目与素材都在，恢复连接后照常继续。
      </p>
      <div class="boot-actions">
        <button class="btn" type="button" :disabled="session.loading" @click="retryBoot">
          {{ session.loading ? '正在重连…' : '重新连接' }}
        </button>
        <button class="btn ghost" type="button" @click="signOut">改用其他账号登录</button>
      </div>
    </div>
  </div>
  <div
    v-else
    class="app-layout"
    :class="{ 'is-collapsed': collapsed, 'is-compact': compact, 'is-motion-off': prefs.reduceMotion }"
  >
    <a class="skip-link" href="#app-main">跳到主内容</a>

    <AppSidebar
      :collapsed="collapsed"
      :open="drawerOpen"
      :compact="compact"
      @toggle="toggleNav"
      @navigate="closeDrawer"
      @open-settings="openSettings"
      @open-index="openIndex"
      @sign-out="signOut"
    />

    <div class="app-main">
      <AppTopbar :compact="compact" @open-nav="openDrawer" @open-index="indexOpen = true" @open-settings="openSettings" />
      <main
        id="app-main"
        tabindex="-1"
        class="app-content"
        :class="{ 'content-studio': isStudio }"
      >
        <RouterView />
      </main>
    </div>

    <Transition name="nav-fade">
      <div v-if="drawerOpen" class="nav-backdrop" @click="closeDrawer" />
    </Transition>

    <AppIndexDrawer :open="indexOpen" @close="indexOpen = false" />
    <SettingsDialog :open="settingsOpen" :section="settingsSection" @close="closeSettings" />
    <DialogHost />
    <InboxDialog />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppSidebar from './AppSidebar.vue'
import AppTopbar from './AppTopbar.vue'
import AppIndexDrawer from './AppIndexDrawer.vue'
import SettingsDialog from '../components/settings/SettingsDialog.vue'
import type { SettingsSection } from '../components/settings/sections'
import { isSettingsSection } from '../components/settings/sections'
import { describeError } from '../api/errors'
import DialogHost from '../components/ui/DialogHost.vue'
import InboxDialog from '../components/shell/InboxDialog.vue'
import { useInboxStore } from '../stores/inbox'
import { useProjectStore } from '../stores/project'
import { useSessionStore } from '../stores/session'
import { usePreferencesStore } from '../stores/preferences'
import { useUiStore } from '../stores/ui'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const project = useProjectStore()
const inbox = useInboxStore()
const prefs = usePreferencesStore()
const ui = useUiStore()

/** 登录页不套外壳；其余页面在会话就绪后才出现顶栏与侧栏。 */
const showShell = computed(() => session.ready && route.name !== 'login')

/** 有令牌但读不到身份：不能当未登录处理，也不能让页面空着。 */
const bootFailed = computed(() => !session.ready && Boolean(session.bootError))

async function retryBoot() {
  await session.retryBootstrap()
}

async function signOut() {
  await session.logout()
  await router.replace({ name: 'login' })
}

const drawerOpen = ref(false)
const indexOpen = ref(false)
const settingsOpen = ref(false)
const settingsSection = ref<SettingsSection>('profile')
const compact = ref(false)
/** 创作工作台要独占整屏，去掉外壳给普通页面的外边距。 */
const isStudio = computed(() => route.path === '/workspace/create')
/**
 * 写作现场里外壳导航默认收起成图标条：工作台自己有一列流程导航，
 * 两列并排会吃掉三成屏宽。用户在这里点开只影响本次进入，不改动全局偏好。
 */
const studioExpanded = ref(false)
const collapsed = computed(() => {
  if (compact.value) return false
  if (isStudio.value) return !studioExpanded.value
  return prefs.navCollapsed
})

const mediaQuery = window.matchMedia('(max-width: 1024px)')

function syncCompact(event: MediaQueryListEvent | MediaQueryList) {
  compact.value = event.matches
  // 回到桌面宽度时抽屉必须收起，否则会与固定侧栏叠在一起。
  if (!event.matches) drawerOpen.value = false
}

function closeDrawer() {
  drawerOpen.value = false
}

function openDrawer() {
  drawerOpen.value = true
}

/** 设置是全局浮层：任何页面（含设置页本身）都从当前页上方打开，入口不做静默失效。 */
function openSettings(section: SettingsSection = 'profile') {
  settingsSection.value = section
  indexOpen.value = false
  drawerOpen.value = false
  settingsOpen.value = true
}

/** 深链打开时地址栏保留分区参数；关闭后清掉，刷新不会又弹一次。 */
function closeSettings() {
  settingsOpen.value = false
  if (!route.query.settings) return
  const query = { ...route.query }
  delete query.settings
  void router.replace({ path: route.path, query })
}

function openIndex() {
  drawerOpen.value = false
  indexOpen.value = true
}

/** 同一个固定按钮在小屏开抽屉、在桌面折叠图标栏，避免两套入口互相打架。 */
function toggleNav() {
  if (compact.value) {
    drawerOpen.value = !drawerOpen.value
    return
  }
  if (isStudio.value) {
    studioExpanded.value = !studioExpanded.value
    return
  }
  prefs.toggleNav()
}

function onDrawerKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') closeDrawer()
}

watch(drawerOpen, (open) => {
  document.body.style.overflow = open && compact.value ? 'hidden' : ''
  if (open) window.addEventListener('keydown', onDrawerKeydown)
  else window.removeEventListener('keydown', onDrawerKeydown)
})

watch(
  () => route.path,
  () => {
    closeDrawer()
    indexOpen.value = false
    settingsOpen.value = false
    studioExpanded.value = false
  },
)

/** 旧地址 /settings 会带 settings 参数落到首页；分区校验通过后直接打开同一套浮层。 */
watch(
  () => route.query.settings,
  (value) => {
    if (!isSettingsSection(value)) return
    settingsSection.value = value
    indexOpen.value = false
    drawerOpen.value = false
    settingsOpen.value = true
  },
  { immediate: true },
)

function onUnhandledRejection(event: PromiseRejectionEvent) {
  // 已知失败码补上「下一步去哪儿改」，未知异常只显示原话。
  ui.toast(`操作失败 · ${describeError(event.reason)}`, 'bad')
}

let unreadTimer: number | undefined

async function loadShellData() {
  if (!session.ready) return
  // 三个数据源互相独立：身份清单取不到不影响项目与通知，避免一处 403 拖空整个外壳。
  await Promise.allSettled([project.load(), inbox.load()])
}

// 登录成功（或令牌恢复完成）之后才取外壳数据；登录页期间不再发出必然 401 的请求。
watch(() => session.ready, (ready) => {
  if (ready) void loadShellData()
})

onMounted(async () => {
  syncCompact(mediaQuery)
  mediaQuery.addEventListener('change', syncCompact)
  window.addEventListener('unhandledrejection', onUnhandledRejection)
  await loadShellData()
  unreadTimer = window.setInterval(() => {
    if (session.ready) void inbox.load()
  }, 20000)
})

onUnmounted(() => {
  mediaQuery.removeEventListener('change', syncCompact)
  window.removeEventListener('unhandledrejection', onUnhandledRejection)
  window.removeEventListener('keydown', onDrawerKeydown)
  document.body.style.overflow = ''
  if (unreadTimer) window.clearInterval(unreadTimer)
})
</script>

<style scoped>
.app-layout {
  --nav-current: var(--nav-width);
  min-height: 100vh;
}

.app-layout.is-collapsed {
  --nav-current: var(--nav-width-collapsed);
}

.app-layout.is-compact {
  --nav-current: 0px;
}

/* 动效降级：只把外壳的时长变量归零，组件仍保留同一套过渡定义。 */
.app-layout.is-motion-off {
  --motion-nav: 0ms;
  --motion-fast: 0ms;
}

.app-main {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  margin-left: var(--nav-current);
  transition: margin-left var(--motion-nav) var(--ease-out);
}

.app-content {
  flex: 1;
  min-width: 0;
}

.app-content {
  width: 100%;
  max-width: var(--content-max);
  margin: 0 auto;
  padding: var(--space-3) var(--page-gutter) var(--space-6);
}

/* 五区工作台：全宽、无内外边距，滚动交给内部区域。 */
.app-content.content-studio {
  max-width: none;
  padding: 0;
  overflow: hidden;
}

.app-content:focus {
  outline: none;
}

.nav-backdrop {
  position: fixed;
  inset: 0;
  z-index: 35;
  background: var(--ds-overlay);
  backdrop-filter: blur(2px);
}

.nav-fade-enter-active,
.nav-fade-leave-active {
  transition: opacity var(--motion-nav) var(--ease-out);
}

.nav-fade-enter-from,
.nav-fade-leave-to {
  opacity: 0;
}

.skip-link {
  position: fixed;
  top: var(--space-1);
  left: var(--space-2);
  z-index: 60;
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-m);
  background: var(--ds-interactive);
  color: var(--ds-on-interactive);
  font-size: 13px;
  font-weight: 650;
  text-decoration: none;
  transform: translateY(-200%);
  transition: transform var(--motion-fast) var(--ease-out);
}

.skip-link:focus-visible {
  transform: translateY(0);
}

/* 启动故障页：与登录页同为全屏，但语义是「服务连不上」而不是「请登录」。 */
.boot-fail {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: var(--space-4);
  background: var(--ds-bg);
}

.boot-card {
  width: 100%;
  max-width: 520px;
  padding: var(--space-4);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
}

.boot-mark {
  width: 32px;
  height: 32px;
  margin-bottom: var(--space-2);
  border-radius: 50%;
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
  font-size: 18px;
  font-weight: 700;
  line-height: 32px;
  text-align: center;
}

.boot-title {
  margin: 0 0 var(--space-1);
  font-size: 18px;
  font-weight: 650;
  color: var(--ds-text-primary);
}

.boot-reason {
  margin: 0 0 var(--space-2);
  font-size: 14px;
  line-height: 1.6;
  color: var(--ds-text-primary);
}

.boot-hint {
  margin: 0 0 var(--space-3);
  font-size: 13px;
  line-height: 1.7;
  color: var(--ds-text-muted);
}

.boot-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

@media (max-width: 1024px) {
.app-main {
    margin-left: 0;
  }

  .app-content {
    padding: var(--space-2) var(--space-2) var(--space-5);
  }
}
</style>
