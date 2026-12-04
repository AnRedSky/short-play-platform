<template>
  <Teleport to="body">
    <div class="modal-backdrop tag-editor-backdrop" @click.self="emit('close')">
      <div
        ref="dialogRef"
        class="modal tag-editor-modal"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        @keydown="onKeydown"
      >
        <div class="modal-head">
          <div class="modal-heading">
            <h3 :id="titleId">模型标签</h3>
            <p>{{ model.providerName }} · <span class="mono">{{ model.model }}</span></p>
          </div>
          <button type="button" class="icon-btn modal-close" aria-label="关闭标签编辑" @click="emit('close')">
            <AppIcon name="close" :size="18" />
          </button>
        </div>

        <div class="modal-body">
          <div class="tag-mode-tabs" role="tablist" aria-label="标签配置方式">
            <button
              type="button"
              role="tab"
              :aria-selected="mode === 'auto'"
              :class="{ 'is-active': mode === 'auto' }"
              @click="useAutoMode"
            >
              自动识别
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="mode === 'manual'"
              :class="{ 'is-active': mode === 'manual' }"
              @click="useManualMode"
            >
              手动配置
            </button>
          </div>

          <p class="tag-mode-hint">
            {{ mode === 'auto'
              ? '按模型能力与名称特征自动匹配分类；新增模型会立即得到标签，无需登录或保存。'
              : '为这个模型选择任意数量的标签；同一模型可以同时属于多个分类。' }}
          </p>

          <section class="tag-section" aria-label="可用标签">
            <div class="tag-section-head">
              <b>分类标签</b>
              <span>{{ activeTags.length }} 个已选择</span>
            </div>
            <div class="tag-choice-grid">
              <label
                v-for="tag in allTags"
                :key="tag.key"
                class="tag-choice"
                :class="[`is-${tag.tone}`, { 'is-selected': selected.includes(tag.key), 'is-disabled': mode === 'auto' }]"
              >
                <input
                  type="checkbox"
                  :checked="mode === 'auto' ? autoTags.includes(tag.key) : selected.includes(tag.key)"
                  :disabled="mode === 'auto'"
                  @change="toggleTag(tag.key)"
                />
                <span class="tag-dot" aria-hidden="true" />
                <span>{{ tag.label }}</span>
                <small v-if="!tag.builtin">自定义</small>
              </label>
            </div>
          </section>

          <section class="tag-section" aria-label="自定义标签">
            <div class="tag-section-head">
              <b>自定义标签</b>
              <span>最多 {{ CUSTOM_LABEL_MAX }} 个字</span>
            </div>
            <div class="tag-create">
              <input
                v-model="customLabel"
                class="field"
                type="text"
                maxlength="12"
                placeholder="例如 高并发、竖屏、成本优先"
                aria-label="新标签名称"
                @keydown.enter.prevent="addCustom"
              />
              <AppButton size="sm" variant="secondary" icon="plus" @click="addCustom">新增</AppButton>
            </div>

            <div v-if="customTags.length" class="custom-tag-list">
              <div v-for="tag in customTags" :key="tag.key" class="custom-tag-row">
                <template v-if="editingTag === tag.key">
                  <input
                    v-model="editingLabel"
                    class="field"
                    type="text"
                    maxlength="12"
                    :aria-label="`重命名标签 ${tag.label}`"
                    @keydown.enter.prevent="saveRename(tag.key)"
                    @keydown.esc="editingTag = ''"
                  />
                  <AppButton size="sm" variant="secondary" @click="saveRename(tag.key)">保存</AppButton>
                  <button type="button" class="inline-link" @click="editingTag = ''">取消</button>
                </template>
                <template v-else>
                  <span class="custom-tag-name">{{ tag.label }}</span>
                  <button type="button" class="inline-link" @click="startRename(tag)">重命名</button>
                  <button type="button" class="inline-link is-danger" @click="removeCustom(tag.key)">删除</button>
                </template>
              </div>
            </div>
            <p v-else class="tag-empty-hint">还没有自定义标签。新增后可在顶部筛选和任意模型上使用。</p>
          </section>

          <p v-if="error" class="tag-error" role="alert">{{ error }}</p>
        </div>

        <div class="modal-foot">
          <span class="modal-hint">标签保存在本机浏览器，未登录也可使用</span>
          <button type="button" class="btn" @click="emit('close')">取消</button>
          <button type="button" class="btn primary" @click="save">{{ mode === 'auto' ? '应用自动识别' : '保存标签' }}</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import AppButton from '../ds/AppButton.vue'
import AppIcon from '../ds/AppIcon.vue'
import { useUiStore } from '../../stores/ui'
import {
  autoTagsForModel,
  modelTagKey,
  useModelTagsStore,
  type ModelTagDefinition,
  type TagProfile,
  type TagProvider,
} from '../../stores/modelTags'

const props = defineProps<{ model: TagProfile; provider?: TagProvider }>()
const emit = defineEmits<{ close: [] }>()

const CUSTOM_LABEL_MAX = 12
const store = useModelTagsStore()
const ui = useUiStore()
const titleId = `tag-editor-${useId()}`
const dialogRef = ref<HTMLElement | null>(null)
const key = computed(() => modelTagKey(props.model))
const mode = ref<'auto' | 'manual'>(store.modeFor(key.value))
const selected = ref<string[]>(
  store.modeFor(key.value) === 'manual'
    ? [...(store.recordFor(key.value)?.tags || [])]
    : [...autoTagsForModel({ ...props.model, providerCapabilities: props.provider?.capabilityCodes || [] })],
)
const autoTags = computed(() =>
  autoTagsForModel({ ...props.model, providerCapabilities: props.provider?.capabilityCodes || [] }),
)
const allTags = computed(() => store.allTags)
const customTags = computed(() => store.customTags)
const activeTags = computed(() => (mode.value === 'auto' ? autoTags.value : selected.value))
const customLabel = ref('')
const editingTag = ref('')
const editingLabel = ref('')
const error = ref('')

