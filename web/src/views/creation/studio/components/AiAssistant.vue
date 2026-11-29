<template>
  <div v-if="store.aiOpen" class="ss-ai-backdrop" @click="store.aiOpen = false" />
  <aside class="ss-ai" :class="{ 'is-closed': !store.aiOpen }" aria-label="智能编剧助手">
    <header class="ss-ai-head">
      <div class="ss-ai-brand">
        <span class="ss-ai-mark"><AppIcon name="spark" :size="14" /></span>
        <span>
          <b>智能编剧助手</b>
          <small>候选区 · 不直接覆盖正式稿</small>
        </span>
      </div>
      <button type="button" class="ss-mini-btn ss-ai-close" aria-label="收起编剧助手" @click="store.aiOpen = false">收起</button>
    </header>

    <div class="ss-ai-context">
      <span class="ss-ai-context-dot" aria-hidden="true" />
      上下文：<b>{{ store.moduleLabel(store.moduleKey) }}</b>
      <span v-if="episodeLabel">· {{ episodeLabel }}</span>
      <span v-if="sceneLabel">· {{ sceneLabel }}</span>
    </div>

    <div v-if="locked" class="ss-ai-locked">
      正式剧本已定稿锁定，助手候选仅供查看，不能写回正文；如需修改请先从版本管理恢复历史版本。
    </div>

    <div class="ss-ai-skills" role="tablist" aria-label="智能能力">
      <button
        v-for="item in AI_SKILLS"
        :key="item"
        type="button"
        role="tab"
        class="ss-ai-skill"
        :class="{ 'is-on': store.skill === item }"
        :aria-selected="store.skill === item"
        @click="store.skill = item"
      >
        {{ item }}
      </button>
    </div>

    <div class="ss-ai-scroll">
      <p class="ss-ai-note">
        {{ skillNote }}内容先进入候选区，可采纳、局部修改、重新生成、对比或驳回；采纳后才写入正式内容。
      </p>

      <article
        v-for="candidate in store.candidates"
        :key="candidate.id"
        class="ss-cand"
        :class="{ 'is-accepted': candidate.status === '已采纳', 'is-rejected': candidate.status === '已驳回' }"
      >
        <div class="ss-cand-head">
          <div>
            <div class="ss-cand-skill">{{ candidate.skill }}</div>
            <div class="ss-cand-title">{{ candidate.title }}</div>
          </div>
          <span class="ss-pill" :class="statusTone(candidate.status)">{{ candidate.status }}</span>
        </div>
        <div class="ss-cand-target">{{ candidate.target }} · {{ candidate.createdAt }}</div>

        <div v-if="editingId === candidate.id" class="ss-stack">
          <textarea v-model="editText" class="ss-area" rows="7" aria-label="局部修改候选内容"></textarea>
          <div class="ss-cand-actions">
            <button type="button" class="ss-mini-btn is-primary" @click="saveEdit(candidate.id)">保存修改</button>
            <button type="button" class="ss-mini-btn" @click="editingId = ''">取消</button>
          </div>
        </div>
        <div v-else class="ss-cand-body" :class="{ 'is-expanded': expandedId === candidate.id }" @click="toggleExpand(candidate.id)">
          {{ candidate.content }}
        </div>

        <div v-if="compareId === candidate.id && candidate.diff" class="ss-cand-diff">
          <div class="is-before">原：{{ candidate.diff.before }}</div>
          <div class="is-after">改：{{ candidate.diff.after }}</div>
        </div>

        <div class="ss-cand-suggest">{{ candidate.suggestion }}</div>

        <div v-if="candidate.status === '待处理'" class="ss-cand-actions">
          <button type="button" class="ss-mini-btn is-primary" @click="accept(candidate.id)">采纳</button>
          <button type="button" class="ss-mini-btn" @click="startEdit(candidate)">局部修改</button>
          <button type="button" class="ss-mini-btn" @click="regenerate(candidate.id)">重新生成</button>
          <button type="button" class="ss-mini-btn" :disabled="!candidate.diff" @click="toggleCompare(candidate.id)">对比</button>
          <button type="button" class="ss-mini-btn" @click="reject(candidate.id)">驳回</button>
        </div>
        <div v-else class="ss-faint">
          {{ candidate.status === '已采纳' ? '已写入正式内容，可在创作管理查看记录。' : '已驳回，正式内容保持原样。' }}
        </div>
      </article>
    </div>

    <div class="ss-ai-compose">
      <div class="ss-ai-prompts">
        <button v-for="item in quickPrompts" :key="item" type="button" @click="store.prompt = item">{{ item }}</button>
      </div>
      <div class="ss-ai-input-row">
        <textarea
          v-model="store.prompt"
          :placeholder="`描述你在「${store.moduleLabel(store.moduleKey)}」里想要什么，例如：${skillNote}`"
          aria-label="向智能编剧助手描述要求"
          @keydown.meta.enter.prevent="generate"
          @keydown.ctrl.enter.prevent="generate"
        ></textarea>
        <button type="button" class="ss-ai-send" @click="generate">生成候选</button>
      </div>
      <p class="ss-ai-footnote">当前能力：{{ store.skill }} · 生成结果需要你确认；智能不会自动改写已定稿版本。</p>
    </div>
  </aside>
