<template>
  <div class="ss-board">
    <section v-if="risk" class="st-alert">
      <span class="st-alert-icon">!</span>
      <div class="st-alert-main">
        <b>连续性高危：{{ risk.target }} 在第 {{ risk.ep }} 集 {{ risk.scene }}</b>
        <p>{{ risk.risk }}</p>
        <small>{{ risk.from }} → {{ risk.to }}；该状态会阻断定稿门禁，修改后请重新发起审核。</small>
      </div>
      <button type="button" class="ss-mini-btn" @click="jumpScene(risk.ep)">去场次修改</button>
      <button type="button" class="ss-mini-btn is-on" @click="resolve(risk.id)">标记已解决</button>
    </section>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />状态总览</div>
          <p class="ss-card-sub">人物受伤、换装、身份变化，道具损坏与转移，场景变更；每条都关联集数与场次，只做剧本设定，不生成视觉素材。</p>
        </div>
        <AppButton size="sm" variant="secondary" icon="plus" @click="add">新增状态</AppButton>
      </div>

      <div class="st-filters">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          class="ss-chip"
          :class="{ 'is-on': filter === tab.key }"
          @click="filter = tab.key"
        >
          {{ tab.label }} <span class="st-count">{{ tab.count }}</span>
        </button>
      </div>

      <div class="st-list">
        <article v-for="state in filtered" :key="state.id" class="st-row" :class="{ 'is-risk': state.risk }">
          <div class="st-row-target">
            <span class="st-type">{{ state.targetType }}</span>
            <b>{{ state.target }}</b>
            <span class="ss-faint">{{ state.id }}</span>
          </div>
          <div class="st-row-change">
            <p>{{ state.change }}</p>
            <div class="st-transition"><span>{{ state.from }}</span><i>→</i><span>{{ state.to }}</span></div>
          </div>
          <div class="st-row-link">
            <span class="ss-tag">E{{ String(state.ep).padStart(2, '0') }}</span>
            <small>{{ state.scene }}</small>
            <span v-if="state.risk" class="ss-pill is-bad">冲突</span>
            <span v-else class="ss-pill is-ok">已同步</span>
          </div>
          <div class="st-row-actions">
            <button type="button" class="ss-mini-btn" @click="jumpScene(state.ep)">去场次</button>
            <button v-if="state.risk" type="button" class="ss-mini-btn" @click="resolve(state.id)">解决</button>
          </div>
        </article>
      </div>
    </section>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />按集时间线</div>
          <p class="ss-card-sub">同一条状态在后续集数里必须能被追溯；这里按集汇总，便于审核连续性。</p>
        </div>
      </div>
      <div class="st-timeline">
        <div v-for="group in timeline" :key="group.ep" class="st-ep">
          <span class="st-ep-no">第 {{ group.ep }} 集</span>
          <div class="st-ep-items">
            <button
              v-for="state in group.items"
              :key="state.id"
              type="button"
              class="st-ep-chip"
              :class="{ 'is-risk': state.risk }"
              @click="jumpScene(state.ep)"
            >
              <b>{{ state.target }}</b>
              <small>{{ state.change }}</small>
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 剧情状态：人物 / 道具 / 场景状态的时间轴管理，强关联集次与场次，演示高危冲突阻断。 */
import { computed, ref } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { ContinuityState } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()
const filter = ref<'all' | ContinuityState['targetType']>('all')

const risk = computed(() => store.doc.statuses.find((state) => state.risk))
const tabs = computed(() => [
  { key: 'all' as const, label: '全部', count: store.doc.statuses.length },
  { key: '人物' as const, label: '人物', count: store.doc.statuses.filter((item) => item.targetType === '人物').length },
  { key: '道具' as const, label: '道具', count: store.doc.statuses.filter((item) => item.targetType === '道具').length },
  { key: '场景' as const, label: '场景', count: store.doc.statuses.filter((item) => item.targetType === '场景').length },
  { key: '环境' as const, label: '环境', count: store.doc.statuses.filter((item) => item.targetType === '环境').length },
])
const filtered = computed(() =>
  filter.value === 'all' ? store.doc.statuses : store.doc.statuses.filter((item) => item.targetType === filter.value),
)
const timeline = computed(() => {
  const map = new Map<number, ContinuityState[]>()
  for (const state of store.doc.statuses) {
    const list = map.get(state.ep) ?? []
    list.push(state)
    map.set(state.ep, list)
  }
  return [...map.entries()].sort((a, b) => a[0] - b[0]).map(([ep, items]) => ({ ep, items }))
})

function jumpScene(ep: number) {
  store.selectEpisode(ep)
  store.selectModule('script')
}

function add() {
  store.addState()
  ui.toast(`已新增状态并关联第 ${store.episodeNo} 集，请补全目标与变更`, 'info')
}

function resolve(id: string) {
  store.resolveState(id)
  ui.toast('已标记冲突解决，可重新发起审核验证连续性', 'ok')
}
</script>

<style scoped>
.st-alert {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr) auto auto;
  gap: 4px 10px;
  align-items: center;
  padding: 10px 12px;
  border: 1px solid rgba(255, 143, 143, 0.32);
  border-radius: var(--radius-m);
  background: var(--ds-danger-soft);
}
.st-alert-icon {
  width: 24px;
  height: 24px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--ds-danger);
  color: #1a0d0d;
  font-weight: 700;
}
.st-alert-main { display: grid; gap: 2px; }
.st-alert-main b { font-size: 11.5px; color: var(--ds-text-primary); }
.st-alert-main p { font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.st-alert-main small { font-size: 9.5px; color: var(--ds-text-muted); }
.st-filters { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 8px; }
.st-count { font-family: var(--mono); font-size: 9px; color: var(--ds-text-disabled); }
.st-list { display: grid; }
.st-row {
  display: grid;
  grid-template-columns: 118px minmax(0, 1fr) 104px auto;
  gap: 10px;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid var(--ds-border);
}
.st-row:last-child { border-bottom: 0; }
.st-row.is-risk { background: linear-gradient(90deg, var(--ds-danger-soft), transparent 60%); }
.st-row-target { display: grid; gap: 2px; }
.st-type { font-size: 9px; letter-spacing: 0.08em; color: var(--ds-text-disabled); }
.st-row-target b { font-size: 11.5px; color: var(--ds-text-primary); }
.st-row-change { display: grid; gap: 3px; min-width: 0; }
.st-row-change p { font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.st-transition { display: flex; align-items: center; gap: 4px; font-size: 9px; color: var(--ds-text-disabled); }
.st-transition i { color: var(--ds-interactive); font-style: normal; }
.st-row-link { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.st-row-link small { font-size: 9px; color: var(--ds-text-disabled); }
.st-row-actions { display: flex; gap: 4px; }
.st-timeline { display: grid; gap: 7px; }
.st-ep { display: grid; grid-template-columns: 56px minmax(0, 1fr); gap: 8px; align-items: start; }
.st-ep-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-disabled); padding-top: 3px; }
.st-ep-items { display: flex; flex-wrap: wrap; gap: 5px; }
.st-ep-chip {
  display: grid;
  gap: 1px;
  padding: 4px 7px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  text-align: left;
  cursor: pointer;
}
.st-ep-chip.is-risk { border-color: rgba(255, 143, 143, 0.4); }
.st-ep-chip b { font-size: 9.5px; color: var(--ds-text-secondary); }
.st-ep-chip small { font-size: 9px; color: var(--ds-text-disabled); }
</style>
