<template>
  <div>
    <div v-if="ui.dialog?.open" class="modal-backdrop" @click.self="ui.closeDialog()">
      <form
        ref="dialogRef"
        class="modal"
        :class="{ wide: ui.dialog.wide }"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="dialogTitleId"
        @submit.prevent="submit"
      >
        <div class="modal-head">
          <div class="modal-heading">
            <h3 :id="dialogTitleId">{{ ui.dialog.title }}</h3>
            <p v-if="ui.dialog.subtitle">{{ ui.dialog.subtitle }}</p>
          </div>
          <button type="button" class="icon-btn modal-close" aria-label="关闭弹窗" @click="ui.closeDialog()">
            <AppIcon name="close" :size="18" />
          </button>
        </div>
        <div class="modal-body">
          <div class="form-grid">
            <div v-for="field in ui.dialog.fields || []" :key="field.key" class="field-wrap" :class="{ full: field.full || field.type === 'textarea' }">
              <label class="field-label" :for="`dlg-${field.key}`">{{ field.label }}<span v-if="field.required" class="text-bad">*</span></label>
              <!-- 必填与错误都要能被读屏拿到：星号和红框只对看得见的人有效。 -->
              <select
                v-if="field.type === 'select'"
                :id="`dlg-${field.key}`"
                v-model="values[field.key]"
                class="field"
                :aria-required="field.required ? 'true' : undefined"
                :aria-invalid="invalidKey === field.key"
                :aria-describedby="invalidKey === field.key ? formErrorId : undefined"
              >
                <option v-for="option in field.options || []" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
              <textarea
                v-else-if="field.type === 'textarea'"
                :id="`dlg-${field.key}`"
                v-model="values[field.key]"
                :rows="field.rows || 3"
                class="field"
                :placeholder="field.placeholder"
                :aria-required="field.required ? 'true' : undefined"
                :aria-invalid="invalidKey === field.key"
                :aria-describedby="invalidKey === field.key ? formErrorId : undefined"
              ></textarea>
              <input v-else-if="field.type === 'checkbox'" :id="`dlg-${field.key}`" v-model="values[field.key]" type="checkbox" :aria-required="field.required ? 'true' : undefined" />
              <input
                v-else-if="field.type === 'file'"
                :id="`dlg-${field.key}`"
                type="file"
                class="field"
                :aria-required="field.required ? 'true' : undefined"
                :aria-invalid="invalidKey === field.key"
                :aria-describedby="invalidKey === field.key ? formErrorId : undefined"
                @change="onFileChange(field.key, $event)"
              />
              <input
                v-else
                :id="`dlg-${field.key}`"
                v-model="values[field.key]"
                :type="field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'"
                class="field"
                :placeholder="field.placeholder"
                :aria-required="field.required ? 'true' : undefined"
                :aria-invalid="invalidKey === field.key"
                :aria-describedby="invalidKey === field.key ? formErrorId : undefined"
              />
              <small v-if="field.hint" class="field-hint">{{ field.hint }}</small>
            </div>
          </div>
          <p v-if="error" :id="formErrorId" class="form-error text-bad" role="alert">{{ error }}</p>
        </div>
        <div class="modal-foot">
          <span class="modal-hint">按 Esc 取消</span>
          <button type="button" class="btn" @click="ui.closeDialog()">取消</button>
          <button type="submit" class="btn" :class="ui.dialog.danger ? 'danger' : 'primary'" :disabled="submitting">{{ submitting ? '提交中…' : ui.dialog.submitLabel || '确认提交' }}</button>
        </div>
      </form>
    </div>

    <div v-if="ui.confirmState?.open" class="modal-backdrop" @click.self="ui.settleConfirm(false)">
      <div class="modal confirm-modal" role="alertdialog" aria-modal="true" :aria-labelledby="confirmTitleId" :aria-describedby="confirmDescId">
        <div class="confirm-head">
          <span class="confirm-icon" :class="{ danger: ui.confirmState.danger }" aria-hidden="true">
            <AppIcon :name="ui.confirmState.danger ? 'warning' : 'check'" :size="20" />
          </span>
          <div>
            <h3 :id="confirmTitleId">{{ ui.confirmState.title }}</h3>
            <p :id="confirmDescId">{{ ui.confirmState.message }}</p>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn" @click="ui.settleConfirm(false)">取消</button>
          <button class="btn" :class="ui.confirmState.danger ? 'danger' : 'primary'" @click="ui.settleConfirm(true)">确认</button>
        </div>
      </div>
    </div>

    <div class="toast-root" aria-live="polite">
      <div v-for="toast in ui.toasts" :key="toast.id" class="toast" :class="{ bad: toast.tone === 'bad' }">{{ toast.text }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, reactive, ref, useId, watch } from 'vue'
import { describeError } from '../../api/errors'
import AppIcon from '../ds/AppIcon.vue'
import { useUiStore } from '../../stores/ui'

const ui = useUiStore()
const dialogRef = ref<HTMLFormElement | null>(null)
const dialogTitleId = `dialog-title-${useId()}`
const confirmTitleId = `confirm-title-${useId()}`
const confirmDescId = `confirm-desc-${useId()}`
const formErrorId = `dialog-error-${useId()}`
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- 动态表单字段值类型由 DialogField 决定
const values = reactive<Record<string, any>>({})
const error = ref('')
const invalidKey = ref('')
const submitting = ref(false)
let previousFocus: HTMLElement | null = null
let previousBodyOverflow = ''
let ownsScrollLock = false

function onFileChange(key: string, event: Event) {
  const input = event.target as HTMLInputElement
  values[key] = input.files?.[0] ?? null
  if (invalidKey.value === key) invalidKey.value = ''
}

