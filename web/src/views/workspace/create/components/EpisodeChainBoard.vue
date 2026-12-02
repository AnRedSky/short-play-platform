<template>
  <section class="ecb">
    <header class="ecb-head">
      <div>
        <b>单集执行链</b>
        <small>七步进度按真实对象派生，与集状态同源；切换集即看该集卡在哪一步</small>
      </div>
      <span class="ecb-tag" :class="{ 'is-estimated': estimated }">
        {{ estimated ? '按集状态估算' : '后端派生' }}
      </span>
    </header>

    <div class="ecb-body">
      <article class="ecb-current">
        <header>
          <b>第 {{ active?.no ?? '—' }} 集</b>
          <span class="ecb-status" :class="`is-${tone}`">{{ active?.status || '未开始' }}</span>
          <small>{{ summary }}</small>
        </header>
        <ol class="ecb-chain">
          <li v-for="step in steps" :key="step.key" :class="{ 'is-done': step.done, 'is-current': step.current }">
            <i>{{ step.done ? '✓' : step.index + 1 }}</i>
            <span>{{ step.name }}</span>
          </li>
        </ol>
        <div class="ecb-bar"><i :style="{ width: `${percent}%` }" /></div>
        <ul v-if="blockers.length" class="ecb-blocks">
          <li v-for="(reason, index) in blockers" :key="`${index}-${reason}`">{{ reason }}</li>
        </ul>
        <p v-else class="ecb-note">当前没有阻断项；项目段与集进度自洽，未出现集进度越过项目段的情况。</p>
      </article>

      <article class="ecb-overview">
        <header>
          <b>全剧 {{ rows.length }} 集</b>
          <small>点一行切换集</small>
        </header>
        <ul class="ecb-list">
          <li
            v-for="row in rows"
            :key="row.record_id || row.no"
            :class="{ 'is-on': Number(row.no) === Number(active?.no) }"
            @click="emit('episode', Number(row.no))"
          >
            <span class="ecb-no">E{{ String(row.no).padStart(2, '0') }}</span>
            <span class="ecb-step">{{ row.stepName || '—' }}</span>
            <span class="ecb-progress">{{ row.progress || '0 / 7' }}</span>
            <span class="ecb-status" :class="`is-${stateTone(row.status)}`">{{ row.status }}</span>
          </li>
          <li v-if="!rows.length" class="is-empty">还没有分集，先在分集规划里补齐集次。</li>
        </ul>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
/** 单集执行链：七步进度、当前步骤与阻断原因都读后端派生结果，前端只补展示口径。 */
import { computed } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { episodeStateTone } from '../../../../composables/episodeState'
import {
  chainBlockers,
  chainPercent,
  chainSummary,
  episodeChain,
} from '../domain/episode-chain'

const props = defineProps<{
  states: Row[]
  ep: number
}>()
const emit = defineEmits<{ (event: 'episode', no: number): void }>()

const rows = computed<Row[]>(() => props.states)
const active = computed<Row | undefined>(() =>
  rows.value.find((row) => Number(row.no) === Number(props.ep)) ?? rows.value[0],
)
const chain = computed(() => episodeChain(active.value))
const steps = computed(() => chain.value.steps)
const estimated = computed(() => chain.value.estimated)
const summary = computed(() => chainSummary(active.value))
const blockers = computed(() => chainBlockers(active.value))
const percent = computed(() => chainPercent(active.value))
const tone = computed(() => episodeStateTone(active.value?.status))

function stateTone(status: unknown): string {
  return episodeStateTone(status)
}
</script>

<style scoped>
.ecb { display: flex; flex-direction: column; gap: var(--space-2); }
.ecb-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); }
.ecb-head b { font-size: 12.5px; color: var(--ds-text-primary); }
.ecb-head small { display: block; margin-top: 2px; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.ecb-tag { padding: 1px 6px; font-size: 10px; color: var(--ds-ok); border: 1px solid var(--ds-ok); border-radius: 999px; }
.ecb-tag.is-estimated { color: var(--ds-warn); border-color: var(--ds-warn); }
.ecb-body { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: var(--space-2); }
.ecb-current, .ecb-overview { display: grid; gap: 8px; padding: 10px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); align-content: start; }
.ecb-current header { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.ecb-current header b { font-size: 12px; color: var(--ds-text-primary); }
.ecb-current header small { font-size: 10.5px; color: var(--ds-text-muted); }
.ecb-chain { display: flex; gap: 4px; margin: 0; padding: 0; list-style: none; flex-wrap: wrap; }
.ecb-chain li { display: flex; align-items: center; gap: 4px; padding: 3px 7px; font-size: 10.5px; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.ecb-chain li i { display: inline-flex; align-items: center; justify-content: center; width: 14px; height: 14px; font-size: 9px; font-style: normal; color: var(--ds-text-disabled); border: 1px solid var(--ds-border-strong); border-radius: 50%; }
.ecb-chain li.is-done { color: var(--ds-ok); border-color: var(--ds-ok); }
.ecb-chain li.is-done i { color: var(--ds-ok); border-color: var(--ds-ok); }
.ecb-chain li.is-current { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.ecb-chain li.is-current i { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.ecb-bar { height: 4px; background: var(--ds-surface-2); border-radius: 999px; overflow: hidden; }
.ecb-bar i { display: block; height: 100%; background: var(--ds-ok); }
.ecb-blocks { display: grid; gap: 3px; margin: 0; padding: 0; list-style: none; }
.ecb-blocks li { font-size: 10.5px; line-height: 1.5; color: var(--ds-danger); }
.ecb-note { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-disabled); }
.ecb-overview header { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.ecb-overview header b { font-size: 12px; color: var(--ds-text-primary); }
.ecb-overview header small { font-size: 10px; color: var(--ds-text-disabled); }
.ecb-list { display: grid; gap: 3px; margin: 0; padding: 0; list-style: none; max-height: 210px; overflow: auto; }
.ecb-list li { display: grid; grid-template-columns: 38px minmax(0, 1fr) 52px auto; align-items: center; gap: 6px; padding: 4px 6px; font-size: 10.5px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid transparent; border-radius: var(--radius-s); cursor: pointer; }
.ecb-list li:hover { border-color: var(--ds-border-strong); }
.ecb-list li.is-on { border-color: var(--ds-interactive); }
.ecb-list li.is-empty { grid-template-columns: 1fr; color: var(--ds-text-disabled); cursor: default; }
.ecb-no { color: var(--ds-text-primary); }
.ecb-step, .ecb-progress { color: var(--ds-text-muted); }
.ecb-status { padding: 1px 6px; font-size: 9.5px; border: 1px solid var(--ds-border); border-radius: 999px; }
.ecb-status.is-done { color: var(--ds-ok); border-color: var(--ds-ok); }
.ecb-status.is-danger { color: var(--ds-danger); border-color: var(--ds-danger); }
.ecb-status.is-waiting { color: var(--ds-warn); border-color: var(--ds-warn); }
.ecb-status.is-active { color: var(--ds-interactive); border-color: var(--ds-interactive); }
.ecb-status.is-muted { color: var(--ds-text-disabled); }

@media (max-width: 1100px) {
  .ecb-body { grid-template-columns: minmax(0, 1fr); }
}
</style>
