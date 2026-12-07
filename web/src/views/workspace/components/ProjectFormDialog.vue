<template>
  <div v-if="open" class="modal-backdrop" @click.self="requestClose">
    <form class="modal create-modal" role="dialog" aria-modal="true" :aria-labelledby="titleId" novalidate @submit.prevent="submit">
      <div class="modal-head">
        <div>
          <h3 :id="titleId">{{ editing ? '项目设置' : '新建项目' }}</h3>
          <p>{{ editing ? '改名称、题材、集数、制作设定与预算；负责人转移与状态推进仍在各自入口完成。' : '基础信息、制作设定与预算团队同页填写；提交后直接进入剧本创作，也可先存草稿。' }}</p>
        </div>
        <button type="button" class="icon-btn modal-close" aria-label="关闭新建项目弹窗" @click="requestClose">
          <AppIcon name="close" :size="18" />
        </button>
      </div>

      <div class="modal-body">
        <p v-if="optionsError" class="pill bad">选项加载失败 · {{ optionsError }}</p>

        <section class="form-section">
          <div class="section-head">
            <h4>基础信息</h4>
            <span class="muted">名称、题材与集数会写入通知、审计与交付包</span>
          </div>
          <div class="fields">
            <div class="field-wrap">
              <label class="field-label" for="np-name">项目名称 <span class="text-bad">*</span></label>
              <input
                id="np-name"
                ref="nameInput"
                v-model="form.name"
                class="field"
                :class="{ invalid: errors.name }"
                placeholder="例：雾城来信"
                aria-required="true"
                :aria-invalid="!!errors.name"
                :aria-describedby="errors.name ? 'np-name-error' : undefined"
              />
              <small v-if="errors.name" id="np-name-error" class="field-error">{{ errors.name }}</small>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-genre">题材 <span class="text-bad">*</span></label>
              <select
                id="np-genre"
                v-model="form.genre"
                class="field"
                :class="{ invalid: errors.genre }"
                aria-required="true"
                :aria-invalid="!!errors.genre"
                :aria-describedby="errors.genre ? 'np-genre-error' : undefined"
              >
                <option value="">请选择题材</option>
                <option v-for="genre in genreOptions" :key="genre" :value="genre">{{ genre }}</option>
              </select>
              <small v-if="errors.genre" id="np-genre-error" class="field-error">{{ errors.genre }}</small>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-audience">目标受众</label>
              <select id="np-audience" v-model="form.audience" class="field">
                <option value="">不限定（按剧本受众）</option>
                <option v-for="audience in audienceOptions" :key="audience" :value="audience">{{ audience }}</option>
              </select>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-episodes">集数 <span class="text-bad">*</span></label>
              <input
                id="np-episodes"
                v-model.number="form.episodes"
                class="field"
                :class="{ invalid: errors.episodes }"
                type="number"
                min="1"
                max="60"
                aria-required="true"
                :aria-invalid="!!errors.episodes"
                :aria-describedby="errors.episodes ? 'np-episodes-error' : undefined"
              />
              <small v-if="errors.episodes" id="np-episodes-error" class="field-error">{{ errors.episodes }}</small>
              <small v-else class="field-hint">单项目上限 60 集，超出需管理员审批。</small>
            </div>
          </div>
        </section>

        <section class="form-section">
          <div class="section-head">
            <h4>制作设定</h4>
            <span class="muted">约束会随剧本、镜头与质检口径一起流转</span>
          </div>
          <div class="fields">
            <div class="field-wrap">
              <label class="field-label" for="np-duration">单集时长</label>
              <select id="np-duration" v-model="form.duration" class="field">
                <option v-for="duration in durationOptions" :key="duration" :value="duration">{{ duration }}</option>
              </select>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-ratio">画幅与分辨率</label>
              <select id="np-ratio" v-model="form.ratio" class="field">
                <option v-for="item in ratioOptions" :key="item.value" :value="item.value">{{ item.label }}</option>
              </select>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-language">语言</label>
              <select id="np-language" v-model="form.language" class="field">
                <option v-for="language in languageOptions" :key="language" :value="language">{{ language }}</option>
              </select>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-style">影像风格</label>
              <select id="np-style" v-model="form.style" class="field">
                <option value="">不限定（沿用导演设定）</option>
                <option v-for="style in styleOptions" :key="style" :value="style">{{ style }}</option>
              </select>
            </div>
            <div class="field-wrap full">
              <label class="field-label" for="np-constraints">内容约束与禁区</label>
              <textarea id="np-constraints" v-model="form.constraints" class="field" rows="2" placeholder="例：禁止血腥正面镜头；不得出现真实品牌标识"></textarea>
            </div>
          </div>
        </section>

        <section class="form-section">
          <div class="section-head">
            <h4>预算与团队</h4>
            <span class="muted">超 80% 触发告警，超 100% 阻断新任务</span>
          </div>
          <div class="fields">
            <div class="field-wrap">
              <label class="field-label" for="np-budget">总预算（元） <span class="text-bad">*</span></label>
              <input
                id="np-budget"
                v-model.number="form.budget"
                class="field"
                :class="{ invalid: errors.budget }"
                type="number"
                min="1000"
                step="100"
                aria-required="true"
                :aria-invalid="!!errors.budget"
                :aria-describedby="errors.budget ? 'np-budget-error' : undefined"
              />
              <small v-if="errors.budget" id="np-budget-error" class="field-error">{{ errors.budget }}</small>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-dept">归属部门</label>
              <select id="np-dept" v-model="form.deptId" class="field">
                <option value="">暂不指定</option>
                <option v-for="dept in departments" :key="dept.id" :value="dept.id">{{ dept.name }}</option>
              </select>
              <small v-if="!departments.length" class="field-hint">
                当前没有可用部门，项目先不归属部门；需要归属时请让组织管理员先把部门建起来。
              </small>
            </div>
            <div class="field-wrap">
              <label class="field-label" for="np-owner">项目负责人 <span v-if="!editing" class="text-bad">*</span></label>
              <select
                v-if="!editing"
                id="np-owner"
                v-model="form.ownerId"
                class="field"
                :class="{ invalid: errors.ownerId }"
                aria-required="true"
                :aria-invalid="!!errors.ownerId"
                :aria-describedby="errors.ownerId ? 'np-owner-error' : undefined"
              >
                <option value="" disabled>请选择负责人</option>
                <option v-for="user in owners" :key="user.id" :value="user.id">{{ user.name }}</option>
              </select>
              <input v-else id="np-owner" class="field" :value="ownerName || '未指定'" disabled />
              <small v-if="editing" class="field-hint">负责人转移在员工授权页单独完成，避免一表改多类受控信息。</small>
              <small v-if="errors.ownerId" id="np-owner-error" class="field-error">{{ errors.ownerId }}</small>
            </div>
            <div v-if="!editing" class="field-wrap">
              <label class="field-label" for="np-start-mode">启动方式</label>
              <select id="np-start-mode" v-model="form.startMode" class="field">
                <option value="draft">先存草稿，稍后开始剧本创作</option>
                <option value="start">创建后直接进入剧本创作</option>
              </select>
            </div>
          </div>
        </section>

        <p v-if="error" class="form-error text-bad" role="alert">{{ error }}</p>
        <p class="muted footnote">* 为必填项。提交后由服务端校验必填与集数上限，前端不替代服务端校验。</p>
      </div>

      <div class="modal-foot">
        <span class="foot-note muted">{{ editing ? '保存后立即生效；集数变化不会自动增删已写分集' : '3 段 · 13 项字段同页填写，窗口较矮时在弹窗内滚动查看' }}</span>
        <div class="foot-actions">
          <button type="button" class="btn" :disabled="saving" @click="requestClose">取消</button>
          <button type="submit" class="btn primary" :disabled="saving">{{ saving ? '提交中…' : editing ? '保存设置' : '创建项目' }}</button>
        </div>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, useId, watch } from 'vue'
