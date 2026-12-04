<template>
  <div class="settings-shell" :class="`is-${variant}`">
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

        <div class="nav-account">
          <span class="nav-avatar" aria-hidden="true">{{ session.identity?.avatar || session.shortName.slice(0, 1) }}</span>
          <span class="nav-account-text">
            <b :title="session.shortName">{{ session.shortName }}</b>
            <small :title="session.roleName">{{ session.roleName }}</small>
          </span>
        </div>

        <nav ref="navRef" class="nav-list" aria-label="设置分类列表" @keydown.down.prevent="moveFocus(1)" @keydown.up.prevent="moveFocus(-1)">
          <template v-for="section in sections" :key="section.key">
            <div v-if="section.key === 'navigation'" class="nav-divider" role="separator" />
            <button
              type="button"
              class="nav-item"
              :class="{ 'is-active': active === section.key && !query.trim() }"
              :aria-current="active === section.key && !query.trim() ? 'page' : undefined"
              @click="select(section.key)"
            >
              <span class="nav-ico" :class="`tone-${section.tone}`"><AppIcon :name="section.icon" :size="15" /></span>
              <span class="nav-label">{{ section.label }}</span>
            </button>
          </template>
        </nav>
      </aside>

      <section class="settings-main">
        <header class="settings-head">
          <span class="head-icon"><AppIcon :name="query.trim() ? 'search' : current.icon" :size="18" /></span>
          <div class="head-text">
            <h2>{{ query.trim() ? '搜索结果' : current.label }}</h2>
            <p>{{ query.trim() ? `在全部设置中匹配「${query.trim()}」，共 ${filtered.length} 项` : current.desc }}</p>
          </div>
          <button v-if="variant === 'dialog'" type="button" class="head-close" aria-label="关闭设置" title="关闭设置" @click="emit('close')">
            <AppIcon name="close" :size="16" />
          </button>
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
                  <p>{{ session.identity?.dept || '未分配部门' }}</p>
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
                    <div class="row-label">设置入口</div>
                    <p class="row-desc">点顶栏头像即可在任意页面上方打开设置浮层，不打断当前所在的页面。</p>
                  </div>
                  <div class="row-value">顶栏头像 · 浮层</div>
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

            <section v-show="active === 'models'" class="setting-section" aria-label="模型配置">
              <div class="model-summary">
                <div class="ms-cell">
                  <span>供应商</span>
                  <b>{{ providers.length }}</b>
                  <small>{{ activeProviders }} 个启用</small>
                </div>
                <div class="ms-cell">
                  <span>已验证</span>
                  <b>{{ verifiedProviders }}</b>
                  <small>最近一次连通性测试</small>
                </div>
                <div class="ms-cell">
                  <span>模型档案</span>
                  <b>{{ profiles.length }}</b>
                  <small>可被路由引用</small>
                </div>
                <div class="ms-cell">
                  <span>默认模型</span>
                  <b>{{ routedCapabilities }}/{{ keyCapabilities.length }}</b>
                  <small>关键能力已配置</small>
                </div>
              </div>

              <div v-if="!canReadModels" class="model-note">
                <AppIcon name="lock" :size="16" />
                <p>当前身份没有模型配置的查看权限，请联系管理员分配「模型管理」或「自有模型」权限。</p>
              </div>

              <template v-else>
                <div class="group-head">
                  <p class="group-title">默认模型路由</p>
                  <div class="group-tools">
                    <button
                      v-if="canManageModels && profiles.length && routedCapabilities < keyCapabilities.length"
                      type="button"
                      class="text-btn"
                      @click="autoRoute"
                    >
                      自动补齐
                    </button>
                    <button type="button" class="text-btn" @click="reloadModels">刷新</button>
                  </div>
                </div>

                <div v-if="modelsLoading && !modelsLoaded" class="model-note">
                  <span class="model-spinner" aria-hidden="true" />
                  <p>正在读取模型配置…</p>
                </div>
                <div v-else-if="modelError" class="model-note is-bad">
                  <AppIcon name="warning" :size="16" />
                  <p>{{ modelError }}</p>
                  <AppButton size="sm" variant="secondary" @click="reloadModels">重试</AppButton>
                </div>
                <div v-else>
                  <div v-if="routedCapabilities === 0" class="model-note model-lead">
                    <AppIcon name="warning" :size="16" />
                    <p>六类关键能力都还没有主模型：先在下方确认供应商连通，再登记模型档案。</p>
                  </div>
                  <div class="cap-grid">
                    <div v-for="cap in keyCapabilities" :key="cap.code" class="cap-cell">
                      <div class="cap-top">
                        <span class="cap-name">{{ cap.name }}</span>
                        <span class="pill" :class="cap.primary ? 'is-ok' : 'is-idle'">{{ cap.primary ? '已配置' : '未配置' }}</span>
                      </div>
                      <p class="cap-primary" :title="cap.primary || cap.hint">{{ cap.primary || '尚未指定主模型' }}</p>
                      <small>{{ cap.models ? `${cap.models} 个档案` : cap.hint }}</small>
                    </div>
                  </div>
                </div>
                <p class="group-hint">主模型可在模型管理中指定；设置面板只展示当前路由，避免误改生产链路。</p>

                <div class="group-head">
                  <p class="group-title">供应商连接</p>
                  <span class="group-note">密钥仅以掩码回显</span>
                </div>
                <div class="rows">
                  <div v-for="provider in providers" :key="provider.code" class="row">
                    <div class="row-main">
                      <div class="row-label">
                        {{ provider.name }}
                        <span class="model-tag">{{ provider.code }}</span>
                      </div>
                      <p class="row-desc"><span class="mono">{{ provider.endpoint }}</span> · {{ provider.kind }}</p>
                      <p class="row-desc is-sub">
                        密钥 {{ provider.masked === '—' ? '未设置' : provider.masked }} · {{ provider.test }} · 超时 {{ provider.timeoutSeconds }} 秒
                        <template v-if="provider.pendingAdd"> · 上游待新增 {{ provider.pendingAdd }}</template>
                      </p>
                    </div>
                    <div class="row-value provider-actions">
                      <span class="pill" :class="provider.status === '启用' && provider.verifyStatus === '已验证' ? 'is-ok' : 'is-idle'">
                        {{ provider.status }}
                      </span>
                      <button v-if="canManageModels" type="button" class="text-btn" @click="editProvider(provider)">配置</button>
                      <button
                        v-if="canManageModels"
                        type="button"
                        class="text-btn"
                        :disabled="testingProvider === provider.code"
                        @click="testProvider(provider)"
                      >
                        {{ testingProvider === provider.code ? '测试中' : '测试' }}
                      </button>
                    </div>
                  </div>
                  <div v-if="!providers.length" class="model-empty">
                    <b>尚未登记供应商</b>
                    <p>先在模型管理中完成一键接入，设置面板会自动读出连接状态。</p>
                  </div>
                </div>

                <div class="group-head">
                  <p class="group-title">模型档案</p>
                  <button v-if="canManageModels" type="button" class="text-btn" @click="createProfile">新增模型</button>
                </div>
                <div class="rows">
                  <div v-for="profile in profiles.slice(0, 6)" :key="profile.id" class="row">
                    <div class="row-main">
                      <div class="row-label mono">{{ profile.model }}</div>
                      <p class="row-desc">{{ profile.providerName }} · {{ profile.cap }} · 更新于 {{ profile.updatedAt }}</p>
                    </div>
                    <div class="row-value">
                      <span class="pill" :class="profile.status === '启用' ? 'is-ok' : 'is-idle'">{{ profile.status }}</span>
                    </div>
                  </div>
                  <div v-if="profiles.length > 6" class="row">
                    <div class="row-main">
                      <p class="row-desc">另有 {{ profiles.length - 6 }} 个模型档案，在模型管理中查看完整清单。</p>
                    </div>
                  </div>
                  <div v-if="!profiles.length && !modelsLoading" class="model-empty">
                    <b>尚未登记模型档案</b>
                    <p>先确认供应商连通，再登记模型标识与能力；登记后默认模型才有可选项。</p>
                    <AppButton v-if="canManageModels" size="sm" icon="plus" @click="createProfile">新增第一个模型</AppButton>
                  </div>
                </div>
              </template>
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
          <div class="foot-actions">
            <AppButton variant="primary" icon="check" @click="emit('close')">{{ variant === 'dialog' ? '完成' : '返回' }}</AppButton>
          </div>
        </footer>
      </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppButton from '../ds/AppButton.vue'
