<template>
  <nav class="stage-tabs" aria-label="制作阶段">
    <button
      v-for="(item, index) in items"
      :key="item.key"
      type="button"
      class="stage-tab"
      :class="{ 'is-active': item.key === active, 'is-current': isCurrent(item) }"
      :title="stageTitle(item)"
      @click="emit('select', item.key)"
    >
      <AppIcon :name="item.icon" :size="16" />
      <span class="st-label">{{ item.label }}</span>
      <span class="st-count">{{ item.count }}</span>
      <span v-if="index < items.length - 1" class="st-flow" aria-hidden="true">›</span>
    </button>
  </nav>
</template>

<script setup lang="ts">
/** 顶部下方制作导航：七个阶段横排，箭头表示生产顺序。 */
import AppIcon from '../../../../components/ds/AppIcon.vue'
import type { StageIcon, StageKey } from '../helpers'

const props = defineProps<{
  items: Array<{
    key: StageKey
    label: string
    icon: StageIcon
    count: number | string
    projectStages?: string[]
  }>
  active: StageKey
  /** 项目阶段链的当前段键：由后端下发，用来标出工作台阶段对应到项目哪一段。 */
  currentProjectStage?: string
}>()
const emit = defineEmits<{ (event: 'select', key: StageKey): void }>()

function isCurrent(item: { projectStages?: string[] }): boolean {
  if (!props.currentProjectStage) return false
  return (item.projectStages ?? []).includes(props.currentProjectStage)
}

function stageTitle(item: { label: string; projectStages?: string[] }): string {
  if (!item.projectStages?.length) return item.label
  const names: Record<string, string> = {
    script: '剧本创作',
    plan: '导演规划',
    video: '视频生产',
    audio: '音频字幕',
    post: '后期合成',
    qc: '质量检测',
    delivery: '终审交付',
  }
  return `${item.label} · 项目阶段：${item.projectStages.map((key) => names[key] ?? key).join('、')}`
}
</script>

<style scoped>
.stage-tabs {
  display: flex; align-items: stretch; gap: 2px; flex: none;
  height: 56px; padding: 0 var(--space-3);
  overflow-x: auto; overflow-y: hidden;
  background: var(--ds-surface-1);
  border-bottom: 1px solid var(--ds-border);
}
.stage-tabs::-webkit-scrollbar {
  height: 0;
}
.stage-tab {
  position: relative; display: flex; align-items: center; gap: 6px;
  flex: none; padding: 0 14px; cursor: pointer;
  color: var(--ds-text-muted); background: none; border: 0;
  font-size: 13px; white-space: nowrap; border-radius: 0;
  transition: color var(--motion-fast) var(--ease-out), background var(--motion-fast) var(--ease-out);
}
.stage-tab:hover { color: var(--ds-text-secondary); background: var(--ds-surface-2); }
.stage-tab.is-active { color: var(--ds-text-primary); background: var(--ds-surface-2); }
.stage-tab.is-active::after {
  content: ''; position: absolute; inset: auto 12px 0 12px; height: 2px;
  background: var(--ds-interactive); border-radius: 2px 2px 0 0;
}
.stage-tab.is-active :deep(.ds-icon) { color: var(--ds-interactive); }
.stage-tab.is-current .st-label::after {
  content: '当前';
  margin-left: 6px; padding: 1px 4px;
  font-size: 10px; font-weight: 500; color: var(--ds-interactive);
  background: var(--ds-interactive-soft); border-radius: 3px;
}
.st-label { font-weight: 560; }
.st-count { font-family: var(--mono); font-size: 10.5px; color: var(--ds-text-muted); }
.stage-tab.is-active .st-count { color: var(--ds-interactive); }
.st-flow { margin-left: 4px; color: var(--ds-text-muted); font-size: 11px; }

@media (max-width: 860px) {
  .stage-tabs { height: 47px; padding: 0 6px; }
  .stage-tab { padding: 0 9px; font-size: 12px; gap: 4px; }
  .st-count, .st-flow { display: none; }
}
</style>
