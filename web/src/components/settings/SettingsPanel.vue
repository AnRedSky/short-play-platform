<template>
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
              @keydown.esc="onSearchEscape"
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
          <button type="button" class="head-close" aria-label="关闭设置" title="关闭设置" @click="emit('close')">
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
            <ProfileSettings v-show="active === 'profile'" />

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

            <AppearanceSettings v-show="active === 'appearance'" />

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
                    <p class="row-desc">把导航、动效与主题恢复为出厂状态：导航展开、动效开启、深色主题。</p>
                  </div>
                  <AppButton variant="secondary" size="sm" icon="history" @click="restorePrefs">恢复默认</AppButton>
                </div>
              </div>
            </section>

            <section v-show="active === 'models'" class="setting-section" aria-label="模型配置">
              <div v-if="!canReadModels" class="model-note">
                <AppIcon name="lock" :size="16" />
                <p>当前身份没有模型配置的查看权限，请联系管理员分配「模型管理」或「自有模型」权限。</p>
              </div>

              <div v-else class="model-workbench">
                <div class="model-topbar">
                  <div class="model-tabs" role="tablist" aria-label="模型配置步骤">
                    <button
                      id="model-tab-providers"
                      type="button"
                      class="model-tab"
                      :class="{ 'is-active': modelTab === 'providers' }"
                      role="tab"
                      :tabindex="modelTab === 'providers' ? 0 : -1"
                      :aria-selected="modelTab === 'providers'"
                      aria-controls="model-pane-providers"
                      @click="modelTab = 'providers'"
                      @keydown="onModelTabKey"
                    >
                      <span class="model-tab-ico"><AppIcon name="resource" :size="16" /></span>
                      <span class="model-tab-copy">
                        <b>供应商连接</b>
                        <small>{{ activeProviders }} 个启用 · {{ verifiedProviders }} 已验证</small>
                      </span>
                    </button>
                    <button
                      id="model-tab-profiles"
                      type="button"
                      class="model-tab"
                      :class="{ 'is-active': modelTab === 'profiles' }"
                      role="tab"
                      :tabindex="modelTab === 'profiles' ? 0 : -1"
                      :aria-selected="modelTab === 'profiles'"
                      aria-controls="model-pane-profiles"
                      @click="modelTab = 'profiles'"
                      @keydown="onModelTabKey"
                    >
                      <span class="model-tab-ico"><AppIcon name="layers" :size="16" /></span>
                      <span class="model-tab-copy">
                        <b>模型管理</b>
                        <small>{{ profiles.length }} 个 · {{ enabledProfiles }} 个启用</small>
                      </span>
                    </button>
                    <button
                      id="model-tab-routes"
                      type="button"
                      class="model-tab"
                      :class="{ 'is-active': modelTab === 'routes' }"
                      role="tab"
                      :tabindex="modelTab === 'routes' ? 0 : -1"
                      :aria-selected="modelTab === 'routes'"
                      aria-controls="model-pane-routes"
                      @click="modelTab = 'routes'"
                      @keydown="onModelTabKey"
                    >
                      <span class="model-tab-ico"><AppIcon name="target" :size="16" /></span>
                      <span class="model-tab-copy">
                        <b>默认路由</b>
                        <small>{{ routedCapabilities }}/{{ keyCapabilities.length }} 已指定</small>
                      </span>
                    </button>
                  </div>

                  <div class="model-top-actions">
                    <button type="button" class="icon-btn" title="刷新模型配置" aria-label="刷新模型配置" :disabled="modelsLoading" @click="reloadModels">
                      <AppIcon name="state" :size="16" />
                    </button>
                    <button type="button" class="text-btn" @click="openAdvancedModels">完整管理</button>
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

                <div v-else class="model-pane-wrap">
                  <div v-if="modelTab === 'providers'" id="model-pane-providers" class="model-pane" role="tabpanel" aria-labelledby="model-tab-providers">
                    <div class="pane-toolbar">
                      <div class="pane-title">
                        <b>供应商连接</b>
                        <span>{{ activeProviders }} 个启用 · {{ verifiedProviders }} 已验证 · 连接参数可折叠</span>
                      </div>
                      <div class="pane-actions">
                        <AppButton v-if="canManageModels" size="sm" variant="secondary" icon="plus" @click="createProvider">添加供应商</AppButton>
                      </div>
                    </div>

                    <div v-if="providerNotice" class="provider-notice" role="status">
                      <AppIcon name="check" :size="15" />
                      <div class="provider-notice-copy">
                        <b>{{ providerNotice.title }}</b>
                        <p v-show="providerNoticeOpen" id="provider-notice-detail">{{ providerNotice.detail }}</p>
                      </div>
                      <button
                        type="button"
                        class="inline-link"
                        :aria-expanded="providerNoticeOpen"
                        aria-controls="provider-notice-detail"
                        @click="providerNoticeOpen = !providerNoticeOpen"
                      >
                        {{ providerNoticeOpen ? '收起' : '展开' }}
                      </button>
                    </div>

                    <article v-for="provider in providers" :key="provider.code" class="provider-card">
                      <header class="provider-head">
                        <span class="provider-logo" aria-hidden="true">{{ (provider.name || 'M').slice(0, 1) }}</span>
                        <div class="provider-title">
                          <div class="provider-name-line">
                            <b>{{ provider.name }}</b>
                            <span class="pill" :class="provider.status === '启用' && provider.verifyStatus === '已验证' ? 'is-ok' : 'is-idle'">
                              <span class="health-dot" aria-hidden="true" />{{ provider.status === '启用' ? provider.verifyStatus : '已停用' }}
                            </span>
                          </div>
                          <p><span class="mono">{{ provider.code }}</span> · {{ provider.adapter }} · {{ provider.kind }}</p>
                        </div>
                        <label class="provider-switch" :title="provider.status === '启用' ? '停用供应商' : '启用供应商'">
                          <span>{{ provider.status }}</span>
                          <button
                            type="button"
                            class="switch"
                            :class="{ 'is-on': provider.status === '启用' }"
                            role="switch"
                            :aria-checked="provider.status === '启用'"
                            :aria-label="`${provider.status === '启用' ? '停用' : '启用'}供应商 ${provider.name}`"
                            :disabled="!canManageModels || providerBusy === provider.code"
                            @click="toggleProvider(provider)"
                          >
                            <span class="switch-knob" />
                          </button>
                        </label>
                      </header>

                      <dl v-show="providerConfigOpen[provider.code]" :id="`provider-config-${provider.code}`" class="provider-meta">
                        <div class="is-wide">
                          <dt>端点</dt>
                          <dd class="mono">
                            {{ provider.endpoint }}
                            <button type="button" class="inline-link" @click="copyEndpoint(provider)">复制</button>
                          </dd>
                        </div>
                        <div>
                          <dt>密钥</dt>
                          <dd class="mono">{{ provider.masked === '—' ? '未设置' : provider.masked }}</dd>
                        </div>
                        <div>
                          <dt>超时</dt>
                          <dd>{{ provider.timeoutSeconds }} 秒</dd>
                        </div>
                        <div class="is-wide">
                          <dt>最近测试</dt>
                          <dd>{{ provider.test }}</dd>
                        </div>
                        <div class="is-wide">
                          <dt>能力范围</dt>
                          <dd :title="provider.capabilities">{{ provider.capabilities || '未声明能力' }}</dd>
                        </div>
                      </dl>

                      <p v-if="provider.lastError && provider.lastError !== '—'" class="provider-alert">
                        <AppIcon name="warning" :size="14" />
                        <span>{{ provider.lastError }}</span>
                      </p>
                      <p v-if="providerFeedback[provider.code]" class="provider-feedback" :class="`is-${providerFeedback[provider.code].tone}`">
                        <AppIcon :name="providerFeedback[provider.code].tone === 'ok' ? 'check' : 'warning'" :size="14" />
                        <span>{{ providerFeedback[provider.code].text }}</span>
                      </p>

                      <footer class="provider-foot">
                        <div class="provider-actions">
                          <button
                            type="button"
                            class="inline-link provider-config-toggle"
                            :aria-expanded="Boolean(providerConfigOpen[provider.code])"
                            :aria-controls="`provider-config-${provider.code}`"
                            @click="toggleProviderConfig(provider)"
                          >
                            <AppIcon name="arrow" :size="12" class="config-caret" />
                            {{ providerConfigOpen[provider.code] ? '收起配置' : '展开配置' }}
                          </button>
                          <AppButton
                            size="sm"
                            variant="secondary"
                            icon="state"
                            :loading="testingProvider === provider.code"
                            :disabled="!canManageModels"
                            @click="testProvider(provider)"
                          >
                            {{ testingProvider === provider.code ? '测试中' : '测试连接' }}
                          </AppButton>
                          <AppButton
                            size="sm"
                            variant="secondary"
                            icon="download"
                            :loading="fetchingModels === provider.code"
                            :disabled="!canManageModels || provider.status !== '启用'"
                            @click="fetchProviderModels(provider)"
                          >
                            获取模型
                          </AppButton>
                          <AppButton size="sm" variant="ghost" icon="settings" :disabled="!canManageModels" @click="editProvider(provider)">
                            编辑连接
                          </AppButton>
                        </div>
                        <span v-if="provider.pendingAdd" class="provider-pending">上游待登记 {{ provider.pendingAdd }} 个</span>
                      </footer>
                    </article>

                    <div v-if="!providers.length" class="model-empty">
                      <span class="empty-ico"><AppIcon name="resource" :size="20" /></span>
                      <b>还没有接入供应商</b>
                      <p>先登记端点与认证信息，通过连通性验证后，才能获取模型并参与能力路由。</p>
                      <AppButton v-if="canManageModels" size="sm" icon="plus" @click="createProvider">添加供应商</AppButton>
                    </div>

                    <p class="model-footnote">
                      密钥只以掩码回显；修改端点或密钥后供应商会回到未验证，需重新测试。停用供应商不会自动改写已配置的主模型。
                    </p>
                  </div>

                  <div v-else-if="modelTab === 'profiles'" id="model-pane-profiles" class="model-pane" role="tabpanel" aria-labelledby="model-tab-profiles">
                    <div class="pane-toolbar">
                      <div class="pane-title">
                        <b>模型管理</b>
                        <span>{{ profiles.length }} 个模型 · {{ enabledProfiles }} 个启用 · 按供应商分组</span>
                      </div>
                      <div class="pane-actions">
                        <AppButton v-if="canManageModels" size="sm" variant="primary" icon="plus" @click="createProfile">自定义模型</AppButton>
                      </div>
                    </div>

                    <div class="model-categories" role="group" aria-label="模型分类">
                      <button
                        v-for="group in modelGroupOptions"
                        :key="group.key"
                        type="button"
                        class="model-category"
                        :class="{ 'is-active': modelGroup === group.key }"
                        :aria-pressed="modelGroup === group.key"
                        @click="modelGroup = group.key"
                      >
                        {{ group.label }}<span>{{ group.count }}</span>
                      </button>
                      <span class="model-filter-note">按供应商能力筛选</span>
                    </div>

                    <div v-if="modelGroups.length" class="model-groups">
                      <section v-for="group in modelGroups" :key="group.providerCode" class="model-provider-group">
                        <header class="model-group-head">
                          <span class="provider-logo" aria-hidden="true">{{ (group.providerName || 'M').slice(0, 1) }}</span>
                          <div class="model-group-title">
                            <b>{{ group.providerName }}</b>
                            <small>
                              <span class="mono">{{ group.providerCode }}</span>
                              · {{ group.models.length }} 个模型
                              <template v-if="group.provider"> · {{ group.provider.status }} · {{ group.provider.verifyStatus }}</template>
                            </small>
                          </div>
                          <div class="model-group-actions">
                            <AppButton
                              v-if="canManageModels && group.provider"
                              size="sm"
                              variant="ghost"
                              icon="download"
                              :loading="fetchingModels === group.provider.code"
                              :disabled="group.provider.status !== '启用'"
                              @click="fetchProviderModels(group.provider)"
                            >
                              获取模型
                            </AppButton>
                          </div>
                        </header>

                        <div class="model-list">
                          <div v-for="profile in group.models" :key="profile.id" class="model-row">
                            <span class="model-row-ico" aria-hidden="true"><AppIcon name="layers" :size="17" /></span>
                            <div class="model-row-main">
                              <div class="model-row-title">
                                <b class="mono">{{ profile.model }}</b>
                                <span class="model-cap">{{ profile.cap || capabilityLabel(profile.capability) }}</span>
                                <span v-if="keyCapabilities.some((cap) => cap.primaryId === profile.id)" class="model-default">默认</span>
                              </div>
                              <p>更新于 {{ profile.updatedAt }} · {{ profile.status === '启用' ? '参与路由候选' : '已停用' }}</p>
                            </div>
                            <div class="model-row-side">
                              <span class="pill" :class="profile.status === '启用' ? 'is-ok' : 'is-idle'">{{ profile.status }}</span>
                              <button
                                type="button"
                                class="switch"
                                :class="{ 'is-on': profile.status === '启用' }"
                                role="switch"
                                :aria-checked="profile.status === '启用'"
                                :aria-label="`${profile.status === '停用' ? '启用' : '停用'}模型 ${profile.model}`"
                                :disabled="!canManageModels || profileBusy === profile.id"
                                @click="toggleProfile(profile)"
                              >
                                <span class="switch-knob" />
                              </button>
                            </div>
                          </div>
                        </div>
                      </section>
                    </div>

                    <div v-else-if="!profiles.length" class="model-empty">
                      <span class="empty-ico"><AppIcon name="layers" :size="20" /></span>
                      <b>还没有模型档案</b>
                      <p>从供应商拉取上游清单，勾选后一次登记；也可以手动补一个模型标识。档案启用且供应商验证通过后，才能被指定为默认模型。</p>
                      <div class="empty-actions">
                        <AppButton
                          v-if="canManageModels && providers.length"
                          size="sm"
                          variant="primary"
                          icon="download"
                          :loading="Boolean(fetchingModels)"
                          @click="fetchProviderModels(providers[0])"
                        >
                          从上游获取
                        </AppButton>
                        <AppButton v-if="canManageModels" size="sm" variant="secondary" icon="plus" @click="createProfile">自定义模型</AppButton>
                      </div>
                    </div>

                    <div v-else class="model-empty is-compact">
                      <span class="empty-ico"><AppIcon name="layers" :size="20" /></span>
                      <b>当前分类下暂无模型</b>
                      <p>分类按供应商能力范围筛选模型；可切换其他分类，或查看全部模型。</p>
                      <AppButton size="sm" variant="secondary" @click="modelGroup = 'all'">查看全部模型</AppButton>
                    </div>

                    <p class="model-footnote">分类按供应商的能力范围筛选，组内保留该供应商的全部模型。停用模型会立即退出路由候选；如果它正是某项能力的主模型，系统会先提示影响范围再执行。</p>
                  </div>

                  <div v-else id="model-pane-routes" class="model-pane" role="tabpanel" aria-labelledby="model-tab-routes">
                    <div class="pane-toolbar">
                      <div class="pane-title">
                        <b>默认模型分类</b>
                        <span>{{ routedCapabilities }}/{{ keyCapabilities.length }} 已指定主模型</span>
                      </div>
                      <div class="pane-actions">
                        <button
                          v-if="canManageModels && profiles.length && routedCapabilities < keyCapabilities.length"
                          type="button"
                          class="text-btn"
                          @click="autoRoute"
                        >
                          自动补齐
                        </button>
                        <button type="button" class="text-btn" @click="openAdvancedModels">完整路由</button>
                      </div>
                    </div>

                    <div v-if="routedCapabilities === 0" class="model-note model-lead">
                      <AppIcon name="warning" :size="16" />
                      <p>默认模型分类都还没有主模型：先在模型档案中登记并启用，再逐项指定。</p>
                    </div>

                    <div class="route-grid">
                      <article v-for="cap in keyCapabilities" :key="cap.code" class="route-card" :class="{ 'is-set': Boolean(cap.primary) }">
                        <header class="route-head">
                          <span class="route-ico" aria-hidden="true"><AppIcon :name="capIcon(cap.code)" :size="16" /></span>
                          <div class="route-title">
                            <b>{{ cap.name }}</b>
                            <small>{{ cap.hint }}</small>
                          </div>
                          <span class="pill" :class="cap.primary ? 'is-ok' : 'is-idle'">{{ cap.primary ? '已指定' : '未指定' }}</span>
                        </header>
                        <div class="route-model">
                          <span>主模型</span>
                          <strong class="mono" :title="cap.primary || '尚未指定主模型'">{{ cap.primary || '尚未指定' }}</strong>
                        </div>
                        <footer class="route-foot">
                          <span>{{ cap.models }} 个档案 · {{ cap.routeFallback }}</span>
                          <button v-if="canManageModels" type="button" class="text-btn" @click="assignRoute(cap)">
                            {{ cap.primary ? '调整' : cap.models ? '指定' : '先登记' }}
                          </button>
                          <span v-else class="route-readonly">只读</span>
                        </footer>
                      </article>
                    </div>

                    <p class="model-footnote">
                      路由变更写入审计，保存后只影响新建任务；执行中的任务按原模型快照完成。设置面板覆盖推理、图像、视频、音频与嵌入式等默认模型分类。
                    </p>
                  </div>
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
                    <p class="row-desc">亮暗双主题、8 像素栅格、最小字号 11，组件尺寸与间距遵循统一令牌。</p>
                  </div>
                  <div class="row-value">亮 / 暗 · 8 像素栅格</div>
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
            <AppButton variant="primary" icon="check" @click="emit('close')">完成</AppButton>
          </div>
        </footer>
      </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppButton from '../ds/AppButton.vue'