import AppIcon from '../ds/AppIcon.vue'
import { usePreferencesStore } from '../../stores/preferences'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import { modelApi, type CapabilityRow, type ModelProfileRow, type ProviderPatch, type ProviderRow } from '../../services/models'
import type { SettingsSection } from './sections'
import type { IconName } from '../ds/icons'
import pkg from '../../../package.json'

const props = withDefaults(defineProps<{ variant?: 'page' | 'dialog'; initialSection?: SettingsSection }>(), {
  variant: 'page',
  initialSection: 'profile',
})

const emit = defineEmits<{ close: []; navigate: [path: string] }>()

type SectionKey = SettingsSection

interface Section {
  key: SectionKey
  label: string
  icon: IconName
  desc: string
  tone: 'blue' | 'green' | 'amber' | 'violet' | 'cyan' | 'rose' | 'neutral'
}

interface SearchEntry {
  key: SectionKey
  label: string
  hint: string
}

const session = useSessionStore()
const prefs = usePreferencesStore()
const ui = useUiStore()

const appVersion = pkg.version
const active = ref<SectionKey>(props.initialSection)
const query = ref('')
const navRef = ref<HTMLElement | null>(null)
const scrollRef = ref<HTMLElement | null>(null)

/** 模型配置：只在进入该分类时取一次，避免每次打开设置都打后端。 */
const providers = ref<ProviderRow[]>([])
const capabilities = ref<CapabilityRow[]>([])
const profiles = ref<ModelProfileRow[]>([])
const modelsLoading = ref(false)
const modelsLoaded = ref(false)
const modelError = ref('')
const testingProvider = ref('')
const canReadModels = computed(() => session.can(['models.manage', 'models.own']))
const canManageModels = computed(() => session.can('models.manage'))

