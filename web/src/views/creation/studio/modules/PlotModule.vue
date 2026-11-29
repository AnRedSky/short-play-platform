<template>
  <div class="ss-board">
    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />主线与支线</div>
            <p class="ss-card-sub">{{ mainCount }} 条主线、{{ sideCount }} 条支线，各自标注覆盖集数。</p>
          </div>
        </div>
        <div class="pm-threads">
          <article v-for="thread in store.doc.plot.threads" :key="thread.id" class="pm-thread" :class="{ 'is-side': thread.kind === '支线' }">
            <div class="pm-thread-head">
              <span class="ss-pill" :class="thread.kind === '主线' ? 'is-accent' : 'is-mute'">{{ thread.kind }}</span>
              <b>{{ thread.title }}</b>
              <span class="ss-tag">{{ thread.eps }}</span>
            </div>
            <p>{{ thread.summary }}</p>
            <small>{{ thread.status }}</small>
          </article>
        </div>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />高潮与收束</div>
            <p class="ss-card-sub">高潮不是最大声的一场，而是主角必须付代价的那一次选择。</p>
          </div>
          <button type="button" class="ss-mini-btn" @click="askAi">AI 检查结构</button>
        </div>
        <div class="ss-field">
          <label class="ss-label" for="plot-premise">一句话前提</label>
          <textarea id="plot-premise" v-model="store.doc.plot.premise" class="ss-area is-line" rows="2"></textarea>
        </div>
        <div class="ss-field pm-gap">
          <label class="ss-label" for="plot-climax">高潮与结局落点</label>
          <textarea id="plot-climax" v-model="store.doc.plot.climax" class="ss-area is-tall" rows="6"></textarea>
        </div>
      </section>
    </div>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />剧情结构图</div>
          <p class="ss-card-sub">按幕分组的关键事件；点事件可跳到对应集的分集剧本。</p>
        </div>
        <span class="ss-tag">{{ store.doc.plot.events.length }} 个事件</span>
      </div>
      <div class="pm-acts">
        <div v-for="act in acts" :key="act.name" class="pm-act">
          <div class="pm-act-head">
            <b>{{ act.name }}</b>
            <span>{{ act.events.length }} 事件</span>
          </div>
          <button
            v-for="event in act.events"
            :key="event.id"
            type="button"
            class="pm-event"
            @click="jump(event.ep)"
          >
            <span class="pm-event-meta">
              <span class="ss-tag">E{{ String(event.ep).padStart(2, '0') }}</span>
              <span class="pm-type" :class="`is-${event.type}`">{{ event.type }}</span>
            </span>
            <b>{{ event.title }}</b>
            <small>{{ event.impact }}</small>
          </button>
        </div>
      </div>
    </section>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />反转设计</div>
          <p class="ss-card-sub">每个反转都要有前置铺垫；没有铺垫的反转是漏洞。</p>
        </div>
        <span class="ss-tag">{{ store.doc.plot.reversals.length }} 个反转</span>
      </div>
      <div class="pm-reversals">
        <article v-for="reversal in store.doc.plot.reversals" :key="reversal.id" class="pm-reversal">
          <div class="pm-reversal-head">
            <span class="ss-tag">E{{ String(reversal.ep).padStart(2, '0') }}</span>
            <b>{{ reversal.title }}</b>
          </div>
          <p><span>真相</span>{{ reversal.truth }}</p>
          <p class="is-plant"><span>铺垫</span>{{ reversal.plant }}</p>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 剧情设计：主线支线、关键事件结构图、反转与高潮收束。 */
import { computed } from 'vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()

const mainCount = computed(() => store.doc.plot.threads.filter((thread) => thread.kind === '主线').length)
const sideCount = computed(() => store.doc.plot.threads.filter((thread) => thread.kind === '支线').length)

const acts = computed(() => {
  const map = new Map<string, typeof store.doc.plot.events>()
  for (const event of store.doc.plot.events) {
    const list = map.get(event.act) ?? []
    list.push(event)
    map.set(event.act, list)
  }
  return [...map.entries()].map(([name, events]) => ({ name, events }))
})

function jump(ep: number) {
  store.selectEpisode(ep)
  store.selectModule('script')
}

function askAi() {
  store.skill = '剧情创作'
  store.prompt = '检查四幕结构与反转铺垫是否成立'
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成剧情结构意见，见右侧候选区', 'ok')
}
</script>

<style scoped>
.pm-threads { display: grid; gap: 6px; }
.pm-thread {
  display: grid;
  gap: 3px;
  padding: 8px 9px;
  border: 1px solid var(--ds-border);
  border-left: 2px solid var(--ds-interactive);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.pm-thread.is-side { border-left-color: var(--ds-border-strong); }
.pm-thread-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.pm-thread-head b { font-size: 11px; color: var(--ds-text-primary); }
.pm-thread p { font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.pm-thread small { font-size: 9px; color: var(--ds-text-disabled); }
.pm-gap { margin-top: 10px; }
.pm-acts { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
.pm-act { display: grid; gap: 5px; align-content: start; padding: 8px; border: 1px solid var(--ds-border); border-radius: var(--radius-m); background: var(--ds-surface-2); }
.pm-act-head { display: flex; align-items: center; justify-content: space-between; }
.pm-act-head b { font-size: 10.5px; color: var(--ds-text-secondary); }
.pm-act-head span { font-family: var(--mono); font-size: 9px; color: var(--ds-text-disabled); }
.pm-event {
  display: grid;
  gap: 3px;
  padding: 6px 7px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-1);
  text-align: left;
  cursor: pointer;
}
.pm-event:hover { border-color: var(--ds-interactive-line); }
.pm-event-meta { display: flex; align-items: center; gap: 4px; }
.pm-type { font-size: 9px; color: var(--ds-text-muted); }
.pm-type.is-反转 { color: var(--ds-interactive); }
.pm-type.is-高潮 { color: var(--ds-danger); }
.pm-event b { font-size: 10px; font-weight: 560; color: var(--ds-text-secondary); line-height: 1.45; }
.pm-event small { font-size: 9px; line-height: 1.45; color: var(--ds-text-disabled); }
.pm-reversals { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.pm-reversal {
  display: grid;
  gap: 4px;
  padding: 9px;
  border: 1px solid var(--ds-border);
  border-top: 2px solid var(--ds-interactive);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.pm-reversal-head { display: flex; align-items: center; gap: 6px; }
.pm-reversal-head b { font-size: 11px; color: var(--ds-text-primary); }
.pm-reversal p { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.pm-reversal p span { display: inline-block; margin-right: 4px; font-size: 9px; color: var(--ds-text-disabled); }
.pm-reversal p.is-plant { padding-top: 4px; border-top: 1px dashed var(--ds-border); color: var(--ds-text-disabled); }
@media (max-width: 1360px) {
  .pm-reversals { grid-template-columns: minmax(0, 1fr); }
}
</style>
