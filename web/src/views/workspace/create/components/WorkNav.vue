<template>
  <aside class="work-nav" aria-label="流程工作导航">
    <header class="wn-head">
      <span class="wn-kicker">流程工作导航</span>
      <b class="wn-stage">{{ stage.label }}</b>
      <small class="wn-stage-hint">{{ stage.summary }}</small>
    </header>

    <ol class="wn-list">
      <li v-for="(step, index) in stage.steps" :key="step.key">
        <button
          type="button"
          class="wn-item"
          :class="{ 'is-active': step.key === activeStep }"
          @click="emit('select', step.key)"
        >
          <span class="wn-no">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="wn-text">
            <b>{{ step.label }}</b>
            <small>{{ step.hint }}</small>
          </span>
        </button>
      </li>
    </ol>

    <footer class="wn-foot">
      <span class="wn-foot-label">阶段完成度</span>
      <strong class="wn-foot-value">{{ percent }}%</strong>
      <div class="wn-bar" aria-hidden="true"><span :style="{ width: `${percent}%` }" /></div>
    </footer>
  </aside>
</template>

<script setup lang="ts">
/** 左侧流程工作导航：列出当前阶段内部的处理步骤，切换只换中央画布内容。 */
import type { StageDef } from '../helpers'

defineProps<{ stage: StageDef; activeStep: string; percent: number }>()
const emit = defineEmits<{ (event: 'select', key: string): void }>()
</script>

<style scoped>
.work-nav {
  display: flex; flex-direction: column; min-height: 0;
  padding: 12px 10px 10px;
  background: var(--ds-surface-1);
  border-right: 1px solid var(--ds-border);
}
.wn-head { display: grid; gap: 2px; padding: 0 6px 10px; border-bottom: 1px solid var(--ds-border); }
.wn-kicker { font-size: 10.5px; letter-spacing: .12em; color: var(--ds-text-disabled); }
.wn-stage { margin-top: 2px; font-size: 14px; font-weight: 650; color: var(--ds-text-primary); }
.wn-stage-hint { font-size: 11px; color: var(--ds-text-muted); }
.wn-list { list-style: none; display: flex; flex-direction: column; gap: 2px; margin: 10px 0 0; padding: 0; overflow: auto; }
.wn-item {
  display: flex; align-items: flex-start; gap: 8px; width: 100%; padding: 8px 8px;
  cursor: pointer; text-align: left; color: var(--ds-text-muted);
  background: none; border: 0; border-radius: var(--radius-s);
  border-left: 2px solid transparent;
}
.wn-item:hover { color: var(--ds-text-secondary); background: var(--ds-surface-2); }
.wn-item.is-active { color: var(--ds-text-primary); background: var(--ds-interactive-soft); border-left-color: var(--ds-interactive); }
.wn-no { font-family: var(--mono); font-size: 10.5px; color: var(--ds-text-disabled); padding-top: 2px; }
.wn-item.is-active .wn-no { color: var(--ds-interactive); }
.wn-text { display: grid; gap: 2px; min-width: 0; }
.wn-text b { font-size: 12.5px; font-weight: 560; }
.wn-text small { font-size: 10.5px; color: var(--ds-text-disabled); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wn-item.is-active .wn-text small { color: var(--ds-text-muted); }
.wn-foot { display: grid; gap: 4px; margin-top: auto; padding: 10px 6px 2px; border-top: 1px solid var(--ds-border); }
.wn-foot-label { font-size: 10.5px; color: var(--ds-text-disabled); }
.wn-foot-value { font-size: 13px; color: var(--ds-text-secondary); }
.wn-bar { height: 3px; border-radius: 3px; background: var(--ds-surface-3); overflow: hidden; }
.wn-bar span { display: block; height: 100%; background: var(--ds-interactive); }

@media (max-width: 860px) {
  .work-nav { padding: 6px; border-right: 0; border-bottom: 1px solid var(--ds-border); }
  .wn-head, .wn-foot { display: none; }
  .wn-list { flex-direction: row; gap: 4px; margin: 0; overflow-x: auto; overflow-y: hidden; padding-bottom: 2px; }
  .wn-item { flex: none; width: auto; padding: 6px 10px; border-left: 0; border-bottom: 2px solid transparent; }
  .wn-item.is-active { border-left: 0; border-bottom-color: var(--ds-interactive); }
  .wn-text small { display: none; }
}
</style>
