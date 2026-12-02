<template>
  <div class="login-shell">
    <section class="login-card">
      <header class="login-head">
        <span class="login-kicker">SIGN IN</span>
        <h1 class="login-title">登录短剧智能生产平台</h1>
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
            placeholder="admin@example.com"
            :disabled="session.loading"
            required
          />
        </label>
        <label class="login-field">
          <span class="login-label">口令</span>
          <input
            v-model="password"
            class="input"
            type="password"
            autocomplete="current-password"
            placeholder="请输入登录口令"
            :disabled="session.loading"
            required
          />
        </label>

        <p v-if="message" class="login-error">{{ message }}</p>

        <button class="btn primary login-submit" type="submit" :disabled="session.loading">
          {{ session.loading ? '正在登录…' : '登录' }}
        </button>
      </form>

      <p class="login-hint">账号可用邮箱或工号，由管理员在「组织与权限」中创建；口令错误会在此处提示，不会跳回空白页。</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSessionStore } from '../../stores/session'

const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const email = ref('')
const password = ref('')
const failed = ref('')
const message = computed(() => failed.value || session.error)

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
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: 24px;
  background: var(--bg-canvas, #0f1115);
}

.login-card {
  width: 100%;
  max-width: 400px;
  padding: 32px;
  border: 1px solid var(--border-subtle, #262b36);
  border-radius: 12px;
  background: var(--bg-surface, #161a22);
}

.login-kicker {
  font-size: 11px;
  letter-spacing: 0.14em;
  color: var(--text-muted, #8b94a7);
}

.login-title {
  margin: 8px 0 6px;
  font-size: 20px;
  color: var(--text-primary, #eef2f9);
}

.login-desc,
.login-hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--text-muted, #8b94a7);
}

.login-form {
  display: grid;
  gap: 16px;
  margin: 24px 0 16px;
}

.login-field {
  display: grid;
  gap: 6px;
}

.login-label {
  font-size: 12px;
  color: var(--text-muted, #8b94a7);
}

.login-error {
  margin: 0;
  font-size: 12px;
  color: var(--danger, #ff6b6b);
}

.login-submit {
  width: 100%;
  margin-top: 4px;
}
</style>