import { useRouter } from 'vue-router'
import { projectApi } from '../../../services/projects'
import { formatDateTime } from '../../../composables/formatDateTime'
import { useProjectStore } from '../../../stores/project'
import { useSessionStore } from '../../../stores/session'
import { useUiStore } from '../../../stores/ui'
import type { Row } from '../../../services/types.ts'
import AppIcon from '../../../components/ds/AppIcon.vue'
import { audienceOptions, durationOptions, genreOptions, languageOptions, ratioOptions, styleOptions } from './projectOptions'

const props = defineProps<{ open: boolean; project?: Row | null }>()
const emit = defineEmits<{ (event: 'close'): void; (event: 'saved', row: Row): void }>()

const projectStore = useProjectStore()
const ui = useUiStore()
const router = useRouter()
const titleId = `create-project-title-${useId()}`
const nameInput = ref<HTMLInputElement | null>(null)
const saving = ref(false)
const error = ref('')
const optionsError = ref('')
const errors = reactive<Record<string, string>>({})
const departments = ref<{ id: string; name: string }[]>([])
const owners = ref<Row[]>([])
const session = useSessionStore()
const editing = computed(() => Boolean(props.project?.recordId))
let loadedOptions = false

const form = reactive({
  name: '',
  genre: '',
  audience: '',
  episodes: 24,
  duration: '90 秒 / 集',
  ratio: '9:16 · 1080×1920',
  language: '普通话',
  style: '',
  constraints: '',
  budget: 18000,
  deptId: '',
  ownerId: '',
  startMode: 'start',
})
const initialSnapshot = ref(JSON.stringify(form))
const dirty = computed(() => JSON.stringify(form) !== initialSnapshot.value)
const ownerName = computed(
  () =>
    String(props.project?.owner || '') ||
    owners.value.find((row) => String(row.id) === form.ownerId)?.name ||
    '',
)

