<template>
  <div class="ss-board">
    <section class="fd-hero" :class="locked ? 'is-locked' : ready ? 'is-ready' : 'is-blocked'">
      <div class="fd-hero-main">
        <span class="fd-hero-kicker">{{ store.doc.work.id }} · {{ store.doc.work.entryLabel }}</span>
        <h2>《{{ store.doc.work.title }}》{{ locked ? '已定稿' : ready ? '可以定稿' : '尚未满足定稿条件' }}</h2>
        <p>
          {{
            locked
              ? `正式剧本版本已锁定，${store.doc.work.handoff === '已交接' ? '生产需求已交接至素材资产生产工作台。' : '等待交接至生产工作台。'}`
              : ready
                ? '四项前置门禁已通过。锁定后版本转为只读，并自动提取人物、场景、道具、服装需求。'
                : '定稿锁定会阻止后续编辑；请先清掉高危冲突与未通过审核，再回到这里。'
          }}
        </p>
      </div>
      <div class="fd-hero-side">
        <div class="fd-fact"><b>{{ store.series?.score ?? '—' }}</b><small>全剧综合</small></div>
        <div class="fd-fact"><b>{{ passedGate }}/4</b><small>前置门禁</small></div>
      </div>
      <div class="fd-hero-actions">
        <AppButton v-if="!locked" variant="primary" icon="lock" :disabled="!ready" @click="store.drawers.finalize = true">
          {{ ready ? '去定稿锁定' : `还差 ${blocked} 项` }}
        </AppButton>
        <AppButton v-else variant="primary" icon="deliver" :disabled="store.doc.work.handoff === '已交接'" @click="store.drawers.finalize = true">
          {{ store.doc.work.handoff === '已交接' ? '已完成交接' : '去交接生产' }}
        </AppButton>
        <AppButton variant="secondary" icon="history" @click="store.drawers.version = true">查看正式版本</AppButton>
      </div>
    </section>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />定稿门禁</div>
          <p class="ss-card-sub">四项前置由内容推导，任一未过都不放开锁定；正式版本是锁定后的结果。</p>
        </div>
        <span class="ss-tag">{{ passedGate }}/4 前置</span>
      </div>
      <div class="fd-gates">
        <div v-for="item in store.gate.items" :key="item.key" class="fd-gate" :class="{ 'is-pass': item.passed, 'is-pending': item.key === 'version' && !item.passed }">
          <span class="fd-gate-mark">{{ item.passed ? '✓' : item.key === 'version' ? '○' : '×' }}</span>
          <div class="fd-gate-main">
            <b>{{ item.label }}</b>
            <small>{{ item.note }}</small>
          </div>
          <button v-if="!item.passed && item.key !== 'version'" type="button" class="ss-mini-btn" @click="goFix(item.key)">去处理</button>
        </div>
      </div>
    </section>

    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />生产需求提取</div>
            <p class="ss-card-sub">定稿时自动生成；剧本阶段只定义需求，不做任何视觉或声音素材。</p>
          </div>
        </div>
        <div class="fd-require">
          <div class="fd-require-item"><b>{{ store.doc.cast.length }}</b><span>人物</span><small>{{ confirmedCast }} 人已确认</small></div>
          <div class="fd-require-item"><b>{{ locations.length }}</b><span>场景</span><small>{{ store.doc.scenes.length }} 场复用</small></div>
          <div class="fd-require-item"><b>{{ props.length }}</b><span>道具</span><small>{{ props.slice(0, 2).join('、') || '待提取' }}</small></div>
          <div class="fd-require-item"><b>{{ costumeCount }}</b><span>服装造型</span><small>{{ store.doc.statuses.length }} 条状态</small></div>
        </div>
        <div class="fd-lists">
          <div class="fd-list">
            <span class="ss-label">人物需求</span>
            <div class="fd-chips">
              <span v-for="member in store.doc.cast" :key="member.id" class="ss-chip is-static">{{ member.name }} · {{ member.role }}</span>
            </div>
          </div>
          <div class="fd-list">
            <span class="ss-label">场景需求</span>
            <div class="fd-chips">
              <span v-for="location in locations" :key="location" class="ss-chip is-static">{{ location }}</span>
            </div>
          </div>
          <div class="fd-list">
            <span class="ss-label">道具需求</span>
            <div class="fd-chips">
              <span v-for="prop in props" :key="prop" class="ss-chip is-static">{{ prop }}</span>
            </div>
          </div>
        </div>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />交接触点</div>
            <p class="ss-card-sub">创作阶段止于正式剧本与生产需求，素材生产在独立工作台完成。</p>
          </div>
        </div>
        <div class="fd-flow">
          <div class="fd-step is-done">
            <span>01</span>
            <b>正式剧本锁定</b>
            <small>{{ locked ? (store.currentVersion?.id ?? '已锁定') : '待定稿' }}</small>
          </div>
          <div class="fd-step" :class="{ 'is-done': locked }">
            <span>02</span>
            <b>生产需求提取</b>
            <small>{{ locked ? '人物 / 场景 / 道具 / 服装' : '定稿后自动执行' }}</small>
          </div>
          <div class="fd-step" :class="{ 'is-done': store.doc.work.handoff === '已交接' }">
            <span>03</span>
            <b>交接生产工作台</b>
            <small>{{ store.doc.work.handoff }}</small>
          </div>
        </div>
        <p class="fd-note">
          审核通过不代表自动定稿；定稿必须由你确认。锁定后如需修改，应从版本管理恢复历史版本并重新走审核。
        </p>
        <div class="ss-row">
          <button type="button" class="ss-mini-btn" @click="store.drawers.review = true">查看审核记录</button>
          <button type="button" class="ss-mini-btn" @click="store.selectModule('manage')">查看版本与日志</button>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
