<template>
  <Teleport to="body">
    <div v-if="open" class="novel-source-mask" @click.self="emit('close')">
      <section
        ref="panel"
        class="novel-source"
        role="dialog"
        aria-modal="true"
        aria-labelledby="novel-source-title"
        tabindex="-1"
        @keydown.left.prevent="prev"
        @keydown.right.prevent="next"
      >
        <header class="novel-source-head">
          <div>
            <span class="novel-source-kicker">小说原稿</span>
            <b id="novel-source-title">{{ fileName || '未命名原稿' }}</b>
            <small v-if="chapters.length">{{ chapters.length }} 章 · {{ charCount.toLocaleString('zh-CN') }} 字</small>
          </div>
          <button type="button" class="novel-source-close" aria-label="关闭小说原稿" @click="emit('close')">关闭</button>
        </header>

        <div class="novel-source-main">
          <nav class="novel-source-list" aria-label="章节目录">
            <p v-if="issue" class="novel-source-warning" role="status">{{ issue }}</p>
            <p v-if="loading" class="novel-source-empty">正在读取本机原稿…</p>
            <p v-else-if="!chapters.length" class="novel-source-empty">没有可查看的章节。</p>
            <template v-else>
              <button
                v-for="(chapter, index) in chapters"
                :key="chapter.no"
                type="button"
                class="novel-source-item"
                :class="{ 'is-on': index === selectedIndex }"
                :aria-current="index === selectedIndex ? 'true' : undefined"
                @click="selectedIndex = index"
              >
                <span>{{ String(chapter.no).padStart(2, '0') }}</span>
                <b>{{ chapter.title }}</b>
                <small>{{ chapter.chars }} 字</small>
              </button>
            </template>
          </nav>

          <article v-if="selected" class="novel-source-reader">
            <header>
              <div>
                <span>第 {{ selectedIndex + 1 }} / {{ chapters.length }} 章</span>
                <b>{{ selected.title }}</b>
              </div>
              <small>{{ selected.chars }} 字</small>
            </header>
            <p v-if="!hasFullText" class="novel-source-warning" role="status">
              本机只保留了章节摘要，完整正文请回到改编入口重新导入。
            </p>
            <div class="novel-source-body" tabindex="0">{{ selected.body }}</div>
            <footer class="novel-source-foot">
              <button type="button" class="ghost-btn" :disabled="selectedIndex <= 0" @click="prev">上一章</button>
              <span>第 {{ selectedIndex + 1 }} / {{ chapters.length }} 章</span>
              <button type="button" class="ghost-btn" :disabled="selectedIndex >= chapters.length - 1" @click="next">
                下一章
              </button>
            </footer>
          </article>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref, toRef, watch } from 'vue'
import { useModalFocus } from '../../../../composables/useModalFocus'
import type { NovelChapter } from '../domain/novel-import'
import type { NovelSourceSnapshot } from '../domain/novel-source'

interface SourceFallback {
  fileName: string
  chapters: Array<{ no: number; title: string; chars: number; excerpt: string }>
}

const props = defineProps<{
  open: boolean
  source: NovelSourceSnapshot | null
  fallback?: SourceFallback | null
  loading?: boolean
  issue?: string
}>()
const emit = defineEmits<{ (event: 'close'): void }>()

const panel = ref<HTMLElement | null>(null)
const selectedIndex = ref(0)
const chapters = computed<NovelChapter[]>(() => {
  if (props.source?.chapters.length) return props.source.chapters
  return (props.fallback?.chapters ?? []).map((chapter) => ({
    no: chapter.no,
    title: chapter.title,
    chars: chapter.chars,
    body: chapter.excerpt,
  }))
})
const selected = computed(() => chapters.value[selectedIndex.value] ?? null)
const fileName = computed(() => props.source?.fileName || props.fallback?.fileName || '')
const charCount = computed(
  () => props.source?.charCount || chapters.value.reduce((sum, chapter) => sum + chapter.chars, 0),
)
const hasFullText = computed(() => Boolean(props.source?.chapters.length))

