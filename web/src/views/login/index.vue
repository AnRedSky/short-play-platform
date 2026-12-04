<template>
  <div class="login-shell">
    <section class="login-brand" aria-label="产品介绍">
      <div class="brand-grid" aria-hidden="true"></div>
      <header class="brand-head">
        <span class="brand-mark" aria-hidden="true">短</span>
        <span class="brand-word">
          <strong>短剧智能生产</strong>
          <small>创作与交付平台</small>
        </span>
      </header>

      <div class="brand-copy">
        <p class="brand-kicker">制片工作台</p>
        <h1>从一句话，<br />到一个可交付的短剧。</h1>
        <p class="brand-desc">
          剧本、分镜、配音、成片与交付在同一条生产线上完成；每一步都有依据、有人确认、可回溯。
        </p>

        <ul class="brand-points">
          <li v-for="point in points" :key="point.title">
            <span class="point-icon"><AppIcon :name="point.icon" :size="18" /></span>
            <span>
              <b>{{ point.title }}</b>
              <small>{{ point.desc }}</small>
            </span>
          </li>
        </ul>
      </div>

      <footer class="brand-foot">
        <span class="foot-dot" aria-hidden="true" />
        私有化部署 · 数据不出域 · 全流程留痕
      </footer>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <header class="login-head">
          <span class="login-kicker">身份验证</span>
          <h2 class="login-title">登录工作台</h2>
          <p class="login-desc">使用企业账号登录；首次部署请先由管理员完成初始化。</p>
        </header>

        <form class="login-form" @submit.prevent="submit">
          <label class="login-field">
            <span class="login-label">账号</span>
            <input
              v-model.trim="email"
              class="input"
              type="text"
              autocomplete="username"
              placeholder="邮箱或工号"
              :disabled="session.loading"
              required
            />
          </label>

          <label class="login-field">
            <span class="login-label">口令</span>
            <span class="password-wrap">
              <input
                v-model="password"
                class="input"
                :type="showPassword ? 'text' : 'password'"
                autocomplete="current-password"
                placeholder="请输入登录口令"
                :disabled="session.loading"
                required
              />
              <button
                type="button"
                class="password-toggle"
                :class="{ 'is-on': showPassword }"
                :aria-label="showPassword ? '隐藏口令' : '显示口令'"
                :aria-pressed="showPassword"
                @click="showPassword = !showPassword"
              >
                <AppIcon name="eye" :size="17" />
              </button>
            </span>
          </label>

          <p v-if="message" class="login-error" role="alert">{{ message }}</p>

          <button class="btn primary login-submit" type="submit" :disabled="session.loading">
            <span v-if="session.loading" class="login-spinner" aria-hidden="true" />
            {{ session.loading ? '正在登录…' : '登录' }}
          </button>
        </form>

        <p class="login-hint">
          账号可用邮箱或工号，由管理员在「组织与权限」中创建；口令错误会在此处提示，不会跳回空白页。
        </p>
        <RouterLink class="login-alt" to="/model-tags">不登录，先整理模型标签</RouterLink>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppIcon from '../../components/ds/AppIcon.vue'
import type { IconName } from '../../components/ds/icons'
import { useSessionStore } from '../../stores/session'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const email = ref('')
const password = ref('')
const showPassword = ref(false)
const failed = ref('')
const message = computed(() => failed.value || session.error)

const points: Array<{ icon: IconName; title: string; desc: string }> = [
  { icon: 'script', title: '剧本与分镜同源', desc: '一句灵感拆解成分集、场次与镜头，改动向下游同步。' },
  { icon: 'video', title: '生成任务可追踪', desc: '模型、参数与用量逐次记录，失败可重试、结果可对比。' },
  { icon: 'deliver', title: '交付口径统一', desc: '版本、质检与导出清单对齐，谁改了什么一目了然。' },
]

async function submit() {
  failed.value = ''
  try {
    await session.loginWithPassword(email.value, password.value)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/home'
    await router.replace(target)
  } catch {
    failed.value = session.error || '登录失败'
  }
}
</script>

<style scoped>
.login-shell {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(420px, 0.85fr);
  min-height: 100vh;
  background: var(--ds-bg);
}

/* ---------- 左侧品牌区：深色底 + 细网格，不依赖图片 ---------- */
.login-brand {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: var(--space-5);
  padding: 40px 48px 32px;
  overflow: hidden;
  isolation: isolate;
  border-right: 1px solid var(--ds-border);
  background:
    radial-gradient(720px 420px at 18% 8%, rgba(240, 163, 94, 0.14), transparent 62%),
    radial-gradient(560px 420px at 100% 100%, rgba(120, 150, 255, 0.08), transparent 60%),
    linear-gradient(160deg, #10141b, #0a0d12 62%);
}

.brand-grid {
  position: absolute;
  inset: 0;
  z-index: -1;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.028) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.028) 1px, transparent 1px);
  background-size: 64px 64px;
  mask-image: radial-gradient(80% 70% at 30% 40%, #000 30%, transparent 100%);
}