import AppIcon from '../ds/AppIcon.vue'
import AppearanceSettings from './AppearanceSettings.vue'
import ProfileSettings from './ProfileSettings.vue'
import { usePreferencesStore } from '../../stores/preferences'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import type { DialogField } from '../../stores/ui'
import { modelApi, type CapabilityRow, type ModelProfileRow, type ProviderPatch, type ProviderRow } from '../../services/models'
import type { SettingsSection } from './sections'
import {
  PROVIDER_CATEGORIES,
  type ProviderCategoryKey,
} from './providerGroups'
import { PROVIDER_PROTOCOL_PRESETS, providerProtocol } from './providerProtocols'
import { filterProfilesByProviderCategory, groupProfilesByProvider } from './modelGroups'
import type { IconName } from '../ds/icons'
import pkg from '../../../package.json'

const props = withDefaults(defineProps<{ initialSection?: SettingsSection }>(), {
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
const fetchingModels = ref('')
const providerBusy = ref('')
const profileBusy = ref('')
const modelTab = ref<'providers' | 'profiles' | 'routes'>('providers')
const providerFeedback = ref<Record<string, { tone: 'ok' | 'bad'; text: string }>>({})
const modelGroup = ref<'all' | ProviderCategoryKey>('all')
const providerNotice = ref<{ title: string; detail: string } | null>(null)
const providerNoticeOpen = ref(true)
const providerConfigOpen = ref<Record<string, boolean>>({})
const canReadModels = computed(() => session.can(['models.manage', 'models.own']))
const canManageModels = computed(() => session.can('models.manage'))

const sections: Section[] = [
  { key: 'profile', label: '个人资料', icon: 'cast', desc: '姓名、昵称、密码与只读身份信息。', tone: 'blue' },
  { key: 'security', label: '账号与安全', icon: 'lock', desc: '登录方式、会话状态与数据边界。', tone: 'green' },
  { key: 'appearance', label: '外观设置', icon: 'spark', desc: '亮色与暗色主题、降低动效，修改后立即生效。', tone: 'amber' },
  { key: 'models', label: '模型配置', icon: 'layers', desc: '按供应商、模型、默认路由三步维护；覆盖推理、图像、视频、音频与嵌入式。', tone: 'violet' },
  { key: 'navigation', label: '导航与布局', icon: 'panel', desc: '外壳导航的默认形态与小屏表现。', tone: 'cyan' },
  { key: 'data', label: '数据与偏好', icon: 'layers', desc: '偏好存放位置、数据边界与恢复默认。', tone: 'rose' },
  { key: 'about', label: '关于平台', icon: 'settings', desc: '版本、部署形态与界面基线。', tone: 'neutral' },
]

/** 搜索索引：只收录可跳转的设置项，避免把说明文字也当成条目。 */
const searchEntries: SearchEntry[] = [
  { key: 'profile', label: '姓名', hint: '组织内展示与任务留痕' },
  { key: 'profile', label: '昵称', hint: '界面展示名，可留空' },
  { key: 'profile', label: '修改密码', hint: '校验当前密码并退出其他设备' },
  { key: 'profile', label: '账号', hint: '登录标识与审计主体' },
  { key: 'profile', label: '角色', hint: '权限范围' },
  { key: 'security', label: '登录方式', hint: '本地身份令牌' },
  { key: 'security', label: '会话状态', hint: '令牌有效期' },
  { key: 'security', label: '数据来源', hint: '真实后端接口' },
  { key: 'security', label: '退出当前账号', hint: '撤销令牌并返回登录页' },
  { key: 'appearance', label: '主题', hint: '亮色 / 暗色即时切换' },
  { key: 'appearance', label: '降低动效', hint: '关闭全站过渡动画' },
  { key: 'navigation', label: '导航默认折叠', hint: '桌面端图标栏' },
  { key: 'navigation', label: '移动端导航', hint: '自动收起为抽屉' },
  { key: 'navigation', label: '设置入口', hint: '顶栏头像打开浮层' },
  { key: 'models', label: '默认模型', hint: '推理、图像、视频、音频、嵌入式' },
  { key: 'models', label: '供应商连接', hint: '端点、密钥、超时与状态' },
  { key: 'models', label: '自定义模型', hint: '选择供应商并登记模型标识' },
  { key: 'models', label: '连接测试', hint: '验证供应商是否可用' },
  { key: 'data', label: '存放位置', hint: '本机浏览器' },
  { key: 'data', label: '数据边界', hint: '私有化部署' },
  { key: 'data', label: '恢复默认偏好', hint: '导航展开、动效开启、深色主题' },
  { key: 'about', label: '产品名称', hint: '短剧智能生产平台' },
  { key: 'about', label: '部署形态', hint: '私有化' },
  { key: 'about', label: '界面基线', hint: '8 像素栅格、亮暗双主题' },
  { key: 'about', label: '前端版本', hint: appVersion },
]

const current = computed(() => sections.find((section) => section.key === active.value) ?? sections[0])

/** 设置里列出创作链路的全部默认模型分类：文本、推理、图像、视频、音频与嵌入式。 */
const KEY_CAPABILITIES: Array<{ code: string; name: string; hint: string }> = [
  { code: 'text_generation', name: '文本生成', hint: '剧本、大纲与结构化文本' },
  { code: 'reasoning', name: '推理', hint: '剧情逻辑与连续性分析' },
  { code: 'image_generation', name: '图像生成', hint: '人物、场景与分镜' },
  { code: 'image_edit', name: '图像编辑', hint: '局部重绘与风格统一' },
  { code: 'video_generation', name: '视频生成', hint: '镜头动态与成片片段' },
  { code: 'tts', name: '音频', hint: '配音、旁白与音色' },
  { code: 'embedding', name: '嵌入式', hint: '语义检索与知识库向量' },
]

const keyCapabilities = computed(() =>
  KEY_CAPABILITIES.map((item) => {
    const row = capabilities.value.find((cap) => cap.code === item.code)
    return {
      ...item,
      models: row?.models ?? 0,
      primary: row?.routePrimary || '',
      primaryId: row?.routePrimaryId || '',
      routeFallback: row?.routeFallback || '未配置',
      implemented: row?.implemented ?? false,
    }
  }),
)

const activeProviders = computed(() => providers.value.filter((item) => item.status === '启用').length)
const verifiedProviders = computed(() => providers.value.filter((item) => item.status === '启用' && item.verifyStatus === '已验证').length)
const modelGroupOptions = computed(() => [
  { key: 'all' as const, label: '全部', count: profiles.value.length },
  ...PROVIDER_CATEGORIES.map((category) => ({
    key: category.key,
    label: category.label,
    count: filterProfilesByProviderCategory(profiles.value, providers.value, category.key).length,
  })),
])
const filteredProfiles = computed(() =>
  filterProfilesByProviderCategory(profiles.value, providers.value, modelGroup.value),
)
const modelGroups = computed(() => groupProfilesByProvider(filteredProfiles.value, providers.value))
const routedCapabilities = computed(() => keyCapabilities.value.filter((item) => item.primary).length)
const enabledProfiles = computed(() => profiles.value.filter((item) => item.status === '启用').length)

/** 路由候选只认「档案启用 + 供应商启用且已验证」，与后端可路由校验保持同一口径。 */
function providerOf(profile: ModelProfileRow) {
  return providers.value.find((provider) => provider.code === profile.provider)
}

function isProfileRoutable(profile: ModelProfileRow) {
  if (profile.status !== '启用') return false
  const provider = providerOf(profile)
  return Boolean(provider && provider.status === '启用' && provider.verifyStatus === '已验证')
}

function capabilityLabel(code: string) {
  return KEY_CAPABILITIES.find((item) => item.code === code)?.name ?? code
}

function capIcon(code: string): IconName {
  const icons: Record<string, IconName> = {
    text_generation: 'script',
    reasoning: 'idea',
    image_generation: 'assets',
    image_edit: 'cut',
    video_generation: 'video',
    tts: 'voice',
    embedding: 'layers',
  }
  return icons[code] ?? 'layers'
}

/** 三步标签按标准页签的键盘行为移动：左右键换页，Home/End 到首尾。 */
function onModelTabKey(event: KeyboardEvent) {
  const order = ['providers', 'profiles', 'routes'] as const
  const index = order.indexOf(modelTab.value)
  let next = index
  if (event.key === 'ArrowRight') next = (index + 1) % order.length
  else if (event.key === 'ArrowLeft') next = (index - 1 + order.length) % order.length
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = order.length - 1
  else return
  event.preventDefault()
  modelTab.value = order[next]
  nextTick(() => document.getElementById(`model-tab-${order[next]}`)?.focus())
}

function errorText(cause: unknown) {
  return cause instanceof Error && cause.message ? cause.message : '请求失败，请稍后重试'
}

watch(
  [active, canReadModels],
  ([key, canRead]) => {
    // 深链直接落到模型配置时 active 没有变化，必须立即拉一次；权限晚到也要补拉。
    if (key === 'models' && canRead) void loadModels()
  },
  { immediate: true },
)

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

/** 添加供应商：按接入协议模板登记，协议决定适配器与能力范围，认证参数可按网关覆盖。 */
function createProvider() {
  const protocolOptions = PROVIDER_PROTOCOL_PRESETS.map((preset) => ({
    value: preset.key,
    label: `${preset.label} · ${preset.description}`,
  }))
  ui.openDialog({
    title: '添加供应商',
    subtitle: '选择接入协议后填写端点与认证信息。OpenAI 兼容协议覆盖多数厂商和聚合网关；专用协议使用对应适配器。',
    wide: true,
    submitLabel: '添加供应商',
    fields: [
      { key: 'name', label: '供应商名称', required: true, placeholder: '例如 本地图形网关', full: true },
      {
        key: 'protocol',
        label: '接入协议',
        type: 'select',
        required: true,
        value: 'openai',
        options: protocolOptions,
        hint: 'OpenAI 兼容协议可直接接入 OpenAI、深度求索、通义千问、智谱、月之暗面、硅基流动、开放路由等厂商的兼容端点。',
      },
      {
        key: 'base_url',
        label: '端点地址',
        required: true,
        placeholder: 'https://api.example.com/v1',
        hint: '填写厂商兼容端点。参考：深度求索 https://api.deepseek.com/v1；通义 https://dashscope.aliyuncs.com/compatible-mode/v1；Ollama http://127.0.0.1:11434/v1。Azure 填部署级端点，请求头使用 api-key。',
        full: true,
      },
      {
        key: 'auth_type',
        label: '认证方式',
        type: 'select',
        value: '',
        options: [
          { value: '', label: '跟随协议模板（推荐）' },
          { value: 'bearer', label: '令牌认证' },
          { value: 'header', label: '请求头密钥' },
          { value: 'none', label: '无需认证' },
        ],
        hint: 'Azure 选请求头密钥，Ollama 选无需认证；留空时自动采用协议模板默认值。',
      },
      {
        key: 'auth_header',
        label: '认证请求头',
        value: '',
        placeholder: '跟随模板：Authorization',
        hint: '仅请求头密钥方式需要；Azure 填 api-key，自定义网关按实际填写。',
      },
      {
        key: 'auth_scheme',
        label: '认证前缀',
        value: '',
        placeholder: '跟随模板：Bearer',
        hint: '令牌认证常用 Bearer；请求头密钥方式通常留空。',
      },
      {
        key: 'api_key',
        label: '密钥',
        placeholder: '仅提交一次，保存后只显示掩码',
        hint: '令牌或请求头认证时必填；本地无认证服务可留空',
        full: true,
      },
      {
        key: 'timeout_seconds',
        label: '请求超时',
        type: 'number',
        value: 30,
        hint: '单位秒，允许 1–300',
      },
    ],
    onSubmit: async (values) => {
      const name = String(values.name ?? '').trim()
      const endpoint = String(values.base_url ?? '').trim()
      const preset = providerProtocol(String(values.protocol ?? 'openai'))
      const selectedAuth = String(values.auth_type ?? '')
      const authType = selectedAuth || preset.authType
      const authHeader = String(values.auth_header ?? '').trim() || preset.authHeader
      const authScheme = String(values.auth_scheme ?? '').trim() || preset.authScheme
      const apiKey = String(values.api_key ?? '').trim()
      const timeout = Number(values.timeout_seconds)

      if (!name) throw new Error('请填写供应商名称')
      if (name.length > 120) throw new Error('供应商名称不能超过 120 个字符')
      if (!endpoint) throw new Error('请填写端点地址')
      if (endpoint.length > 300) throw new Error('端点地址不能超过 300 个字符')
      if (!/^https?:\/\/\S+$/i.test(endpoint)) throw new Error('端点地址需以 http:// 或 https:// 开头')
      if (!['bearer', 'header', 'none'].includes(authType)) throw new Error('请选择认证方式')
      if (authType === 'header' && !authHeader) throw new Error('选择请求头密钥时必须填写认证请求头')
      if (authHeader.length > 80) throw new Error('认证请求头不能超过 80 个字符')
      if (authScheme.length > 40) throw new Error('认证前缀不能超过 40 个字符')
      if (authType !== 'none' && !apiKey) {
        throw new Error('当前认证方式需要密钥；本地无认证服务可将认证方式改为无需认证')
      }
      if (!Number.isInteger(timeout) || timeout < 1 || timeout > 300) throw new Error('请求超时需为 1–300 的整数')

      try {
        const created = await modelApi.createProvider({
          name,
          adapter: preset.adapter,
          base_url: endpoint,
          auth_type: authType as 'bearer' | 'header' | 'none',
          auth_header: authHeader,
          auth_scheme: authScheme,
          api_key: apiKey || undefined,
          capabilities: [...preset.capabilities],
          timeout_seconds: timeout,
        })
        providerNotice.value = {
          title: `供应商「${created.name}」已添加`,
          detail: `编号 ${created.code}，接入协议「${preset.label}」，已登记 ${preset.capabilities.length} 项能力。建议先测试连接，再从上游获取模型档案。`,
        }
        providerNoticeOpen.value = true
        modelTab.value = 'providers'
        ui.toast(`供应商 ${created.name} 已添加`, 'ok')
        await reloadModels()
        return true
      } catch (cause) {
        ui.toast(`添加失败：${errorText(cause)}`, 'bad')
        return false
      }
    },
  })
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
    providerFeedback.value = {
      ...providerFeedback.value,
      [provider.code]: {
        tone: result.healthy ? 'ok' : 'bad',
        text: result.healthy ? '连接正常，已刷新验证时间' : `连接失败：${result.detail || '上游没有返回详情'}`,
      },
    }
    await reloadModels()
  } catch (cause) {
    providerFeedback.value = {
      ...providerFeedback.value,
      [provider.code]: { tone: 'bad', text: `测试失败：${errorText(cause)}` },
    }
  } finally {
    testingProvider.value = ''
  }
}

async function copyEndpoint(provider: ProviderRow) {
  if (!provider.endpoint || provider.endpoint === '—') return
  try {
    await navigator.clipboard.writeText(provider.endpoint)
    ui.toast('端点地址已复制', 'ok')
  } catch {
    ui.toast('浏览器没有授予剪贴板权限，请手动选择地址', 'bad')
  }
}

function toggleProviderConfig(provider: ProviderRow) {
  providerConfigOpen.value = {
    ...providerConfigOpen.value,
    [provider.code]: !providerConfigOpen.value[provider.code],
  }
}

/** 停用会影响新任务的路由候选，先给一次明确确认；重新启用则直接生效。 */
async function toggleProvider(provider: ProviderRow) {
  if (!canManageModels.value || providerBusy.value) return
  const next = provider.status === '启用' ? '停用' : '启用'
  if (next === '停用') {
    const affected = profiles.value.filter((profile) => profile.provider === provider.code).length
    if (affected) {
      const ok = await ui.confirm(
        '停用供应商',
        `停用后「${provider.name}」下的 ${affected} 个模型不再参与新任务路由，已配置的主模型不会自动改写。需要恢复时再启用并重新测试连接。`,
        true,
      )
      if (!ok) return
    }
  }
  providerBusy.value = provider.code
  try {
    await modelApi.updateProvider(provider.code, { status: next })
    ui.toast(`${provider.name} 已${next}`, 'ok')
    await reloadModels()
  } catch (cause) {
    ui.toast(`${next}失败：${errorText(cause)}`, 'bad')
  } finally {
    providerBusy.value = ''
  }
}

/** 获取模型沿用成熟网关的做法：先预览上游与已登记的差异，用户勾选后才写库。 */
async function fetchProviderModels(provider: ProviderRow) {
  if (!canManageModels.value || fetchingModels.value) return
  if (provider.status !== '启用') {
    ui.toast('供应商已停用，请先启用后再拉取模型', 'bad')
    return
  }
  fetchingModels.value = provider.code
  try {
    const preview = await modelApi.previewProviderModels(provider.code)
    const added = preview.new ?? []
    const known = preview.known ?? []
    if (!preview.upstream?.length) {
      ui.toast('上游没有返回任何模型，请确认端点与密钥是否可用', 'bad')
      return
    }
    if (!added.length) {
      ui.toast(`上游没有新模型：${known.length} 个模型都已登记，无需保存`, 'info')
      return
    }
    const allowed = new Set(provider.capabilityCodes ?? [])
    const capOptions = capabilities.value
      .filter((cap) => cap.implemented && (!allowed.size || allowed.has(cap.code)))
      .map((cap) => ({ value: cap.code, label: cap.cap }))
    const capPool = capOptions.length ? capOptions : KEY_CAPABILITIES.map((item) => ({ value: item.code, label: item.name }))
    const guessed = (model: string) => {
      const name = model.toLowerCase()
      const pick = (code: string) => (capPool.some((option) => option.value === code) ? code : '')
      if (/embed|rerank/.test(name)) return ''
      if (/tts|voice|speech|cosyvoice/.test(name)) return pick('tts')
      if (/whisper|asr|transcri/.test(name)) return pick('asr')
      if (/sd[-_]|stable|diffusion|flux|kolors|image/.test(name)) return pick('image_generation')
      if (/video|wan2|kling|hunyuan/.test(name)) return pick('video_generation')
      return pick('text_generation')
    }
    const importable = added.slice(0, 12)
    const importFields: DialogField[] = [
      ...importable.map((model, index) => ({
        key: `import_${index}`,
        label: model,
        type: 'select' as const,
        full: true,
        value: guessed(model),
        options: [{ value: '', label: '不登记这个模型' }, ...capPool],
      })),
      {
        key: 'auto_route',
        label: '未配置主模型的能力自动补上',
        type: 'select',
        full: true,
        value: 'yes',
        options: [
          { value: 'yes', label: '是，登记后补齐' },
          { value: 'no', label: '否，只登记模型' },
        ],
      },
    ]
    ui.openDialog({
      title: `获取模型 · ${provider.name}`,
      subtitle: `上游返回 ${preview.upstream.length} 个模型，可新增 ${added.length} 个；已登记 ${known.length} 个不会重复创建。为每个模型确认能力族，无法归类的可设为不登记。${added.length > importable.length ? ` 本次先展示前 ${importable.length} 个。` : ''}`,
      wide: true,
      submitLabel: '登记选中模型',
      fields: importFields,
      onSubmit: async (values) => {
        const groups = new Map<string, string[]>()
        importable.forEach((model, index) => {
          const cap = String(values[`import_${index}`] ?? '')
          if (!cap) return
          groups.set(cap, [...(groups.get(cap) ?? []), model])
        })
        if (!groups.size) throw new Error('请至少为一个模型选择能力族')
        let created = 0
        let routeCount = 0
        for (const [cap, models] of groups) {
          const result = await modelApi.syncProviderModels(provider.code, {
            models,
            cap,
            auto_route: values.auto_route === 'yes',
          })
          created += result.created?.length ?? 0
          routeCount += result.routes?.length ?? 0
        }
        ui.toast(`已登记 ${created} 个模型${routeCount ? '，并补齐能力路由' : ''}`, 'ok')
        await reloadModels()
        modelTab.value = 'profiles'
        return true
      },
    })
  } catch (cause) {
    ui.toast(`获取模型失败：${errorText(cause)}`, 'bad')
  } finally {
    fetchingModels.value = ''
  }
}

function routeCandidates(code: string) {
  return profiles.value.filter((profile) => profile.capability === code && isProfileRoutable(profile))
}

async function toggleProfile(profile: ModelProfileRow) {
  if (!canManageModels.value || profileBusy.value) return
  const next = profile.status === '停用' ? '启用' : '停用'
  if (next === '停用') {
    const usedBy = keyCapabilities.value.find((cap) => cap.primaryId === profile.id)
    if (usedBy) {
      const ok = await ui.confirm(
        '停用主模型',
        `「${profile.model}」当前是「${usedBy.name}」的主模型，停用后该能力的路由会失效，后续任务可能直接失败。确定停用？`,
        true,
      )
      if (!ok) return
    }
  }
  profileBusy.value = profile.id
  try {
    await modelApi.updateProfile(profile.id, { status: next })
    ui.toast(`模型 ${profile.model} 已${next}`, 'ok')
    await reloadModels()
  } catch (cause) {
    ui.toast(`${next}失败：${errorText(cause)}`, 'bad')
  } finally {
    profileBusy.value = ''
  }
}

function openAdvancedModels() {
  emit('navigate', '/models/providers')
}

/** 指定默认模型前先读执行中任务数，明确「新任务生效、旧任务不受影响」。 */
async function assignRoute(cap: (typeof keyCapabilities.value)[number]) {
  if (!canManageModels.value) return
  const candidates = routeCandidates(cap.code)
  if (!candidates.length) {
    ui.toast(`「${cap.name}」还没有可用主模型：先登记同能力的模型并启用，且供应商要通过连通性验证`, 'bad')
    modelTab.value = 'profiles'
    return
  }
  let activeTasks = 0
  try {
    const impact = await modelApi.capabilityImpact(cap.code)
    activeTasks = impact.count ?? 0
  } catch {
    // 影响统计失败不阻断配置，路由写入仍由后端校验。
  }
  const fallbacks = [
    '自动降级 → 通知并保留任务',
    'L1 主 → L2 备 → 降档 720p → 挂起',
    '单模型 → 失败即挂起',
    '自动降级 → 挂起并通知',
  ]
  if (cap.routeFallback && cap.routeFallback !== '未配置' && !fallbacks.includes(cap.routeFallback)) {
    fallbacks.unshift(cap.routeFallback)
  }
  const current = candidates.find((profile) => profile.id === cap.primaryId) ?? candidates[0]
  ui.openDialog({
    title: `${cap.primary ? '调整' : '指定'}默认模型 · ${cap.name}`,
    subtitle: `当前${cap.primary ? `主模型为 ${cap.primary}` : '未指定主模型'}；保存后对新建任务生效${activeTasks ? `，执行中 ${activeTasks} 个任务按原快照完成，不受影响` : '，当前没有执行中任务'}。`,
    wide: true,
    submitLabel: '保存路由',
    fields: [
      {
        key: 'primary_id',
        label: '主模型',
        type: 'select',
        required: true,
        value: current.id,
        options: candidates.map((profile) => ({
          value: profile.id,
          label: `${profile.model} · ${profile.providerName}`,
        })),
      },
      {
        key: 'backup_id',
        label: '备选模型',
        type: 'select',
        value: '',
        options: [
          { value: '', label: '无备选（失败按降级策略处理）' },
          ...candidates.map((profile) => ({
            value: profile.id,
            label: `${profile.model} · ${profile.providerName}`,
          })),
        ],
        hint: '需要与主模型不同；没有合适备选可留空。',
      },
      {
        key: 'fallback',
        label: '降级策略',
        type: 'select',
        required: true,
        value: cap.routeFallback !== '未配置' ? cap.routeFallback : fallbacks[0],
        options: fallbacks.map((value) => ({ value, label: value })),
      },
      {
        key: 'reason',
        label: '变更原因',
        type: 'textarea',
        required: true,
        rows: 3,
        placeholder: '例如：新模型画质更稳，按验收样片切换；说明影响范围与回滚条件',
      },
    ],
    onSubmit: async (values) => {
      await modelApi.updateRoute(cap.code, {
        primary_id: String(values.primary_id ?? ''),
        backup_id: String(values.backup_id ?? ''),
        fallback: String(values.fallback ?? ''),
        reason: String(values.reason ?? '').trim(),
      })
      ui.toast(`「${cap.name}」默认模型已更新`, 'ok')
      await reloadModels()
      return true
    },
  })
}

function createProfile() {
  if (!providers.value.length) {
    ui.toast('请先登记供应商，再添加模型', 'bad')
    return
  }
  ui.openDialog({
    title: '自定义模型接入',
    subtitle: '选择供应商并填写与上游一致的模型标识；登记后可在默认模型分类中指定为主模型。',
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

/** 搜索框有内容时 Esc 只清空搜索并阻止冒泡，避免连设置浮层一起关掉。 */
function onSearchEscape(event: KeyboardEvent) {
  if (!query.value.trim()) return
  event.stopPropagation()
  query.value = ''
}

/** 方向键在分类之间移动焦点，符合菜单的键盘习惯。 */
function moveFocus(step: number) {
  const buttons = Array.from(navRef.value?.querySelectorAll<HTMLButtonElement>('button') ?? [])
  if (!buttons.length) return
  const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
  const next = index < 0 ? 0 : (index + step + buttons.length) % buttons.length
  buttons[next].focus()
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
  height: 100%;
  min-height: 0;
  max-height: none;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  overflow: hidden;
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

/* 模型配置：按「供应商 → 模型 → 默认路由」三步组织，避免把三类信息堆在同一屏。 */
.model-workbench {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.model-topbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

.model-tabs {
  display: grid;
  flex: 1;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  min-width: 0;
  padding: 4px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
}

.model-tab {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-m);
  background: transparent;
  color: var(--ds-text-muted);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.model-tab:hover {
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
}

.model-tab.is-active {
  border-color: var(--ds-border-strong);
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.model-tab:focus-visible {
  outline: none;
  box-shadow: inset 0 0 0 1px var(--ds-interactive);
}

.model-tab-ico {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
}

.model-tab.is-active .model-tab-ico {
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.model-tab-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.model-tab-copy b {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 640;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-tab-copy small {
  overflow: hidden;
  font-size: 10.5px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-tab.is-active .model-tab-copy small {
  color: var(--ds-text-secondary);
}

.model-top-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: none;
}

.icon-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  padding: 0;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.icon-btn:hover:not(:disabled) {
  border-color: var(--ds-interactive-line);
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.icon-btn:disabled {
  opacity: 0.55;
  cursor: default;
}

.icon-btn:focus-visible {
  outline: none;
  border-color: var(--ds-interactive);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.model-pane-wrap {
  min-width: 0;
}

.model-pane {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.pane-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.pane-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.pane-title b {
  font-size: 12.5px;
  font-weight: 640;
  color: var(--ds-text-primary);
}

.pane-title span {
  font-size: 11px;
  color: var(--ds-text-muted);
}

.pane-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

/* 模型分类筛选：从供应商模块迁入模型管理，计数口径改为模型数量。 */
.model-categories {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.model-filter-note {
  margin-left: auto;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.model-category {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 30px;
  padding: 0 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-1);
  color: var(--ds-text-secondary);
  font-family: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.model-category span {
  min-width: 16px;
  padding: 1px 5px;
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  color: var(--ds-text-muted);
  font-size: 10px;
  text-align: center;
}

.model-category:hover {
  border-color: var(--ds-border-strong);
  color: var(--ds-text-primary);
}

.model-category.is-active {
  border-color: var(--ds-interactive-line);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.model-category.is-active span {
  background: var(--ds-interactive);
  color: var(--ds-bg-deep);
}

.model-category:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.provider-notice {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 10px 12px;
  border: 1px solid var(--ds-ok-soft);
  border-radius: var(--radius-m);
  background: var(--ds-ok-soft);
  color: var(--ds-ok);
  font-size: 11.5px;
  line-height: 1.55;
}

.provider-notice > svg {
  flex: none;
  margin-top: 1px;
}

.provider-notice-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.provider-notice-copy b {
  font-size: 12px;
  font-weight: 650;
}

.provider-notice-copy p {
  margin: 0;
  color: var(--ds-text-secondary);
}

.provider-notice .inline-link {
  color: var(--ds-ok);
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
  margin-bottom: 0;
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

/* 供应商卡片：身份、健康状态、端点与动作都在一张卡内闭环。 */
.provider-card {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
  overflow: hidden;
}

.provider-head {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px 12px;
}

.provider-logo {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex: none;
  border: 1px solid var(--ds-interactive-line);
  border-radius: var(--radius-m);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
  font-size: 16px;
  font-weight: 700;
  text-transform: uppercase;
}

.provider-title {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  flex: 1;
}

.provider-name-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.provider-name-line b {
  overflow: hidden;
  font-size: 14px;
  font-weight: 650;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.provider-title p {
  overflow: hidden;
  margin: 0;
  font-size: 11px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.health-dot {
  width: 5px;
  height: 5px;
  flex: none;
  border-radius: 50%;
  background: currentColor;
}

.provider-switch {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
  font-size: 11px;
  color: var(--ds-text-muted);
}

.provider-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  margin: 0 16px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-border);
  overflow: hidden;
}

.provider-meta > div {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  padding: 8px 10px;
  background: var(--ds-surface-1);
}

.provider-meta > div.is-wide {
  grid-column: span 2;
}

.provider-meta dt {
  font-size: 10px;
  color: var(--ds-text-muted);
}

.provider-meta dd {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  margin: 0;
  overflow: hidden;
  font-size: 11.5px;
  color: var(--ds-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inline-link {
  flex: none;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ds-interactive);
  font-family: inherit;
  font-size: 11px;
  cursor: pointer;
}

.inline-link:hover {
  color: var(--ds-interactive-hover);
  text-decoration: underline;
}

.provider-config-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 0 6px;
  border-radius: var(--radius-s);
}

.config-caret {
  transition: transform var(--motion-fast) var(--ease-out);
}

.provider-config-toggle[aria-expanded='true'] .config-caret {
  transform: rotate(90deg);
}

.provider-config-toggle:hover {
  background: var(--ds-surface-3);
  text-decoration: none;
}

.provider-config-toggle:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.provider-alert,
.provider-feedback {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 8px 16px 0;
  padding: 7px 9px;
  border-radius: var(--radius-s);
  font-size: 11.5px;
  line-height: 1.55;
}

.provider-alert {
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}

.provider-feedback.is-ok {
  background: var(--ds-ok-soft);
  color: var(--ds-ok);
}

.provider-feedback.is-bad {
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}

.provider-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 16px 12px;
}

.provider-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.provider-pending {
  flex: none;
  font-size: 10.5px;
  color: var(--ds-warn);
}

.model-footnote {
  margin: 0;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

/* 模型档案：一行一个模型，状态开关与路由候选保持同一份数据。 */
.model-groups {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.model-provider-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.model-group-head {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 2px 2px 0;
}

.model-group-title {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  flex: 1;
}

.model-group-title b {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-group-title small {
  overflow: hidden;
  font-size: 10.5px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-group-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: none;
}

.model-list {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
  overflow: hidden;
}

.model-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  padding: 9px 12px;
  border-top: 1px solid var(--ds-border);
}

.model-row:first-child {
  border-top: 0;
}

.model-row-ico {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: none;
  border-radius: var(--radius-s);
  background: var(--ds-surface-3);
  color: var(--ds-text-secondary);
}

.model-row-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.model-row-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.model-row-title b {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 620;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-cap {
  flex: none;
  padding: 1px 6px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  color: var(--ds-text-muted);
  font-size: 10px;
}

.model-default {
  flex: none;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
  font-size: 10px;
  font-weight: 600;
}

.model-row-main p {
  margin: 0;
  overflow: hidden;
  font-size: 10.5px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-row-side {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

/* 关键能力路由：两列卡片，主模型与降级策略一眼可见。 */
.route-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.route-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
}

.route-card.is-set {
  border-color: var(--ds-border-strong);
}

.route-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  min-width: 0;
}

.route-ico {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  border-radius: var(--radius-s);
  background: var(--ds-surface-3);
  color: var(--ds-text-secondary);
}

.route-card.is-set .route-ico {
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.route-title {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  flex: 1;
}

.route-title b {
  font-size: 12.5px;
  font-weight: 640;
  color: var(--ds-text-primary);
}

.route-title small {
  overflow: hidden;
  font-size: 10px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.route-model {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
  padding: 7px 8px;
  border-radius: var(--radius-s);
  background: var(--ds-surface-1);
}

.route-model > span {
  flex: none;
  font-size: 10px;
  color: var(--ds-text-muted);
}

.route-model strong {
  min-width: 0;
  overflow: hidden;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ds-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.route-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--ds-text-muted);
  font-size: 10px;
}

.route-foot > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.route-readonly {
  flex: none;
}

.model-empty {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 18px 16px;
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
}

.empty-ico {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  margin-bottom: 2px;
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-muted);
}

.model-empty.is-compact {
  padding: 14px 16px;
}

.model-empty.is-compact .empty-ico {
  width: 28px;
  height: 28px;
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

.empty-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
}

.settings-scroll {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 12px 24px 8px;
  overflow: auto;
  scrollbar-gutter: stable;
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
    height: 100%;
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

  /* 小屏浮层必须固定外框、内部滚动，否则整层会顶出视口。 */
  .settings-shell .settings-foot {
    position: sticky;
    bottom: 0;
  }

  .settings-shell .settings-main {
    min-height: 0;
  }

  .settings-shell .settings-scroll {
    overflow-y: auto;
  }

  .model-tab {
    padding: 7px 8px;
  }

  .model-tab-copy small {
    display: none;
  }
}

@media (max-width: 640px) {
  .model-top-actions .text-btn {
    display: none;
  }

  /* 三栏在手机上先保留标签文字，图标让位，避免标题被截成「供应…」。 */
  .model-tab {
    justify-content: center;
    padding: 9px 6px;
  }

  .model-tab-ico {
    display: none;
  }

  .model-tab-copy {
    align-items: center;
    text-align: center;
  }

  .provider-head {
    padding: 12px 12px 10px;
  }

  .provider-meta {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    margin: 0 12px;
  }

  .provider-meta > div.is-wide {
    grid-column: span 2;
  }

  .provider-foot {
    flex-wrap: wrap;
    padding: 10px 12px 12px;
  }

  .pane-toolbar {
    flex-wrap: wrap;
    align-items: flex-start;
  }

  .route-grid {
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
