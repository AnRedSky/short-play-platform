<template>
  <div class="ss-board">
    <div class="cm-split">
      <section class="ss-card cm-list-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />人物档案</div>
            <p class="ss-card-sub">{{ store.doc.cast.length }} 人 · {{ confirmed }} 人已确认</p>
          </div>
        </div>
        <div class="cm-list">
          <button
            v-for="member in store.doc.cast"
            :key="member.id"
            type="button"
            class="cm-person"
            :class="{ 'is-on': active?.id === member.id }"
            @click="activeId = member.id"
          >
            <span class="cm-avatar" :style="{ borderColor: member.color }">{{ member.name.slice(0, 1) }}</span>
            <span class="cm-person-main">
              <b>{{ member.name }}</b>
              <small>{{ member.role }} · {{ member.identity }}</small>
            </span>
            <span class="ss-pill" :class="member.status === '已确认' ? 'is-ok' : 'is-warn'">{{ member.status }}</span>
          </button>
        </div>
      </section>

      <section v-if="active" class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />{{ active.name }} · 人物设定</div>
            <p class="ss-card-sub">想要、阻力与秘密三件套决定这个人在每一场戏里会怎么选。</p>
          </div>
          <span class="ss-tag">{{ active.id }}</span>
        </div>

        <div class="ss-grid-3 cm-basic">
          <div class="ss-field">
            <label class="ss-label">姓名</label>
            <input v-model="active.name" class="ss-input" />
          </div>
          <div class="ss-field">
            <label class="ss-label">身份</label>
            <input v-model="active.identity" class="ss-input" />
          </div>
          <div class="ss-field">
            <label class="ss-label">年龄</label>
            <input v-model.number="active.age" type="number" class="ss-input" />
          </div>
        </div>

        <div class="ss-stack cm-gap">
          <div class="ss-field">
            <label class="ss-label">性格关键词</label>
            <div class="ss-row">
              <span v-for="tag in active.persona" :key="tag" class="ss-chip is-static">{{ tag }}</span>
            </div>
          </div>
          <div class="ss-grid-2">
            <div class="ss-field">
              <label class="ss-label">他想要什么</label>
              <textarea v-model="active.want" class="ss-area is-line" rows="2"></textarea>
            </div>
            <div class="ss-field">
              <label class="ss-label">什么阻挡他</label>
              <textarea v-model="active.obstacle" class="ss-area is-line" rows="2"></textarea>
            </div>
          </div>
          <div class="ss-field">
            <label class="ss-label">秘密 / 隐藏动机</label>
            <textarea v-model="active.secret" class="ss-area is-line" rows="2"></textarea>
          </div>
          <div class="ss-field">
            <label class="ss-label">背景介绍</label>
            <textarea v-model="active.background" class="ss-area" rows="3"></textarea>
          </div>
        </div>
      </section>
    </div>

    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />成长弧线</div>
            <p class="ss-card-sub">从「相信什么」到「付出什么代价」，每步都落在集数。</p>
          </div>
        </div>
        <div v-if="active" class="cm-arc">
          <div v-for="(step, index) in active.arc" :key="`${step.stage}-${index}`" class="cm-arc-row">
            <span class="cm-arc-dot" aria-hidden="true" />
            <div>
              <b>{{ step.stage }} <small>{{ step.ep }}</small></b>
              <p>{{ step.change }}</p>
            </div>
          </div>
        </div>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />利益冲突矩阵</div>
            <p class="ss-card-sub">谁和谁在争同一件东西，决定对峙戏的强度。</p>
          </div>
        </div>
        <div v-if="active" class="cm-relations">
          <div v-for="relation in active.relations" :key="relation.to" class="cm-relation">
            <div class="cm-relation-head">
              <b>{{ relation.to }}</b>
              <span class="ss-pill is-mute">{{ relation.kind }}</span>
            </div>
            <p>{{ relation.tension }}</p>
          </div>
        </div>
        <div v-if="active" class="cm-conflict">核心冲突：{{ active.conflict }}</div>
      </section>
    </div>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />人物关系图谱</div>
          <p class="ss-card-sub">连线代表直接关系；点人物切换档案，橙色为当前人物。</p>
        </div>
        <button type="button" class="ss-mini-btn" @click="askAi">AI 检查人物动机</button>
      </div>
      <svg class="cm-graph" viewBox="0 0 600 250" role="img" aria-label="人物关系图谱">
        <g v-for="edge in edges" :key="edge.key">
          <line :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2" stroke="#39424f" stroke-width="1.2" />
        </g>
        <g v-for="node in nodes" :key="node.id" class="cm-node" @click="activeId = node.id">
          <circle :cx="node.x" :cy="node.y" :r="node.id === active?.id ? 20 : 16" :fill="node.id === active?.id ? '#2a2018' : '#171c24'" :stroke="node.color" stroke-width="1.4" />
          <text :x="node.x" :y="node.y + 4" text-anchor="middle" font-size="11" fill="#e9edf3">{{ node.name.slice(0, 1) }}</text>
          <text :x="node.x" :y="node.y + 32" text-anchor="middle" font-size="9.5" fill="#8d97a4">{{ node.name }}</text>
        </g>
      </svg>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 人物设计：档案、性格、动机、成长弧线、关系图谱与利益冲突矩阵。 */
