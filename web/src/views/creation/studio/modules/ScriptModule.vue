<template>
  <div class="sc-board">
    <div class="sc-toolbar">
      <div class="sc-selectors">
        <select :value="store.episodeNo" class="ss-select sc-ep-select" aria-label="选择集数" @change="changeEpisode">
          <option v-for="episode in store.doc.episodes" :key="episode.no" :value="episode.no">
            第 {{ episode.no }} 集 · {{ episode.title }}
          </option>
        </select>
        <span class="ss-tag">{{ store.activeScenes.length }} 场</span>
        <span v-if="store.activeEpisode" class="ss-pill is-mute">{{ store.activeEpisode.status }}</span>
      </div>
      <div class="sc-tools">
        <button type="button" class="ss-mini-btn" @click="store.createScene()">新增场次</button>
        <button type="button" class="ss-mini-btn" @click="askAi('剧本创作', '把当前场次动作扩写到可拍细节')">AI 扩写</button>
        <button type="button" class="ss-mini-btn" @click="askAi('剧本创作', '把当前场次对白改得更少更狠')">AI 改对白</button>
      </div>
    </div>

    <div v-if="store.activeEpisode" class="sc-ep-goal">
      <div class="ss-field">
        <label class="ss-label" :for="`sc-ep-title`">本集标题</label>
        <input :id="`sc-ep-title`" :value="store.activeEpisode.title" class="ss-input" @input="updateEpisode({ title: inputValue($event) })" />
      </div>
      <div class="ss-field">
        <label class="ss-label" :for="`sc-ep-goal`">本集核心目标</label>
        <input :id="`sc-ep-goal`" :value="store.activeEpisode.goal" class="ss-input" @input="updateEpisode({ goal: inputValue($event) })" />
      </div>
    </div>

    <div class="sc-work">
      <aside class="sc-rail" aria-label="场次列表">
        <div class="sc-rail-head">
          <span>场次</span>
          <b>{{ store.activeScenes.length }}</b>
        </div>
        <button
          v-for="scene in store.activeScenes"
          :key="scene.id"
          type="button"
          class="sc-scene"
          :class="{ 'is-on': store.sceneId === scene.id }"
          @click="store.selectScene(scene.id)"
        >
          <span class="sc-scene-no">S{{ String(scene.no).padStart(2, '0') }}</span>
          <span class="sc-scene-main">
            <b>{{ scene.slug }}</b>
            <small>{{ scene.location }} · {{ scene.duration }}秒</small>
          </span>
          <span class="sc-scene-cast">{{ scene.cast.length }}</span>
        </button>
        <button type="button" class="sc-add" @click="store.createScene()">+ 新增场次</button>
      </aside>

      <section v-if="scene" class="sc-editor">
        <div class="sc-editor-head">
          <div class="sc-slug-row">
            <span class="sc-slug-no">{{ scene.id }}</span>
            <input v-model="scene.slug" class="sc-slug" aria-label="场次小标题" />
            <span class="ss-pill" :class="scene.status === '已审' ? 'is-ok' : scene.status === '待审' ? 'is-warn' : 'is-mute'">{{ scene.status }}</span>
          </div>
          <div class="sc-meta">
            <div class="ss-field">
              <label class="ss-label" :for="`sc-location`">场景地点</label>
              <input :id="`sc-location`" v-model="scene.location" class="ss-input" />
            </div>
            <div class="ss-field">
              <label class="ss-label" :for="`sc-time`">时间 / 内外</label>
              <input :id="`sc-time`" v-model="scene.time" class="ss-input" />
            </div>
            <div class="ss-field">
              <label class="ss-label" :for="`sc-duration`">时长（秒）</label>
              <input :id="`sc-duration`" v-model.number="scene.duration" type="number" min="5" max="120" class="ss-input" />
            </div>
          </div>
        </div>

        <div class="sc-cast-row">
          <span class="ss-label">出场人物</span>
          <button
            v-for="name in store.castNames"
            :key="name"
            type="button"
            class="ss-chip"
            :class="{ 'is-on': scene.cast.includes(name) }"
            @click="store.toggleCast(scene.id, name)"
          >
            {{ name }}
          </button>
        </div>

        <div v-if="scene.states.length" class="sc-states">
          <span class="ss-label">当前状态</span>
          <span v-for="state in scene.states" :key="state" class="ss-pill is-info">{{ state }}</span>
        </div>

        <div class="ss-field">
          <label class="ss-label" :for="`sc-action`">动作描述</label>
          <textarea :id="`sc-action`" v-model="scene.action" class="ss-area" rows="4" placeholder="写可被拍出来的动作：谁、在哪里、做了什么、镜头看到什么"></textarea>
        </div>

        <div class="sc-lines">
          <div class="sc-lines-head">
            <span class="ss-label">对白 · {{ scene.lines.length }} 句</span>
            <button type="button" class="ss-mini-btn" @click="store.addLine(scene.id, store.castNames[0])">+ 加一句</button>
          </div>
          <div v-for="(line, index) in scene.lines" :key="line.id" class="sc-line">
            <span class="sc-line-no">{{ String(index + 1).padStart(2, '0') }}</span>
            <select v-model="line.who" class="ss-select sc-line-who" aria-label="说话人物">
              <option v-for="name in castOptions" :key="name" :value="name">{{ name }}</option>
            </select>
            <textarea v-model="line.line" class="ss-area is-line sc-line-text" rows="2" aria-label="台词"></textarea>
            <input v-model="line.emotion" class="ss-input sc-line-emotion" aria-label="情绪提示" placeholder="情绪" />
            <button type="button" class="ss-mini-btn" aria-label="删除这句" @click="store.removeLine(scene.id, line.id)">删</button>
          </div>
        </div>

        <div class="sc-bottom">
          <div class="ss-field">
            <label class="ss-label" :for="`sc-transition`">转场方式</label>
            <input :id="`sc-transition`" v-model="scene.transition" class="ss-input" placeholder="例如：镜头拉远，卷帘门半开" />
          </div>
          <div class="ss-field">
            <label class="ss-label" :for="`sc-ending`">场次结尾 / 悬念</label>
            <input :id="`sc-ending`" v-model="scene.ending" class="ss-input" />
          </div>
        </div>

        <div class="sc-foot">
          <span class="ss-faint">本场 {{ scene.duration }} 秒 · {{ scene.lines.length }} 句对白 · 自动保存已开启</span>
          <div class="ss-row">
            <button type="button" class="ss-mini-btn" @click="askAi('剧本创作', '在当前场次结尾补一个可延续的钩子')">AI 补钩子</button>
            <button type="button" class="ss-mini-btn" @click="reviewScene">发起本集审核</button>
          </div>
        </div>
      </section>
      <p v-else class="ss-empty sc-empty">这一集还没有场次，点「新增场次」开始写第一场。</p>
    </div>
  </div>
