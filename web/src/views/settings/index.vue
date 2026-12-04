<template>
  <AppPage
    context="系统 · 设置"
    title="设置"
    description="个人信息、账号安全与系统偏好。左侧切换分类，右侧逐项调整，改动即时生效并留存在本机。"
  >
    <template #actions>
      <AppButton icon="index" @click="indexOpen = true">打开功能索引</AppButton>
    </template>

    <div class="settings-shell">
      <aside class="settings-nav" aria-label="设置分类">
        <div class="nav-search">
          <label class="search-wrap">
            <AppIcon name="search" :size="14" />
            <input
              v-model="query"
              class="input search"
              type="search"
              placeholder="搜索设置项"
              aria-label="搜索设置项"
              @keydown.esc="query = ''"
            />
          </label>
        </div>

        <nav ref="navRef" class="nav-list" aria-label="设置分类列表" @keydown.down.prevent="moveFocus(1)" @keydown.up.prevent="moveFocus(-1)">
          <button
            v-for="section in sections"
            :key="section.key"
            type="button"
            class="nav-item"
            :class="{ 'is-active': active === section.key && !query.trim() }"
            :aria-current="active === section.key && !query.trim() ? 'page' : undefined"
            @click="select(section.key)"
          >
            <AppIcon :name="section.icon" :size="16" />
            <span class="nav-label">{{ section.label }}</span>
            <span class="nav-count">{{ section.count }}</span>
          </button>
        </nav>

        <div class="nav-account">
          <span class="nav-avatar" aria-hidden="true">{{ session.identity?.avatar || session.shortName.slice(0, 1) }}</span>
          <span class="nav-account-text">
            <b :title="session.shortName">{{ session.shortName }}</b>
            <small :title="session.roleName">{{ session.roleName }}</small>
          </span>
        </div>
      </aside>

      <section class="settings-main">
        <header class="settings-head">
          <span class="head-icon"><AppIcon :name="query.trim() ? 'search' : current.icon" :size="18" /></span>
          <div class="head-text">
            <h2>{{ query.trim() ? '搜索结果' : current.label }}</h2>
            <p>{{ query.trim() ? `在全部设置中匹配「${query.trim()}」，共 ${filtered.length} 项` : current.desc }}</p>
          </div>
          <span v-if="!query.trim()" class="head-meta">{{ current.count }} 项</span>
        </header>

        <div ref="scrollRef" class="settings-scroll">
          <template v-if="query.trim()">
            <div v-if="!filtered.length" class="search-empty">
              <span class="empty-icon"><AppIcon name="search" :size="20" /></span>
              <b>没有匹配的设置项</b>
              <p>试试「动效」「导航」「账号」这类词，或清空搜索返回分类。</p>
              <AppButton size="sm" variant="secondary" @click="query = ''">清空搜索</AppButton>
            </div>
            <div v-else class="rows">
              <button v-for="entry in filtered" :key="`${entry.key}-${entry.label}`" type="button" class="row row-btn" @click="jump(entry)">
                <span class="row-main">
                  <span class="row-label">{{ entry.label }}</span>
                  <span class="row-desc">{{ sectionLabel(entry.key) }} · {{ entry.hint }}</span>
                </span>
                <AppIcon name="arrow" :size="16" />
              </button>
            </div>
          </template>

          <template v-else>
            <section v-show="active === 'profile'" class="setting-section" aria-label="个人资料">
              <div class="profile-hero">
                <span class="profile-avatar" aria-hidden="true">{{ session.identity?.avatar || session.shortName.slice(0, 1) }}</span>
                <div class="profile-text">
                  <div class="profile-name-line">
                    <h3>{{ session.name }}</h3>
                    <span class="online-dot" aria-hidden="true" /><span class="online-text">已登录</span>
                  </div>
                  <p>{{ session.roleName }} · {{ session.identity?.dept || '未分配部门' }}</p>
                </div>
              </div>

              <p class="group-title">身份信息</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">账号</div>
                    <p class="row-desc">登录与审计使用的唯一标识，由管理员在「组织与权限」中创建。</p>
                  </div>
                  <div class="row-value is-strong">
                    <span class="mono">{{ session.name }}</span>
                    <button type="button" class="text-btn" @click="copyAccount">复制</button>
                  </div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">角色</div>
                    <p class="row-desc">决定可见菜单与可执行动作，调整需管理员操作。</p>
                  </div>
                  <div class="row-value is-strong">{{ session.roleName }}</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">部门</div>
                    <p class="row-desc">用于项目归属与协作范围划分。</p>
                  </div>
                  <div class="row-value">{{ session.identity?.dept || '未分配部门' }}</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">权限项</div>
                    <p class="row-desc">当前身份持有的细粒度权限总数，只读展示。</p>
                  </div>
                  <div class="row-value">{{ session.permissions.length }} 项</div>
                </div>
              </div>
            </section>

            <section v-show="active === 'security'" class="setting-section" aria-label="账号与安全">
              <p class="group-title">登录与会话</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">登录方式</div>
                    <p class="row-desc">使用本地身份令牌校验，不经过第三方账号体系。</p>
                  </div>
                  <div class="row-value">本地身份令牌</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">会话状态</div>
                    <p class="row-desc">令牌有效期内保持登录，过期后需要重新验证。</p>
                  </div>
                  <div class="row-value">
                    <span class="state-dot" :class="{ 'is-on': session.ready }" aria-hidden="true" />
                    {{ session.ready ? '已建立' : '未建立' }}
                  </div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">数据来源</div>
                    <p class="row-desc">页面数据全部来自后端接口，不使用本地演示数据。</p>
                  </div>
                  <div class="row-value">真实后端接口</div>
                </div>
              </div>

              <p class="group-title">危险操作</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label is-danger">退出当前账号</div>
                    <p class="row-desc">撤销刷新令牌并回到登录页，未保存的编辑内容会丢失。</p>
                  </div>
                  <AppButton variant="danger" size="sm" @click="signOut">退出登录</AppButton>
                </div>
              </div>
            </section>

            <section v-show="active === 'appearance'" class="setting-section" aria-label="外观与动效">
              <p class="group-title">界面外观</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">主题</div>
                    <p class="row-desc">全局统一深色，保证长时间审片与剪辑时的对比度；暂不提供切换。</p>
                  </div>
                  <div class="row-value">深色 · 已锁定</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">降低动效</div>
                    <p class="row-desc">关闭导航折叠与小屏抽屉的过渡，改为即时切换，适合对动效敏感的使用者。</p>
                  </div>
                  <button
                    type="button"
                    class="switch"
                    role="switch"
                    :aria-checked="prefs.reduceMotion"
                    aria-label="降低动效"
                    :class="{ 'is-on': prefs.reduceMotion }"
                    @click="prefs.setReduceMotion(!prefs.reduceMotion)"
                  >
                    <span class="switch-knob"></span>
                  </button>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">过渡时长</div>
                    <p class="row-desc">轻交互 150 毫秒，常规过渡 200 毫秒；降低动效后统一为即时。</p>
                  </div>
                  <div class="row-value">{{ prefs.reduceMotion ? '已关闭' : '150 / 200 毫秒' }}</div>
                </div>
              </div>
            </section>

            <section v-show="active === 'navigation'" class="setting-section" aria-label="导航与布局">
              <p class="group-title">外壳导航</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">导航默认折叠</div>
                    <p class="row-desc">桌面端把左侧导航收成图标栏，主内容区自动扩宽；刷新后保持选择。</p>
                  </div>
                  <button
                    type="button"
                    class="switch"
                    role="switch"
                    :aria-checked="prefs.navCollapsed"
                    aria-label="导航默认折叠"
                    :class="{ 'is-on': prefs.navCollapsed }"
                    @click="prefs.toggleNav()"
                  >
                    <span class="switch-knob"></span>
                  </button>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">移动端导航</div>
                    <p class="row-desc">宽度小于 1024 时自动收起为抽屉，由顶栏左侧按钮唤出。</p>
                  </div>
                  <div class="row-value">自动</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">功能索引入口</div>
                    <p class="row-desc">顶栏常驻「功能索引」，按当前身份权限列出全部业务页面。</p>
                  </div>
                  <button type="button" class="text-btn" @click="indexOpen = true">打开索引</button>
                </div>
              </div>
            </section>

            <section v-show="active === 'data'" class="setting-section" aria-label="数据与偏好">
              <p class="group-title">偏好存储</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">存放位置</div>
                    <p class="row-desc">导航折叠与动效开关保存在本机浏览器，不随账号同步到其他设备。</p>
                  </div>
                  <div class="row-value">本机浏览器</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">数据边界</div>
                    <p class="row-desc">私有化部署，项目、素材与生成记录均不出域。</p>
                  </div>
                  <div class="row-value">数据不出域</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">恢复默认偏好</div>
                    <p class="row-desc">把导航与动效恢复为出厂状态：导航展开、动效开启。</p>
                  </div>
                  <AppButton variant="secondary" size="sm" icon="history" @click="restorePrefs">恢复默认</AppButton>
                </div>
              </div>
            </section>

            <section v-show="active === 'about'" class="setting-section" aria-label="关于平台">
              <p class="group-title">平台信息</p>
              <div class="rows">
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">产品名称</div>
                    <p class="row-desc">面向短剧生产团队的创作与交付平台。</p>
                  </div>
                  <div class="row-value is-strong">短剧智能生产平台</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">部署形态</div>
                    <p class="row-desc">私有化部署，账号、素材与生成链路均在本地网络内闭环。</p>
                  </div>
                  <div class="row-value">私有化</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">界面基线</div>
                    <p class="row-desc">深色主题、8 像素栅格、最小字号 11，组件尺寸与间距遵循统一令牌。</p>
                  </div>
                  <div class="row-value">深色 · 8 像素栅格</div>
                </div>
                <div class="row">
                  <div class="row-main">
                    <div class="row-label">前端版本</div>
                    <p class="row-desc">当前部署的前端构建版本号，供问题反馈时核对。</p>
                  </div>
                  <div class="row-value mono">{{ appVersion }}</div>
                </div>
              </div>
            </section>
          </template>
        </div>

        <footer class="settings-foot">
          <span class="foot-hint">偏好即时生效，保存在本机浏览器。</span>
          <div class="foot-actions">
            <AppButton variant="secondary" @click="restorePrefs">恢复默认偏好</AppButton>
            <AppButton variant="primary" icon="check" @click="finish">完成</AppButton>
          </div>
        </footer>
      </section>
    </div>

    <AppIndexDrawer :open="indexOpen" @close="indexOpen = false" />
  </AppPage>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppPage from '../../components/ds/AppPage.vue'