const sections: Section[] = [
  { key: 'profile', label: '个人资料', icon: 'cast', desc: '当前登录身份的展示信息，由管理员在组织与权限中维护。', tone: 'blue' },
  { key: 'security', label: '账号与安全', icon: 'lock', desc: '登录方式、会话状态与数据边界。', tone: 'green' },
  { key: 'appearance', label: '外观与动效', icon: 'spark', desc: '界面主题与动效偏好，修改后立即生效。', tone: 'amber' },
  { key: 'models', label: '模型配置', icon: 'layers', desc: '供应商连接、默认模型与档案。密钥只显示掩码，改动即时写入后端。', tone: 'violet' },
  { key: 'navigation', label: '导航与布局', icon: 'panel', desc: '外壳导航的默认形态与小屏表现。', tone: 'cyan' },
  { key: 'data', label: '数据与偏好', icon: 'layers', desc: '偏好存放位置、数据边界与恢复默认。', tone: 'rose' },
  { key: 'about', label: '关于平台', icon: 'settings', desc: '版本、部署形态与界面基线。', tone: 'neutral' },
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
  { key: 'navigation', label: '设置入口', hint: '顶栏头像打开浮层' },
  { key: 'models', label: '默认模型', hint: '六类关键能力的当前路由' },
  { key: 'models', label: '供应商连接', hint: '端点、密钥、超时与状态' },
  { key: 'models', label: '模型档案', hint: '登记模型名称与能力' },
  { key: 'models', label: '连接测试', hint: '验证供应商是否可用' },
  { key: 'data', label: '存放位置', hint: '本机浏览器' },
  { key: 'data', label: '数据边界', hint: '私有化部署' },
  { key: 'data', label: '恢复默认偏好', hint: '导航展开、动效开启' },
  { key: 'about', label: '产品名称', hint: '短剧智能生产平台' },
  { key: 'about', label: '部署形态', hint: '私有化' },
  { key: 'about', label: '界面基线', hint: '深色、8 像素栅格' },
  { key: 'about', label: '前端版本', hint: appVersion },
]

