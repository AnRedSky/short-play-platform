<template>
  <div v-if="open" class="modal-backdrop" @click.self="requestClose">
    <section
      class="modal delete-modal"
      role="alertdialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      :aria-describedby="descId"
    >
      <div class="modal-head">
        <div>
          <h3 :id="titleId">移入回收站</h3>
          <p :id="descId">项目会从列表、详情与统计里消失，可在回收站恢复；彻底删除才清数据与素材文件。</p>
        </div>
        <button type="button" class="icon-btn modal-close" aria-label="关闭删除项目弹窗" @click="requestClose">
          <AppIcon name="close" :size="18" />
        </button>
      </div>

      <div class="modal-body">
        <p v-if="loading" class="muted">正在核对项目关联数据…</p>
        <p v-else-if="loadError" class="form-error text-bad" role="alert">{{ loadError }}</p>

        <template v-else-if="preview">
          <section class="target">
            <div>
              <b>{{ project?.title || preview.name }}</b>
              <span class="muted">编号 {{ project?.id || preview.id }} · 状态 {{ preview.status }}</span>
            </div>
            <span class="pill" :class="preview.deletable ? 'warn' : 'bad'">
              {{ preview.deletable ? '可移入回收站' : '暂不可删除' }}
            </span>
          </section>

          <p v-if="!preview.deletable" class="blocked" role="alert">
            {{ preview.blockedReason }}
          </p>

          <section v-if="preview.deletable" class="consequences">
            <h4>会一并移走的内容</h4>
            <ul class="counts">
              <li v-for="item in visibleCounts" :key="item.key">
                <span>{{ item.label }}</span>
                <b>{{ item.value }}</b>
              </li>
            </ul>
            <p class="muted footnote">审计记录不随项目删除；素材文件在彻底删除时才清理。</p>
          </section>

          <template v-if="preview.deletable">
            <div class="field-wrap">
              <label class="field-label" for="del-reason">删除原因</label>
              <textarea
                id="del-reason"
                v-model="reason"
                class="field"
                rows="2"
                maxlength="500"
                placeholder="例：联调项目，已确认不再使用"
              />
            </div>
            <div class="field-wrap">
              <label class="field-label" for="del-confirm">
                输入项目编号确认 <span class="text-bad">*</span>
              </label>
              <input
                id="del-confirm"
                ref="confirmInput"
                v-model="confirmCode"
                class="field"
                :class="{ invalid: Boolean(codeError) }"
                autocomplete="off"
                :placeholder="`请输入 ${project?.id || preview.id}`"
                :aria-invalid="Boolean(codeError)"
                @keydown.enter.prevent="submit"
              />
              <small class="muted">编号需与项目完全一致，避免误删相邻项目。</small>
            </div>
          </template>

          <p v-if="error" class="form-error text-bad" role="alert">{{ error }}</p>
        </template>
      </div>

      <div class="modal-foot">
        <span class="foot-note muted">
          {{ preview?.deletable ? '删除后可恢复，彻底删除不可逆' : '在制项目请先在生命周期终止' }}
        </span>
        <div class="foot-actions">
          <button type="button" class="btn" :disabled="saving" @click="requestClose">取消</button>
          <button
            v-if="preview && !preview.deletable"
            type="button"
            class="btn"
            @click="emit('lifecycle')"
          >
            去项目生命周期
          </button>
          <button
            v-else
            type="button"
            class="btn danger"
            :disabled="saving || !canSubmit"
            @click="submit"
          >
            {{ saving ? '正在移入…' : '移入回收站' }}
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { projectApi } from '../../../services/projects'
import { useUiStore } from '../../../stores/ui'
import type { Row } from '../../../services/types.ts'
import AppIcon from '../../../components/ds/AppIcon.vue'

type CountItem = { key: string; label: string; value: number }
type Preview = {
  id: string
  name: string
  status: string
  deletable: boolean
  blockedReason: string
  runningTasks: number
  counts: CountItem[]
}

const props = defineProps<{ open: boolean; project: Row | null }>()
const emit = defineEmits<{ (event: 'close'): void; (event: 'deleted'): void; (event: 'lifecycle'): void }>()

const ui = useUiStore()
const titleId = `delete-project-title-${useId()}`
const descId = `delete-project-desc-${useId()}`
const confirmInput = ref<HTMLInputElement | null>(null)
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const error = ref('')
const preview = ref<Preview | null>(null)
const reason = ref('')
const confirmCode = ref('')

const expectedCode = computed(() => String(props.project?.id || preview.value?.id || ''))
const visibleCounts = computed(() => (preview.value?.counts || []).filter((item) => item.value > 0))
const codeError = computed(() =>
  confirmCode.value && confirmCode.value.trim() !== expectedCode.value ? '编号不一致' : '',
)
const canSubmit = computed(
  () => Boolean(preview.value?.deletable) && confirmCode.value.trim() === expectedCode.value,
)

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    preview.value = null
    loadError.value = ''
    error.value = ''
    reason.value = ''
    confirmCode.value = ''
    saving.value = false
    if (!props.project?.recordId) {
      loadError.value = '项目信息不完整，无法删除'
      return
    }
    loading.value = true
    try {
      preview.value = (await projectApi.deletionPreview(
        String(props.project.recordId),
      )) as unknown as Preview
      await nextTick()
      confirmInput.value?.focus()
    } catch (reasonValue) {
      loadError.value = reasonValue instanceof Error ? reasonValue.message : '删除预览加载失败'
    } finally {
      loading.value = false
    }
  },
)

function requestClose() {
  if (saving.value) return
  emit('close')
}

async function submit() {
  if (!canSubmit.value || saving.value || !props.project?.recordId) return
  if (confirmCode.value.trim() !== expectedCode.value) {
    error.value = '请输入与项目编号完全一致的确认码'
    return
  }
  saving.value = true
  error.value = ''
  try {
    await projectApi.remove(String(props.project.recordId), confirmCode.value.trim(), reason.value.trim())
    ui.toast('已移入回收站')
    emit('deleted')
    emit('close')
  } catch (reasonValue) {
    error.value = reasonValue instanceof Error ? reasonValue.message : '删除失败，请稍后再试'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.delete-modal {
  width: min(560px, calc(100vw - 32px));
}

.target {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--surface-2);
}

.target b {
  display: block;
  font-size: 15px;
}

.target span.muted {
  display: block;
  margin-top: 8px;
  font-size: 12px;
}

.blocked {
  margin: 16px 0 0;
  padding: 12px 16px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--danger) 36%, transparent);
  background: var(--danger-soft);
  color: var(--danger);
  line-height: 1.6;
}

.consequences {
  margin-top: 16px;
}

.consequences h4 {
  margin: 0 0 8px;
  font-size: 13px;
  color: var(--muted);
}

.counts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.counts li {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px solid var(--line);
  background: var(--surface);
  font-size: 12px;
}

.counts b {
  color: var(--ds-text-primary);
  font-variant-numeric: tabular-nums;
}

.field-wrap + .field-wrap {
  margin-top: 16px;
}

.field-wrap {
  margin-top: 16px;
}

.foot-note {
  max-width: 300px;
  line-height: 1.5;
}
</style>