import AppButton from '../../components/ds/AppButton.vue'
import AppIcon from '../../components/ds/AppIcon.vue'
import AppIndexDrawer from '../../layouts/AppIndexDrawer.vue'
import { usePreferencesStore } from '../../stores/preferences'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import type { IconName } from '../../components/ds/icons'
import pkg from '../../../package.json'

type SectionKey = 'profile' | 'security' | 'appearance' | 'navigation' | 'data' | 'about'

interface Section {
  key: SectionKey
  label: string
  icon: IconName
  desc: string
  count: number
}

interface SearchEntry {
  key: SectionKey
  label: string
  hint: string
}

const router = useRouter()
const session = useSessionStore()
const prefs = usePreferencesStore()
const ui = useUiStore()

const appVersion = pkg.version
const indexOpen = ref(false)
const active = ref<SectionKey>('profile')
const query = ref('')
const navRef = ref<HTMLElement | null>(null)
const scrollRef = ref<HTMLElement | null>(null)

const sections: Section[] = [
  { key: 'profile', label: '个人资料', icon: 'cast', desc: '当前登录身份的展示信息，由管理员在组织与权限中维护。', count: 4 },
  { key: 'security', label: '账号与安全', icon: 'lock', desc: '登录方式、会话状态与数据边界。', count: 4 },
  { key: 'appearance', label: '外观与动效', icon: 'spark', desc: '界面主题与动效偏好，修改后立即生效。', count: 3 },
  { key: 'navigation', label: '导航与布局', icon: 'panel', desc: '外壳导航的默认形态与小屏表现。', count: 3 },
  { key: 'data', label: '数据与偏好', icon: 'layers', desc: '偏好存放位置、数据边界与恢复默认。', count: 3 },
  { key: 'about', label: '关于平台', icon: 'settings', desc: '版本、部署形态与界面基线。', count: 4 },
]