// 弹窗声明了 aria-modal，焦点就得真的留在里面：否则 Tab 会把焦点挪到遮罩下看不见的页面元素上。
function focusables(container: HTMLElement): HTMLElement[] {
  const selector =
    'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
  return Array.from(container.querySelectorAll<HTMLElement>(selector)).filter(
    (el) => el.getClientRects().length > 0,
  )
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape' && event.key !== 'Tab') return
  if (event.key === 'Escape') {
    event.preventDefault()
    if (ui.confirmState?.open) {
      ui.settleConfirm(false)
      return
    }
    if (ui.dialog?.open) ui.closeDialog()
    return
  }
  const container = document.querySelector<HTMLElement>('[role="alertdialog"], .modal')
  if (!container) return
  const items = focusables(container)
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  const active = document.activeElement as HTMLElement | null
  if (!active || !container.contains(active)) {
    event.preventDefault()
    first.focus()
    return
  }
  if (!event.shiftKey && active === last) {
    event.preventDefault()
    first.focus()
    return
  }
  if (event.shiftKey && active === first) {
    event.preventDefault()
    last.focus()
  }
}

function release() {
  window.removeEventListener('keydown', onKeydown)
  if (ownsScrollLock) {
    document.body.style.overflow = previousBodyOverflow
    ownsScrollLock = false
  }
  if (previousFocus?.isConnected) previousFocus.focus()
  previousFocus = null
}

watch(
  () => Boolean(ui.dialog?.open || ui.confirmState?.open),
  async (open) => {
    if (open) {
      if (!ownsScrollLock) {
        previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
        previousBodyOverflow = document.body.style.overflow
        document.body.style.overflow = 'hidden'
        ownsScrollLock = true
      }
      window.removeEventListener('keydown', onKeydown)
      window.addEventListener('keydown', onKeydown)
      await nextTick()
      if (ui.confirmState?.open) {
        document.querySelector<HTMLElement>('[role="alertdialog"] .btn.primary, [role="alertdialog"] .btn.danger, [role="alertdialog"] .btn')?.focus()
      } else {
        dialogRef.value?.querySelector<HTMLElement>('input:not([type="checkbox"]), select, textarea, input[type="checkbox"]')?.focus()
      }
      return
    }
    release()
  },
  { immediate: true },
)

onBeforeUnmount(release)

// 二级确认叠在弹窗上时，焦点要跟着进到确认框，否则键盘用户还在下面那层按。
watch(
  () => Boolean(ui.confirmState?.open),
  async (open) => {
    if (!open) return
    await nextTick()
    document
      .querySelector<HTMLElement>('[role="alertdialog"] .btn.danger, [role="alertdialog"] .btn.primary, [role="alertdialog"] .btn')
      ?.focus()
  },
)

watch(
  () => ui.dialog,
  async (dialog) => {
    error.value = ''
    invalidKey.value = ''
    for (const key of Object.keys(values)) delete values[key]
    if (!dialog) return
    for (const field of dialog.fields || []) {
      values[field.key] = field.value ?? (field.type === 'checkbox' ? false : field.type === 'select' ? field.options?.[0]?.value ?? '' : '')
    }
    Object.assign(values, dialog.values ?? {})
  },
  { deep: true },
)

async function submit() {
  if (!ui.dialog) return
  for (const field of ui.dialog.fields || []) {
    if (field.type === 'file') {
      if (field.required && !(values[field.key] instanceof File)) {
        invalidKey.value = field.key
        error.value = `「${field.label}」为必填项`
        await nextTick()
        document.getElementById(`dlg-${field.key}`)?.focus()
        return
      }
      continue
    }
    if (field.required && !String(values[field.key] ?? '').trim()) {
      invalidKey.value = field.key
      error.value = `「${field.label}」为必填项`
      await nextTick()
      document.getElementById(`dlg-${field.key}`)?.focus()
      return
    }
  }
  invalidKey.value = ''
  submitting.value = true
  error.value = ''
  try {
    const outcome = await ui.dialog.onSubmit?.(values)
    // 提交方返回 false：说明它在内部又问了人、结果被取消，这次不关闭也不重来。
    if (outcome === false) return
    ui.closeDialog()
  } catch (err) {
    error.value = describeError(err)
  } finally {
    submitting.value = false
    await nextTick()
    // 二级确认被取消、或提交后焦点落空时，把焦点交还弹窗内的提交按钮。
    const active = document.activeElement as HTMLElement | null
    if (ui.dialog?.open && (!active || !dialogRef.value?.contains(active))) {
      dialogRef.value?.querySelector<HTMLElement>('button[type="submit"]')?.focus()
    }
  }
}
</script>

<style scoped>
.modal-body { overflow-y: auto; overflow-x: hidden; min-height: 0; }

.modal-heading {
  min-width: 0;
}

.modal-close {
  flex: none;
  margin: -4px -4px 0 0;
}

.modal-hint {
  margin-right: auto;
  align-self: center;
  font-size: 11px;
  line-height: 1.4;
  color: var(--ds-text-muted);
}

.confirm-modal {
  width: min(480px, 100%);
}

.confirm-head {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: var(--space-1) 0 var(--space-2);
}

.confirm-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 12px;
  background: var(--ds-info-soft);
  color: var(--ds-info);
}

.confirm-icon.danger {
  background: var(--ds-danger-soft);
  color: var(--ds-danger);
}

.confirm-head h3 {
  margin: 0;
  font-size: 16px;
  font-weight: 650;
  line-height: 1.4;
  color: var(--ds-text-primary);
}

.confirm-head p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ds-text-secondary);
}
</style>