let previousFocus: HTMLElement | null = null
let previousBodyOverflow = ''
let ownsScrollLock = false

function reset() {
  const project = props.project
  Object.assign(
    form,
    project
      ? {
          name: String(project.name ?? ''),
          genre: String(project.genre ?? ''),
          audience: String(project.audience ?? ''),
          episodes: Number(project.episodes || 24),
          duration: String(project.duration || '90 秒 / 集'),
          ratio: String(project.ratio || '9:16 · 1080×1920'),
          language: String(project.language || '普通话'),
          style: String(project.style || ''),
          constraints: String(project.constraints || ''),
          budget: Number(project.budget || 0),
          deptId: String(project.deptId || ''),
          ownerId: String(project.ownerId || ''),
          startMode: 'draft',
        }
      : {
          name: '',
          genre: '',
          audience: '',
          episodes: 24,
          duration: '90 秒 / 集',
          ratio: '9:16 · 1080×1920',
          language: '普通话',
          style: '',
          constraints: '',
          budget: 18000,
          deptId: '',
          ownerId: '',
          startMode: 'start',
        },
  )
  initialSnapshot.value = JSON.stringify(form)
  saving.value = false
  error.value = ''
  clearErrors()
}

function clearErrors() {
  for (const key of Object.keys(errors)) delete errors[key]
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  // 上层还有确认弹窗时，Esc 只交给确认弹窗处理。
  if (document.querySelector('[role="alertdialog"]')) return
  event.preventDefault()
  requestClose()
}

function release() {
  window.removeEventListener('keydown', onKeydown)
  if (ownsScrollLock) {
    document.body.style.overflow = previousBodyOverflow
    ownsScrollLock = false
  }
  if (previousFocus?.isConnected) previousFocus.focus()
  previousFocus = null
}

async function loadOptions() {
  if (loadedOptions) return
  optionsError.value = ''
  try {
    const [depts, users] = await Promise.all([projectApi.departments(), projectApi.users()])
    departments.value = depts.rows
      .filter((row) => row.is_active !== false)
      .map((row) => ({ id: String(row.id), name: String(row.name ?? row.code ?? '') }))
      .filter((row) => row.name)
    // 账号接口只回 id / 全名 / 邮箱 / 在职状态：负责人取在职账号，显示名按全名、邮箱兜底。
    owners.value = users.rows
      .filter((row) => row.is_active !== false)
      .map((row) => ({
        ...row,
        name: String(row.full_name ?? row.name ?? row.email ?? ''),
      }))
      .filter((row) => row.name)
    const currentUserId = session.identity?.userId ?? ''
    if (!editing.value && !form.ownerId && currentUserId && owners.value.some((row) => row.id === currentUserId)) {
      form.ownerId = currentUserId
    }
    loadedOptions = true
  } catch (err) {
    optionsError.value = (err as Error).message || '部门与成员读取失败'
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      reset()
      previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
      previousBodyOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      ownsScrollLock = true
      window.addEventListener('keydown', onKeydown)
      await loadOptions()
      await nextTick()
      nameInput.value?.focus()
      return
    }
    release()
  },
  { immediate: true },
)

onBeforeUnmount(release)

function requestClose() {
  if (saving.value) return
  if (!dirty.value) {
    emit('close')
    return
  }
  void ui.confirm('放弃未保存的项目？', '当前填写的基础信息、制作设定与预算尚未提交，关闭后这些内容会丢失。', true).then((yes) => {
    if (yes) emit('close')
  })
}

