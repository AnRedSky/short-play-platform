<template>
  <header class="project-bar">
    <div class="pb-left">
      <div class="pb-title">
        <h1>{{ project?.name || '未选择项目' }}</h1>
        <span v-if="project" class="pill">{{ project.status }}</span>
        <span v-if="project" class="pb-code">{{ project.id }}</span>
      </div>
      <label class="pb-episode">
        <span>分集</span>
        <select :value="ep" aria-label="切换分集" @change="emit('update:ep', Number(($event.target as HTMLSelectElement).value))">
          <option v-for="item in episodes" :key="item" :value="item">第 {{ item }} 集</option>
        </select>
      </label>
    </div>

    <div class="pb-mid">
      <span class="pb-save" :class="{ 'is-dirty': dirty, 'is-saving': saving }">
        <i aria-hidden="true" />
        {{ dirty ? '有未保存改动' : saving ? '保存中…' : `本机已保存 · ${savedAt}` }}
      </span>
      <span v-if="script" class="pb-version">{{ scriptVersionLabel }}</span>
      <span v-if="timeline" class="pb-version">时间线 {{ timeline.version }}</span>
    </div>

    <div class="pb-right">
      <AppButton
        v-if="migratable"
        size="sm"
        variant="ghost"
        icon="history"
        :loading="migrating"
        title="把浏览器里保存的历史正文搬到云端，可逐集核对、失败可重试"
        @click="emit('migrate')"
      >
        迁移本地正文
      </AppButton>
      <AppButton size="sm" variant="ghost" icon="panel" class="pb-panel" @click="emit('toggle-panel')">
        {{ panelOpen ? 'AI 助手' : '资源面板' }}
      </AppButton>
      <AppButton size="sm" variant="secondary" icon="save" :loading="saving" :disabled="!dirty" @click="emit('save')">保存</AppButton>
      <AppButton size="sm" variant="secondary" icon="eye" @click="emit('preview')">预览</AppButton>
      <AppButton size="sm" variant="primary" icon="download" @click="emit('export')">导出</AppButton>
    </div>
  </header>
</template>

<script setup lang="ts">
/** 顶部项目栏：项目身份 + 分集切换 + 保存状态 + 版本 + 预览/导出。 */
import type { Row } from '../../../../services/types.ts'
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { scriptVersionText } from '../domain/script-status'

const props = defineProps<{
  project?: Row
  ep: number
  episodes: number[]
  script?: Row
  timeline?: Row
  dirty: boolean
  saving: boolean
  savedAt: string
  panelOpen: boolean
  migratable?: boolean
  migrating?: boolean
}>()

/** 版本号统一按中文显示，避免顶栏出现「剧本 v4」这种半截英文。 */
const scriptVersionLabel = computed(() =>
  props.script ? `剧本 ${scriptVersionText(props.script.version)}` : '剧本',
)

const emit = defineEmits<{
  (event: 'update:ep', ep: number): void
  (event: 'save'): void
  (event: 'preview'): void
  (event: 'export'): void
  (event: 'toggle-panel'): void
  (event: 'migrate'): void
}>()
</script>

<style scoped>
.project-bar {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-2);
  flex-wrap: wrap; padding: 10px var(--space-3); min-height: 60px;
  background: var(--ds-surface-1); border-bottom: 1px solid var(--ds-border);
  box-shadow: var(--shadow-1); z-index: 1;
}
.pb-left { display: flex; align-items: center; gap: var(--space-2); min-width: 0; flex-wrap: wrap; }
.pb-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.pb-title h1 { margin: 0; font-size: 17px; font-weight: 660; letter-spacing: -0.01em; color: var(--ds-text-primary); white-space: nowrap; }
.pb-code { font-family: var(--mono); font-size: 11px; color: var(--ds-text-muted); }
.pb-episode { display: flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--ds-text-muted); }
.pb-episode select {
  height: 30px; padding: 0 8px; font-size: 12px; color: var(--ds-text-primary);
  background: var(--ds-surface-3); border: 1px solid var(--ds-border); border-radius: var(--radius-s);
}
.pb-mid { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pb-save { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--ds-text-muted); }
.pb-save i { width: 6px; height: 6px; border-radius: 50%; background: var(--ds-ok); }
.pb-save.is-dirty { color: var(--ds-warn); }
.pb-save.is-dirty i { background: var(--ds-warn); }
.pb-save.is-saving { color: var(--ds-info); }
.pb-save.is-saving i { background: var(--ds-info); }
.pb-version { padding: 2px 6px; font-family: var(--mono); font-size: 10.5px; color: var(--ds-text-muted); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.pb-right { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.pb-panel { display: inline-flex; }

@media (max-width: 1100px) {
  .pb-mid { display: none; }
}

@media (max-width: 720px) {
  .project-bar { padding: 8px; }
  .pb-mid { display: none; }
  .pb-title h1 { font-size: 14px; }
}
</style>