/** 定稿交付：四项前置门禁 + 正式版本结果、生产需求提取预览、交接触点与定稿入口。 */
import { computed } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import type { ModuleKey } from '../../../../domain/creation/types'

const store = useCreationStudioStore()

const locked = computed(() => store.doc.work.locked)
const ready = computed(() => store.gate.ready)
const blocked = computed(() => store.gate.items.filter((item) => !item.passed && item.key !== 'version').length)
const passedGate = computed(() => store.gate.items.filter((item) => item.passed && item.key !== 'version').length)
const confirmedCast = computed(() => store.doc.cast.filter((member) => member.status === '已确认').length)
const locations = computed(() => [...new Set(store.doc.scenes.map((scene) => scene.location))])
const props = computed(() => [...new Set(store.doc.statuses.filter((state) => state.targetType === '道具').map((state) => state.target))])
const costumeCount = computed(() => store.doc.statuses.filter((state) => state.change.includes('换装')).length)

const FIX_MODULE: Record<string, ModuleKey> = {
  script: 'script',
  'episode-review': 'review',
  'series-review': 'review',
  continuity: 'state',
}

function goFix(key: string) {
  const target = FIX_MODULE[key]
  if (target) store.selectModule(target)
}
</script>

<style scoped>
.fd-hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}
.fd-hero.is-ready { border-color: rgba(94, 214, 164, 0.32); background: linear-gradient(120deg, var(--ds-ok-soft), transparent 60%), var(--ds-surface-1); }
.fd-hero.is-blocked { border-color: rgba(255, 143, 143, 0.3); background: linear-gradient(120deg, var(--ds-danger-soft), transparent 60%), var(--ds-surface-1); }
.fd-hero.is-locked { border-color: var(--ds-interactive-line); background: linear-gradient(120deg, rgba(240, 163, 94, 0.1), transparent 60%), var(--ds-surface-1); }
.fd-hero-main { display: grid; gap: 4px; grid-column: 1; }
.fd-hero-kicker { font-family: var(--mono); font-size: 9.5px; letter-spacing: 0.08em; color: var(--ds-text-disabled); }
.fd-hero-main h2 { font-size: 20px; font-weight: 700; letter-spacing: -0.01em; color: var(--ds-text-primary); }
.fd-hero-main p { max-width: 72ch; font-size: 11px; line-height: 1.65; color: var(--ds-text-muted); }
.fd-hero-side { display: flex; gap: 8px; grid-column: 2; grid-row: 1 / span 2; align-self: start; }
.fd-fact {
  min-width: 78px;
  padding: 7px 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.fd-fact b { display: block; font-family: var(--mono); font-size: 17px; line-height: 1.25; color: var(--ds-text-primary); }
.fd-fact small { display: block; margin-top: 1px; font-size: 9px; color: var(--ds-text-muted); }
.fd-hero-actions { display: flex; gap: 8px; flex-wrap: wrap; grid-column: 1 / -1; }
.fd-gates { display: grid; gap: 2px; }
.fd-gate { display: flex; align-items: center; gap: 9px; padding: 6px 0; border-bottom: 1px solid var(--ds-border); }
.fd-gate:last-child { border-bottom: 0; }
.fd-gate-mark { width: 18px; height: 18px; display: grid; place-items: center; border-radius: 50%; background: var(--ds-danger-soft); color: var(--ds-danger); font-size: 10px; }
.fd-gate.is-pass .fd-gate-mark { background: var(--ds-ok-soft); color: var(--ds-ok); }
.fd-gate.is-pending .fd-gate-mark { background: var(--ds-surface-3); color: var(--ds-text-muted); }
.fd-gate-main { flex: 1; display: grid; gap: 1px; }
.fd-gate-main b { font-size: 11px; color: var(--ds-text-secondary); }
.fd-gate-main small { font-size: 9.5px; color: var(--ds-text-disabled); }
.fd-require { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
.fd-require-item { display: grid; gap: 1px; padding: 7px 8px; border: 1px solid var(--ds-border); border-radius: var(--radius-s); background: var(--ds-surface-2); }
.fd-require-item b { font-family: var(--mono); font-size: 17px; color: var(--ds-text-primary); }
.fd-require-item span { font-size: 10px; color: var(--ds-text-secondary); }
.fd-require-item small { font-size: 8.5px; color: var(--ds-text-disabled); }
.fd-lists { display: grid; gap: 9px; margin-top: 10px; }
.fd-list { display: grid; gap: 4px; }
.fd-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.fd-flow { display: grid; gap: 6px; }
.fd-step { display: grid; grid-template-columns: 22px minmax(0, 1fr); align-items: baseline; gap: 2px 7px; padding: 7px 8px; border: 1px dashed var(--ds-border-strong); border-radius: var(--radius-s); }
.fd-step b { font-size: 10.5px; color: var(--ds-text-secondary); }
.fd-step small { grid-column: 2; font-size: 9px; color: var(--ds-text-disabled); }
.fd-step span { font-family: var(--mono); font-size: 9px; color: var(--ds-text-disabled); }
.fd-step.is-done { border-style: solid; border-color: rgba(94, 214, 164, 0.3); background: var(--ds-ok-soft); }
.fd-note { margin-top: 8px; font-size: 9.5px; line-height: 1.6; color: var(--ds-text-muted); }
@media (max-width: 1360px) {
  .fd-require { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