/** 搜索索引：只收录可跳转的设置项，避免把说明文字也当成条目。 */
const searchEntries: SearchEntry[] = [
  { key: 'profile', label: '账号', hint: '登录标识与审计主体' },
  { key: 'profile', label: '角色', hint: '权限范围' },
  { key: 'profile', label: '部门', hint: '协作归属' },
  { key: 'profile', label: '权限项', hint: '细粒度权限数量' },
  { key: 'security', label: '登录方式', hint: '本地身份令牌' },
  { key: 'security', label: '会话状态', hint: '令牌有效期' },
  { key: 'security', label: '数据来源', hint: '真实后端接口' },
  { key: 'security', label: '退出当前账号', hint: '撤销令牌并返回登录页' },
  { key: 'appearance', label: '主题', hint: '深色，暂不提供切换' },
  { key: 'appearance', label: '降低动效', hint: '关闭过渡动画' },
  { key: 'appearance', label: '过渡时长', hint: '150 / 200 毫秒' },
  { key: 'navigation', label: '导航默认折叠', hint: '桌面端图标栏' },
  { key: 'navigation', label: '移动端导航', hint: '自动收起为抽屉' },
  { key: 'navigation', label: '功能索引入口', hint: '顶栏常驻' },
  { key: 'data', label: '存放位置', hint: '本机浏览器' },
  { key: 'data', label: '数据边界', hint: '私有化部署' },
  { key: 'data', label: '恢复默认偏好', hint: '导航展开、动效开启' },
  { key: 'about', label: '产品名称', hint: '短剧智能生产平台' },
  { key: 'about', label: '部署形态', hint: '私有化' },
  { key: 'about', label: '界面基线', hint: '深色、8 像素栅格' },
  { key: 'about', label: '前端版本', hint: appVersion },
]