.brand-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: linear-gradient(145deg, #f4b46c, #d9773a);
  color: #1b1206;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.04em;
}

.brand-word strong {
  display: block;
  font-size: 14px;
  font-weight: 650;
  letter-spacing: 0.02em;
  color: var(--ds-text-primary);
}

.brand-word small {
  display: block;
  margin-top: 2px;
  font-size: 10.5px;
  letter-spacing: 0.12em;
  color: var(--ds-text-muted);
}

.brand-copy {
  max-width: 560px;
}

.brand-kicker {
  margin: 0 0 var(--space-2);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.14em;
  color: var(--ds-interactive);
}

.brand-copy h1 {
  margin: 0;
  font-size: clamp(30px, 3vw, 42px);
  font-weight: 700;
  line-height: 1.24;
  letter-spacing: -0.02em;
  color: #f6f8fb;
}

.brand-desc {
  margin: var(--space-2) 0 0;
  max-width: 44ch;
  font-size: 13.5px;
  line-height: 1.8;
  color: var(--ds-text-secondary);
}

.brand-points {
  display: grid;
  gap: var(--space-2);
  margin: var(--space-5) 0 0;
  padding: 0;
  list-style: none;
}

.brand-points li {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
}

.point-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex: none;
  border-radius: 10px;
  border: 1px solid var(--ds-border);
  background: var(--ds-surface-2);
  color: var(--ds-interactive);
}

.brand-points b {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--ds-text-primary);
}

.brand-points small {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.brand-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  letter-spacing: 0.04em;
  color: var(--ds-text-muted);
}

.foot-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ds-ok);
}

/* ---------- 右侧表单区 ---------- */
.login-panel {
  display: grid;
  place-items: center;
  padding: 40px 32px;
  background: var(--ds-bg);
}

.login-card {
  width: 100%;
  max-width: 380px;
}

.login-kicker {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.14em;
  color: var(--ds-text-muted);
}

.login-title {
  margin: 8px 0 6px;
  font-size: 24px;
  font-weight: 680;
  letter-spacing: -0.02em;
  color: var(--ds-text-primary);
}

.login-desc {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ds-text-muted);
}

.login-form {
  display: grid;
  gap: var(--space-2);
  margin: var(--space-4) 0 var(--space-3);
}

.login-field {
  display: grid;
  gap: 6px;
}

.login-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ds-text-secondary);
}

.input {
  width: 100%;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
  font-size: 13.5px;
  outline: none;
  transition:
    border-color var(--motion-fast) var(--ease-out),
    box-shadow var(--motion-fast) var(--ease-out),
    background var(--motion-fast) var(--ease-out);
}

.input::placeholder {
  color: var(--ds-text-disabled);
}

.input:hover {
  border-color: #7a8492;
}

.input:focus {
  border-color: var(--ds-interactive);
  background: var(--ds-surface-3);
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.password-wrap {
  position: relative;
  display: block;
}

.password-wrap .input {
  padding-right: 44px;
}

.password-toggle {
  position: absolute;
  top: 50%;
  right: 4px;
  transform: translateY(-50%);
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: var(--radius-s);
  background: transparent;
  color: var(--ds-text-secondary);
  cursor: pointer;
}

.password-toggle:hover {
  background: var(--ds-surface-1);
  color: var(--ds-text-primary);
}

.password-toggle.is-on {
  color: var(--ds-interactive);
}

.login-error {
  margin: 0;
  padding: 10px 12px;
  border: 1px solid color-mix(in srgb, var(--ds-danger) 42%, transparent);
  border-radius: var(--radius-m);
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
  font-size: 12.5px;
  line-height: 1.6;
}

.login-submit {
  height: 40px;
  margin-top: 4px;
  font-size: 13.5px;
}

.login-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: login-spin 700ms linear infinite;
}

@keyframes login-spin {
  to {
    transform: rotate(360deg);
  }
}

.login-hint {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.75;
  color: var(--ds-text-muted);
}

.login-alt {
  display: inline-flex;
  margin-top: var(--space-3);
  padding: 3px 0;
  color: var(--ds-interactive);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  text-underline-offset: 3px;
}

.login-alt:hover {
  text-decoration: underline;
}

.login-alt:focus-visible {
  outline: none;
  border-radius: 2px;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

@media (max-width: 960px) {
  .login-shell {
    grid-template-columns: minmax(0, 1fr);
  }

  .login-brand {
    display: none;
  }

  .login-panel {
    padding: 32px 24px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .login-spinner {
    animation: none;
  }
}
</style>