</template>

<script setup lang="ts">
/** 右侧智能编剧助手：十项能力、上下文标签、候选区与四类处置动作。 */
import { computed, ref } from 'vue'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import { AI_SKILLS, useCreationStudioStore, type AiSkill } from '../../../../stores/creationStudio'
import { useUiStore } from '../../../../stores/ui'
import type { Candidate } from '../../../../domain/creation/types'

const store = useCreationStudioStore()
const ui = useUiStore()

const locked = computed(() => store.doc.work.locked)
const expandedId = ref('')
const editingId = ref('')
const editText = ref('')
const compareId = ref('')

const episodeLabel = computed(() => (store.activeEpisode ? `第 ${store.activeEpisode.no} 集` : ''))
const sceneLabel = computed(() =>
  store.activeScene ? `S${String(store.activeScene.no).padStart(2, '0')} ${store.activeScene.slug}` : '',
)

const PROMPTS: Record<AiSkill, string[]> = {
  创作引导: ['下一步该做什么', '当前最缺什么'],
  创意拓展: ['再给两个卖点方向', '换一个更狠的开局'],
  故事构建: ['结局再具体一点', '世界观补一条规则'],
  人物创作: ['给反派一个裂缝', '补一条人物关系'],
  剧情创作: ['再设计一个反转', '把支线并进主线'],
  分集创作: ['换一个结尾钩子', '这一集节奏怎么调'],
  剧本创作: ['把动作写具体', '对白再少一点'],
  剧本分析: ['找出最贵的一秒', '哪场戏可以删'],
  连续性检查: ['检查道具状态', '找出跨集冲突'],
  变更影响分析: ['改这一场会影响谁', '列出要同步的集数'],
}

const quickPrompts = computed(() => PROMPTS[store.skill] ?? PROMPTS['创作引导'])

const skillNote = computed(() => {
  const notes: Record<AiSkill, string> = {
    创作引导: '根据已有成果推荐下一步，不重复录入已完成内容。',
    创意拓展: '给出多个可比较的方向，不直接替换你的创意。',
    故事构建: '把梗概、背景与结局补成可指导全剧的方案。',
    人物创作: '检查人物想要、阻力与秘密是否支撑行为。',
    剧情创作: '设计事件与反转，并标注铺垫位置。',
    分集创作: '按 90 秒单集给出目标、冲突与结尾钩子。',
    剧本创作: '按场次补动作与对白，保持人物语气。',
    剧本分析: '按八维口径诊断，不直接改稿。',
    连续性检查: '检查人物、道具、场景状态与集次是否一致。',
    变更影响分析: '评估一处改动会波及哪些集与哪些状态。',
  }
  return notes[store.skill] ?? '按当前上下文生成候选。'
})

function statusTone(status: Candidate['status']): string {
  if (status === '已采纳') return 'is-ok'
  if (status === '已驳回') return 'is-bad'
  return 'is-warn'
}

function toggleExpand(id: string) {
  expandedId.value = expandedId.value === id ? '' : id
}

function accept(id: string) {
  if (locked.value) {
    ui.toast('正式版本已锁定，候选不能写回正文；请先恢复历史版本再修改', 'bad')
    return
  }
  const candidate = store.candidates.find((item) => item.id === id)
  const applied = store.applyCandidate(id)
  if (!applied) return
  if (candidate?.applyField) {
    ui.toast(`已写入正式内容：${candidate.target}`, 'ok')
  } else {
    ui.toast(`已记入创作记录：${candidate?.target ?? '候选'}`, 'info')
  }
}

function startEdit(candidate: Candidate) {
  editingId.value = candidate.id
  editText.value = candidate.content
}

function saveEdit(id: string) {
  store.updateCandidate(id, editText.value.trim())
  editingId.value = ''
  ui.toast('候选已局部修改，仍留在候选区等待采纳', 'info')
}

function regenerate(id: string) {
  store.regenerateCandidate(id)
  expandedId.value = ''
  compareId.value = ''
  ui.toast(`已按「${store.skill}」重新生成一条候选`, 'info')
}

function toggleCompare(id: string) {
  compareId.value = compareId.value === id ? '' : id
}

function reject(id: string) {
  store.rejectCandidate(id)
  ui.toast('候选已驳回，正式内容未改动', 'info')
}

function generate() {
  store.generateCandidate()
  expandedId.value = ''
  const first = store.candidates[0]
  if (first) expandedId.value = first.id
  ui.toast(`已生成「${store.skill}」候选，等待你处置`, 'ok')
}
</script>
