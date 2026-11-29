<template>
  <div class="ss-board">
    <section class="ss-card is-focus">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />一句话故事与主题</div>
          <p class="ss-card-sub">这一行决定观众为什么点开；下面所有段落都必须能回到这句话。</p>
        </div>
        <button type="button" class="ss-mini-btn" @click="askAi('故事构建', '把故事梗概压缩成一句可传播的话')">AI 压缩</button>
      </div>
      <div class="ss-field">
        <label class="ss-label" for="story-logline">故事线（logline）</label>
        <textarea id="story-logline" v-model="store.doc.story.logline" class="ss-area" rows="2"></textarea>
      </div>
      <div class="ss-grid-2 sm-two">
        <div class="ss-field">
          <label class="ss-label" for="story-theme">主题表达</label>
          <textarea id="story-theme" v-model="store.doc.story.theme" class="ss-area is-line" rows="2"></textarea>
        </div>
        <div class="ss-field">
          <label class="ss-label" for="story-conflict">核心矛盾</label>
          <textarea id="story-conflict" v-model="store.doc.story.conflict" class="ss-area is-line" rows="2"></textarea>
        </div>
      </div>
    </section>

    <div class="ss-split">
      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />故事背景与世界观</div>
            <p class="ss-card-sub">只写会影响人物选择的规则，不写百科式设定。</p>
          </div>
        </div>
        <div class="ss-stack">
          <div class="ss-field">
            <label class="ss-label" for="story-background">故事背景</label>
            <textarea id="story-background" v-model="store.doc.story.background" class="ss-area" rows="3"></textarea>
          </div>
          <div class="ss-field">
            <label class="ss-label" for="story-world">世界观 / 规则</label>
            <textarea id="story-world" v-model="store.doc.story.worldview" class="ss-area" rows="3"></textarea>
          </div>
          <div class="ss-field">
            <label class="ss-label" for="story-ending">结局方向</label>
            <textarea id="story-ending" v-model="store.doc.story.ending" class="ss-area" rows="3"></textarea>
          </div>
        </div>
      </section>

      <section class="ss-card">
        <div class="ss-card-head">
          <div>
            <div class="ss-card-title"><i />故事主线</div>
            <p class="ss-card-sub">从欲望到代价的一条因果链。</p>
          </div>
        </div>
        <div class="ss-field">
          <label class="ss-label" for="story-mainline">主线推进</label>
          <textarea id="story-mainline" v-model="store.doc.story.mainline" class="ss-area is-tall" rows="6"></textarea>
        </div>
        <div class="ss-field sm-gap">
          <label class="ss-label" for="story-synopsis">故事梗概</label>
          <textarea id="story-synopsis" v-model="store.doc.story.synopsis" class="ss-area is-tall" rows="7"></textarea>
        </div>
        <p class="ss-faint">梗概只写「发生了什么」，不写镜头与台词；这两部分留给分集与场次。</p>
      </section>
    </div>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />三幕与关键转折</div>
          <p class="ss-card-sub">短剧按 16 集 × 90 秒排布，每个转折都要落在具体集数。</p>
        </div>
        <span class="ss-tag">{{ store.doc.story.beats.length }} 个节拍</span>
      </div>
      <div class="sm-beats">
        <article v-for="(beat, index) in store.doc.story.beats" :key="beat.id" class="sm-beat">
          <span class="sm-beat-no">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="sm-beat-main">
            <div class="sm-beat-head">
              <b>{{ beat.title }}</b>
              <span class="ss-pill is-mute">{{ beat.act }}</span>
            </div>
            <p>{{ beat.summary }}</p>
            <small>转折：{{ beat.turn }}</small>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 故事方案：背景、世界观、核心矛盾、主线、梗概、结局与三幕节拍的结构化编辑。 */
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()

function askAi(skill: '故事构建', prompt: string) {
  store.skill = skill
  store.prompt = prompt
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成故事方案候选，可在右侧对比后采纳', 'ok')
}
</script>

<style scoped>
.sm-two { margin-top: 10px; }
.sm-gap { margin-top: 10px; }
.sm-beats { display: grid; gap: 2px; }
.sm-beat {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr);
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1px solid var(--ds-border);
}
.sm-beat:last-child { border-bottom: 0; }
.sm-beat-no { font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); }
.sm-beat-main { display: grid; gap: 3px; }
.sm-beat-head { display: flex; align-items: center; gap: 6px; }
.sm-beat-head b { font-size: 11.5px; font-weight: 600; color: var(--ds-text-primary); }
.sm-beat-main p { font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sm-beat-main small { font-size: 9.5px; line-height: 1.5; color: var(--ds-warn); }
</style>