const current = computed(() => sections.find((section) => section.key === active.value) ?? sections[0])

/** 设置里只列创作链路最关键的六类能力，完整目录交给模型管理页。 */
const KEY_CAPABILITIES: Array<{ code: string; name: string; hint: string }> = [
  { code: 'text_generation', name: '文本生成', hint: '剧本、大纲与结构化文本' },
  { code: 'reasoning', name: '推理', hint: '剧情逻辑与连续性分析' },
  { code: 'image_generation', name: '图像生成', hint: '人物、场景与分镜' },
  { code: 'image_edit', name: '图像编辑', hint: '局部重绘与风格统一' },
  { code: 'video_generation', name: '视频生成', hint: '镜头动态与成片片段' },
  { code: 'tts', name: '语音合成', hint: '对白配音与旁白' },
]

const keyCapabilities = computed(() =>
  KEY_CAPABILITIES.map((item) => {
    const row = capabilities.value.find((cap) => cap.code === item.code)
    return {
      ...item,
      models: row?.models ?? 0,
      primary: row?.routePrimary || '',
      routeFallback: row?.routeFallback || '未配置',
    }
  }),
)

const activeProviders = computed(() => providers.value.filter((item) => item.status === '启用').length)
const verifiedProviders = computed(() => providers.value.filter((item) => item.verifyStatus === '已验证').length)
const routedCapabilities = computed(() => keyCapabilities.value.filter((item) => item.primary).length)

function errorText(cause: unknown) {
  return cause instanceof Error && cause.message ? cause.message : '请求失败，请稍后重试'
}

watch(active, (key) => {
  if (key === 'models') void loadModels()
})

/** 菜单可以直接落到某一分类；浮层复用实例时也要跟着跳。 */
watch(
  () => props.initialSection,
  (section) => {
    if (section !== active.value) select(section)
  },
)

watch(query, () => {
  if (scrollRef.value) scrollRef.value.scrollTop = 0
})

async function loadModels(force = false) {
  if (!canReadModels.value || modelsLoading.value) return
  if (modelsLoaded.value && !force) return
  modelsLoading.value = true
  modelError.value = ''
  try {
    const [providerRows, capabilityRows, profileRows] = await Promise.all([
      modelApi.providers(),
      modelApi.capabilities(),
      modelApi.profiles(),
    ])
    providers.value = providerRows
    capabilities.value = capabilityRows
    profiles.value = profileRows
    modelsLoaded.value = true
  } catch (cause) {
    modelError.value = `模型配置读取失败：${errorText(cause)}`
  } finally {
    modelsLoading.value = false
  }
}

async function reloadModels() {
  await loadModels(true)
}

