<template>
  <div class="ss-board">
    <section class="ss-card is-focus">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />创意记录</div>
          <p class="ss-card-sub">灵感可以零散，先把「为什么想写」和「卖给谁」写清楚，后面所有结构都从这里长出来。</p>
        </div>
        <div class="im-head-actions">
          <button type="button" class="ss-mini-btn" @click="extend('创意拓展', '围绕当前灵感再给三个方向')">AI 拓展方向</button>
          <button type="button" class="ss-mini-btn" @click="extend('创意拓展', '把核心卖点提炼成一句话')">提炼卖点</button>
        </div>
      </div>

      <div class="ss-field">
        <label class="ss-label" for="idea-inspiration">创作灵感</label>
        <textarea id="idea-inspiration" v-model="store.doc.idea.inspiration" class="ss-area is-tall" rows="4" placeholder="一句话、一个画面、一条新闻都可以"></textarea>
      </div>

      <div class="ss-grid-2 im-fields">
        <div class="ss-field">
          <label class="ss-label" for="idea-theme">故事主题</label>
          <input id="idea-theme" v-model="store.doc.idea.theme" class="ss-input" />
        </div>
        <div class="ss-field">
          <label class="ss-label" for="idea-genre">题材方向</label>
          <input id="idea-genre" v-model="store.doc.idea.genre" class="ss-input" />
        </div>
        <div class="ss-field">
          <label class="ss-label" for="idea-audience">目标受众</label>
          <input id="idea-audience" v-model="store.doc.idea.audience" class="ss-input" />
        </div>
        <div class="ss-field">
          <label class="ss-label" for="idea-position">创作定位</label>
          <input id="idea-position" v-model="store.doc.idea.positioning" class="ss-input" />
        </div>
        <div class="ss-field im-wide">
          <label class="ss-label" for="idea-selling">核心卖点</label>
          <textarea id="idea-selling" v-model="store.doc.idea.sellingPoint" class="ss-area is-line" rows="2"></textarea>
        </div>
      </div>

      <div class="im-tone">
        <span class="ss-label">情绪基调</span>
        <span v-for="tone in store.doc.idea.tone" :key="tone" class="ss-chip is-static">{{ tone }}</span>
      </div>
    </section>

    <section class="ss-card">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />创意分析结果与方向</div>
          <p class="ss-card-sub">每个方向都带风险说明；选定方向后才写入故事方案，其余保留作对照。</p>
        </div>
        <span class="ss-tag">{{ store.doc.idea.directions.length }} 个方向</span>
      </div>

      <div class="im-directions">
        <article v-for="direction in store.doc.idea.directions" :key="direction.id" class="im-direction">
          <div class="im-direction-head">
            <span class="ss-mono">{{ direction.score }}</span>
            <b>{{ direction.title }}</b>
            <button type="button" class="ss-mini-btn" @click="adopt(direction.id)">设为主线</button>
          </div>
          <p>{{ direction.logline }}</p>
          <div class="im-direction-meta"><span>角度：{{ direction.angle }}</span></div>
          <div class="im-direction-risk">风险：{{ direction.risk }}</div>
        </article>
      </div>
    </section>

    <section class="ss-card is-quiet">
      <div class="ss-card-head">
        <div>
          <div class="ss-card-title"><i />从哪里开始，不影响这里</div>
          <p class="ss-card-sub">创意、故事、剧本、IP、模板、AI 六种入口都会落到同一份创意记录；已有内容不会被要求重填。</p>
        </div>
        <button type="button" class="ss-link" @click="store.drawers.entry = true">切换入口 →</button>
      </div>
      <div class="ss-row">
        <span class="ss-pill is-accent">当前：{{ store.doc.work.entryLabel }}</span>
        <span class="ss-faint">入口只决定推荐起点，故事方案、人物、分集都在同一套数据里。</span>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
/** 故事构思：灵感、主题、题材、受众、卖点、定位录入，叠加 AI 拓展与方向选择。 */
import { useCreationStudioStore } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'

const store = useCreationStudioStore()
const ui = useUiStore()

function extend(skill: '创意拓展', prompt: string) {
  store.skill = skill
  store.prompt = prompt
  store.generateCandidate()
  store.aiOpen = true
  ui.toast('已生成创意候选，见右侧候选区', 'ok')
}

function adopt(id: string) {
  const direction = store.doc.idea.directions.find((item) => item.id === id)
  if (!direction) return
  store.doc.story.logline = direction.logline
  store.doc.story.mainline = direction.angle
  ui.toast(`已将「${direction.title}」设为主线方向`, 'ok')
}
</script>

<style scoped>
.im-head-actions { display: flex; gap: 6px; }
.im-fields { margin-top: 10px; }
.im-wide { grid-column: 1 / -1; }
.im-tone { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.im-directions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.im-direction {
  display: grid;
  gap: 4px;
  padding: 9px 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
}
.im-direction-head { display: flex; align-items: center; gap: 6px; }
.im-direction-head .ss-mono { font-size: 11px; color: var(--ds-interactive); }
.im-direction-head b { flex: 1; font-size: 11.5px; color: var(--ds-text-primary); }
.im-direction p { font-size: 10.5px; line-height: 1.6; color: var(--ds-text-muted); }
.im-direction-meta { font-size: 9.5px; color: var(--ds-text-disabled); }
.im-direction-risk { padding-top: 4px; border-top: 1px dashed var(--ds-border); font-size: 9.5px; line-height: 1.5; color: var(--ds-warn); }
@media (max-width: 1360px) {
  .im-directions { grid-template-columns: minmax(0, 1fr); }
}
</style>