import { computed, ref, watch } from 'vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()
const activeId = ref(store.doc.cast[0]?.id ?? '')

const active = computed(() => store.doc.cast.find((member) => member.id === activeId.value))
const confirmed = computed(() => store.doc.cast.filter((member) => member.status === '已确认').length)

const nodes = computed(() =>
  store.doc.cast.map((member, index) => {
    const angle = (Math.PI * 2 * index) / Math.max(1, store.doc.cast.length) - Math.PI / 2
    return {
      id: member.id,
      name: member.name,
      color: member.color,
      x: Math.round(300 + Math.cos(angle) * 235),
      y: Math.round(128 + Math.sin(angle) * 82),
    }
  }),
)

const edges = computed(() => {
  const list: Array<{ key: string; x1: number; y1: number; x2: number; y2: number }> = []
  for (const member of store.doc.cast) {
    for (const relation of member.relations) {
      const from = nodes.value.find((node) => node.name === member.name)
      const to = nodes.value.find((node) => node.name === relation.to)
      if (!from || !to) continue
      const key = [from.id, to.id].sort().join('-')
      if (list.some((edge) => edge.key === key)) continue
      list.push({ key, x1: from.x, y1: from.y, x2: to.x, y2: to.y })
    }
  }
  return list
})

watch(
  () => store.doc.cast.length,
  () => {
    if (!active.value) activeId.value = store.doc.cast[0]?.id ?? ''
  },
)

function askAi() {
  store.skill = '人物创作'
  store.prompt = `${active.value?.name ?? '主角'}的动机是否站得住`
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成人物动机评审候选', 'ok')
}
</script>

<style scoped>
.cm-split { display: grid; grid-template-columns: 196px minmax(0, 1fr); gap: 10px; align-items: start; }
.cm-list { display: grid; gap: 2px; }
.cm-person {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr);
  gap: 2px 7px;
  align-items: center;
  padding: 7px 6px;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  background: none;
  text-align: left;
  cursor: pointer;
}
.cm-person:hover { background: var(--ds-surface-2); }
.cm-person.is-on { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.cm-avatar {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  border: 1px solid var(--ds-border);
  background: var(--ds-surface-3);
  font-size: 12px;
  color: var(--ds-text-primary);
}
.cm-person-main { display: grid; gap: 1px; min-width: 0; }
.cm-person-main b { font-size: 11.5px; color: var(--ds-text-primary); }
.cm-person-main small { font-size: 9px; color: var(--ds-text-disabled); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cm-person .ss-pill { grid-column: 2; justify-self: start; height: 16px; font-size: 9px; }
.cm-basic { margin-bottom: 8px; }
.cm-arc { display: grid; gap: 2px; }
.cm-arc-row {
  display: grid;
  grid-template-columns: 10px minmax(0, 1fr);
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--ds-border);
}
.cm-arc-row:last-child { border-bottom: 0; }
.cm-arc-dot { width: 5px; height: 5px; margin-top: 6px; border-radius: 50%; background: var(--ds-interactive); }
.cm-arc-row b { font-size: 10.5px; color: var(--ds-text-secondary); }
.cm-arc-row b small { font-family: var(--mono); font-size: 9px; font-weight: 400; color: var(--ds-text-disabled); }
.cm-arc-row p { margin-top: 2px; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-muted); }
.cm-relations { display: grid; gap: 6px; }
.cm-relation { display: grid; gap: 2px; padding-bottom: 5px; border-bottom: 1px dashed var(--ds-border); }
.cm-relation:last-child { border-bottom: 0; }
.cm-relation-head { display: flex; align-items: center; gap: 6px; }
.cm-relation-head b { font-size: 10.5px; color: var(--ds-text-secondary); }
.cm-relation p { font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.cm-conflict { margin-top: 8px; padding: 7px 8px; border-left: 2px solid var(--ds-danger); background: var(--ds-danger-soft); font-size: 10px; line-height: 1.55; color: var(--ds-text-secondary); }
.cm-graph { width: 100%; height: auto; max-height: 250px; }
.cm-node { cursor: pointer; }
</style>