/** 存量的密钥永不回显，只有填写了新值才随保存提交。 */
function editProvider(provider: ProviderRow) {
  ui.openDialog({
    title: `配置供应商 · ${provider.name}`,
    subtitle: '保存后立即生效；更换端点或密钥会重新标记为未验证，建议随后做一次连接测试。',
    fields: [
      {
        key: 'base_url',
        label: '端点地址',
        value: provider.endpoint === '—' ? '' : provider.endpoint,
        required: true,
        placeholder: 'http://127.0.0.1:11435/v1',
        hint: '完整的兼容接口地址，需包含版本段',
        full: true,
      },
      {
        key: 'api_key',
        label: '轮换密钥',
        placeholder: '留空表示沿用现有密钥',
        hint: `当前密钥 ${provider.masked === '—' ? '未设置' : provider.masked}`,
        full: true,
      },
      {
        key: 'timeout_seconds',
        label: '请求超时',
        type: 'number',
        value: provider.timeoutSeconds,
        hint: '单位秒，允许 1–300',
      },
      {
        key: 'status',
        label: '启用状态',
        type: 'select',
        value: provider.status,
        options: [
          { value: '启用', label: '启用' },
          { value: '停用', label: '停用' },
        ],
      },
    ],
    submitLabel: '保存配置',
    onSubmit: async (values) => {
      const patch: ProviderPatch = {}
      const endpoint = String(values.base_url ?? '').trim()
      const apiKey = String(values.api_key ?? '').trim()
      const timeout = Number(values.timeout_seconds)
      const status = String(values.status ?? '')
      if (endpoint && endpoint !== provider.endpoint) patch.base_url = endpoint
      if (apiKey) patch.api_key = apiKey
      if (Number.isFinite(timeout) && timeout !== provider.timeoutSeconds) patch.timeout_seconds = timeout
      if ((status === '启用' || status === '停用') && status !== provider.status) patch.status = status
      if (!Object.keys(patch).length) {
        ui.toast('没有需要保存的改动', 'info')
        return false
      }
      try {
        await modelApi.updateProvider(provider.code, patch)
        ui.toast('供应商配置已保存', 'ok')
        await reloadModels()
        return true
      } catch (cause) {
        ui.toast(`保存失败：${errorText(cause)}`, 'bad')
        return false
      }
    },
  })
}

async function testProvider(provider: ProviderRow) {
  testingProvider.value = provider.code
  try {
    const result = await modelApi.testProvider(provider.code)
    ui.toast(result.healthy ? `${provider.name} 连接正常` : `${provider.name} 连接失败：${result.detail || '无返回详情'}`, result.healthy ? 'ok' : 'bad')
    await reloadModels()
  } catch (cause) {
    ui.toast(`测试失败：${errorText(cause)}`, 'bad')
  } finally {
    testingProvider.value = ''
  }
}

function createProfile() {
  if (!providers.value.length) {
    ui.toast('请先登记供应商，再添加模型', 'bad')
    return
  }
  ui.openDialog({
    title: '新增模型档案',
    subtitle: '档案登记的是可被路由引用的模型标识，名称需与上游一致。',
    fields: [
      {
        key: 'provider',
        label: '所属供应商',
        type: 'select',
        value: providers.value[0].code,
        options: providers.value.map((item) => ({ value: item.code, label: `${item.name} · ${item.code}` })),
        required: true,
        full: true,
      },
      {
        key: 'model',
        label: '模型标识',
        required: true,
        placeholder: '例如 qwen2.5-7b-instruct',
        hint: '与上游接口返回的模型名完全一致',
        full: true,
      },
      {
        key: 'cap',
        label: '能力',
        type: 'select',
        value: 'text_generation',
        options: KEY_CAPABILITIES.map((item) => ({ value: item.code, label: item.name })),
        required: true,
      },
      {
        key: 'status',
        label: '初始状态',
        type: 'select',
        value: '待验证',
        options: [
          { value: '待验证', label: '待验证' },
          { value: '启用', label: '启用' },
        ],
      },
      {
        key: 'note',
        label: '备注',
        type: 'textarea',
        placeholder: '显存、并发或价格等需要交接的信息',
        rows: 3,
        full: true,
      },
    ],
    submitLabel: '登记模型',
    onSubmit: async (values) => {
      try {
        await modelApi.createProfile({
          provider: String(values.provider ?? ''),
          model: String(values.model ?? '').trim(),
          cap: String(values.cap ?? 'text_generation'),
          status: String(values.status ?? '待验证') as '启用' | '待验证' | '停用',
          note: String(values.note ?? '').trim(),
        })
        ui.toast('模型档案已登记', 'ok')
        await reloadModels()
        return true
      } catch (cause) {
        ui.toast(`登记失败：${errorText(cause)}`, 'bad')
        return false
      }
    },
  })
}

