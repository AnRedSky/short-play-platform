<template>
  <section class="setting-section" aria-label="个人资料">
    <div class="profile-hero">
      <span class="profile-avatar" aria-hidden="true">{{ session.identity?.avatar || displayName.slice(0, 1) }}</span>
      <div class="profile-text">
        <div class="profile-name-line">
          <h3>{{ displayName }}</h3>
          <span class="online-dot" aria-hidden="true" /><span class="online-text">已登录</span>
        </div>
        <p>{{ session.identity?.dept || '未分配部门' }}</p>
      </div>
    </div>

    <p class="group-title">基础信息</p>
    <form class="edit-card" novalidate @submit.prevent="saveProfile">
      <div class="form-grid">
        <label class="form-field">
          <span class="form-label">姓名</span>
          <input
            v-model="profileForm.fullName"
            class="form-input"
            type="text"
            maxlength="200"
            autocomplete="name"
            placeholder="用于组织内识别"
            :aria-invalid="Boolean(profileError)"
          />
          <span class="form-hint">姓名会出现在成员列表与任务留痕中，最多 200 个字符。</span>
        </label>
        <label class="form-field">
          <span class="form-label">昵称</span>
          <input
            v-model="profileForm.nickname"
            class="form-input"
            type="text"
            maxlength="60"
            autocomplete="nickname"
            placeholder="留空则显示姓名"
            :aria-invalid="Boolean(profileError)"
          />
          <span class="form-hint">昵称只影响界面展示，不改变账号与审计主体。</span>
        </label>
      </div>
      <p v-if="profileError" class="form-note is-bad" role="alert">{{ profileError }}</p>
      <div class="form-actions">
        <span class="form-hint">账号 {{ session.identity?.email || '—' }} 不可在此修改。</span>
        <div class="action-group">
          <AppButton variant="secondary" size="sm" :disabled="profileSaving || !profileDirty" @click="resetProfile">
            撤销改动
          </AppButton>
          <AppButton variant="primary" size="sm" icon="check" :loading="profileSaving" :disabled="!profileDirty" @click="saveProfile">
            保存资料
          </AppButton>
        </div>
      </div>
    </form>

    <p class="group-title">只读身份</p>
    <div class="rows">
      <div class="row">
        <div class="row-main">
          <div class="row-label">账号</div>
          <p class="row-desc">登录与审计使用的唯一标识，由管理员在「组织与权限」中创建。</p>
        </div>
        <div class="row-value is-strong">
          <span class="mono">{{ session.identity?.email || '—' }}</span>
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

    <p class="group-title">修改密码</p>
    <form class="edit-card" novalidate @submit.prevent="changePassword">
      <div class="form-grid">
        <label class="form-field is-wide">
          <span class="form-label">当前密码</span>
          <input
            v-model="passwordForm.current"
            class="form-input"
            type="password"
            maxlength="256"
            autocomplete="current-password"
            placeholder="输入当前登录密码"
            :aria-invalid="Boolean(passwordError)"
          />
        </label>
        <label class="form-field">
          <span class="form-label">新密码</span>
          <input
            v-model="passwordForm.next"
            class="form-input"
            type="password"
            maxlength="256"
            autocomplete="new-password"
            :placeholder="`至少 ${session.passwordMinLength} 个字符`"
            :aria-invalid="Boolean(passwordError)"
          />
        </label>
        <label class="form-field">
          <span class="form-label">确认新密码</span>
          <input
            v-model="passwordForm.confirm"
            class="form-input"
            type="password"
            maxlength="256"
            autocomplete="new-password"
            placeholder="再次输入新密码"
            :aria-invalid="Boolean(passwordError)"
          />
        </label>
      </div>
      <p class="form-hint">
        修改成功后，本机保持登录，其他设备将无法继续续期；新密码至少 {{ session.passwordMinLength }} 个字符。
      </p>
      <p v-if="passwordError" class="form-note is-bad" role="alert">{{ passwordError }}</p>
      <p v-else-if="passwordSaved" class="form-note is-ok" role="status">密码已更新，其他设备将无法继续续期。</p>
      <div class="form-actions is-end">
        <AppButton variant="primary" size="sm" icon="lock" :loading="passwordSaving" @click="changePassword">
          更新密码
        </AppButton>
      </div>
    </form>
  </section>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import AppButton from '../ds/AppButton.vue'
import { validatePasswordDraft, validateProfileDraft } from './accountValidation'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'

const session = useSessionStore()
const ui = useUiStore()