const current = computed(() => sections.find((section) => section.key === active.value) ?? sections[0])

watch(query, () => {
  if (scrollRef.value) scrollRef.value.scrollTop = 0
})

const filtered = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  if (!keyword) return []
  return searchEntries.filter((entry) => `${entry.label}${entry.hint}${sectionLabel(entry.key)}`.toLowerCase().includes(keyword))
})

function sectionLabel(key: SectionKey) {
  return sections.find((section) => section.key === key)?.label ?? ''
}

function select(key: SectionKey) {
  active.value = key
  query.value = ''
  nextTick(() => {
    if (scrollRef.value) scrollRef.value.scrollTop = 0
  })
}

function jump(entry: SearchEntry) {
  active.value = entry.key
  query.value = ''
  nextTick(() => {
    if (scrollRef.value) scrollRef.value.scrollTop = 0
  })
}

/** 方向键在分类之间移动焦点，符合菜单的键盘习惯。 */
function moveFocus(step: number) {
  const buttons = Array.from(navRef.value?.querySelectorAll<HTMLButtonElement>('button') ?? [])
  if (!buttons.length) return
  const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
  const next = index < 0 ? 0 : (index + step + buttons.length) % buttons.length
  buttons[next].focus()
}

async function copyAccount() {
  try {
    await navigator.clipboard.writeText(session.name)
    ui.toast('账号已复制', 'ok')
  } catch {
    ui.toast('复制失败，请手动选择账号文本', 'bad')
  }
}

function restorePrefs() {
  const alreadyDefault = !prefs.navCollapsed && !prefs.reduceMotion
  prefs.reset()
  ui.toast(alreadyDefault ? '当前已经是默认偏好' : '已恢复默认偏好', 'ok')
}

async function signOut() {
  const ok = await ui.confirm('退出当前账号', '将撤销刷新令牌并回到登录页，未保存的编辑内容会丢失。', true)
  if (!ok) return
  await session.logout()
  router.push('/login')
}

/** 完成：回到进入设置前的页面，直接打开设置时退回首页。 */
function finish() {
  if (window.history.state?.back) router.back()
  else router.push('/home')
}
</script>