async function autoRoute() {
  const ok = await ui.confirm('自动补齐默认模型', '将给「已有可用模型但未指定主模型」的能力自动指定主模型，并写入审计记录。', false)
  if (!ok) return
  try {
    const result = await modelApi.autoRoute()
    ui.toast(`已补齐 ${result.filled?.length ?? 0} 项能力路由`, 'ok')
    await reloadModels()
  } catch (cause) {
    ui.toast(`补齐失败：${errorText(cause)}`, 'bad')
  }
}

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
  emit('navigate', '/login')
}
</script>

<style scoped>
.settings-shell {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
  box-shadow: 0 28px 70px rgba(0, 0, 0, 0.42);
  overflow: hidden;
}

.settings-shell.is-page {
  width: min(1120px, 100%);
  margin: 0 auto;
  height: auto;
  min-height: 0;
  max-height: none;
  animation: settings-in var(--motion-base) var(--ease-out);
}

/* 弹窗形态：外框交给浮层提供，面板随内容收缩，超过浮层上限再内部滚动。 */
.settings-shell.is-dialog {
  height: auto;
  min-height: 0;
  max-height: none;
  border: 0;
  border-radius: 0;
  box-shadow: none;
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
  .settings-shell.is-page {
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

.nav-account {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0 8px 10px;
  padding: 9px 10px;
  min-width: 0;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
}

.nav-avatar {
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

.nav-account-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
}

.nav-account-text b {
  overflow: hidden;
  color: var(--ds-text-primary);
  font-size: 12.5px;
  font-weight: 640;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.nav-account-text small {
  margin-top: 2px;
  overflow: hidden;
  color: var(--ds-text-muted);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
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
  gap: 9px;
  height: 38px;
  padding: 0 8px;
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

.nav-ico {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  flex: none;
  border-radius: 7px;
  background: var(--tone-soft, var(--ds-surface-3));
  color: var(--tone-ink, var(--ds-text-secondary));
}

.tone-blue {
  --tone-base: var(--ds-info);
  --tone-ink: var(--ds-info);
}

.tone-green {
  --tone-base: var(--ds-ok);
  --tone-ink: var(--ds-ok);
}

.tone-amber {
  --tone-base: var(--ds-interactive);
  --tone-ink: var(--ds-interactive);
}

.tone-violet {
  --tone-base: #b9a4ff;
  --tone-ink: #c3b2ff;
}

.tone-cyan {
  --tone-base: #7fd4e6;
  --tone-ink: #93deed;
}

.tone-rose {
  --tone-base: #f0a3b3;
  --tone-ink: #f3b3c0;
}

.tone-neutral {
  --tone-base: var(--ds-text-muted);
  --tone-ink: var(--ds-text-secondary);
}

.tone-blue,
.tone-green,
.tone-amber,
.tone-violet,
.tone-cyan,
.tone-rose,
.tone-neutral {
  --tone-soft: color-mix(in srgb, var(--tone-base) 14%, transparent);
}

.nav-divider {
  height: 1px;
  margin: 6px 8px;
  background: var(--ds-border);
}

.nav-label {
  flex: 1;
  min-width: 0;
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

.head-close {
  flex: none;
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  margin: -2px -4px 0 2px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  background: transparent;
  color: var(--ds-text-muted);
  cursor: pointer;
  transition: color var(--motion-fast) var(--ease-out), background var(--motion-fast) var(--ease-out);
}

.head-close:hover {
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
}

.head-close:focus-visible {
  outline: none;
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

/* 模型配置：四格概览 + 行内操作，沿用右侧设置行的密度。 */
.model-summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1px;
  margin-bottom: 16px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-border);
  overflow: hidden;
}

.ms-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  background: var(--ds-surface-2);
}

.ms-cell > span {
  font-size: 11px;
  color: var(--ds-text-muted);
}

.ms-cell > b {
  font-size: 18px;
  line-height: 1.2;
  font-weight: 650;
  color: var(--ds-text-primary);
  font-variant-numeric: tabular-nums;
}

.ms-cell > small {
  font-size: 11px;
  line-height: 1.4;
  color: var(--ds-text-muted);
}

.model-note {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-m);
  color: var(--ds-text-secondary);
  font-size: 12.5px;
  line-height: 1.6;
}

.model-note.is-bad {
  border-color: var(--ds-border-strong);
  color: var(--ds-text-secondary);
}

.model-note p {
  flex: 1;
  min-width: 0;
}

.model-lead {
  margin-bottom: 8px;
}

.model-spinner {
  width: 12px;
  height: 12px;
  flex: none;
  border: 1.5px solid var(--ds-border-strong);
  border-top-color: var(--ds-interactive);
  border-radius: 50%;
  animation: model-spin 0.9s linear infinite;
}

@keyframes model-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .model-spinner {
    animation: none;
  }
}

.group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 4px 0 8px;
}

