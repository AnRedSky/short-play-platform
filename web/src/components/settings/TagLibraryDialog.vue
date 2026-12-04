<template>
  <Teleport to="body">
    <div class="modal-backdrop tag-library-backdrop" @click.self="emit('close')">
      <div ref="dialogRef" class="modal tag-library-modal" role="dialog" aria-modal="true" :aria-labelledby="titleId" @keydown="onKeydown">
        <div class="modal-head">
          <div class="modal-heading">
            <h3 :id="titleId">标签库</h3>
            <p>内置分类固定保留；自定义标签可新增、重命名和删除，删除会同步移除模型上的绑定。</p>
          </div>
          <button type="button" class="icon-btn modal-close" aria-label="关闭标签库" @click="emit('close')">
            <AppIcon name="close" :size="18" />
          </button>
        </div>

        <div class="modal-body">
          <section class="tag-library-section" aria-label="内置标签">
            <div class="tag-library-head"><b>内置分类</b><span>自动识别与手动配置都可使用</span></div>
            <div class="tag-library-chips">
              <span v-for="tag in builtinTags" :key="tag.key" class="library-chip" :class="`is-${tag.tone}`">{{ tag.label }}</span>
            </div>
          </section>

          <section class="tag-library-section" aria-label="自定义标签">
            <div class="tag-library-head"><b>自定义标签</b><span>{{ customTags.length }} 个</span></div>
            <div class="tag-create">
              <input
                v-model="label"
                class="field"
                type="text"
                maxlength="12"
                placeholder="输入标签名称，例如 高并发"
                aria-label="新标签名称"
                @keydown.enter.prevent="add"
              />
              <AppButton size="sm" variant="secondary" icon="plus" @click="add">新增</AppButton>
            </div>

            <div v-if="customTags.length" class="library-list">
              <div v-for="tag in customTags" :key="tag.key" class="library-row">
                <template v-if="editing === tag.key">
                  <input
                    v-model="editingLabel"
                    class="field"
                    type="text"
                    maxlength="12"
                    :aria-label="`重命名标签 ${tag.label}`"
                    @keydown.enter.prevent="saveRename(tag.key)"
                    @keydown.esc="editing = ''"
                  />
                  <AppButton size="sm" variant="secondary" @click="saveRename(tag.key)">保存</AppButton>
                  <button type="button" class="inline-link" @click="editing = ''">取消</button>
                </template>
                <template v-else>
                  <span class="library-name">{{ tag.label }}</span>
                  <button type="button" class="inline-link" @click="startRename(tag)">重命名</button>
                  <button type="button" class="inline-link is-danger" @click="remove(tag.key)">删除</button>
                </template>
              </div>
            </div>
            <p v-else class="library-empty">还没有自定义标签，新增后会自动出现在模型管理顶部的筛选中。</p>
          </section>

          <p v-if="error" class="library-error" role="alert">{{ error }}</p>
        </div>

        <div class="modal-foot">
          <span class="modal-hint">标签保存在本机浏览器，不需要登录</span>
          <button type="button" class="btn primary" @click="emit('close')">完成</button>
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
import { BUILTIN_MODEL_TAGS, useModelTagsStore, type ModelTagDefinition } from '../../stores/modelTags'

const emit = defineEmits<{ close: [] }>()
const store = useModelTagsStore()
const ui = useUiStore()
const titleId = `tag-library-${useId()}`
const dialogRef = ref<HTMLElement | null>(null)
const builtinTags = computed(() => [...BUILTIN_MODEL_TAGS])
const customTags = computed(() => store.customTags)
const label = ref('')
const editing = ref('')
const editingLabel = ref('')
const error = ref('')
let previousFocus: HTMLElement | null = null

function add() {
  error.value = ''
  try {
    store.addCustomTag(label.value)
    label.value = ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '新增标签失败'
  }
}

function startRename(tag: ModelTagDefinition) {
  editing.value = tag.key
  editingLabel.value = tag.label
  void nextTick(() => document.querySelector<HTMLInputElement>('.library-row input')?.focus())
}

function saveRename(key: string) {
  error.value = ''
  try {
    store.renameCustomTag(key, editingLabel.value)
    editing.value = ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '重命名失败'
  }
}

async function remove(key: string) {
  const tag = customTags.value.find((item) => item.key === key)
  const ok = await ui.confirm(`删除标签「${tag?.label || key}」？`, '所有模型上绑定的这个标签也会一起移除。', true)
  if (!ok) return
  store.removeCustomTag(key)
}

function focusables(): HTMLElement[] {
  if (!dialogRef.value) return []
  return [...dialogRef.value.querySelectorAll<HTMLElement>('button, input, [href], [tabindex]:not([tabindex="-1"])')]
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

onBeforeUnmount(() => previousFocus?.focus())
</script>

<style scoped>
.tag-library-backdrop {
  z-index: 120;
}

.tag-library-modal {
  width: min(560px, 100%);
}

.tag-library-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: var(--space-3);
}

.tag-library-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.tag-library-head b {
  font-size: 11.5px;
  color: var(--ds-text-primary);
}

.tag-library-head span {
  font-size: 10px;
  color: var(--ds-text-muted);
}

.tag-library-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.library-chip {
  padding: 4px 8px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  font-size: 10.5px;
}

.library-chip.is-multi {
  border-color: var(--ds-interactive-line);
  color: var(--accent-ink);
}

.tag-create {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tag-create .field {
  flex: 1;
}

.library-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.library-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 0 8px;
  border: 1px dashed var(--ds-border);
  border-radius: var(--radius-s);
}

.library-row .field {
  min-width: 0;
  flex: 1;
}

.library-name {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  font-size: 11px;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.library-empty,
.library-error {
  margin: 0;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.library-error {
  color: var(--ds-danger);
}

.modal-hint {
  margin-right: auto;
  align-self: center;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}
</style>
