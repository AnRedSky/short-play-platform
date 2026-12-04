<template>
  <div class="tag-board">
    <div class="tag-toolbar">
      <div class="tag-filter-head">
        <div class="model-categories" role="group" aria-label="按标签筛选模型">
          <button
            type="button"
            class="model-category"
            :class="{ 'is-active': !selectedTags.length }"
            :aria-pressed="!selectedTags.length"
            @click="clearTags"
          >
            全部<span>{{ profiles.length }}</span>
          </button>
          <button
            v-for="tag in tagOptions"
            :key="tag.key"
            type="button"
            class="model-category"
            :class="[`is-${tag.tone}`, { 'is-active': selectedTags.includes(tag.key) }]"
            :aria-pressed="selectedTags.includes(tag.key)"
            @click="toggleTag(tag.key)"
          >
            {{ tag.label }}<span>{{ tag.count }}</span>
          </button>
        </div>
      </div>
      <div class="tag-toolbar-side">
        <div v-if="selectedTags.length > 1" class="match-mode" role="group" aria-label="多标签组合方式">
          <button type="button" :class="{ 'is-active': matchMode === 'any' }" :aria-pressed="matchMode === 'any'" @click="matchMode = 'any'">
            任一标签
          </button>
          <button type="button" :class="{ 'is-active': matchMode === 'all' }" :aria-pressed="matchMode === 'all'" @click="matchMode = 'all'">
            全部标签
          </button>
        </div>
        <button v-if="showTagLibrary" type="button" class="text-btn" @click="libraryOpen = true">标签库</button>
        <button type="button" class="text-btn" @click="toggleAllGroups">
          {{ allCollapsed ? '全部展开' : '全部收起' }}
        </button>
      </div>
    </div>

    <p v-if="selectedTags.length" class="tag-filter-summary" role="status">
      已选 {{ selectedTags.length }} 个标签，{{ matchMode === 'all' ? '同时满足' : '满足任一' }}；当前显示 {{ filteredProfiles.length }} 个模型。
    </p>

    <div v-if="groups.length" class="model-groups">
      <section v-for="group in groups" :key="group.providerCode" class="model-provider-group">
        <header class="model-group-head">
          <button
            type="button"
            class="model-group-toggle"
            :aria-expanded="!collapsed[group.providerCode]"
            :aria-controls="`model-group-${group.providerCode}`"
            @click="toggleGroup(group.providerCode)"
          >
            <span class="provider-logo" aria-hidden="true">{{ (group.providerName || 'M').slice(0, 1) }}</span>
            <span class="model-group-title">
              <b>{{ group.providerName }}</b>
              <small>{{ group.models.length }} 个模型</small>
            </span>
            <AppIcon name="arrow" :size="13" class="group-caret" :class="{ 'is-open': !collapsed[group.providerCode] }" />
          </button>
          <div v-if="!collapsed[group.providerCode]" class="model-group-actions">
            <span v-if="group.provider" class="model-group-status">
              <span class="mono">{{ group.providerCode }}</span>
              <template v-if="group.provider.status"> · {{ group.provider.status }}</template>
              <template v-if="group.provider.verifyStatus"> · {{ group.provider.verifyStatus }}</template>
            </span>
            <slot name="group-actions" :provider="group.provider" />
          </div>
        </header>

        <div v-if="!collapsed[group.providerCode]" :id="`model-group-${group.providerCode}`" class="model-list">
          <div v-for="profile in group.models" :key="profile.id" class="model-row">
            <span class="model-row-ico" aria-hidden="true"><AppIcon name="layers" :size="17" /></span>
            <div class="model-row-main">
              <div class="model-row-title">
                <b class="mono">{{ profile.model }}</b>
                <span class="model-cap">{{ profile.cap || capabilityName(profile.capability) }}</span>
                <span v-if="primaryIds.includes(profile.id)" class="model-default">默认</span>
                <span class="tag-mode" :class="modeFor(profile)">{{ modeFor(profile) === 'auto' ? '自动识别' : '手动配置' }}</span>
              </div>
              <p>更新于 {{ profile.updatedAt || '未记录' }} · {{ profile.status === '停用' ? '已停用' : profile.status === '本地' ? '仅本机标签' : '参与路由候选' }}</p>
              <div class="model-tags">
                <button
                  v-for="tag in tagsFor(profile)"
                  :key="tag.key"
                  type="button"
                  class="model-tag"
                  :class="`is-${tag.tone}`"
                  :aria-pressed="selectedTags.includes(tag.key)"
                  :title="`按「${tag.label}」筛选`"
                  @click="toggleTag(tag.key)"
                >
                  {{ tag.label }}
                </button>
                <button type="button" class="tag-edit" @click="openEditor(profile)">编辑标签</button>
              </div>
            </div>
            <div class="model-row-side">
              <slot name="row-trailing" :model="profile" :provider="providerFor(profile.provider)" />
            </div>
          </div>
        </div>
      </section>
    </div>

    <div v-else-if="!profiles.length" class="model-empty">
      <span class="empty-ico"><AppIcon name="layers" :size="20" /></span>
      <b>{{ emptyTitle }}</b>
      <p>{{ emptyHint }}</p>
      <slot name="empty-actions" />
    </div>

    <div v-else class="model-empty is-compact">
      <span class="empty-ico"><AppIcon name="layers" :size="20" /></span>
      <b>当前标签组合下暂无模型</b>
      <p>试试减少标签，或切换为“任一标签”查看更宽的结果。</p>
      <AppButton size="sm" variant="secondary" @click="clearTags">清除标签筛选</AppButton>
    </div>

    <ModelTagEditor v-if="editorModel" :model="editorModel" :provider="providerFor(editorModel.provider)" @close="editorModel = null" />
    <TagLibraryDialog v-if="libraryOpen" @close="libraryOpen = false" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AppButton from '../ds/AppButton.vue'