.group-head .group-title {
  margin: 0;
}

.group-tools {
  display: flex;
  align-items: center;
  gap: 12px;
}

.group-note {
  font-size: 11px;
  color: var(--ds-text-muted);
}

.group-hint {
  margin: 8px 0 18px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

/* 六类关键能力压成三列小卡：一眼看清覆盖情况，也不把供应商区推到首屏之外。 */
.cap-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.cap-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
}

.cap-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
}

.cap-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12.5px;
  font-weight: 620;
  color: var(--ds-text-primary);
}

.cap-primary {
  margin: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--ds-text-secondary);
}

.cap-cell > small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  color: var(--ds-text-muted);
}

.model-tag {
  display: inline-flex;
  align-items: center;
  height: 16px;
  margin-left: 6px;
  padding: 0 5px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  color: var(--ds-text-muted);
  font-size: 10px;
  font-weight: 500;
  vertical-align: 1px;
}

.provider-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.provider-actions .text-btn:disabled {
  opacity: 0.55;
  cursor: default;
  text-decoration: none;
}

.model-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 16px 14px;
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}

.model-empty b {
  font-size: 13px;
  color: var(--ds-text-primary);
}

.model-empty p {
  max-width: 520px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--ds-text-muted);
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
  flex: 1;
  min-width: 0;
}

.profile-name-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.profile-name-line h3 {
  flex: 0 1 auto;
  min-width: 0;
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
  flex: none;
  border-radius: 50%;
  background: var(--ds-ok);
}

.online-text {
  flex: none;
  font-size: 11px;
  white-space: nowrap;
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
  justify-content: flex-end;
  gap: 16px;
  padding: 12px 24px;
  border-top: 1px solid var(--ds-border);
  background: var(--ds-bg-deep);
  box-shadow: 0 -16px 28px -22px rgba(0, 0, 0, 0.9);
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

  /* 页面形态在小屏要跟着文档流长，否则固定高度会把左栏标签挤成 0。 */
  .settings-shell.is-page {
    height: auto;
    min-height: 0;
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
    display: none;
  }

  .nav-account {
    display: none;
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

  .settings-main {
    min-height: 520px;
  }

  .settings-scroll {
    overflow: visible;
  }

  /* 只有弹窗需要底部操作条常驻；独立页面让它跟着内容走，避免盖住末行。 */
  .settings-shell.is-dialog .settings-foot {
    position: sticky;
    bottom: 0;
  }

  /* 小屏弹窗必须固定外框、内部滚动，否则整层会顶出视口。 */
  .settings-shell.is-dialog .settings-main {
    min-height: 0;
  }

  .settings-shell.is-dialog .settings-scroll {
    overflow-y: auto;
  }

  .model-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .cap-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .cap-grid {
    grid-template-columns: minmax(0, 1fr);
  }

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
