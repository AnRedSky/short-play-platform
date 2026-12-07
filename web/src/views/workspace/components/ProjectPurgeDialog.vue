<template>
  <div v-if="open" class="modal-backdrop" @click.self="requestClose">
    <section
      class="modal purge-modal"
      role="alertdialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      :aria-describedby="descId"
    >
      <div class="modal-head">
        <div>
          <h3 :id="titleId">彻底删除项目</h3>
          <p :id="descId">项目、分集、剧本、场景、人物、镜头、素材记录与生成任务都会删除，素材文件一并清理。</p>
        </div>
        <button type="button" class="icon-btn modal-close" aria-label="关闭彻底删除弹窗" @click="requestClose">
          <AppIcon name="close" :size="18" />
        </button>
      </div>

      <div class="modal-body">
        <p class="warning" role="alert">
          彻底删除不可恢复，审计记录会保留。确认项目已经不再需要，再继续。
        </p>
        <div class="target">
          <b>{{ project?.name }}</b>
          <span class="muted">编号 {{ project?.id }} · 原状态 {{ project?.status }}</span>
        </div>
        <div class="field-wrap">
          <label class="field-label" for="purge-confirm">
            输入项目编号确认 <span class="text-bad">*</span>
          </label>
          <input
            id="purge-confirm"
            ref="confirmInput"
            v-model="confirmCode"
            class="field"
            autocomplete="off"
            :placeholder="`请输入 ${project?.id || ''}`"
            @keydown.enter.prevent="submit"
          />
        </div>
        <p v-if="error" class="form-error text-bad" role="alert">{{ error }}</p>
      </div>

      <div class="modal-foot">
        <span class="foot-note muted">彻底删除后同编号可重新立项</span>
        <div class="foot-actions">
          <button type="button" class="btn" :disabled="saving" @click="requestClose">取消</button>
          <button type="button" class="btn danger" :disabled="saving || !canSubmit" @click="submit">
            {{ saving ? '正在删除…' : '彻底删除' }}
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, useId, watch } from 'vue'
import { projectApi } from '../../../services/projects'
import type { Row } from '../../../services/types.ts'
import AppIcon from '../../../components/ds/AppIcon.vue'

const props = defineProps<{ open: boolean; project: Row | null }>()
const emit = defineEmits<{ (event: 'close'): void; (event: 'purged'): void }>()

const titleId = `purge-project-title-${useId()}`
const descId = `purge-project-desc-${useId()}`
const confirmInput = ref<HTMLInputElement | null>(null)
const confirmCode = ref('')
const saving = ref(false)
const error = ref('')

const canSubmit = computed(
  () => Boolean(props.project?.id) && confirmCode.value.trim() === String(props.project?.id),
)

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    confirmCode.value = ''
    error.value = ''
    saving.value = false
    await nextTick()
    confirmInput.value?.focus()
  },
)

function requestClose() {
  if (saving.value) return
  emit('close')
}

async function submit() {
  if (!canSubmit.value || saving.value || !props.project?.recordId) return
  saving.value = true
  error.value = ''
  try {
    await projectApi.purge(String(props.project.recordId), confirmCode.value.trim())
    emit('purged')
    emit('close')
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '彻底删除失败，请稍后再试'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.purge-modal {
  width: min(520px, calc(100vw - 32px));
}

.warning {
  margin: 0 0 16px;
  padding: 12px 16px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--danger) 36%, transparent);
  background: var(--danger-soft);
  color: var(--danger);
  line-height: 1.6;
}

.target {
  display: grid;
  gap: 8px;
  padding: 16px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--surface-2);
}

.target span {
  font-size: 12px;
}

.field-wrap {
  margin-top: 16px;
}

.foot-note {
  max-width: 260px;
  line-height: 1.5;
}
</style>