<style scoped>
.settings-shell {
  display: grid;
  grid-template-columns: 232px minmax(0, 1fr);
  height: calc(100vh - 320px);
  min-height: 480px;
  max-height: 880px;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
  box-shadow: 0 28px 70px rgba(0, 0, 0, 0.42);
  overflow: hidden;
  animation: settings-in var(--motion-base) var(--ease-out);
}

@keyframes settings-in {
  from {
    opacity: 0;
    transform: translateY(6px) scale(0.995);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .settings-shell {
    animation: none;
  }
}

.settings-nav {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--ds-bg-deep);
  border-right: 1px solid var(--ds-border);
}

.nav-search {
  padding: 14px 12px 8px;
}

.search-wrap {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-muted);
  transition: border-color var(--motion-fast) var(--ease-out);
}

.search-wrap:focus-within {
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.search-wrap .search {
  flex: 1;
  min-width: 0;
  height: 30px;
  padding: 0;
  border: 0;
  background: transparent;
  box-shadow: none;
  font-size: 12.5px;
}

.search-wrap .search:focus {
  outline: none;
  box-shadow: none;
}

.nav-list {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 4px 8px 12px;
  overflow: auto;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 36px;
  padding: 0 10px;
  border: 0;
  border-radius: var(--radius-m);
  background: transparent;
  color: var(--ds-text-secondary);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.nav-item:hover {
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
}

.nav-item:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: -2px;
}

.nav-item.is-active {
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.nav-item.is-active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 9px;
  bottom: 9px;
  width: 2px;
  border-radius: 2px;
  background: var(--ds-interactive);
}

.nav-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-count {
  font-size: 10.5px;
  color: var(--ds-text-muted);
  opacity: 0.72;
  font-variant-numeric: tabular-nums;
}

.nav-item.is-active .nav-count {
  color: var(--accent-ink);
  opacity: 0.75;
}

.nav-account {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid var(--ds-border);
}

.nav-avatar {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  color: var(--accent-ink);
  font-size: 12px;
  font-weight: 700;
}

.nav-account-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.nav-account-text b {
  font-size: 12.5px;
  font-weight: 640;
  color: var(--ds-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-account-text small {
  font-size: 11px;
  color: var(--ds-text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.settings-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.settings-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 18px 24px;
  border-bottom: 1px solid var(--ds-border);
}

.head-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: none;
  border: 1px solid var(--ds-interactive-line);
  border-radius: 9px;
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.head-text {
  flex: 1;
  min-width: 0;
}

.head-text h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 660;
  color: var(--ds-text-primary);
}

.head-text p {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.head-meta {
  flex: none;
  font-size: 11px;
  color: var(--ds-text-muted);
  padding-top: 4px;
}

.settings-scroll {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 12px 24px 8px;
  overflow: auto;
}

.setting-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.group-title {
  margin: 8px 0 0;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--ds-text-muted);
}

.setting-section .group-title:first-child {
  margin-top: 0;
}

.profile-hero {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 20px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
}

.profile-avatar {
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  flex: none;
  border-radius: var(--radius-pill);
  background: var(--ds-interactive-soft);
  border: 1px solid var(--ds-interactive-line);
  box-shadow: 0 0 0 3px rgba(240, 163, 94, 0.08);
  color: var(--accent-ink);
  font-size: 22px;
  font-weight: 700;
}

.profile-text {
  min-width: 0;
}

.profile-name-line {
  display: flex;
  align-items: center;
  gap: 8px;
}

.profile-name-line h3 {
  margin: 0;
  font-size: 18px;
  font-weight: 660;
  color: var(--ds-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.online-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ds-ok);
}

.online-text {
  font-size: 11px;
  color: var(--ds-ok);
}

.profile-text p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--ds-text-muted);
}

.rows {
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
  overflow: hidden;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 12px 16px;
  border-top: 1px solid var(--ds-border);
}

.row:first-child {
  border-top: 0;
}

.row-main {
  min-width: 0;
}

.row-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ds-text-primary);
}

.row-label.is-danger {
  color: var(--ds-danger);
}