const profileForm = reactive({
  fullName: session.identity?.fullName ?? '',
  nickname: session.identity?.nickname ?? '',
})
const profileSaving = ref(false)
const profileError = ref('')

const passwordForm = reactive({ current: '', next: '', confirm: '' })
const passwordSaving = ref(false)
const passwordError = ref('')
const passwordSaved = ref(false)

const displayName = computed(() => session.identity?.nickname || session.identity?.fullName || '未登录')
const profileDirty = computed(
  () =>
    profileForm.fullName.trim() !== (session.identity?.fullName ?? '') ||
    profileForm.nickname.trim() !== (session.identity?.nickname ?? ''),
)

watch(
  () => [session.identity?.fullName, session.identity?.nickname],
  () => resetProfile(),
)

function resetProfile() {
  profileForm.fullName = session.identity?.fullName ?? ''
  profileForm.nickname = session.identity?.nickname ?? ''
  profileError.value = ''
}

async function saveProfile() {
  if (profileSaving.value) return
  profileError.value = validateProfileDraft(profileForm)
  if (profileError.value) return
  const fullName = profileForm.fullName.trim()
  const nickname = profileForm.nickname.trim()
  if (!profileDirty.value) {
    ui.toast('资料没有变化', 'info')
    return
  }
  profileSaving.value = true
  try {
    const patch: { full_name?: string; nickname?: string } = {}
    if (fullName !== (session.identity?.fullName ?? '')) patch.full_name = fullName
    if (nickname !== (session.identity?.nickname ?? '')) patch.nickname = nickname
    await session.updateProfile(patch)
    ui.toast('个人资料已保存', 'ok')
  } catch (cause) {
    profileError.value = cause instanceof Error && cause.message ? cause.message : '保存失败，请稍后重试'
  } finally {
    profileSaving.value = false
  }
}

async function changePassword() {
  if (passwordSaving.value) return
  passwordError.value = validatePasswordDraft(passwordForm, session.passwordMinLength)
  passwordSaved.value = false
  if (passwordError.value) return
  passwordSaving.value = true
  try {
    await session.changePassword({
      current_password: passwordForm.current,
      new_password: passwordForm.next,
    })
    passwordForm.current = ''
    passwordForm.next = ''
    passwordForm.confirm = ''
    passwordSaved.value = true
    ui.toast('密码已更新，其他设备将无法继续续期', 'ok')
  } catch (cause) {
    passwordError.value = cause instanceof Error && cause.message ? cause.message : '密码更新失败，请稍后重试'
  } finally {
    passwordSaving.value = false
  }
}

async function copyAccount() {
  const account = session.identity?.email
  if (!account) return
  try {
    await navigator.clipboard.writeText(account)
    ui.toast('账号已复制', 'ok')
  } catch {
    ui.toast('复制失败，请手动选择账号文本', 'bad')
  }
}
</script>

<style scoped>
.group-title {
  margin: 8px 0 0;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.14em;
  color: var(--ds-text-muted);
}

.group-title:first-child {
  margin-top: 0;
}

.profile-hero {  display: flex;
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

.edit-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-2);
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 16px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.form-field.is-wide {
  grid-column: 1 / -1;
}

.form-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ds-text-secondary);
}

.form-input {
  width: 100%;
  height: var(--control-md);
  padding: 0 10px;
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-s);
  background: var(--ds-surface-1);
  color: var(--ds-text-primary);
  font-size: var(--text-sm);
}

.form-input::placeholder {
  color: var(--ds-text-disabled);
}

.form-input:focus-visible {
  outline: 2px solid var(--ds-interactive);
  outline-offset: 1px;
  border-color: var(--ds-interactive);
}

.form-input[aria-invalid="true"] {
  border-color: var(--ds-danger);
  background: var(--ds-danger-soft);
}

.form-hint {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.form-note {
  margin: 0;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  font-size: 12px;
  line-height: 1.6;
}

.form-note.is-bad {
  border-color: color-mix(in srgb, var(--ds-danger) 40%, transparent);
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}

.form-note.is-ok {
  border-color: color-mix(in srgb, var(--ds-ok) 40%, transparent);
  background: var(--ds-ok-soft);
  color: var(--ds-ok);
}

.form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.form-actions.is-end {
  justify-content: flex-end;
}

.action-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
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

@media (max-width: 720px) {
  .form-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .form-field.is-wide {
    grid-column: auto;
  }

  .row {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }

  .row-value {
    text-align: left;
  }
}
</style>
