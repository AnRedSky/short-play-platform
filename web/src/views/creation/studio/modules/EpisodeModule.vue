<template>
  <div class="ss-board">
    <div class="em-split">
      <section class="ss-card em-list-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />分集清单</div>
            <p class="ss-card-sub">{{ store.doc.work.episodeCount }} 集 / 90 秒单集</p>
          </div>
        </div>
        <div class="em-list">
          <button
            v-for="episode in store.doc.episodes"
            :key="episode.no"
            type="button"
            class="em-ep"
            :class="{ 'is-on': store.episodeNo === episode.no }"
            @click="store.selectEpisode(episode.no)"
          >
            <span class="em-no">{{ String(episode.no).padStart(2, '0') }}</span>
            <span class="em-ep-main">
              <b>{{ episode.title }}</b>
              <small>{{ sceneCount(episode.no) }} 场 · {{ episode.hookType }}</small>
            </span>
            <span class="em-dot" :class="`is-${episode.status}`" :title="episode.status" />
          </button>
        </div>
      </section>

      <section v-if="active" class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />第 {{ active.no }} 集 · {{ active.title }}</div>
            <p class="ss-card-sub">一集只解决一个目标；冲突、事件和钩子都必须服务这个目标。</p>
          </div>
          <span class="ss-pill" :class="active.status === '已审' ? 'is-ok' : active.status === '未开始' ? 'is-mute' : 'is-warn'">{{ active.status }}</span>
        </div>

        <div class="ss-grid-2">
          <div class="ss-field">
            <label class="ss-label" :for="`ep-title-${active.no}`">集标题</label>
            <input :id="`ep-title-${active.no}`" v-model="active.title" class="ss-input" />
          </div>
          <div class="ss-field">
            <label class="ss-label" :for="`ep-hook-${active.no}`">结尾钩子类型</label>
            <select :id="`ep-hook-${active.no}`" v-model="active.hookType" class="ss-select">
              <option v-for="type in HOOK_TYPES" :key="type" :value="type">{{ type }}</option>
            </select>
          </div>
        </div>

        <div class="ss-stack em-gap">
          <div class="ss-field">
            <label class="ss-label" :for="`ep-goal-${active.no}`">本集剧情目标</label>
            <textarea :id="`ep-goal-${active.no}`" v-model="active.goal" class="ss-area is-line" rows="2"></textarea>
          </div>
          <div class="ss-field">
            <label class="ss-label" :for="`ep-conflict-${active.no}`">核心冲突</label>
            <textarea :id="`ep-conflict-${active.no}`" v-model="active.conflict" class="ss-area is-line" rows="2"></textarea>
          </div>

          <div class="ss-field">
            <label class="ss-label">关键事件</label>
            <div class="em-events">
              <div v-for="(event, index) in active.events" :key="`${active.no}-${index}`" class="em-event">
                <span class="ss-mono">{{ index + 1 }}</span>
                <input v-model="active.events[index]" class="ss-input" aria-label="关键事件" />
                <button type="button" class="ss-mini-btn" aria-label="删除事件" @click="active.events.splice(index, 1)">删</button>
              </div>
              <div class="em-event-add">
                <input v-model="newEvent" class="ss-input" placeholder="补一个关键事件，回车添加" @keydown.enter.prevent="addEvent" />
                <button type="button" class="ss-mini-btn" @click="addEvent">添加</button>
              </div>
            </div>
          </div>

          <div class="ss-grid-2">
            <div class="ss-field">
              <label class="ss-label" :for="`ep-change-${active.no}`">人物发展</label>
              <textarea :id="`ep-change-${active.no}`" v-model="active.change" class="ss-area is-line" rows="2"></textarea>
            </div>
            <div class="ss-field">
              <label class="ss-label" :for="`ep-hook-text-${active.no}`">结尾悬念</label>
              <textarea :id="`ep-hook-text-${active.no}`" v-model="active.cliffhanger" class="ss-area is-line" rows="2"></textarea>
            </div>
          </div>
        </div>

        <div class="em-actions">
          <button type="button" class="ss-mini-btn" @click="askAi('分集创作', '按当前集目标换一个结尾钩子')">AI 换钩子</button>
          <button type="button" class="ss-mini-btn" @click="askAi('分集创作', '检查这一集节奏是否可以压到 90 秒')">AI 调节奏</button>
          <button type="button" class="ss-mini-btn" @click="store.selectModule('script')">去写这一集 →</button>
        </div>
      </section>
    </div>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />全剧节奏带</div>
          <p class="ss-card-sub">每集一个格子；钩子类型决定观众在哪个位置被拉住。</p>
        </div>
        <div class="ss-row">
          <AppButton size="sm" variant="secondary" icon="plus" @click="addEpisode">新增一集</AppButton>
          <button type="button" class="ss-mini-btn" @click="askAi('分集创作', '按 16 集重排一次钩子分布')">AI 重排分集</button>
        </div>
      </div>
      <div class="em-band">
        <button
          v-for="episode in store.doc.episodes"
          :key="episode.no"
          type="button"
          class="em-band-cell"
          :class="{ 'is-on': store.episodeNo === episode.no }"
          :title="`第 ${episode.no} 集：${episode.goal}`"
          @click="store.selectEpisode(episode.no)"
        >
          <span>{{ episode.no }}</span>
          <i :class="`is-${episode.status}`" />
          <small>{{ episode.hookType.replace('钩子', '') }}</small>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 分集规划：16 集清单、单集目标/冲突/事件/人物变化/钩子编辑与 AI 生成重排。 */