.row-desc {
  margin: 3px 0 0;
  max-width: 58ch;
  font-size: 12px;
  line-height: 1.65;
  color: var(--ds-text-muted);
}

.row-value {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  font-size: 12.5px;
  color: var(--ds-text-secondary);
  text-align: right;
}

.row-value.is-strong {
  color: var(--ds-text-primary);
  font-weight: 600;
}

.mono {
  font-family: var(--mono);
  font-size: 12px;
  letter-spacing: 0.02em;
}

.text-btn {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ds-interactive);
  font-size: 12px;
  cursor: pointer;
}

.text-btn:hover {
  text-decoration: underline;
}

.state-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ds-border-strong);
}

.state-dot.is-on {
  background: var(--ds-ok);
}

.switch {
  position: relative;
  width: 42px;
  height: 24px;
  flex: none;
  padding: 0;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out);
}

.switch:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: 2px;
}

.switch.is-on {
  border-color: var(--ds-interactive);
  background: var(--ds-interactive);
}

.switch-knob {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 18px;
  height: 18px;
  border-radius: var(--radius-pill);
  background: var(--ds-text-secondary);
  transition:
    transform var(--motion-nav) var(--ease-out),
    background var(--motion-fast) var(--ease-out);
}

.switch.is-on .switch-knob {
  transform: translateX(18px);
  background: var(--ds-on-interactive);
}

.row-btn {
  width: 100%;
  border: 0;
  border-top: 1px solid var(--ds-border);
  background: transparent;
  color: var(--ds-text-muted);
  text-align: left;
  cursor: pointer;
}

.row-btn:first-child {
  border-top: 0;
}

.row-btn:hover {
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.row-btn:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: -2px;
}

.row-btn .row-main {
  display: flex;
  flex-direction: column;
}

.search-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 48px 24px;
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-l);
  text-align: center;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  margin-bottom: 4px;
  border-radius: var(--radius-pill);
  background: var(--ds-surface-2);
  color: var(--ds-text-muted);
}

.search-empty b {
  font-size: 13px;
  color: var(--ds-text-primary);
}

.search-empty p {
  margin: 0 0 6px;
  max-width: 42ch;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ds-text-muted);
}

.settings-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 24px;
  border-top: 1px solid var(--ds-border);
  background: var(--ds-bg-deep);
  box-shadow: 0 -16px 28px -22px rgba(0, 0, 0, 0.9);
}

.foot-hint {
  font-size: 11.5px;
  color: var(--ds-text-muted);
}

.foot-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 1080px) {
  .settings-shell {
    grid-template-columns: 204px minmax(0, 1fr);
  }
}

@media (max-width: 900px) {
  .settings-shell {
    grid-template-columns: minmax(0, 1fr);
    height: auto;
    max-height: none;
  }

  .settings-nav {
    flex-direction: row;
    align-items: center;
    min-width: 0;
    width: 100%;
    border-right: 0;
    border-bottom: 1px solid var(--ds-border);
    overflow: hidden;
  }

  .nav-search {
    flex: none;
    width: 176px;
    padding: 8px;
  }

  .nav-list {
    flex: 1;
    flex-direction: row;
    min-width: 0;
    padding: 8px;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
    mask-image: linear-gradient(90deg, #000 0, #000 94%, transparent 100%);
  }

  .nav-list::-webkit-scrollbar {
    display: none;
  }

  .nav-item {
    flex: none;
    height: 40px;
    padding: 0 12px;
  }

  .nav-item.is-active::before {
    left: 10px;
    right: 10px;
    top: auto;
    bottom: 0;
    width: auto;
    height: 2px;
  }

  .nav-count,
  .nav-account {
    display: none;
  }

  .settings-main {
    min-height: 520px;
  }

  .settings-scroll {
    overflow: visible;
  }

  .settings-foot {
    position: sticky;
    bottom: 0;
  }
}

@media (max-width: 640px) {
  .settings-head,
  .settings-scroll,
  .settings-foot {
    padding-left: 16px;
    padding-right: 16px;
  }

  .row {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .row-value {
    text-align: left;
  }

  .foot-hint {
    display: none;
  }

  .foot-actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
