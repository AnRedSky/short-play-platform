<template>
  <div class="tag-page">
    <header class="tag-page-head">
      <div class="tag-brand">
        <span class="tag-brand-mark"><AppIcon name="layers" :size="20" /></span>
        <div>
          <h1>模型标签管理</h1>
          <p>不登录也能维护标签；目录来自上次同步的模型快照或你手动添加的本机模型。</p>
        </div>
      </div>
      <div class="tag-page-actions">
        <span class="tag-offline">本地保存 · 无需登录</span>
        <AppButton size="sm" variant="secondary" icon="plus" @click="addLocalModel">添加本机模型</AppButton>
        <AppButton size="sm" variant="ghost" @click="goBack">{{ session.ready ? '返回工作台' : '去登录' }}</AppButton>
      </div>
    </header>

    <main class="tag-page-main">
      <section class="tag-page-card">
        <div class="tag-card-head">
          <div>
            <b>模型与标签</b>
            <p v-if="catalog.savedAt">目录同步于 {{ formatTime(catalog.savedAt) }}；标签始终保存在当前浏览器。</p>
            <p v-else>当前浏览器还没有同步过模型目录，可先登录同步，或添加本机模型后直接打标签。</p>
          </div>
          <span class="tag-count">{{ profiles.length }} 个模型 · {{ providers.length }} 个供应商</span>
        </div>

        <ModelTagBoard
          :providers="providers"
          :profiles="profiles"
          empty-title="还没有可打标签的模型"
          empty-hint="登录同步模型目录，或手动添加一个本机模型；标签、筛选和自定义标签都不需要登录。"
        >
          <template #empty-actions>
            <div class="tag-empty-actions">
              <AppButton size="sm" variant="primary" icon="plus" @click="addLocalModel">添加本机模型</AppButton>
              <AppButton v-if="!session.ready" size="sm" variant="secondary" @click="goBack">去登录同步</AppButton>
            </div>
          </template>
          <template #row-trailing="{ model }">
            <span v-if="model.status === '本地'" class="pill is-idle">本机</span>
            <button v-if="model.status === '本地'" type="button" class="inline-link is-danger" @click="removeLocal(model.id)">移除</button>
          </template>
        </ModelTagBoard>
      </section>
    </main>

    <DialogHost v-if="!session.ready" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '../../components/ds/AppButton.vue'
import AppIcon from '../../components/ds/AppIcon.vue'
import ModelTagBoard from '../../components/settings/ModelTagBoard.vue'
import DialogHost from '../../components/ui/DialogHost.vue'
import { useSessionStore } from '../../stores/session'
import { useUiStore } from '../../stores/ui'
import {
  addLocalModel as persistLocalModel,
  localModels,
  mergeCatalog,
  readModelCatalog,
  removeLocalModel,
  type CachedCatalogModel,
  type CachedModelCatalog,
  type LocalCatalogModel,
} from '../../services/modelCatalogCache'

const CAPABILITY_LABELS: Record<string, string> = {
  text_generation: '文本生成',
  reasoning: '推理',
  image_generation: '图像生成',
  image_edit: '图像编辑',
  video_generation: '视频生成',
  tts: '语音合成',
  asr: '语音识别',
  embedding: '嵌入式',
}

const router = useRouter()
const session = useSessionStore()
const ui = useUiStore()
const catalog = ref<CachedModelCatalog>(readModelCatalog())
const locals = ref<LocalCatalogModel[]>(localModels())

const merged = computed(() => mergeCatalog(catalog.value, locals.value))
const providers = computed(() => merged.value.providers)
const profiles = computed<CachedCatalogModel[]>(() => merged.value.profiles)

function refresh() {
  catalog.value = readModelCatalog()
  locals.value = localModels()
}

function formatTime(value: string) {
  return value.replace('T', ' ').slice(0, 16)
}