watch(
  () => props.open,
  (open) => {
    if (open) selectedIndex.value = 0
  },
)
watch(chapters, (rows) => {
  if (selectedIndex.value >= rows.length) selectedIndex.value = Math.max(rows.length - 1, 0)
})

function prev() {
  if (selectedIndex.value > 0) selectedIndex.value -= 1
}

function next() {
  if (selectedIndex.value < chapters.value.length - 1) selectedIndex.value += 1
}

useModalFocus({
  open: toRef(props, 'open'),
  panel,
  onClose: () => emit('close'),
  initial: '.novel-source-close',
})
</script>

<style scoped>
.novel-source-mask {
  position: fixed;
  inset: 0;
  z-index: 80;
  display: grid;
  place-items: center;
  padding: var(--space-4);
  background: rgb(0 0 0 / 62%);
}
.novel-source {
  display: flex;
  flex-direction: column;
  width: min(1040px, 100%);
  max-height: min(760px, calc(100vh - 32px));
  overflow: hidden;
  color: var(--ds-text-primary);
  background: var(--ds-surface-1);
  border: 1px solid var(--ds-border-strong);
  border-radius: var(--radius-m);
  box-shadow: var(--shadow-3);
}
.novel-source-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-4);
  border-bottom: 1px solid var(--ds-border);
}
.novel-source-head > div { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.novel-source-kicker { font-size: 10px; color: var(--ds-text-muted); }
.novel-source-head b { font-size: 16px; }
.novel-source-head small { color: var(--ds-text-muted); }
.novel-source-close {
  height: 28px;
  padding: 0 10px;
  color: var(--ds-text-secondary);
  cursor: pointer;
  background: var(--ds-surface-2);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-s);
}
.novel-source-close:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.novel-source-main {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  min-height: 0;
  flex: 1;
}
.novel-source-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 0;
  padding: var(--space-3);
  overflow: auto;
  border-right: 1px solid var(--ds-border);
}
.novel-source-item {
  display: grid;
  grid-template-columns: 24px minmax(0, 1fr) auto;
  gap: 6px;
  align-items: center;
  padding: 8px;
  color: var(--ds-text-secondary);
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--radius-s);
}
.novel-source-item:hover { background: var(--ds-surface-2); }
.novel-source-item.is-on { color: var(--ds-text-primary); background: var(--ds-surface-2); border-color: var(--ds-interactive); }
.novel-source-item span { font-size: 10px; color: var(--ds-text-muted); }
.novel-source-item b { overflow: hidden; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.novel-source-item small { font-size: 10px; color: var(--ds-text-muted); }
.novel-source-reader {
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: var(--space-4);
}
.novel-source-reader > header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--ds-border);
}
.novel-source-reader > header div { display: flex; flex-direction: column; gap: 4px; }
.novel-source-reader > header span { font-size: 10px; color: var(--ds-text-muted); }
.novel-source-reader > header b { font-size: 15px; }
.novel-source-reader > header small { color: var(--ds-text-muted); }
.novel-source-warning {
  margin: var(--space-3) 0 0;
  padding: 8px 10px;
  font-size: 11px;
  color: var(--ds-warning);
  background: var(--ds-warning-soft);
  border-radius: var(--radius-s);
}
.novel-source-body {
  min-height: 0;
  flex: 1;
  padding: var(--space-4) 0;
  overflow: auto;
  font-size: 13px;
  line-height: 1.9;
  color: var(--ds-text-secondary);
  white-space: pre-wrap;
}
.novel-source-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--ds-border);
}
.novel-source-foot span { font-size: 11px; color: var(--ds-text-muted); }
.novel-source-empty { padding: var(--space-3); color: var(--ds-text-muted); }
@media (max-width: 720px) {
  .novel-source-mask { padding: 0; }
  .novel-source { width: 100%; max-height: 100vh; border-radius: 0; border: 0; }
  .novel-source-main { grid-template-columns: minmax(0, 1fr); }
  .novel-source-list { max-height: 30vh; border-right: 0; border-bottom: 1px solid var(--ds-border); }
}
</style>