import { computed, ref } from 'vue'
import AppButton from '../../../../components/ds/AppButton.vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()
const newEvent = ref('')

const HOOK_TYPES = ['信息钩子', '反转钩子', '情感钩子', '危机钩子', '身份钩子', '待设定']
const active = computed(() => store.doc.episodes.find((episode) => episode.no === store.episodeNo))

function sceneCount(no: number) {
  return store.doc.scenes.filter((scene) => scene.ep === no).length
}

function addEvent() {
  if (!active.value || !newEvent.value.trim()) return
  active.value.events.push(newEvent.value.trim())
  newEvent.value = ''
}

function addEpisode() {
  store.addEpisode()
  ui.toast(`已新增第 ${store.episodeNo} 集，等待填写剧情目标`, 'info')
}

function askAi(skill: '分集创作', prompt: string) {
  store.skill = skill
  store.prompt = prompt
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成分集候选，可在右侧采纳', 'ok')
}
</script>

<style scoped>
.em-split { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 10px; align-items: start; }
.em-list { display: grid; gap: 1px; }
.em-ep {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr) 8px;
  gap: 6px;
  align-items: center;
  padding: 5px 6px;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  background: none;
  text-align: left;
  cursor: pointer;
}
.em-ep:hover { background: var(--ds-surface-2); }
.em-ep.is-on { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.em-no { font-family: var(--mono); font-size: 10px; color: var(--ds-text-disabled); }
.em-ep-main { display: grid; gap: 1px; min-width: 0; }
.em-ep-main b { font-size: 10.5px; font-weight: 560; color: var(--ds-text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.em-ep-main small { font-size: 8.5px; color: var(--ds-text-disabled); }
.em-dot { width: 5px; height: 5px; border-radius: 50%; background: var(--ds-text-disabled); }
.em-dot.is-已审 { background: var(--ds-ok); }
.em-dot.is-待审 { background: var(--ds-warn); }
.em-dot.is-已写 { background: var(--ds-info); }
.em-gap { margin-top: 10px; }
.em-events { display: grid; gap: 4px; }
.em-event { display: grid; grid-template-columns: 16px minmax(0, 1fr) auto; gap: 4px; align-items: center; }
.em-event .ss-mono { font-size: 9px; color: var(--ds-text-disabled); }
.em-event-add { display: flex; gap: 4px; }
.em-actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; padding-top: 9px; border-top: 1px solid var(--ds-border); }
.em-band { display: grid; grid-template-columns: repeat(16, minmax(0, 1fr)); gap: 3px; }
.em-band-cell {
  display: grid;
  gap: 2px;
  place-items: center;
  padding: 5px 2px;
  border: 1px solid var(--ds-border);
  border-radius: 4px;
  background: var(--ds-surface-2);
  cursor: pointer;
}
.em-band-cell.is-on { border-color: var(--ds-interactive); }
.em-band-cell span { font-family: var(--mono); font-size: 9px; color: var(--ds-text-muted); }
.em-band-cell i { width: 100%; height: 2px; border-radius: 1px; background: var(--ds-surface-3); }
.em-band-cell i.is-已审 { background: var(--ds-ok); }
.em-band-cell i.is-待审 { background: var(--ds-warn); }
.em-band-cell i.is-已写 { background: var(--ds-info); }
.em-band-cell small { font-size: 8px; color: var(--ds-text-disabled); white-space: nowrap; }
@media (max-width: 1360px) {
  .em-split { grid-template-columns: minmax(0, 1fr); }
  .em-list { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .em-band { grid-template-columns: repeat(8, minmax(0, 1fr)); }
}
</style>