/** 本机模型只存在浏览器缓存，按模型名识别分类，和历史标签口径保持一致。 */
function inferLocalCapability(model: string) {
  const name = model.toLowerCase()
  if (/(embed|rerank|bge-|m3e|gte-|e5-)/.test(name)) return 'embedding'
  if (/(tts|voice|speech|cosyvoice)/.test(name)) return 'tts'
  if (/(whisper|asr|transcri|sensevoice)/.test(name)) return 'asr'
  if (/(inpaint|img2img|image-edit|edit-image)/.test(name)) return 'image_edit'
  if (/(video|sora|veo|kling|hunyuan|wan2|runway)/.test(name)) return 'video_generation'
  if (/(sd[-_]|stable|diffusion|flux|kolors|image|dall-e|midjourney|seedream)/.test(name)) return 'image_generation'
  return 'text_generation'
}

function goBack() {
  void router.push(session.ready ? '/home' : '/login')
}

function addLocalModel() {
  ui.openDialog({
    title: '添加本机模型',
    subtitle: '只用于本地标签管理，不会写入后端，也不会参与实际生成路由；分类按模型标识自动识别。',
    submitLabel: '添加本机模型',
    fields: [
      { key: 'provider_name', label: '供应商名称', required: true, placeholder: '例如 本地推理服务', full: true },
      { key: 'model', label: '模型标识', required: true, placeholder: '例如 qwen-vl-max', full: true },
    ],
    onSubmit: (values) => {
      const model = String(values.model || '').trim()
      const capability = inferLocalCapability(model)
      const cap = CAPABILITY_LABELS[capability] || capability
      try {
        persistLocalModel({
          providerName: String(values.provider_name || ''),
          model,
          capability,
          cap,
        })
        refresh()
        ui.toast('本机模型已添加', 'ok')
        return true
      } catch (cause) {
        throw cause instanceof Error ? cause : new Error('添加本机模型失败')
      }
    },
  })
}

function removeLocal(id: string) {
  removeLocalModel(id)
  refresh()
  ui.toast('本机模型已移除，已绑定的标签仍保留在本机', 'info')
}

onMounted(refresh)
</script>

<style scoped>
.tag-page {
  min-height: 100vh;
  padding: var(--space-4) var(--page-gutter) var(--space-6);
  background:
    radial-gradient(circle at 20% 0%, var(--ds-interactive-soft), transparent 38%),
    var(--ds-bg);
}

.tag-page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  max-width: 1120px;
  margin: 0 auto var(--space-4);
}

.tag-brand {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  min-width: 0;
}

.tag-brand-mark {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex: none;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-m);
  background: var(--ds-surface-1);
  color: var(--ds-interactive);
}

.tag-brand h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 650;
  line-height: 1.35;
  color: var(--ds-text-primary);
}

.tag-brand p {
  max-width: 56ch;
  margin: 3px 0 0;
  font-size: 11px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.tag-page-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.tag-offline {
  padding: 4px 8px;
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-pill);
  background: var(--ds-surface-1);
  color: var(--ds-text-muted);
  font-size: 10px;
  white-space: nowrap;
}

.tag-page-main {
  max-width: 1120px;
  margin: 0 auto;
}

.tag-page-card {
  padding: var(--space-3);
  border: 1px solid var(--ds-border);
  border-radius: var(--radius-l);
  background: var(--ds-surface-1);
  box-shadow: var(--shadow-1);
}

.tag-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--ds-border);
}

.tag-card-head b {
  font-size: 13px;
  color: var(--ds-text-primary);
}

.tag-card-head p {
  margin: 3px 0 0;
  font-size: 10.5px;
  line-height: 1.6;
  color: var(--ds-text-muted);
}

.tag-count {
  flex: none;
  font-size: 10.5px;
  color: var(--ds-text-muted);
}

.tag-empty-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: center;
}

@media (max-width: 720px) {
  .tag-page {
    padding: var(--space-3) var(--space-2) var(--space-5);
  }

  .tag-page-head {
    flex-direction: column;
  }

  .tag-page-actions {
    justify-content: flex-start;
  }

  .tag-page-card {
    padding: var(--space-2);
  }

  .tag-card-head {
    flex-direction: column;
  }
}
</style>