</template>

<script setup lang="ts">
/** 专业剧本编辑器：集 → 场次 → 场景 → 人物 → 动作 → 对白，全要素编辑。 */
import { computed } from 'vue'
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { EpisodePlan } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()

const scene = computed(() => store.activeScene)
const castOptions = computed(() => {
  if (!scene.value) return store.castNames
  return [...new Set([...store.castNames, ...scene.value.cast])]
})

function inputValue(event: Event): string {
  return (event.target as HTMLInputElement).value
}

function changeEpisode(event: Event) {
  const no = Number((event.target as HTMLSelectElement).value)
  store.selectEpisode(no)
}

function updateEpisode(patch: Partial<EpisodePlan>) {
  store.updateEpisode(store.episodeNo, patch)
}

function askAi(skill: '剧本创作', prompt: string) {
  store.skill = skill
  store.prompt = prompt
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成剧本候选，可在右侧对比后局部采纳', 'ok')
}

function reviewScene() {
  store.reviewEpisode = store.episodeNo
  store.reviewScope = 'episode'
  store.drawers.review = true
}
</script>

<style scoped>
.sc-board { display: grid; gap: 9px; }
.sc-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}
.sc-selectors { display: flex; align-items: center; gap: 6px; min-width: 0; }
.sc-ep-select { width: auto; min-width: 186px; }
.sc-tools { display: flex; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
.sc-ep-goal {
  display: grid;
  grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
  gap: 8px;
  padding: 8px 9px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}
.sc-work { display: grid; grid-template-columns: 152px minmax(0, 1fr); gap: 9px; align-items: start; }
.sc-rail {
  display: grid;
  gap: 2px;
  padding: 8px 7px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}
.sc-rail-head { display: flex; align-items: center; justify-content: space-between; padding: 0 4px 5px; font-size: 10px; color: var(--ds-text-disabled); }
.sc-rail-head b { font-family: var(--mono); color: var(--ds-text-muted); }
.sc-scene {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) 14px;
  gap: 5px;
  align-items: center;
  padding: 6px 5px;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  background: none;
  text-align: left;
  cursor: pointer;
}
.sc-scene:hover { background: var(--ds-surface-2); }
.sc-scene.is-on { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.sc-scene-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-interactive); }
.sc-scene-main { display: grid; gap: 1px; min-width: 0; }
.sc-scene-main b { font-size: 10.5px; font-weight: 560; color: var(--ds-text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sc-scene-main small { font-size: 8.5px; color: var(--ds-text-disabled); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sc-scene-cast { font-family: var(--mono); font-size: 8.5px; color: var(--ds-text-disabled); text-align: right; }
.sc-add {
  margin-top: 3px;
  padding: 6px;
  border: 1px dashed var(--ds-border-strong);
  border-radius: var(--radius-s);
  background: none;
  font-size: 10px;
  color: var(--ds-text-muted);
  cursor: pointer;
}
.sc-add:hover { border-color: var(--ds-interactive-line); color: var(--ds-interactive); }
.sc-editor {
  display: grid;
  gap: 9px;
  padding: 11px 12px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}
.sc-editor-head { display: grid; gap: 7px; }
.sc-slug-row { display: flex; align-items: center; gap: 7px; }
.sc-slug-no { font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); }
.sc-slug {
  flex: 1;
  min-width: 0;
  height: 26px;
  padding: 0 5px;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
  background: transparent;
  font-size: 17px;
  font-weight: 650;
  color: var(--ds-text-primary);
}
.sc-slug:hover { border-color: var(--ds-border); background: var(--ds-surface-2); }
.sc-slug:focus { outline: none; border-color: var(--ds-interactive); }
.sc-meta { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1.4fr) 76px; gap: 6px; }
.sc-cast-row, .sc-states { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
.sc-lines {
  display: grid;
  gap: 5px;
  padding: 8px 0;
  border-top: 1px solid var(--ds-border);
  border-bottom: 1px solid var(--ds-border);
}
.sc-lines-head { display: flex; align-items: center; justify-content: space-between; }
.sc-line {
  display: grid;
  grid-template-columns: 18px 84px minmax(0, 1fr) 66px auto;
  gap: 4px;
  align-items: start;
}
.sc-line-no { font-family: var(--mono); font-size: 9px; line-height: 30px; color: var(--ds-text-disabled); }
.sc-line-who { font-size: 10px; padding: 0 3px; }
.sc-line-text { min-height: 30px; }
.sc-line-emotion { height: 30px; font-size: 10px; }
.sc-bottom { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); gap: 8px; }
.sc-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.sc-empty { min-height: 220px; }
@media (max-width: 1360px) {
  .sc-work { grid-template-columns: minmax(0, 1fr); }
  .sc-rail { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .sc-rail-head, .sc-add { display: none; }
  .sc-line { grid-template-columns: 16px 74px minmax(0, 1fr) auto; }
  .sc-line-emotion { display: none; }
}
</style>