function validateAll() {
  clearErrors()
  error.value = ''
  if (!form.name.trim()) errors.name = '请填写项目名称'
  if (!form.genre.trim()) errors.genre = '请填写题材'
  const episodes = Number(form.episodes)
  const minEpisodes = editing.value ? Math.max(1, Number(props.project?.done || 0)) : 1
  if (!Number.isInteger(episodes) || episodes < minEpisodes || episodes > 60) {
    errors.episodes =
      minEpisodes > 1 ? `集数不能低于已成片的 ${minEpisodes} 集，且不超过 60 集` : '集数需为 1–60 的整数'
  }
  const budget = Number(form.budget)
  const minBudget = editing.value ? Math.max(0, Number(props.project?.actual || 0)) : 1000
  if (!Number.isFinite(budget) || budget < minBudget) {
    errors.budget =
      minBudget > 1000 ? `总预算不能低于已发生的 ${minBudget} 元` : '总预算不低于 1000 元'
  }
  if (!editing.value) {
    if (!form.ownerId) errors.ownerId = '请选择项目负责人'
    else if (!owners.value.some((row) => row.id === form.ownerId)) errors.ownerId = '负责人选项未加载，请稍后重试'
  }
  const first = ['name', 'genre', 'episodes', 'budget', 'ownerId'].find((key) => errors[key])
  if (first) {
    error.value = '请修正标记字段后再提交'
    void nextTick(() => document.getElementById(`np-${first}`)?.focus())
    return false
  }
  return true
}

async function submit() {
  if (saving.value || !validateAll()) return
  saving.value = true
  error.value = ''
  try {
    const payload = {
      name: form.name,
      genre: form.genre,
      audience: form.audience,
      episodes: Number(form.episodes),
      duration: form.duration,
      ratio: form.ratio,
      language: form.language,
      style: form.style,
      constraints: form.constraints,
      budget: Number(form.budget),
      departmentId: form.deptId,
    }
    if (editing.value && props.project?.recordId) {
      const updated = await projectApi.update(String(props.project.recordId), payload)
      ui.toast(`「${updated.name}」设置已保存`)
      emit('saved', updated)
      emit('close')
      return
    }
    const created = await projectApi.create({
      ...payload,
      actual: 0,
      estimated: 0,
      status: form.startMode === 'start' ? '剧本创作中' : '草稿',
      phase: form.startMode === 'start' ? '剧本创作' : '待开始剧本',
      done: 0,
      delivered: 0,
      quality: '未检测',
      ownerId: form.ownerId,
      startMode: form.startMode,
      budgetState: '正常',
      created: formatDateTime(new Date()).slice(0, 10),
      updated: formatDateTime(new Date()),
      members: [{ userId: form.ownerId, role: '管理' }],
    })
    projectStore.select(String(created.id))
    await projectStore.load()
    ui.toast(`项目《${created.name}》已创建（${created.id}）`)
    emit('close')
    router.push({ path: '/workspace/create', query: { project: String(created.id) } })
  } catch (err) {
    error.value = (err as Error).message || (editing.value ? '保存失败，请稍后重试' : '创建失败，请稍后重试')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.create-modal { width: min(1000px, 100%); }
.modal-body {
  flex: 1 1 auto;
  overflow-y: auto;
  min-height: 0;
  padding-right: 4px;
  scrollbar-width: thin;
  scrollbar-color: #2a323d transparent;
}
.modal-body::-webkit-scrollbar { width: 8px; }
.modal-body::-webkit-scrollbar-thumb { background: #39434f; border-radius: 8px; }
.create-modal .modal-foot { justify-content: space-between; align-items: center; }
.foot-note { font-size: var(--fs-label); }
.foot-actions { display: flex; gap: 8px; }
@media (max-width: 640px) { .foot-note { display: none; } }
.form-section + .form-section { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }
.section-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.section-head h4 { font-size: var(--fs-card); font-weight: 700; color: var(--ink); margin: 0; }
.section-head .muted { font-size: var(--fs-label); }
.fields { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 12px; }
.field-wrap.full { grid-column: 1 / -1; }
.footnote { font-size: var(--fs-label); margin-top: 10px; }
@media (max-width: 900px) {
  .fields { grid-template-columns: 1fr 1fr; }
}
</style>