import AppIcon from '../ds/AppIcon.vue'
import ModelTagEditor from './ModelTagEditor.vue'
import TagLibraryDialog from './TagLibraryDialog.vue'
import { useModelTagsStore, type TagProfile, type TagProvider } from '../../stores/modelTags'

const props = withDefaults(
  defineProps<{
    providers: TagProvider[]
    profiles: TagProfile[]
    primaryIds?: string[]
    emptyTitle?: string
    emptyHint?: string
    showTagLibrary?: boolean
  }>(),
  {
    primaryIds: () => [],
    emptyTitle: '还没有模型',
    emptyHint: '模型接入后，可以在标签库中维护分类，再为每个模型绑定标签。',
    showTagLibrary: true,
  },
)

const tagStore = useModelTagsStore()
const selectedTags = ref<string[]>([])
const matchMode = ref<'any' | 'all'>('any')
const collapsed = ref<Record<string, boolean>>({})
const editorModel = ref<TagProfile | null>(null)
const libraryOpen = ref(false)

const providerByCode = computed(() => new Map(props.providers.map((provider) => [provider.code, provider])))

function providerFor(code: string): TagProvider | undefined {
  return providerByCode.value.get(code)
}

function tagsFor(profile: TagProfile) {
  const provider = providerFor(profile.provider)
  return tagStore
    .tagsFor({ ...profile, providerCapabilities: provider?.capabilityCodes || [] })
    .map((key) => tagStore.definition(key))
    .filter((tag): tag is NonNullable<typeof tag> => Boolean(tag))
}

function modeFor(profile: TagProfile) {
  return tagStore.modeFor(`${profile.provider}::${profile.model}`)
}

const tagOptions = computed(() =>
  tagStore.allTags.map((tag) => ({
    ...tag,
    count: props.profiles.filter((profile) => tagsFor(profile).some((item) => item.key === tag.key)).length,
  })),
)

