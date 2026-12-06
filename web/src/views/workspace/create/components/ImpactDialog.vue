<template>
  <div class="impact-mask" @click.self="emit('close')">
    <section ref="modalPanel" class="impact" role="dialog" aria-modal="true" aria-label="上游修改影响报告" tabindex="-1">
      <header class="impact-head">
        <div>
          <span class="impact-kicker">上游修改影响分析</span>
          <b>{{ report.object }} · {{ report.field }}</b>
          <small>只做提示，不覆盖已确认的下游内容</small>
        </div>
        <button type="button" class="impact-close" aria-label="关闭" @click="emit('close')">×</button>
      </header>

      <div class="impact-diff">
        <div><span>修改前</span><p>{{ report.from || '（空）' }}</p></div>
        <i aria-hidden="true">→</i>
        <div><span>修改后</span><p>{{ report.to || '（空）' }}</p></div>
      </div>

      <div class="impact-kpis">
        <article><small>受影响剧集</small><b>{{ episodeCount }}</b></article>
        <article><small>受影响场次</small><b>{{ sceneCount }}</b></article>
        <article><small>直接影响</small><b class="is-bad">{{ report.counts['直接冲突'] }}</b></article>
        <article><small>不受影响</small><b>{{ report.untouched }}</b></article>
      </div>

      <div class="impact-groups">
        <article v-for="group in groups" :key="group.cls">
          <header>
            <b>{{ group.cls }}</b>
            <span :class="`is-${group.cls === '直接冲突' ? 'bad' : group.cls === '可能需要修改' ? 'warn' : 'hint'}`">{{ group.items.length }}</span>
            <small>{{ group.note }}</small>
          </header>
          <ul v-if="group.items.length">
            <li v-for="item in group.items.slice(0, detail ? 20 : 3)" :key="`${item.cls}-${item.label}`">
              <b>{{ item.label }}</b>
              <small v-if="detail">{{ item.detail }}</small>
            </li>
          </ul>
          <p v-else class="impact-none">没有落到这一类的内容。</p>
        </article>
      </div>

      <footer class="impact-foot">
        <button type="button" class="impact-link" @click="detail = !detail">{{ detail ? '收起明细' : '查看影响详情' }}</button>
        <span v-if="sceneCount">生产需求按受影响场次估算 {{ sceneCount }} 条，确认后请在对应工作区逐项复核。</span>
        <span v-else>没有受影响场次，生产需求无需跟着调整。</span>
        <div>
          <button type="button" @click="emit('defer')">暂不处理</button>
          <button type="button" class="is-primary" @click="emit('confirm')">确认修改</button>
        </div>
      </footer>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 上游修改影响报告弹窗：四类分级、明细开关与两种后续操作。 */
import { computed, ref } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { ImpactClass, ImpactReport } from '../domain/continuity'

const props = defineProps<{ report: ImpactReport }>()
const emit = defineEmits<{
  (event: 'confirm'): void
  (event: 'defer'): void
  (event: 'close'): void
}>()

const modalPanel = ref<HTMLElement | null>(null)
// 这个弹层由父级用 v-if 控制，挂载即是打开状态：进场即接管焦点，关闭时归还触发按钮。
useModalFocus({
  open: ref(true),
  panel: modalPanel,
  onClose: () => emit('close'),
})

const detail = ref(false)
const notes: Record<ImpactClass, string> = {
  直接冲突: '正文或大纲还写着旧值，必须改',
  可能需要修改: '涉及该对象，需按新设定复核动作与台词',
  仅需复核: '下游提到该对象，确认是否需要跟着调整',
}

const groups = computed(() =>
  (['直接冲突', '可能需要修改', '仅需复核'] as ImpactClass[]).map((cls) => ({
    cls,
    note: notes[cls],
    items: props.report.items.filter((row) => row.cls === cls),
  })),
)
const episodeCount = computed(() => new Set(props.report.items.filter((row) => row.ep > 0).map((row) => row.ep)).size)
const sceneCount = computed(() => props.report.items.filter((row) => row.scene).length)
</script>

<style scoped>
.impact-mask { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; padding: 24px; background: rgba(16, 20, 28, 0.44); }
.impact { display: flex; flex-direction: column; gap: 10px; width: min(760px, 100%); max-height: min(82vh, 720px); padding: 14px 16px 12px; overflow: hidden; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-l); box-shadow: 0 18px 48px rgba(12, 16, 24, 0.24); }
.impact-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.impact-head > div { display: grid; gap: 2px; }
.impact-kicker { font-size: 9.5px; letter-spacing: .12em; color: var(--ds-text-muted); }
.impact-head b { font-size: 14px; color: var(--ds-text-primary); }
.impact-head small { font-size: 10px; color: var(--ds-text-muted); }
.impact-close { width: 24px; height: 24px; font-size: 16px; line-height: 1; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 1px solid var(--ds-border); border-radius: 5px; }
.impact-diff { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center; gap: 8px; padding: 8px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.impact-diff span { font-size: 9px; color: var(--ds-text-muted); }
.impact-diff p { margin: 1px 0 0; font-size: 11px; line-height: 1.55; color: var(--ds-text-secondary); }
.impact-diff i { font-style: normal; color: var(--ds-text-muted); }
.impact-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
.impact-kpis article { display: flex; flex-direction: column; gap: 1px; padding: 6px 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.impact-kpis small { font-size: 9px; color: var(--ds-text-muted); }
.impact-kpis b { font-size: 14px; color: var(--ds-text-primary); }
.impact-kpis b.is-bad { color: var(--ds-danger); }
.impact-groups { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; min-height: 0; overflow: auto; }
.impact-groups article { display: flex; flex-direction: column; gap: 5px; padding: 8px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 6px; }
.impact-groups header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px; }
.impact-groups header b { font-size: 11px; color: var(--ds-text-primary); }
.impact-groups header span { padding: 0 5px; font-size: 9px; border-radius: 999px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); }
.impact-groups header span.is-bad { color: var(--ds-danger); }
.impact-groups header span.is-warn { color: var(--ds-warning); }
.impact-groups header span.is-hint { color: var(--ds-text-muted); }
.impact-groups header small { width: 100%; font-size: 9px; line-height: 1.5; color: var(--ds-text-muted); }
.impact-groups ul { display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; list-style: none; }
.impact-groups li { padding: 4px 6px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 4px; }
.impact-groups li b { font-size: 10px; color: var(--ds-text-secondary); }
.impact-groups li small { display: block; margin-top: 1px; font-size: 9px; line-height: 1.5; color: var(--ds-text-muted); }
.impact-none { margin: 0; font-size: 9px; color: var(--ds-text-muted); }
.impact-foot { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding-top: 8px; border-top: 1px solid var(--ds-border); }
.impact-foot > span { flex: 1; min-width: 220px; font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.impact-foot div { display: flex; gap: 6px; }
.impact-foot button { height: 26px; padding: 0 12px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 5px; }
.impact-foot button.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: transparent; }
.impact-link { padding: 0; font-size: 10px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 0; }
@media (max-width: 900px) {
  .impact-groups { grid-template-columns: minmax(0, 1fr); }
  .impact-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