let previousFocus: HTMLElement | null = null

function useAutoMode() {
  mode.value = 'auto'
  error.value = ''
}

function useManualMode() {
  if (mode.value === 'manual') return
  mode.value = 'manual'
  selected.value = [...autoTags.value]
}

function toggleTag(tagKey: string) {
  if (mode.value === 'auto') return
  selected.value = selected.value.includes(tagKey)
    ? selected.value.filter((item) => item !== tagKey)
    : [...selected.value, tagKey]
}

function addCustom() {
  error.value = ''
  try {
    const tag = store.addCustomTag(customLabel.value)
    customLabel.value = ''
    mode.value = 'manual'
    if (!selected.value.includes(tag.key)) selected.value = [...selected.value, tag.key]
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '新增标签失败'
  }
}

function startRename(tag: ModelTagDefinition) {
  editingTag.value = tag.key
  editingLabel.value = tag.label
  void nextTick(() => document.querySelector<HTMLInputElement>('.custom-tag-row input')?.focus())
}

function saveRename(tagKey: string) {
  error.value = ''
  try {
    store.renameCustomTag(tagKey, editingLabel.value)
    editingTag.value = ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '重命名失败'
  }
}

async function removeCustom(tagKey: string) {
  const tag = allTags.value.find((item) => item.key === tagKey)
  const ok = await ui.confirm(
    `删除标签「${tag?.label || tagKey}」？`,
    '删除后，所有模型上绑定的这个标签也会一起移除。',
    true,
  )
  if (!ok) return
  store.removeCustomTag(tagKey)
  selected.value = selected.value.filter((item) => item !== tagKey)
}

function save() {
  if (mode.value === 'auto') store.useAuto(key.value)
  else store.setManual(key.value, selected.value)
  emit('close')
}

function focusables(): HTMLElement[] {
  if (!dialogRef.value) return []
  return [...dialogRef.value.querySelectorAll<HTMLElement>('button, input, [href], select, textarea, [tabindex]:not([tabindex="-1"])')]
    .filter((element) => !element.hasAttribute('disabled') && element.offsetParent !== null)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    event.preventDefault()
    emit('close')
    return
  }
  if (event.key !== 'Tab') return
  const items = focusables()
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

onMounted(() => {
  previousFocus = document.activeElement as HTMLElement | null
  void nextTick(() => focusables()[0]?.focus())
})

onBeforeUnmount(() => {
  previousFocus?.focus()
})
</script>

<style scoped>
.tag-editor-backdrop {
  z-index: 120;
}

.tag-editor-modal {
  width: min(640px, 100%);
  max-height: min(760px, calc(100vh - 48px));
}

.tag-mode-tabs {
  display: inline-flex;
  gap: 2px;
  margin-bottom: 6px;
  padding: 2px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-1);
}

.tag-mode-tabs button {
  min-height: 28px;
  padding: 0 10px;
  border: 0;
  border-radius: calc(var(--radius-s) - 2px);
  background: transparent;
  color: var(--ds-text-muted);
  font-family: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.tag-mode-tabs button.is-active {
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.tag-mode-tabs button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.tag-mode-hint {
  margin: 0 0 var(--space-3);
  font-size: 11px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.tag-section {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: var(--space-2);
}

.tag-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.tag-section-head b {
  font-size: 11.5px;
  color: var(--ds-text-primary);
}

.tag-section-head span {
  font-size: 10px;
  color: var(--ds-text-muted);
}

.tag-choice-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tag-choice {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 30px;
  padding: 0 9px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-1);
  color: var(--ds-text-secondary);
  font-size: 11px;
  cursor: pointer;
}

.tag-choice input {
  width: 12px;
  height: 12px;
  margin: 0;
  accent-color: var(--ds-interactive);
}

.tag-choice.is-selected {
  border-color: var(--ds-interactive-line);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.tag-choice.is-disabled {
  cursor: default;
}

.tag-choice.is-disabled input {
  accent-color: var(--ds-text-muted);
}

.tag-choice small {
  padding: 1px 4px;
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  color: var(--ds-text-muted);
  font-size: 9px;
}

.tag-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ds-text-muted);
}

.tag-choice.is-multi .tag-dot {
  background: var(--ds-interactive);
}

.tag-choice.is-image .tag-dot {
  background: #818cf8;
}

.tag-choice.is-video .tag-dot {
  background: #f472b6;
}

.tag-choice.is-audio .tag-dot {
  background: #34d399;
}

.tag-choice.is-custom .tag-dot {
  background: var(--ds-info);
}

.tag-create {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tag-create .field {
  flex: 1;
}

.custom-tag-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.custom-tag-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 30px;
  padding: 0 8px;
  border: 1px dashed var(--ds-border);
  border-radius: var(--radius-s);
}

.custom-tag-row .field {
  min-width: 0;
  flex: 1;
}

.custom-tag-name {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  font-size: 11px;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tag-empty-hint,
.tag-error {
  margin: 0;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.tag-error {
  color: var(--ds-danger);
}

.modal-hint {
  margin-right: auto;
  align-self: center;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}
</style>