const filteredProfiles = computed(() => {
  if (!selectedTags.value.length) return props.profiles
  return props.profiles.filter((profile) => {
    const tags = new Set(tagsFor(profile).map((tag) => tag.key))
    return matchMode.value === 'all'
      ? selectedTags.value.every((tag) => tags.has(tag))
      : selectedTags.value.some((tag) => tags.has(tag))
  })
})

const groups = computed(() => {
  const order = new Map(props.providers.map((provider, index) => [provider.code, index]))
  const map = new Map<string, { providerCode: string; providerName: string; provider?: TagProvider; models: TagProfile[] }>()
  for (const profile of filteredProfiles.value) {
    const provider = providerFor(profile.provider)
    const current = map.get(profile.provider)
    if (current) {
      current.models.push(profile)
      continue
    }
    map.set(profile.provider, {
      providerCode: profile.provider,
      providerName: provider?.name || profile.providerName || '未关联供应商',
      provider,
      models: [profile],
    })
  }
  return [...map.values()].sort(
    (left, right) =>
      (order.get(left.providerCode) ?? Number.MAX_SAFE_INTEGER) - (order.get(right.providerCode) ?? Number.MAX_SAFE_INTEGER),
  )
})

const allCollapsed = computed(() => groups.value.length > 0 && groups.value.every((group) => collapsed.value[group.providerCode]))

function toggleGroup(code: string) {
  collapsed.value = { ...collapsed.value, [code]: !collapsed.value[code] }
}

function toggleAllGroups() {
  const next: Record<string, boolean> = { ...collapsed.value }
  const collapse = !allCollapsed.value
  for (const group of groups.value) next[group.providerCode] = collapse
  collapsed.value = next
}

function toggleTag(key: string) {
  selectedTags.value = selectedTags.value.includes(key)
    ? selectedTags.value.filter((item) => item !== key)
    : [...selectedTags.value, key]
}

function clearTags() {
  selectedTags.value = []
}

function openEditor(profile: TagProfile) {
  editorModel.value = profile
}

function capabilityName(code: string) {
  const names: Record<string, string> = {
    text_generation: '文本生成',
    reasoning: '推理',
    image_generation: '图像生成',
    image_edit: '图像编辑',
    video_generation: '视频生成',
    tts: '语音合成',
    asr: '语音识别',
    music_generation: '配乐',
    sound_effect: '音效',
    embedding: '嵌入式',
  }
  return names[code] || code || '未声明能力'
}
</script>

<style scoped>
.tag-board {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tag-toolbar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.tag-filter-head {
  min-width: 0;
  flex: 1;
}

.model-categories {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.model-category {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 30px;
  padding: 0 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-1);
  color: var(--ds-text-secondary);
  font-family: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition:
    background var(--motion-fast) var(--ease-out),
    border-color var(--motion-fast) var(--ease-out),
    color var(--motion-fast) var(--ease-out);
}

.model-category span {
  min-width: 16px;
  padding: 1px 5px;
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  color: var(--ds-text-muted);
  font-size: 10px;
  text-align: center;
}

.model-category:hover {
  border-color: var(--ds-border-strong);
  color: var(--ds-text-primary);
}

.model-category.is-active {
  border-color: var(--ds-interactive-line);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
}

.model-category.is-active span {
  background: var(--ds-interactive);
  color: var(--ds-bg-deep);
}

.model-category:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.tag-toolbar-side {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: none;
}

.match-mode {
  display: inline-flex;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-1);
}

.match-mode button {
  min-height: 24px;
  padding: 0 7px;
  border: 0;
  border-radius: calc(var(--radius-s) - 2px);
  background: transparent;
  color: var(--ds-text-muted);
  font-family: inherit;
  font-size: 10.5px;
  cursor: pointer;
}

.match-mode button.is-active {
  background: var(--ds-surface-3);
  color: var(--ds-text-primary);
}

.match-mode button:focus-visible {
  outline: none;
  box-shadow: 0 0 0 2px var(--ds-focus-ring);
}

.tag-filter-summary {
  margin: -4px 0 0;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.model-groups {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.model-provider-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.model-group-head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  padding: 2px;
}

.model-group-toggle {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  flex: 1;
  padding: 3px 4px;
  border: 0;
  border-radius: var(--radius-s);
  background: transparent;
  color: inherit;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
}

.model-group-toggle:hover {
  background: var(--ds-surface-2);
}

.model-group-toggle:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.provider-logo {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: none;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
  background: var(--ds-surface-2);
  color: var(--ds-text-primary);
  font-size: 12px;
  font-weight: 700;
}

.model-group-title {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-width: 0;
  flex: 1;
}

.model-group-title b {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-group-title small {
  flex: none;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.group-caret {
  flex: none;
  color: var(--ds-text-muted);
  transition: transform var(--motion-fast) var(--ease-out);
}

.group-caret.is-open {
  transform: rotate(90deg);
}

.model-group-actions {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: none;
}

.model-group-status {
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.model-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding-left: 38px;
}

.model-row {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
}

.model-row-ico {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex: none;
  border-radius: var(--radius-s);
  background: var(--ds-surface-3);
  color: var(--ds-text-muted);
}

.model-row-main {
  min-width: 0;
  flex: 1;
}

.model-row-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.model-row-title b {
  overflow: hidden;
  max-width: 100%;
  font-size: 12px;
  font-weight: 600;
  color: var(--ds-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-cap {
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  background: var(--ds-surface-3);
  color: var(--ds-text-secondary);
  font-size: 10px;
}

.model-default {
  padding: 1px 5px;
  border-radius: var(--radius-pill);
  background: var(--ds-interactive-soft);
  color: var(--accent-ink);
  font-size: 9.5px;
}

.tag-mode {
  font-size: 9.5px;
  color: var(--ds-text-muted);
}

.tag-mode.manual {
  color: var(--ds-info);
}

.model-row-main p {
  margin: 3px 0 0;
  overflow: hidden;
  font-size: 10.5px;
  color: var(--ds-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-top: 5px;
}

.model-tag {
  min-height: 22px;
  padding: 0 7px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-2);
  color: var(--ds-text-secondary);
  font-family: inherit;
  font-size: 10px;
  cursor: pointer;
}

.model-tag.is-multi {
  border-color: var(--ds-interactive-line);
  color: var(--accent-ink);
}

.model-tag.is-image {
  border-color: rgba(129, 140, 248, 0.35);
}

.model-tag.is-video {
  border-color: rgba(244, 114, 182, 0.35);
}

.model-tag.is-audio {
  border-color: rgba(52, 211, 153, 0.35);
}

.model-tag.is-custom {
  border-style: dashed;
}

.model-tag[aria-pressed='true'] {
  background: var(--ds-interactive-soft);
  border-color: var(--ds-interactive-line);
  color: var(--accent-ink);
}

.model-tag:hover,
.tag-edit:hover {
  color: var(--ds-text-primary);
}

.model-tag:focus-visible,
.tag-edit:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--ds-focus-ring);
}

.tag-edit {
  min-height: 22px;
  padding: 0 6px;
  border: 0;
  background: transparent;
  color: var(--ds-text-muted);
  font-family: inherit;
  font-size: 10px;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.model-row-side {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: none;
}

.model-empty {
  display: grid;
  justify-items: center;
  gap: 6px;
  padding: var(--space-5) var(--space-4);
  border: 1px dashed var(--ds-border);
  border-radius: var(--radius-m);
  text-align: center;
}

.model-empty.is-compact {
  padding: var(--space-4);
}

.empty-ico {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: var(--radius-m);
  background: var(--ds-surface-2);
  color: var(--ds-text-muted);
}

.model-empty b {
  font-size: 12.5px;
  color: var(--ds-text-primary);
}

.model-empty p {
  max-width: 48ch;
  margin: 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

@media (max-width: 640px) {
  .tag-toolbar-side {
    width: 100%;
    justify-content: flex-end;
  }

  .model-list {
    padding-left: 0;
  }

  .model-group-status {
    display: none;
  }
}
</style>
