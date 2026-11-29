<template>
  <section class="script-flow-canvas">
    <header class="sfc-head">
      <div class="sfc-head-main">
        <h2 class="sfc-title">{{ pageTitle }}</h2>
        <p class="sfc-sub">{{ pageDesc }}</p>
      </div>
      <div class="sfc-head-tools">
        <div class="sfc-meta">
          <span v-if="script" class="pill accent">{{ script.version }} · {{ script.status }}</span>
          <span class="pill">{{ episodeRows.length }} 集</span>
          <span class="pill">第 {{ ep }} 集 · {{ epScenes.length }} 场 {{ shots.length }} 镜</span>
        </div>
        <div v-if="editableSteps.includes(step)" class="sfc-actions">
          <button type="button" class="sfc-action" @click="openEditor('manual')">手动编辑</button>
          <button type="button" class="sfc-action is-primary" @click="openEditor('ai')">智能生成</button>
        </div>
        <div v-else-if="step === 'script'" class="sfc-actions">
          <span class="sfc-hint">在下方分场正文中直接编辑台词，改完点顶部保存</span>
        </div>
        <div v-else-if="step === 'review' && script && !script.locked" class="sfc-actions">
          <button type="button" class="sfc-action is-primary" @click="emit('review')">发起审核</button>
        </div>
      </div>
    </header>

    <nav v-if="storyGroupActive" class="sfc-story-tabs" aria-label="故事创作内容页签">
      <span class="sfc-story-label">故事创作</span>
      <button
        v-for="item in storyTabs"
        :key="item.key"
        type="button"
        :class="{ 'is-on': item.key === step }"
        @click="emit('select', item.key)"
      >
        <b>{{ item.label }}</b>
        <small>{{ storyTabState(item.key) }}</small>
      </button>
    </nav>


    <!-- 01 创作任务 -->
    <div v-if="step === 'task'" class="sfc-board">
      <article class="sfc-card sfc-entry-panel">
        <header class="sfc-card-head">
          <div><b>创作入口</b><small>先选入口，再选具体方式；已有内容不会清空</small></div>
          <span class="sfc-tag">当前：{{ currentEntry.label }}</span>
        </header>
        <div class="sfc-entry-grid sfc-entry-grid--two">
          <button
            v-for="mode in creationEntries"
            :key="mode.key"
            type="button"
            class="sfc-entry-item"
            :class="{ 'is-on': mode.key === entry }"
            :title="mode.note"
            @click="chooseEntry(mode.key)"
          >
            <span class="sfc-entry-icon"><AppIcon :name="mode.icon" :size="16" /></span>
            <span class="sfc-entry-text">
              <b>{{ mode.label }}</b>
              <small>{{ mode.badge }}</small>
            </span>
            <span class="sfc-entry-go" aria-hidden="true">→</span>
          </button>
        </div>
        <footer class="sfc-card-foot">
          <span>{{ currentEntry.note }}</span>
          <button type="button" class="sfc-link" @click="startEntryFlow">按此入口开始 →</button>
        </footer>

        <section class="sfc-entry-choice">
          <header class="sfc-choice-head">
            <div>
              <b>{{ currentEntry.label }} · 选择一种方式</b>
              <small>两种方式最终落到同一份创作数据</small>
            </div>
            <span class="sfc-tag">{{ currentEntry.choices.length }} 种</span>
          </header>
          <div class="sfc-choice-grid">
            <button
              v-for="item in currentEntry.choices"
              :key="item.key"
              type="button"
              class="sfc-choice-item"
              :class="{ 'is-on': item.key === choiceKey }"
              @click="chooseChoice(item.key)"
            >
              <span class="sfc-choice-icon"><AppIcon :name="item.kind === 'upload' ? 'story' : 'spark'" :size="15" /></span>
              <span class="sfc-choice-text">
                <b>{{ item.label }}</b>
                <small>{{ item.badge }}</small>
              </span>
            </button>
          </div>
        </section>

        <section v-if="activeChoice" class="sfc-entry-input">
          <header class="sfc-entry-input-head">
            <div>
              <b>{{ activeChoice.inputTitle }}</b>
              <small>{{ activeChoice.inputHint }}</small>
            </div>
            <span class="sfc-tag">{{ activeChoice.label }}</span>
          </header>

          <template v-if="activeChoice.kind === 'text'">
            <textarea
              v-if="!ideaProposal"
              v-model="textInput"
              class="sfc-entry-textarea"
              :rows="activeChoice.key === 'spark' ? 3 : 5"
              :placeholder="activeChoice.placeholder"
              @input="resetResult"
            />
            <footer v-if="!ideaProposal" class="sfc-entry-actions">
              <span>{{ textInput.trim().length }} 字 · {{ activeChoice.key === 'spark' ? '一句话足以开始' : '偏好越清楚，方向越可用' }}</span>
              <button type="button" class="sfc-action is-primary" :disabled="!textInput.trim() || busy" @click="makeIdea">
                生成故事创意方案
              </button>
            </footer>
          </template>

          <template v-else>
            <div
              class="sfc-upload"
              :class="{ 'is-filled': Boolean(fileName), 'is-busy': busy }"
              role="button"
              tabindex="0"
              @click="pickFile"
              @keydown.enter.prevent="pickFile"
              @dragover.prevent
              @drop.prevent="onDrop"
            >
              <input ref="fileInput" type="file" class="sfc-file" :accept="activeChoice.accept" @change="onFileChange" />
              <span class="sfc-upload-icon"><AppIcon name="download" :size="18" /></span>
              <b>{{ fileName || '点击选择文件，或拖到这里' }}</b>
              <small>{{ fileName ? `${fileSizeText} · 已读取正文 ${textInput.trim().length.toLocaleString('zh-CN')} 字` : activeChoice.inputHint }}</small>
              <em v-if="fileName">重新选择</em>
            </div>
            <textarea
              v-if="!analysisResult"
              v-model="textInput"
              class="sfc-entry-textarea is-import"
              rows="4"
              :placeholder="activeChoice.placeholder"
              @input="resetResult"
            />
            <footer v-if="!analysisResult" class="sfc-entry-actions">
              <span>{{ textInput.trim() ? `正文 ${textInput.trim().length.toLocaleString('zh-CN')} 字` : '上传文件或粘贴正文，二选一即可' }}</span>
              <button type="button" class="sfc-action is-primary" :disabled="!textInput.trim() || busy" @click="analyzeContent">
                {{ busy ? '正在分析…' : '分析内容完整度' }}
              </button>
            </footer>
          </template>

          <p v-if="entryError" class="sfc-entry-error">{{ entryError }}</p>

          <div v-if="ideaProposal" class="sfc-entry-result">
            <header>
              <span class="sfc-result-badge">故事创意方案</span>
              <b>{{ ideaProposal.title }}</b>
              <small>{{ ideaProposal.source }}</small>
            </header>
            <p>{{ ideaProposal.premise }}</p>
            <dl>
              <div><dt>核心卖点</dt><dd>{{ ideaProposal.selling }}</dd></div>
              <div><dt>主题</dt><dd>{{ ideaProposal.theme }}</dd></div>
              <div><dt>开场钩子</dt><dd>{{ ideaProposal.hook }}</dd></div>
            </dl>

            <footer v-if="ideaPhase === 'proposal'" class="sfc-entry-actions">
              <span>创意方案已形成，下一步生成三套可比方向</span>
              <span class="sfc-result-actions">
                <button type="button" class="sfc-link" @click="editIdea">重新输入</button>
                <button type="button" class="sfc-action is-primary" :disabled="busy || saving" @click="submitIdea">生成三套故事方向</button>
              </span>
            </footer>

            <section v-if="ideaPhase === 'directions'" ref="directionRef" class="sfc-direction">
              <header class="sfc-direction-head">
                <div><b>故事方向确认</b><small>比较卖点、主题与风险，选定一套再生成故事方案</small></div>
                <span class="sfc-tag">{{ ideaDirections.length }} 套</span>
              </header>
              <div v-if="ideaDirections.length" class="sfc-direction-grid">
                <button
                  v-for="plan in ideaDirections"
                  :key="String(plan.id)"
                  type="button"
                  class="sfc-direction-card"
                  :class="{ 'is-on': Boolean(selectedDirectionId) && String(plan.id) === String(activeDirection?.id) }"
                  @click="selectDirection(plan)"
                >
                  <span class="sfc-direction-top">
                    <b>{{ plan.title }}</b>
                    <em>{{ plan.score }} 分</em>
                  </span>
                  <small>{{ plan.selling }}</small>
                  <span class="sfc-direction-meta">主题：{{ plan.theme }}</span>
                  <span class="sfc-direction-hook">钩子：{{ plan.hook }}</span>
                  <span class="sfc-direction-risk">风险：{{ plan.risk || '待评估' }}</span>
                </button>
              </div>
              <p v-else class="sfc-empty">正在生成方向，稍等片刻；若接口失败可返回重新输入。</p>
              <footer class="sfc-entry-actions">
                <span>已选方向会作为后续故事方案的基准</span>
                <button type="button" class="sfc-link" @click="editIdea">重新输入</button>
              </footer>
            </section>

            <section v-if="ideaPhase === 'plan' && ideaStoryPlan" ref="planRef" class="sfc-plan-preview">
              <header class="sfc-direction-head">
                <div><b>故事方案已生成</b><small>按「{{ activeDirection?.title }}」补齐背景、主线、矛盾与结局</small></div>
                <span class="sfc-tag">待确认</span>
              </header>
              <dl class="sfc-plan-fields">
                <div><dt>世界观与背景</dt><dd>{{ ideaStoryPlan.background }}</dd></div>
                <div><dt>故事主线</dt><dd>{{ ideaStoryPlan.mainline }}</dd></div>
                <div><dt>核心矛盾</dt><dd>{{ ideaStoryPlan.conflict }}</dd></div>
                <div><dt>结局方向</dt><dd>{{ ideaStoryPlan.ending }}</dd></div>
              </dl>
              <footer class="sfc-entry-actions">
                <span>确认后写入故事方案，进入故事创作</span>
                <span class="sfc-result-actions">
                  <button type="button" class="sfc-link" @click="ideaPhase = 'directions'">重新选方向</button>
                  <button type="button" class="sfc-action is-primary" :disabled="busy || saving" @click="applyIdea">生成故事方案并进入</button>
                </span>
              </footer>
            </section>
          </div>

          <div v-if="analysisResult" ref="resultRef" class="sfc-entry-result sfc-import-result">
            <header>
              <span class="sfc-result-badge">完整度 {{ analysisResult.score }}%</span>
              <b>识别为「{{ importTypeLabel }}」</b>
              <small>{{ analysisResult.summary }}</small>
            </header>
            <p>{{ analysisResult.excerpt }}</p>
            <ul class="sfc-result-evidence">
              <li v-for="item in analysisResult.evidence" :key="item">{{ item }}</li>
            </ul>

            <div v-if="importPhase === 'confirm'" class="sfc-result-route">
              <span>原始内容分析已生成，确认后再决定改编方案与工作区。</span>
              <span class="sfc-result-actions">
                <button type="button" class="sfc-link" @click="editImport">重新上传</button>
                <button type="button" class="sfc-action is-primary" :disabled="busy || saving" @click="confirmImport">
                  确认分析结果
                </button>
              </span>
            </div>

            <section v-if="importPhase === 'plan'" ref="planRef" class="sfc-plan-preview">
              <header class="sfc-direction-head">
                <div>
                  <b>{{ analysisResult.target === 'script' ? '剧本续写与优化方案' : '故事改编方案' }}</b>
                  <small>{{ analysisResult.label }} · 已保留原内容结构，缺口在对应工作区继续补</small>
                </div>
                <span class="sfc-tag">待确认</span>
              </header>

              <div v-if="analysisResult.target === 'script'" class="sfc-structured">
                <div class="sfc-structured-grid">
                  <div><b>{{ analysisResult.stats.episodes }}</b><span>集</span></div>
                  <div><b>{{ analysisResult.stats.scenes }}</b><span>场</span></div>
                  <div><b>{{ analysisResult.stats.lines }}</b><span>句对白</span></div>
                  <div><b>{{ analysisResult.stats.characters }}</b><span>个说话人</span></div>
                </div>
                <p v-if="analysisResult.drafts[0]">
                  第 {{ analysisResult.drafts[0].no }} 集「{{ analysisResult.drafts[0].title }}」已整理 {{ analysisResult.drafts[0].scenes.length }} 场；
                  第一场：{{ analysisResult.drafts[0].scenes[0]?.location }} · {{ analysisResult.drafts[0].scenes[0]?.time }} · {{ analysisResult.drafts[0].scenes[0]?.chars }}。
                </p>
                <p class="sfc-structured-note">确认后按以上集、场、对白创建分集稿，直接进入分集剧本续写。</p>
              </div>

              <dl v-else-if="importStoryPlan" class="sfc-plan-fields">
                <div><dt>世界观与背景</dt><dd>{{ importStoryPlan.background }}</dd></div>
                <div><dt>故事主线</dt><dd>{{ importStoryPlan.mainline }}</dd></div>
                <div><dt>核心矛盾</dt><dd>{{ importStoryPlan.conflict }}</dd></div>
                <div><dt>结局方向</dt><dd>{{ importStoryPlan.ending }}</dd></div>
              </dl>

              <footer class="sfc-entry-actions">
                <span>确认后写入创作简报，并进入{{ analysisResult.label }}</span>
                <span class="sfc-result-actions">
                  <button type="button" class="sfc-link" @click="importPhase = 'confirm'">回到分析</button>
                  <button type="button" class="sfc-action is-primary" :disabled="busy || saving" @click="submitImport">
                    进入{{ analysisResult.label }}
                  </button>
                </span>
              </footer>
            </section>
          </div>
        </section>

        <div class="sfc-flow">
          <div class="sfc-flow-head">
            <b>「{{ currentEntry.label }}」启动流程</b>
            <small>按步骤落到六个工作区，所有入口最终共用同一份剧本数据</small>
          </div>
          <ol class="sfc-flow-steps">
            <li
              v-for="(item, index) in currentEntry.flow"
              :key="item.key"
              :class="{ 'is-done': flowDone(item.doneKey), 'is-current': index === currentFlowIndex }"
            >
                <button type="button" @click="emit('select', resolveFlowTarget(item.target))">
                <span class="sfc-flow-top">
                  <span class="sfc-flow-no">{{ String(index + 1).padStart(2, '0') }}</span>
                  <span class="sfc-flow-state">{{ flowDone(item.doneKey) ? '已具备' : '待处理' }}</span>
                </span>
                <span class="sfc-flow-body">
                  <b>{{ item.label }}</b>
                  <small>{{ item.desc }}</small>
                </span>
              </button>
            </li>
          </ol>
          <footer class="sfc-flow-foot">
            <span>{{ flowSummary }}</span>
            <button type="button" class="sfc-link" @click="startEntryFlow">{{ flowCta }} →</button>
          </footer>
        </div>
      </article>

      <article class="sfc-card sfc-guide">
        <header class="sfc-card-head">
          <div><b>创作引导</b><small>按内容完整度推导下一步，不按页面停留时间计算</small></div>
          <span class="sfc-tag">{{ audit.percent }}% · {{ audit.score }}/{{ audit.total }} 项</span>
        </header>
        <div class="sfc-guide-top">
          <div class="sfc-guide-score">
            <b>{{ audit.percent }}<em>%</em></b>
            <span class="sfc-guide-bar"><i :style="{ width: `${audit.percent}%` }" /></span>
            <small>{{ audit.items.filter((row) => row.state === 'done').length }}/10 项已完整</small>
          </div>
          <div class="sfc-guide-next">
            <small>下一步建议</small>
            <b>{{ audit.next?.label || '全部完成' }}</b>
            <p>{{ audit.next?.missing[0] || '内容项已齐，可进入审核或交付。' }}</p>
          </div>
          <div class="sfc-guide-actions">
            <button v-if="audit.next" type="button" class="sfc-action" @click="emit('select', audit.next.target)">去看看</button>
            <button v-if="audit.next && editableSteps.includes(audit.next.target)" type="button" class="sfc-action is-primary" @click="fixAudit(audit.next.target)">智能补齐</button>
            <button v-if="!audit.next" type="button" class="sfc-action is-primary" @click="emit('review')">发起审核</button>
          </div>
        </div>
        <ul v-if="visibleAudit.length" class="sfc-guide-list">
          <li v-for="row in visibleAudit" :key="row.key">
            <button type="button" @click="fixAudit(row.target)">
              <span class="sfc-guide-name">{{ row.label }}</span>
              <small>{{ row.missing[0] || '还有内容待补' }}</small>
              <em>{{ row.score }}/{{ row.total }}</em>
            </button>
          </li>
        </ul>
        <p v-else class="sfc-empty">当前内容项均已完整，可以发起审核或生成交付。</p>
      </article>

      <div class="sfc-kpis">
        <article v-for="item in taskKpis" :key="item.label" class="sfc-kpi">
          <small>{{ item.label }}</small>
          <b>{{ item.value }}<em>{{ item.unit }}</em></b>
          <span>{{ item.note }}</span>
        </article>
      </div>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>当前集要做什么</b><small>数据来自第 {{ ep }} 集场次、镜头与状态</small></div>
            <span class="sfc-tag">第 {{ ep }} 集</span>
          </header>
          <div class="sfc-facts">
            <div><span>本集标题</span><b>{{ activeEpisode?.title || '未命名' }}</b></div>
            <div><span>场次 / 镜头</span><b>{{ epScenes.length }} 场 · {{ shots.length }} 镜</b></div>
            <div><span>台词</span><b>{{ lineCount }} 句</b></div>
            <div><span>时长</span><b>{{ episodeSeconds }} 秒</b></div>
            <div><span>时间线</span><b>{{ timeline?.version || episodeState?.timeline || activeEpisode?.timeline || '未建立' }}</b></div>
            <div><span>状态</span><b>{{ episodeState?.status || activeEpisode?.status || '待生产' }}</b></div>
          </div>
          <footer class="sfc-card-foot">
            <span>当前在「创作任务」，可沿主线继续往故事、人物与分集推进。</span>
            <button type="button" class="sfc-link" @click="emit('select', 'script')">去本集剧本 →</button>
          </footer>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>需要先处理</b><small>按剧本、审核与分集状态推导</small></div>
            <span class="sfc-tag">{{ pending.length }} 项</span>
          </header>
          <ul v-if="pending.length" class="sfc-pending">
            <li v-for="item in pending" :key="item.key">
              <span class="sfc-level" :class="item.level">{{ item.level }}</span>
              <div><b>{{ item.title }}</b><small>{{ item.note }}</small></div>
              <button type="button" class="sfc-mini" @click="emit('select', item.step)">去处理</button>
            </li>
          </ul>
          <p v-else class="sfc-empty">当前没有阻断项，可以继续推进分集剧本或发起审核。</p>
        </article>
      </div>

      <article class="sfc-card is-quiet">
        <header class="sfc-card-head">
          <div><b>项目创作设定</b><small>来自立项信息，后续素材与分镜共用同一口径</small></div>
          <span class="sfc-tag">{{ project?.status || '—' }}</span>
        </header>
        <div class="sfc-facts is-four">
          <div><span>题材</span><b>{{ project?.genre || '—' }}</b></div>
          <div><span>受众</span><b>{{ project?.audience || '—' }}</b></div>
          <div><span>画幅</span><b>{{ project?.ratio || '—' }}</b></div>
          <div><span>单集时长</span><b>{{ project?.duration || '—' }}</b></div>
          <div class="is-wide"><span>影像风格</span><b>{{ project?.style || '—' }}</b></div>
          <div class="is-wide"><span>创作限制</span><b>{{ project?.constraints || '—' }}</b></div>
        </div>
      </article>
    </div>

    <!-- 02 故事构思 -->
    <div v-else-if="step === 'idea'" class="sfc-board">
      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>创作起点</b><small>立项简报、本人编辑稿与当前题材定位</small></div>
            <span class="sfc-tag">{{ briefs.length + (ideaValues.premise ? 1 : 0) }} 版</span>
          </header>
          <div v-if="briefs.length || ideaValues.premise" class="sfc-briefs">
            <div v-if="ideaValues.premise" class="sfc-brief is-local">
              <div class="sfc-brief-top">
                <b>{{ ideaValues.selling ? '当前编辑稿 · 核心概念' : '当前编辑稿 · 一句话创意' }}</b>
                <span class="pill accent">本页立即生效</span>
              </div>
              <p>{{ ideaValues.premise }}</p>
              <small v-if="ideaValues.theme">主题：{{ ideaValues.theme }}</small>
              <small v-if="ideaValues.hook">开场：{{ ideaValues.hook }}</small>
            </div>
            <div v-for="brief in briefs" :key="brief.id" class="sfc-brief">
              <div class="sfc-brief-top">
                <b>{{ brief.version }} · {{ brief.mode }}</b>
                <span class="pill">{{ brief.status }}</span>
              </div>
              <p>{{ brief.note }}</p>
              <small>{{ brief.by }} · {{ brief.at }}</small>
            </div>
          </div>
          <p v-else class="sfc-empty">还没有创作简报，点上方「手动编辑」写一段文字创意，或用「智能生成」起草。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>题材与卖点</b><small>故事构思要锁定的四项基础</small></div>
          </header>
          <div class="sfc-facts">
            <div><span>题材</span><b>{{ project?.genre || '—' }}</b></div>
            <div><span>目标受众</span><b>{{ project?.audience || '—' }}</b></div>
            <div class="is-wide"><span>核心卖点</span><b>{{ ideaValues.selling || chosenPlan?.selling || '—' }}</b></div>
            <div class="is-wide"><span>主题</span><b>{{ ideaValues.theme || chosenPlan?.theme || '—' }}</b></div>
            <div class="is-wide"><span>开场钩子</span><b>{{ ideaValues.hook || chosenPlan?.hook || '—' }}</b></div>
          </div>
        </article>
      </div>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>创意方向对比</b><small>选中方案作为故事方案与分集规划的共同基准</small></div>
          <span class="sfc-tag">{{ creativePlans.length }} 个方向</span>
        </header>
        <div v-if="creativePlans.length" class="sfc-plan-grid">
          <article v-for="plan in creativePlans" :key="plan.id" class="sfc-plan" :class="{ 'is-chosen': plan.chosen }">
            <header><b>{{ plan.title }}</b><span v-if="plan.chosen" class="sfc-badge">已选</span><span v-else class="sfc-tag">候选</span></header>
            <p>{{ plan.selling }}</p>
            <dl>
              <div><dt>主题</dt><dd>{{ plan.theme }}</dd></div>
              <div><dt>开场钩子</dt><dd>{{ plan.hook }}</dd></div>
              <div><dt>风险</dt><dd>{{ plan.risk }}</dd></div>
            </dl>
            <footer><span>评分 {{ plan.score }}</span><small>{{ plan.id }}</small></footer>
          </article>
        </div>
        <p v-else class="sfc-empty">还没有创意方向，先由智能助手生成三套差异化提案。</p>
      </article>
    </div>

    <!-- 03 故事方案 -->
    <div v-else-if="step === 'story'" class="sfc-board">
      <article v-if="chosenPlan" class="sfc-card is-focus">
        <header class="sfc-card-head">
          <div><b>{{ chosenPlan.title }}</b><small>当前采用的创意方案 · 评分 {{ chosenPlan.score }}</small></div>
          <span class="sfc-badge">正式方向</span>
        </header>
        <div class="sfc-facts">
          <div class="is-wide"><span>一句话故事</span><b>{{ ideaValues.selling || chosenPlan.selling }}</b></div>
          <div class="is-wide"><span>主题</span><b>{{ ideaValues.theme || chosenPlan.theme }}</b></div>
          <div class="is-wide"><span>开场钩子</span><b>{{ ideaValues.hook || chosenPlan.hook }}</b></div>
        </div>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>世界观与背景</b><small>故事发生的地域、时代与影像基调</small></div></header>
          <div class="sfc-facts">
            <div><span>题材</span><b>{{ project?.genre || '—' }}</b></div>
            <div><span>语言</span><b>{{ project?.language || '—' }}</b></div>
            <div class="is-wide"><span>背景设定</span><b>{{ storyBackground }}</b></div>
            <div class="is-wide"><span>影像风格</span><b>{{ project?.style || '—' }}</b></div>
            <div class="is-wide"><span>创作限制</span><b>{{ project?.constraints || '—' }}</b></div>
          </div>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>主线与结局</b><small>用同一套设定指导后续分集与剧本</small></div></header>
          <div class="sfc-facts">
            <div class="is-wide"><span>核心矛盾</span><b>{{ storyConflict }}</b></div>
            <div class="is-wide"><span>故事主线</span><b>{{ storyMainline }}</b></div>
            <div class="is-wide"><span>结局方向</span><b>{{ storyEnding }}</b></div>
            <div><span>集数</span><b>{{ episodeRows.length }} 集</b></div>
            <div><span>单集时长</span><b>{{ project?.duration || '—' }}</b></div>
          </div>
        </article>
      </div>
    </div>

    <!-- 04 人物设计 -->
    <div v-else-if="step === 'cast'" class="sfc-board">
      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>人物档案</b><small>外观、服装与一致性约束</small></div>
            <span class="sfc-tag">{{ displayCharacters.length }} 人</span>
          </header>
          <div class="sfc-cast-grid">
            <button
              v-for="person in displayCharacters"
              :key="person.id"
              type="button"
              class="sfc-cast"
              @click="emit('cast', String(person.id))"
            >
              <header><b>{{ person.name }}</b><span class="pill">{{ person.status }}</span></header>
              <p>{{ person.age }} 岁 · {{ person.look }}</p>
              <small>{{ person.costume }} · {{ person.version }}</small>
              <footer><span>{{ person.reuse }}</span><span>{{ person.refs }} 张参考</span></footer>
            </button>
          </div>
          <p v-if="!displayCharacters.length" class="sfc-empty">还没有人物档案，先在素材设定中建立角色。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>人物关系与动机</b><small>从本集台词与出场推断</small></div></header>
          <div class="sfc-cast-notes">
            <div v-for="person in displayCharacters.slice(0, 4)" :key="person.id">
              <b>{{ person.name }}</b>
              <p>外观约束：{{ person.forbid }}</p>
              <small>出现在 {{ person.reuse || '待排期' }}</small>
            </div>
          </div>
        </article>
      </div>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>本集出场人物</b><small>第 {{ ep }} 集镜头中出现的角色</small></div>
          <span class="sfc-tag">{{ epCast.length }} 人</span>
        </header>
        <div class="sfc-chips">
          <span v-for="name in epCast" :key="name" class="sfc-chip">{{ name }}</span>
          <span v-if="!epCast.length" class="sfc-empty">本集镜头还没有标注出场人物。</span>
        </div>
      </article>
    </div>

    <!-- 05 剧情设计 -->
    <div v-else-if="step === 'plot'" class="sfc-board">
      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>第 {{ ep }} 集场次结构</b><small>按场次顺序排布，标出每场的关键动作</small></div>
            <span class="sfc-tag">{{ epScenes.length }} 场</span>
          </header>
          <ol class="sfc-beats">
            <li v-for="(scene, index) in epScenes" :key="scene.no">
              <span class="sfc-beat-no">{{ String(index + 1).padStart(2, '0') }}</span>
              <div>
                <b>第 {{ scene.no }} 场 · {{ scene.slug }}</b>
                <p>{{ scene.keyAction }}</p>
                <p v-if="scene.turn" class="sfc-turn">转折：{{ scene.turn }}</p>
                <small>{{ scene.shots.length }} 镜 · {{ scene.seconds }} 秒</small>
              </div>
            </li>
          </ol>
          <p v-if="!epScenes.length" class="sfc-empty">本集还没有场次数据。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>悬念与转折</b><small>从场次收尾和台词里提取</small></div></header>
          <div class="sfc-turns">
            <div v-for="(scene, index) in epScenes" :key="scene.no">
              <span>{{ String(index + 1).padStart(2, '0') }}</span>
              <div><b>{{ scene.ending || scene.slug }}</b><small>{{ scene.chars.length ? scene.chars.join('、') : '无人物' }}</small></div>
            </div>
            <p v-if="!epScenes.length" class="sfc-empty">暂无悬念信息。</p>
          </div>
        </article>
      </div>
    </div>

    <!-- 06 剧情状态 -->
    <div v-else-if="step === 'state'" class="sfc-board">
      <div class="sfc-kpis">
        <article class="sfc-kpi"><small>分集状态</small><b>{{ states.length }}<em>条</em></b><span>覆盖 {{ coveredEpisodes }} 集</span></article>
        <article class="sfc-kpi"><small>已锁定剧本</small><b>{{ lockedEpisodes }}<em>集</em></b><span>下游可开始生产</span></article>
        <article class="sfc-kpi"><small>已通过质检</small><b>{{ qcEpisodes }}<em>集</em></b><span>等待终审或交付</span></article>
        <article class="sfc-kpi"><small>受阻</small><b>{{ blockedEpisodes }}<em>集</em></b><span>需先处理阻断</span></article>
      </div>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>集次连续性台账</b><small>每条状态对应具体集，剧情节点的前后依赖在这里核对</small></div>
          <span class="sfc-tag">第 {{ ep }} 集高亮</span>
        </header>
        <div class="sfc-table-wrap">
          <table class="sfc-table">
            <thead><tr><th>集</th><th>当前节点</th><th>状态</th><th>剧本</th><th>资产</th><th>时间线</th><th>质检</th><th>更新</th></tr></thead>
            <tbody>
              <tr v-for="row in states" :key="row.id" :class="{ 'is-on': Number(row.ep) === ep }">
                <td>{{ row.ep }}</td>
                <td>{{ row.currentStep || '—' }}</td>
                <td>{{ row.status || '—' }}</td>
                <td>{{ row.scriptLocked ? '已锁' : '未锁' }}</td>
                <td>{{ row.assetsLocked ? '已锁' : '未锁' }}</td>
                <td>{{ row.timelineLocked ? '已锁' : '未锁' }}</td>
                <td>{{ row.qcPassed ? '通过' : '未通过' }}</td>
                <td class="is-muted">{{ row.updated || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="!states.length" class="sfc-empty">还没有分集状态，推进生产后由系统写入。</p>
        </div>
      </article>
    </div>

    <!-- 07 分集规划 -->
    <div v-else-if="step === 'episode'" class="sfc-board">
      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>全剧分集规划</b><small>点任意一集切换当前集，并直接进入该集剧本</small></div>
          <span class="sfc-tag">{{ displayEpisodes.length }} 集</span>
        </header>
        <div class="sfc-ep-grid">
          <button
            v-for="row in displayEpisodes"
            :key="row.no"
            type="button"
            class="sfc-ep-card"
            :class="{ 'is-on': Number(row.no) === ep }"
            @click="pickEpisode(Number(row.no))"
          >
            <span class="sfc-ep-no">{{ String(row.no).padStart(2, '0') }}</span>
            <b>{{ row.title || '未命名' }}</b>
            <small>{{ row.scenes }} 场 · {{ row.shots }} 镜</small>
            <span class="sfc-ep-status">{{ row.status || '待规划' }}</span>
          </button>
        </div>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>第 {{ ep }} 集目标</b><small>本集标题、场次与镜头体量</small></div></header>
          <div class="sfc-facts">
            <div><span>标题</span><b>{{ activeEpisode?.title || '未命名' }}</b></div>
            <div><span>场次</span><b>{{ activeEpisode?.scenes ?? epScenes.length }} 场</b></div>
            <div><span>镜头</span><b>{{ activeEpisode?.shots ?? shots.length }} 镜</b></div>
            <div><span>时长</span><b>{{ activeEpisode?.duration || `${episodeSeconds} 秒` }}</b></div>
            <div v-if="content[`episode.${ep}`]?.goal" class="is-wide"><span>本集目标</span><b>{{ content[`episode.${ep}`].goal }}</b></div>
            <div v-if="content[`episode.${ep}`]?.hook" class="is-wide"><span>结尾钩子</span><b>{{ content[`episode.${ep}`].hook }}</b></div>
          </div>
        </article>
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>本集落点</b><small>场次收尾与当前状态</small></div></header>
          <div class="sfc-facts">
            <div class="is-wide"><span>场次收尾</span><b>{{ epScenes.at(-1)?.ending || '待补充' }}</b></div>
            <div><span>生产节点</span><b>{{ episodeState?.currentStep || '—' }}</b></div>
            <div><span>状态</span><b>{{ episodeState?.status || activeEpisode?.status || '—' }}</b></div>
          </div>
        </article>
      </div>
    </div>

    <!-- 08 分集剧本 -->
    <div v-else-if="step === 'script'" class="sfc-board is-script">
      <div class="sfc-tabs" role="tablist" aria-label="剧本编辑视图">
        <button :class="{ 'is-on': scriptTab === 'scenes' }" type="button" @click="scriptTab = 'scenes'">分场正文</button>
        <button :class="{ 'is-on': scriptTab === 'lines' }" type="button" @click="scriptTab = 'lines'">台词校对</button>
        <button :class="{ 'is-on': scriptTab === 'version' }" type="button" @click="scriptTab = 'version'">版本与锁稿</button>
      </div>

      <ScriptCanvas
        :shots="shots"
        :script="script"
        :ep="ep"
        :selected-id="selectedId"
        :step="scriptTab"
        @select="emit('select-shot', $event)"
        @update="emit('update', $event)"
      />
    </div>

    <!-- 09 剧本审核 -->
    <div v-else-if="step === 'review'" class="sfc-board">
      <div class="sfc-kpis">
        <article class="sfc-kpi"><small>审核记录</small><b>{{ reviews.length }}<em>条</em></b><span>剧本与分集节点</span></article>
        <article class="sfc-kpi"><small>通过</small><b>{{ passedReviews }}<em>条</em></b><span>含正式版本锁定</span></article>
        <article class="sfc-kpi"><small>单集已审</small><b>{{ reviewedEpisodes }}<em>集</em></b><span>覆盖 {{ episodeRows.length }} 集体量</span></article>
        <article class="sfc-kpi"><small>待审集</small><b>{{ Math.max(0, episodeRows.length - reviewedEpisodes) }}<em>集</em></b><span>按分集剧本推进</span></article>
      </div>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>审核结论</b><small>项目内的剧本审核节点与后续动作</small></div>
          <span class="sfc-tag">{{ script?.version || '—' }}</span>
        </header>
        <div v-if="reviews.length" class="sfc-review-list">
          <div v-for="review in reviews" :key="review.id" class="sfc-review">
            <div class="sfc-review-main">
              <b>{{ review.node }}</b>
              <p>{{ review.note }}</p>
              <small>{{ review.auditor }} · {{ review.at }} · {{ review.object }}</small>
            </div>
            <div class="sfc-review-side">
              <span class="pill" :class="review.result === '通过' ? 'ok' : 'warn'">{{ review.result }}</span>
              <span class="sfc-tag">{{ review.version }}</span>
            </div>
          </div>
        </div>
        <p v-else class="sfc-empty">还没有审核记录，先完成本集剧本再发起审核。</p>
      </article>

      <article class="sfc-card is-quiet">
        <header class="sfc-card-head"><div><b>审核前自检</b><small>只列与本项目数据相符的检查项</small></div></header>
        <ul class="sfc-checks">
          <li v-for="check in reviewChecks" :key="check.label" :class="{ 'is-ok': check.ok }">
            <span class="sfc-check-dot" aria-hidden="true" />
            <b>{{ check.label }}</b>
            <small>{{ check.note }}</small>
          </li>
        </ul>
      </article>
    </div>

    <!-- 10 剧本定稿 -->
    <div v-else class="sfc-board">
      <article class="sfc-card is-focus">
        <header class="sfc-card-head">
          <div><b>{{ script?.version || '未建立版本' }} · {{ script?.status || '草稿' }}</b><small>{{ script?.note || '当前还没有正式剧本版本。' }}</small></div>
          <span class="sfc-badge">{{ script?.locked ? '已锁定' : '未锁定' }}</span>
        </header>
        <div class="sfc-facts is-four">
          <div><span>集数</span><b>{{ script?.episodes ?? episodeRows.length }} 集</b></div>
          <div><span>场次</span><b>{{ script?.scenes ?? '—' }} 场</b></div>
          <div><span>镜头</span><b>{{ script?.shots ?? '—' }} 镜</b></div>
          <div><span>台词</span><b>{{ script?.lines ?? '—' }} 句</b></div>
          <div><span>定稿人</span><b>{{ script?.by || '—' }}</b></div>
          <div><span>定稿时间</span><b>{{ script?.at || '—' }}</b></div>
          <div><span>下游基准</span><b>{{ script?.locked ? '已作为唯一基准' : '尚未锁定' }}</b></div>
          <div><span>交接状态</span><b>{{ deliveryCount ? '已有交付记录' : '待交接' }}</b></div>
        </div>
        <footer class="sfc-card-foot">
          <span>定稿后剧本只读；需要改稿先恢复历史版本，再重新走审核。</span>
          <button type="button" class="sfc-link" @click="emit('demo', '版本管理')">查看版本管理 →</button>
        </footer>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>定稿门禁</b><small>通过后正式交接给素材、分镜与视频阶段</small></div></header>
          <ul class="sfc-checks">
            <li v-for="gate in finalGates" :key="gate.label" :class="{ 'is-ok': gate.ok }">
              <span class="sfc-check-dot" aria-hidden="true" />
              <b>{{ gate.label }}</b>
              <small>{{ gate.note }}</small>
            </li>
          </ul>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>下游交接</b><small>下游阶段按锁定版本拆解，不重复录入口径</small></div></header>
          <div class="sfc-handoff">
            <div><b>素材设定</b><small>{{ characters.length }} 个人物 · {{ epCast.length }} 人本集出场</small></div>
            <div><b>分镜设计</b><small>按 {{ script?.scenes ?? epScenes.length }} 场拆解镜头</small></div>
            <div><b>视频生成</b><small>按锁定剧本与参考图生成</small></div>
          </div>
          <footer class="sfc-card-foot">
            <span>{{ script?.locked ? '正式版本已锁定，下游可直接引用。' : '剧本未锁定，下游不应开工。' }}</span>
            <button type="button" class="sfc-mini" @click="emit('demo', '交接单')">生成交接单</button>
          </footer>
        </article>
      </div>
    </div>

    <CreationEditor
      :open="editorOpen"
      :mode="editorMode"
      :step="editorStep || step"
      :project="project"
      :briefs="briefs"
      :chosen-plan="chosenPlan"
      :characters="characters"
      :scenes="epScenes"
      :active-episode="activeEpisode"
      :ep="ep"
      :content="content"
      :story-mainline="storyMainline"
      :story-ending="storyEnding"
      :start-cast-id="startCastId"
      @close="editorOpen = false"
      @apply="applyContent"
    />
  </section>
</template>

<script setup lang="ts">
/** 剧本阶段中央工作区：十个步骤共用同一份项目数据，只切换视图，不跳独立页面。 */
import { computed, nextTick, ref, watch } from 'vue'
import type { Row } from '../../../../mock/db'
import AppIcon from '../../../../components/ds/AppIcon.vue'
import ScriptCanvas from './ScriptCanvas.vue'
import CreationEditor from '../components/CreationEditor.vue'
import { auditScriptFlow, type FlowAudit } from '../audit'
import {
  analyzeImport,
  buildIdeaProposal,
  buildImportedStoryPlan,
  buildStoryPlan,
  documentTextFromFile,
  type EntryAnalysis,
  type EntryStoryPlan,
  type EntrySubmitPayload,
  type IdeaProposal,
} from '../entry'
import {
  creationEntries,
  creationEntryOf,
  normalizeChoiceKey,
  secondsOf,
  stageOf,
  storyCreationSteps,
  type CreationChoiceKey,
} from '../helpers'

const props = defineProps<{
  step: string
  entry: string
  entryChoice: string
  project?: Row
  saving?: boolean
  content: Record<string, Record<string, string>>
  startCastId?: string
  script?: Row
  shots: Row[]
  ep: number
  selectedId: string
  episodeRows: Row[]
  states: Row[]
  reviews: Row[]
  characters: Row[]
  locations: Row[]
  creativePlans: Row[]
  briefs: Row[]
  timeline?: Row
  deliveryCount: number
  audit?: FlowAudit
}>()

const emit = defineEmits<{
  (event: 'select', key: string): void
  (event: 'entry', key: string): void
  (event: 'entry-choice', key: string): void
  (event: 'entry-submit', payload: EntrySubmitPayload): void
  (event: 'start', key: string): void
  (event: 'apply', payload: { scope: string; id?: string; source: 'manual' | 'ai'; values: Record<string, string> }): void
  (event: 'review'): void
  (event: 'episode', ep: number): void
  (event: 'cast', id: string): void
  (event: 'select-shot', id: string): void
  (event: 'update', payload: { id: string; field: 'desc' | 'line'; value: string }): void
  (event: 'demo', label: string): void
}>()

const scriptTab = ref<'scenes' | 'lines' | 'version'>('scenes')

const VIEWS: Record<string, { title: string; desc: string }> = {
  task: { title: '剧本创作 · 创作入口', desc: '先看当前进度、本集要做什么和需要先处理的问题，再沿创作主线推进。' },
  idea: { title: '剧本创作 · 故事构思', desc: '沉淀创作起点、题材定位与创意方向，选中方案后作为故事方案基准。' },
  story: { title: '剧本创作 · 故事方案', desc: '把背景、主线、核心矛盾与结局写成可指导全剧的标准化方案。' },
  cast: { title: '剧本创作 · 人物设计', desc: '人物档案、外观约束与出场关系集中管理，保证前后集行为与造型一致。' },
  plot: { title: '剧本创作 · 剧情设计', desc: '按场次结构梳理事件、悬念与转折，明确每场在整集里的作用。' },
  state: { title: '剧本创作 · 剧情状态', desc: '按集核对剧本、资产、时间线与质检状态，提前发现连续性断点。' },
  episode: { title: '剧本创作 · 分集规划', desc: '逐集确认标题、体量与状态，点任意一集可切换当前集并进入剧本。' },
  script: { title: '剧本创作 · 分集剧本', desc: '按集 → 场次 → 镜头 → 台词组织正文，改动进入保存队列；右侧助手给建议。' },
  review: { title: '剧本创作 · 剧本审核', desc: '汇总剧本审核节点与单集覆盖，审核前先按项目数据自检。' },
  deliver: { title: '剧本创作 · 剧本定稿', desc: '锁定正式版本、确认定稿门禁，再把同一口径交接给下游四个阶段。' },
}

const view = computed(() => VIEWS[props.step] ?? VIEWS.task)
const storyTabs = stageOf('script').steps.filter((item) => storyCreationSteps.includes(item.key))
const storyGroupActive = computed(() => storyCreationSteps.includes(props.step))
const activeStoryTab = computed(() => storyTabs.find((item) => item.key === props.step) ?? storyTabs[0])
const pageTitle = computed(() => (storyGroupActive.value ? '故事创作' : view.value.title))
const pageDesc = computed(() =>
  storyGroupActive.value ? `${activeStoryTab.value.label}：${view.value.desc}` : view.value.desc,
)
const currentEntry = computed(() => creationEntryOf(props.entry))
const chosenPlanStrict = computed(() => props.creativePlans.find((row) => row.chosen))
const ideaDirections = computed(() => props.creativePlans.slice(0, 3))
const activeDirection = computed(() => {
  const picked = ideaDirections.value.find((row) => String(row.id) === selectedDirectionId.value)
  return picked ?? chosenPlanStrict.value ?? ideaDirections.value[0]
})
const ideaStoryPlan = computed<EntryStoryPlan | null>(() =>
  ideaProposal.value ? buildStoryPlan(ideaProposal.value, activeDirection.value) : null,
)
const importStoryPlan = computed<EntryStoryPlan | null>(() =>
  analysisResult.value ? buildImportedStoryPlan(analysisResult.value, fileName.value || '粘贴内容') : null,
)
const importTypeLabel = computed(() => {
  if (!analysisResult.value) return ''
  if (analysisResult.value.target === 'script') return '结构化剧本'
  return analysisResult.value.target === 'episode' ? '分集框架' : '故事内容'
})

/** 入口的二级方式：切换入口或父级记录变化时同步，表单只保留当前方式的内容。 */
const choiceKey = ref<CreationChoiceKey>(normalizeChoiceKey(creationEntryOf(props.entry).key, props.entryChoice))
const activeChoice = computed(() => currentEntry.value.choices.find((item) => item.key === choiceKey.value) ?? currentEntry.value.choices[0])
const textInput = ref('')
const fileName = ref('')
const fileSize = ref(0)
const busy = ref(false)
const entryError = ref('')
const ideaProposal = ref<IdeaProposal | null>(null)
const ideaPhase = ref<'proposal' | 'directions' | 'plan'>('proposal')
const selectedDirectionId = ref('')
const analysisResult = ref<EntryAnalysis | null>(null)
const importPhase = ref<'analysis' | 'confirm' | 'plan'>('analysis')
const importPlan = ref<EntryStoryPlan | null>(null)
const fileInput = ref<HTMLInputElement>()
const resultRef = ref<HTMLElement>()
const directionRef = ref<HTMLElement>()
const planRef = ref<HTMLElement>()

/** 新阶段插在结果下方，滚动到当前阶段，避免用户误以为没有下一步。 */
function revealStage(kind: 'direction' | 'plan') {
  void nextTick(() => {
    window.setTimeout(() => {
      const target = kind === 'direction' ? directionRef.value : planRef.value
      target?.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }, 80)
  })
}

watch(
  () => [props.entry, props.entryChoice] as const,
  ([entry, choice]) => {
    const next = normalizeChoiceKey(creationEntryOf(entry).key, choice)
    if (next === choiceKey.value) return
    choiceKey.value = next
    resetResult()
    textInput.value = ''
    fileName.value = ''
    fileSize.value = 0
  },
)

function resetResult() {
  ideaProposal.value = null
  ideaPhase.value = 'proposal'
  selectedDirectionId.value = ''
  analysisResult.value = null
  importPhase.value = 'analysis'
  importPlan.value = null
  entryError.value = ''
}

function chooseEntry(key: string) {
  emit('entry', key)
  resetResult()
}

function chooseChoice(key: CreationChoiceKey) {
  choiceKey.value = key
  emit('entry-choice', key)
  resetResult()
  textInput.value = ''
  fileName.value = ''
  fileSize.value = 0
}

function pickFile() {
  fileInput.value?.click()
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  await loadFile(file)
  input.value = ''
}

async function onDrop(event: DragEvent) {
  const file = event.dataTransfer?.files?.[0]
  if (!file) return
  await loadFile(file)
}

/** 读取正文后立即给出字数和格式提示，分析仍由用户显式触发，便于先核对内容。 */
async function loadFile(file: File) {
  resetResult()
  entryError.value = ''
  if (file.size > 20 * 1024 * 1024) {
    entryError.value = '文件超过 20 MB，请拆分后再上传。'
    return
  }
  busy.value = true
  fileName.value = file.name
  fileSize.value = file.size
  try {
    const text = await documentTextFromFile(file)
    textInput.value = text.trim().slice(0, 120000)
    if (!textInput.value) entryError.value = '文件里没有读到正文，可以改用粘贴内容。'
  } catch (err) {
    entryError.value = err instanceof Error ? `正文读取失败：${err.message}` : '正文读取失败，请改用粘贴内容。'
  } finally {
    busy.value = false
  }
}

const fileSizeText = computed(() => {
  if (!fileSize.value) return ''
  return fileSize.value >= 1024 * 1024
    ? `${(fileSize.value / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(fileSize.value / 1024))} KB`
})

function makeIdea() {
  if (!textInput.value.trim()) return
  entryError.value = ''
  proposeIdea()
}

/** 创意入口先本地形成同一个方案结构，再交给页面写入简报与三套方向。 */
function proposeIdea() {
  const preference = choiceKey.value === 'preference'
  ideaProposal.value = buildIdeaProposal(textInput.value, preference)
  ideaPhase.value = 'proposal'
  selectedDirectionId.value = ''
  analysisResult.value = null
}

function submitIdea() {
  if (!ideaProposal.value) return
  emit('entry-submit', {
    action: 'generate-directions',
    entry: 'idea',
    choice: choiceKey.value,
    text: textInput.value.trim(),
    proposal: ideaProposal.value,
  })
  ideaPhase.value = 'directions'
  revealStage('direction')
}

function selectDirection(row: Row) {
  selectedDirectionId.value = String(row.id)
  emit('entry-submit', {
    action: 'select-direction',
    entry: 'idea',
    choice: choiceKey.value,
    text: textInput.value.trim(),
    proposal: ideaProposal.value ?? undefined,
    planId: String(row.id),
  })
  ideaPhase.value = 'plan'
  revealStage('plan')
}

function applyIdea() {
  if (!ideaProposal.value || !ideaStoryPlan.value) return
  emit('entry-submit', {
    action: 'apply-idea',
    entry: 'idea',
    choice: choiceKey.value,
    text: textInput.value.trim(),
    proposal: ideaProposal.value,
    planId: String(activeDirection.value?.id ?? ''),
    storyPlan: ideaStoryPlan.value,
  })
}

function editIdea() {
  ideaProposal.value = null
  ideaPhase.value = 'proposal'
  selectedDirectionId.value = ''
}

function editImport() {
  analysisResult.value = null
  importPhase.value = 'analysis'
  importPlan.value = null
}

function confirmImport() {
  if (!analysisResult.value) return
  importPlan.value = importStoryPlan.value
  importPhase.value = 'plan'
  revealStage('plan')
}

function analyzeContent() {
  const text = textInput.value.trim()
  if (!text) return
  busy.value = true
  entryError.value = ''
  ideaProposal.value = null
  importPhase.value = 'confirm'
  importPlan.value = null
  window.setTimeout(() => {
    analysisResult.value = analyzeImport(text, choiceKey.value === 'script' ? 'script' : 'story')
    busy.value = false
    void nextTick(() => resultRef.value?.scrollIntoView({ block: 'center', behavior: 'smooth' }))
  }, 450)
}

function submitImport() {
  if (!analysisResult.value) return
  emit('entry-submit', {
    action: 'apply-import',
    entry: 'import',
    choice: choiceKey.value,
    text: textInput.value.trim(),
    fileName: fileName.value,
    fileSize: fileSize.value,
    analysis: analysisResult.value,
    storyPlan: importPlan.value ?? importStoryPlan.value ?? undefined,
  })
}

/** 故事创作二级页签的状态同样取统一审计，避免页签与引导各算一套。 */
function storyTabState(key: string): string {
  const item = audit.value.items.find((row) => row.key === key)
  if (!item) return '待开始'
  if (item.state === 'done') return '已成稿'
  return item.state === 'partial' ? '待完善' : '待开始'
}

/** 入口流程完成度直接取项目数据，避免入口自己维护第二套进度。 */
function flowDone(key: string): boolean {
  switch (key) {
    case 'brief':
      return props.briefs.length > 0 || Boolean(ideaProposal.value)
    case 'directions':
      return props.creativePlans.length > 0 || Boolean(ideaProposal.value)
    case 'chosen':
      return Boolean(chosenPlanStrict.value)
    case 'imported':
      return Boolean(textInput.value.trim() || props.content.import?.summary)
    case 'analyzed':
      return Boolean(analysisResult.value || props.content.import?.score)
    case 'routed':
      return Boolean(props.content.import?.target)
    case 'cast':
      return props.characters.length > 0
    case 'plot':
      return props.shots.length > 0
    case 'episodes':
      return props.episodeRows.length > 0
    case 'script':
      return Boolean(props.script)
    case 'review':
      return props.reviews.length > 0
    case 'scriptReady':
      return String(props.script?.status ?? '').includes('通过') || props.script?.locked === true
    default:
      return false
  }
}

const currentFlowIndex = computed(() => currentEntry.value.flow.findIndex((item) => !flowDone(item.doneKey)))
const flowTarget = computed(() => currentEntry.value.flow.find((item) => !flowDone(item.doneKey)) ?? currentEntry.value.flow[0])
const flowCta = computed(() => (currentFlowIndex.value === -1 ? '查看启动流程' : `从「${flowTarget.value.label}」开始`))
const flowSummary = computed(() =>
  currentFlowIndex.value === -1
    ? audit.value.next
      ? `启动流程已就绪；内容还有 ${audit.value.items.filter((row) => row.state !== 'done').length} 项待补，下一步：${audit.value.next.label}。`
      : '当前方式所需内容均已具备，可进入审核或定稿。'
    : `共 ${currentEntry.value.flow.length} 步，已完成 ${currentEntry.value.flow.filter((item) => flowDone(item.doneKey)).length} 步；点击任一步可进入对应工作区。`,
)

/** 导入入口的第三步按分析结果落到匹配工作区，其余步骤用固定目标。 */
function resolveFlowTarget(target: string): string {
  if (target !== 'auto') return target
  return analysisResult.value?.target || props.content.import?.target || 'story'
}

function startEntryFlow() {
  const target = flowTarget.value
  if (target) emit('start', resolveFlowTarget(target.target))
}

/** 手动编辑与智能生成共用同一个右侧面板。 */
const editorOpen = ref(false)
const editorMode = ref<'manual' | 'ai'>('manual')
const editorStep = ref('')
const editableSteps = ['idea', 'story', 'cast', 'plot', 'episode']

function openEditor(mode: 'manual' | 'ai', target = props.step) {
  editorStep.value = target
  editorMode.value = mode
  editorOpen.value = true
}

/** 引导面板：能直接编辑的步骤打开智能补齐，其余跳到对应工作区。 */
function fixAudit(target: string) {
  if (editableSteps.includes(target)) {
    openEditor('ai', target)
    return
  }
  emit('select', target)
}

function applyContent(payload: { scope: string; id?: string; source: 'manual' | 'ai'; values: Record<string, string> }) {
  editorOpen.value = false
  emit('apply', payload)
}

const activeEpisode = computed(() => displayEpisodes.value.find((row) => Number(row.no) === props.ep))
const episodeState = computed(() => props.states.find((row) => Number(row.ep) === props.ep))
const chosenPlan = computed(() => props.creativePlans.find((row) => row.chosen) ?? props.creativePlans[0])
const ideaValues = computed(() => props.content.idea ?? {})
const storyValues = computed(() => props.content.story ?? {})
const displayCharacters = computed(() =>
  props.characters.map((row) => ({ ...row, ...(props.content[`cast.${row.id}`] ?? {}) })),
)
const displayEpisodes = computed(() =>
  props.episodeRows.map((row) => ({ ...row, ...(props.content[`episode.${row.no}`] ?? {}) })),
)
const storyBackground = computed(() => storyValues.value.background || String(props.briefs[0]?.note ?? '尚未写定故事背景。'))
const storyConflict = computed(() => storyValues.value.conflict || String(chosenPlan.value?.risk ?? '待补充核心矛盾。'))

const epScenes = computed(() => {
  const groups = new Map<string, Row[]>()
  for (const shot of props.shots) {
    const key = String(shot.scene ?? '01')
    groups.set(key, [...(groups.get(key) ?? []), shot])
  }
  return [...groups.entries()]
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([no, list]) => {
      const patch = props.content[`plot.${no}`] ?? {}
      return {
        no,
        shots: list,
        slug: list[0]?.desc ? String(list[0].desc).split('，')[0] : `第 ${no} 场`,
        keyAction: patch.keyAction || String(list[0]?.desc ?? '—'),
        turn: patch.turn || '',
        ending: patch.ending || String(list.at(-1)?.line ?? ''),
        chars: [...new Set(list.map((shot) => String(shot.chars ?? '')).filter(Boolean))],
        seconds: list.reduce((total, shot) => total + secondsOf(shot.duration), 0),
      }
    })
})

const lineCount = computed(() => props.shots.filter((shot) => String(shot.line ?? '').trim()).length)
const episodeSeconds = computed(() => epScenes.value.reduce((total, scene) => total + scene.seconds, 0))
const epCast = computed(() => [...new Set(props.shots.flatMap((shot) => String(shot.chars ?? '').split('、')).filter(Boolean))])

const audit = computed<FlowAudit>(() =>
  props.audit ??
  auditScriptFlow({
    project: props.project,
    briefs: props.briefs,
    creativePlans: props.creativePlans,
    characters: props.characters,
    episodeRows: props.episodeRows,
    states: props.states,
    reviews: props.reviews,
    script: props.script,
    deliveryCount: props.deliveryCount,
    content: props.content,
    ep: props.ep,
  }),
)
const visibleAudit = computed(() => audit.value.items.filter((row) => row.state !== 'done').slice(0, 4))

const taskKpis = computed(() => [
  { label: '剧本体量', value: props.script?.episodes ?? props.episodeRows.length, unit: '集', note: `${props.script?.scenes ?? '—'} 场 · ${props.script?.shots ?? '—'} 镜` },
  { label: '本集场次', value: epScenes.value.length, unit: '场', note: `${props.shots.length} 镜 · ${episodeSeconds.value} 秒` },
  { label: '全剧台词', value: props.script?.lines ?? '—', unit: '句', note: `本集 ${lineCount.value} 句已写` },
  { label: '审核记录', value: props.reviews.length, unit: '条', note: `${props.script?.version ?? '—'} · ${props.script?.status ?? '草稿'}` },
])

const pending = computed(() => {
  const list: Array<{ key: string; title: string; note: string; level: '高' | '中' | '低'; step: string }> = []
  if (!props.script) list.push({ key: 'script', title: '还没有剧本版本', note: '先在分集剧本建立正文，再进入审核。', level: '高', step: 'script' })
  if (props.characters.length === 0) list.push({ key: 'cast', title: '人物档案缺失', note: '没有人物档案，后续分镜与生成无法锁定外观。', level: '高', step: 'cast' })
  if (props.reviews.length === 0) list.push({ key: 'review', title: '尚未发起剧本审核', note: '正式版本需要审核通过后才能作为下游基准。', level: '中', step: 'review' })
  if (epScenes.value.length === 0) list.push({ key: 'plot', title: `第 ${props.ep} 集没有场次正文`, note: '本集镜头未建立，先补场次与动作。', level: '中', step: 'plot' })
  return list.slice(0, 3)
})

const storyMainline = computed(() => {
  if (storyValues.value.mainline) return storyValues.value.mainline
  const groups = new Set(displayEpisodes.value.slice(0, 8).map((row) => String(row.title ?? '')).filter(Boolean))
  return groups.size ? `前八集依次铺开：${[...groups].join('、')}；后续按分集规划推进。` : '尚未建立分集主线。'
})

const storyEnding = computed(() => {
  if (storyValues.value.ending) return storyValues.value.ending
  const last = displayEpisodes.value.at(-1)
  return last ? `第 ${last.no} 集《${last.title}》收束全剧，回扣开场钩子。` : '尚未确定结局集。'
})

const coveredEpisodes = computed(() => new Set(props.states.map((row) => Number(row.ep))).size)
const lockedEpisodes = computed(() => props.states.filter((row) => row.scriptLocked).length)
const qcEpisodes = computed(() => props.states.filter((row) => row.qcPassed).length)
const blockedEpisodes = computed(() => props.states.filter((row) => row.blocked).length)

const passedReviews = computed(() => props.reviews.filter((row) => row.result === '通过').length)
const reviewedEpisodes = computed(() => new Set(props.reviews.filter((row) => row.positions).flatMap((row) => {
  const matches = String(row.positions).matchAll(/E(\d{2})/g)
  return [...matches].map((match) => Number(match[1]))
})).size)

const reviewChecks = computed(() => [
  { label: '正式版本已锁定', ok: props.script?.locked === true, note: props.script?.locked ? `${props.script.version} 已作为下游唯一基准` : '未锁定，下游不应开工' },
  { label: '人物档案完整', ok: props.characters.length >= 2, note: `当前 ${props.characters.length} 人已建档` },
  { label: '本集场次与台词齐备', ok: epScenes.value.length > 0 && lineCount.value > 0, note: `${epScenes.value.length} 场 · ${lineCount.value} 句台词` },
  { label: '审核记录可追溯', ok: props.reviews.length > 0, note: `${props.reviews.length} 条审核记录` },
])

const finalGates = computed(() => [
  { label: '正式剧本版本', ok: Boolean(props.script), note: props.script?.id ?? '未建立' },
  { label: '剧本审核通过', ok: String(props.script?.status ?? '').includes('通过'), note: props.script?.status ?? '待审核' },
  { label: '锁定为下游基准', ok: props.script?.locked === true, note: props.script?.locked ? '已锁定' : '未锁定' },
  { label: '全剧分集覆盖', ok: props.episodeRows.length >= Number(props.script?.episodes ?? 0), note: `${props.episodeRows.length}/${props.script?.episodes ?? props.episodeRows.length} 集已登记` },
])

function pickEpisode(no: number) {
  emit('episode', no)
  emit('select', 'script')
}
</script>

<style scoped>
.script-flow-canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.sfc-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.sfc-head-main { min-width: 0; }
.sfc-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.sfc-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.sfc-story-tabs { display: flex; align-items: center; gap: 5px; min-width: 0; padding: 5px 7px; overflow-x: auto; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-story-label { flex: none; padding: 0 6px; font-size: 9.5px; color: var(--ds-text-disabled); white-space: nowrap; }
.sfc-story-tabs button { display: flex; align-items: baseline; gap: 5px; flex: none; padding: 5px 9px; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: var(--radius-s); }
.sfc-story-tabs button:hover { background: var(--ds-surface-1); border-color: var(--ds-border); }
.sfc-story-tabs button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-story-tabs b { font-size: 11px; font-weight: 600; color: var(--ds-text-secondary); }
.sfc-story-tabs button.is-on b { color: var(--ds-interactive); }
.sfc-story-tabs small { font-size: 8.5px; color: var(--ds-text-disabled); }
.sfc-meta { display: flex; align-items: center; gap: var(--space-1); flex-wrap: wrap; }
.sfc-head-tools { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
.sfc-actions { display: flex; align-items: center; gap: 6px; }
.sfc-action { height: 28px; padding: 0 10px; font-size: 11px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-action:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sfc-action.is-primary { color: #fff; background: var(--ds-interactive); border-color: var(--ds-interactive); }
.sfc-hint { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-board { display: flex; flex-direction: column; gap: var(--space-2); flex: 1; min-height: 0; }
.sfc-board.is-script { gap: 8px; }
.sfc-guide { gap: 10px; }
.sfc-guide-top { display: grid; grid-template-columns: minmax(120px, 0.8fr) minmax(0, 1.2fr) auto; align-items: center; gap: 12px; }
.sfc-guide-score { display: grid; gap: 4px; }
.sfc-guide-score b { font-size: 26px; line-height: 1; color: var(--ds-text-primary); }
.sfc-guide-score b em { font-size: 11px; font-style: normal; color: var(--ds-text-muted); }
.sfc-guide-score small { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-guide-bar { display: block; height: 4px; overflow: hidden; background: var(--ds-surface-2); border-radius: 999px; }
.sfc-guide-bar i { display: block; height: 100%; background: linear-gradient(90deg, var(--ds-interactive), var(--ds-warning)); border-radius: inherit; }
.sfc-guide-next { display: grid; gap: 2px; min-width: 0; padding-left: 12px; border-left: 1px solid var(--ds-border); }
.sfc-guide-next small { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-guide-next b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-guide-next p { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-guide-actions { display: flex; flex-direction: column; gap: 5px; }
.sfc-guide-list { list-style: none; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; margin: 0; padding: 0; }
.sfc-guide-list li { min-width: 0; }
.sfc-guide-list button { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 8px; width: 100%; padding: 7px 9px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-guide-list button:hover { border-color: var(--ds-border-strong); }
.sfc-guide-name { font-size: 11px; color: var(--ds-text-primary); }
.sfc-guide-list small { grid-column: 1; font-size: 9.5px; color: var(--ds-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-guide-list em { grid-column: 2; grid-row: 1 / span 2; align-self: center; font-size: 9.5px; font-style: normal; color: var(--ds-text-disabled); }
.sfc-entry-panel { gap: 9px; background: linear-gradient(180deg, var(--ds-surface-1), var(--ds-surface-2)); }
.sfc-entry-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.sfc-entry-item { display: flex; align-items: center; gap: 8px; min-width: 0; padding: 8px 9px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-entry-item:hover { border-color: var(--ds-border-strong); }
.sfc-entry-item.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-entry-icon { flex: none; display: grid; place-items: center; width: 26px; height: 26px; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-entry-item.is-on .sfc-entry-icon { color: var(--ds-interactive); border-color: var(--ds-interactive-line); }
.sfc-entry-text { display: grid; gap: 1px; min-width: 0; }
.sfc-entry-text b { font-size: 11.5px; font-weight: 580; color: var(--ds-text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-entry-text small { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-entry-item.is-on .sfc-entry-text b { color: var(--ds-text-primary); }
.sfc-entry-go { flex: none; margin-left: auto; font-size: 11px; color: var(--ds-text-disabled); }
.sfc-entry-item.is-on .sfc-entry-go { color: var(--ds-interactive); }
.sfc-entry-grid--two { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sfc-entry-choice { display: grid; gap: 6px; padding-top: 9px; border-top: 1px solid var(--ds-border); }
.sfc-choice-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sfc-choice-head b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-choice-head small { margin-left: 8px; font-size: 10px; color: var(--ds-text-muted); }
.sfc-choice-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.sfc-choice-item { display: flex; align-items: center; gap: 8px; padding: 8px 10px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-choice-item:hover { border-color: var(--ds-border-strong); }
.sfc-choice-item.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-choice-icon { flex: none; display: grid; place-items: center; width: 24px; height: 24px; color: var(--ds-text-muted); background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-choice-item.is-on .sfc-choice-icon { color: var(--ds-interactive); }
.sfc-choice-text { display: grid; gap: 1px; min-width: 0; }
.sfc-choice-text b { font-size: 11.5px; color: var(--ds-text-secondary); }
.sfc-choice-text small { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-choice-item.is-on .sfc-choice-text b { color: var(--ds-text-primary); }
.sfc-entry-input { display: grid; gap: 8px; padding: 11px 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-entry-input-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.sfc-entry-input-head b { display: block; font-size: 12px; color: var(--ds-text-primary); }
.sfc-entry-input-head small { display: block; margin-top: 2px; font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-entry-textarea { width: 100%; padding: 8px 10px; font: inherit; font-size: 11.5px; line-height: 1.6; color: var(--ds-text-primary); resize: vertical; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-entry-textarea:focus { outline: none; border-color: var(--ds-interactive-line); }
.sfc-entry-textarea.is-import { max-height: 104px; }
.sfc-entry-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.sfc-entry-actions > span { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-disabled); }
.sfc-action:disabled { opacity: .55; cursor: not-allowed; }
.sfc-upload { display: grid; place-items: center; gap: 4px; padding: 16px 12px; text-align: center; cursor: pointer; background: var(--ds-surface-2); border: 1px dashed var(--ds-border-strong); border-radius: var(--radius-s); }
.sfc-upload:hover, .sfc-upload.is-filled { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.sfc-upload.is-busy { opacity: .7; pointer-events: none; }
.sfc-upload-icon { color: var(--ds-interactive); }
.sfc-upload b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-upload small { max-width: 100%; font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-upload em { margin-top: 2px; font-size: 9.5px; font-style: normal; color: var(--ds-interactive); }
.sfc-file { display: none; }
.sfc-entry-error { margin: 0; padding: 7px 9px; font-size: 10px; color: var(--ds-danger); background: var(--ds-danger-soft); border-radius: var(--radius-s); }
.sfc-entry-result { display: grid; gap: 8px; padding: 11px 12px; background: var(--ds-surface-2); border: 1px solid var(--ds-border-strong); border-left: 3px solid var(--ds-interactive); border-radius: var(--radius-s); }
.sfc-entry-result header { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sfc-entry-result header b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-entry-result header small { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-result-badge { padding: 2px 7px; font-size: 9px; color: var(--ds-interactive); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sfc-entry-result > p { margin: 0; font-size: 11px; line-height: 1.65; color: var(--ds-text-secondary); }
.sfc-entry-result dl { display: grid; gap: 5px; margin: 0; }
.sfc-entry-result dl div { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 8px; }
.sfc-entry-result dt { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-entry-result dd { margin: 0; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-muted); }
.sfc-result-evidence { display: flex; flex-wrap: wrap; gap: 4px; margin: 0; padding: 0; list-style: none; }
.sfc-result-evidence li { padding: 3px 7px; font-size: 9.5px; color: var(--ds-text-muted); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-result-route { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 7px; border-top: 1px solid var(--ds-border); }
.sfc-result-route span { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-disabled); }
.sfc-result-actions { display: flex; flex: none; align-items: center; gap: 8px; }
.sfc-result-actions .sfc-link { padding: 0; font-size: 10px; }
.sfc-direction, .sfc-plan-preview { display: grid; gap: 8px; padding-top: 9px; border-top: 1px solid var(--ds-border); }
.sfc-direction-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.sfc-direction-head b { display: block; font-size: 12px; color: var(--ds-text-primary); }
.sfc-direction-head small { display: block; margin-top: 2px; font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-direction-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.sfc-direction-card { display: grid; gap: 4px; min-width: 0; padding: 9px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-direction-card:hover { border-color: var(--ds-border-strong); }
.sfc-direction-card.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-direction-top { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; }
.sfc-direction-top b { min-width: 0; overflow: hidden; font-size: 10.5px; color: var(--ds-text-secondary); text-overflow: ellipsis; white-space: nowrap; }
.sfc-direction-top em { flex: none; font-size: 9px; font-style: normal; color: var(--ds-interactive); }
.sfc-direction-card.is-on .sfc-direction-top b { color: var(--ds-text-primary); }
.sfc-direction-card small { font-size: 9.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-direction-meta, .sfc-direction-hook, .sfc-direction-risk { display: -webkit-box; overflow: hidden; font-size: 9px; line-height: 1.5; color: var(--ds-text-disabled); -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.sfc-direction-risk { color: var(--ds-warning); }
.sfc-plan-fields { display: grid; gap: 6px; margin: 0; }
.sfc-plan-fields div { display: grid; grid-template-columns: 78px minmax(0, 1fr); gap: 8px; }
.sfc-plan-fields dt { font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-plan-fields dd { margin: 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.sfc-structured { display: grid; gap: 7px; }
.sfc-structured-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; }
.sfc-structured-grid div { display: flex; align-items: baseline; gap: 3px; padding: 7px 9px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-structured-grid b { font-size: 16px; color: var(--ds-text-primary); }
.sfc-structured-grid span { font-size: 9px; color: var(--ds-text-disabled); }
.sfc-structured p { margin: 0; font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); }
.sfc-structured-note { color: var(--ds-interactive) !important; }
.sfc-flow { display: grid; gap: 6px; padding-top: 9px; border-top: 1px solid var(--ds-border); }
.sfc-flow-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.sfc-flow-head b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-flow-head small { font-size: 10px; color: var(--ds-text-muted); text-align: right; }
.sfc-flow-steps { list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); gap: 5px; margin: 0; padding: 0; }
.sfc-flow-steps li { min-width: 0; }
.sfc-flow-steps li button { display: flex; flex-direction: column; gap: 3px; width: 100%; height: 100%; padding: 8px 9px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-flow-steps li button:hover { border-color: var(--ds-border-strong); }
.sfc-flow-steps li.is-current button { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-flow-steps li.is-done button { border-color: color-mix(in srgb, var(--ds-success) 35%, var(--ds-border)); }
.sfc-flow-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.sfc-flow-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-flow-body { display: grid; gap: 2px; min-width: 0; }
.sfc-flow-body b { font-size: 11.5px; font-weight: 580; color: var(--ds-text-primary); }
.sfc-flow-body small { font-size: 9.5px; line-height: 1.45; color: var(--ds-text-muted); }
.sfc-flow-state { margin-top: auto; font-size: 9px; color: var(--ds-text-disabled); }
.sfc-flow-steps li.is-done .sfc-flow-state { color: var(--ds-success); }
.sfc-flow-steps li.is-current .sfc-flow-state { color: var(--ds-interactive); }
.sfc-flow-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.sfc-flow-foot span { font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-kpi { display: grid; gap: 3px; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-kpi small { font-size: 10.5px; color: var(--ds-text-disabled); }
.sfc-kpi b { font-size: 22px; font-weight: 620; color: var(--ds-text-primary); }
.sfc-kpi em { margin-left: 3px; font-size: 10.5px; font-style: normal; font-weight: 400; color: var(--ds-text-muted); }
.sfc-kpi span { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-card { display: flex; flex-direction: column; gap: 10px; padding: 14px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-card.is-focus { border-color: var(--ds-interactive-line); }
.sfc-card.is-quiet { background: var(--ds-surface-2); }
.sfc-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.sfc-card-head b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-card-head small { display: block; margin-top: 2px; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-tag { flex: none; padding: 2px 7px; font-size: 10px; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-badge { flex: none; padding: 2px 7px; font-size: 10px; color: var(--ds-interactive); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sfc-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.sfc-facts.is-four { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.sfc-facts div { display: grid; gap: 2px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-facts .is-wide { grid-column: 1 / -1; }
.sfc-facts span { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-facts b { font-size: 12px; line-height: 1.55; color: var(--ds-text-secondary); }
.sfc-card-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: auto; padding-top: 8px; border-top: 1px solid var(--ds-border); }
.sfc-card-foot span { font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-link { flex: none; padding: 0; font-size: 11px; color: var(--ds-interactive); cursor: pointer; background: none; border: 0; }
.sfc-link:hover { text-decoration: underline; }
.sfc-mini { flex: none; padding: 3px 8px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-mini:hover { border-color: var(--ds-border-strong); color: var(--ds-text-primary); }
.sfc-empty { margin: 0; padding: 12px 0; font-size: 11.5px; color: var(--ds-text-muted); }
.sfc-pending { list-style: none; display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; }
.sfc-pending li { display: flex; align-items: center; gap: 9px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-level { flex: none; width: 20px; height: 20px; display: grid; place-items: center; font-size: 10px; border-radius: 50%; background: var(--ds-surface-3); color: var(--ds-text-muted); }
.sfc-level.高 { color: var(--ds-danger); background: var(--ds-danger-soft); }
.sfc-level.中 { color: var(--ds-warning); background: var(--ds-warning-soft); }
.sfc-pending li > div { min-width: 0; flex: 1; display: grid; gap: 2px; }
.sfc-pending b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-pending small { font-size: 10.5px; line-height: 1.45; color: var(--ds-text-muted); }
.sfc-briefs { display: flex; flex-direction: column; gap: 8px; }
.sfc-brief { display: grid; gap: 5px; padding: 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-brief.is-local { background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); }
.sfc-brief.is-local .pill { color: var(--ds-interactive); }
.sfc-turn { font-size: 10px; color: var(--ds-warning); }
.sfc-brief-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sfc-brief-top b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-brief p { margin: 0; font-size: 12px; line-height: 1.65; color: var(--ds-text-secondary); }
.sfc-brief small { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-plan-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-plan { display: flex; flex-direction: column; gap: 8px; padding: 12px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-plan.is-chosen { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.sfc-plan header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sfc-plan header b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-plan p { margin: 0; font-size: 12px; color: var(--ds-text-secondary); }
.sfc-plan dl { display: grid; gap: 5px; margin: 0; }
.sfc-plan dl div { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 8px; }
.sfc-plan dt { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-plan dd { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-plan footer { display: flex; align-items: center; justify-content: space-between; margin-top: auto; padding-top: 6px; border-top: 1px solid var(--ds-border); font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cast-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.sfc-cast { display: flex; flex-direction: column; gap: 5px; padding: 10px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-cast:hover { border-color: var(--ds-border-strong); }
.sfc-cast header { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.sfc-cast header b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-cast p { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-secondary); }
.sfc-cast small { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cast footer { display: flex; justify-content: space-between; margin-top: auto; padding-top: 5px; border-top: 1px solid var(--ds-border); font-size: 10px; color: var(--ds-text-disabled); }
.sfc-cast-notes { display: flex; flex-direction: column; gap: 8px; }
.sfc-cast-notes div { padding: 9px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-cast-notes b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-cast-notes p { margin: 3px 0 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-cast-notes small { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.sfc-chip { padding: 3px 9px; font-size: 11px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-beats { list-style: none; display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; }
.sfc-beats li { display: flex; gap: 9px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-beat-no { flex: none; font-family: var(--mono); font-size: 10.5px; color: var(--ds-interactive); }
.sfc-beats div { display: grid; gap: 2px; }
.sfc-beats b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-beats p { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-beats small { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-turns { display: flex; flex-direction: column; gap: 6px; }
.sfc-turns div { display: flex; gap: 9px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-turns span { flex: none; font-family: var(--mono); font-size: 10px; color: var(--ds-text-disabled); }
.sfc-turns b { font-size: 11.5px; color: var(--ds-text-secondary); }
.sfc-turns small { display: block; margin-top: 2px; font-size: 10px; color: var(--ds-text-disabled); }
.sfc-table-wrap { overflow: auto; }
.sfc-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.sfc-table th { padding: 7px 8px; text-align: left; font-weight: 500; color: var(--ds-text-disabled); border-bottom: 1px solid var(--ds-border); white-space: nowrap; }
.sfc-table td { padding: 7px 8px; color: var(--ds-text-secondary); border-bottom: 1px solid var(--ds-border); white-space: nowrap; }
.sfc-table tr.is-on td { background: var(--ds-interactive-soft); color: var(--ds-text-primary); }
.sfc-table .is-muted { color: var(--ds-text-disabled); }
.sfc-ep-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; }
.sfc-ep-card { display: flex; flex-direction: column; gap: 3px; padding: 9px 10px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-ep-card:hover { border-color: var(--ds-border-strong); }
.sfc-ep-card.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-ep-no { font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); }
.sfc-ep-card b { font-size: 11.5px; color: var(--ds-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-ep-card small { font-size: 10px; color: var(--ds-text-muted); }
.sfc-ep-status { margin-top: auto; font-size: 9.5px; color: var(--ds-text-disabled); }
.sfc-tabs { display: inline-flex; align-items: center; gap: 2px; padding: 2px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); align-self: flex-start; }
.sfc-tabs button { padding: 4px 11px; font-size: 11px; color: var(--ds-text-muted); cursor: pointer; background: none; border: 0; border-radius: 4px; }
.sfc-tabs button:hover { color: var(--ds-text-secondary); }
.sfc-tabs button.is-on { color: var(--ds-text-primary); background: var(--ds-surface-1); box-shadow: var(--shadow-1); }
.sfc-review-list { display: flex; flex-direction: column; gap: 8px; }
.sfc-review { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-review-main { min-width: 0; }
.sfc-review-main b { font-size: 12.5px; color: var(--ds-text-primary); }
.sfc-review-main p { margin: 3px 0; font-size: 11px; line-height: 1.55; color: var(--ds-text-secondary); }
.sfc-review-main small { font-size: 10px; color: var(--ds-text-disabled); }
.sfc-review-side { flex: none; display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
.sfc-checks { list-style: none; display: flex; flex-direction: column; gap: 7px; margin: 0; padding: 0; }
.sfc-checks li { display: flex; align-items: center; gap: 8px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-check-dot { flex: none; width: 7px; height: 7px; border-radius: 50%; background: var(--ds-warning); }
.sfc-checks li.is-ok .sfc-check-dot { background: var(--ds-success); }
.sfc-checks b { font-size: 11.5px; color: var(--ds-text-primary); }
.sfc-checks small { margin-left: auto; font-size: 10px; color: var(--ds-text-muted); text-align: right; }
.sfc-handoff { display: flex; flex-direction: column; gap: 7px; }
.sfc-handoff div { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-handoff b { font-size: 11.5px; color: var(--ds-text-primary); white-space: nowrap; }
.sfc-handoff small { font-size: 10px; color: var(--ds-text-muted); text-align: right; }

@media (max-width: 1100px) {
  .sfc-facts.is-four { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sfc-ep-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 860px) {
  .sfc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sfc-entry-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sfc-cols, .sfc-plan-grid, .sfc-cast-grid { grid-template-columns: minmax(0, 1fr); }
  .sfc-ep-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 620px) {
  .sfc-entry-grid--two, .sfc-choice-grid, .sfc-direction-grid { grid-template-columns: minmax(0, 1fr); }
  .sfc-entry-actions, .sfc-result-route { align-items: flex-start; flex-direction: column; }
  .sfc-structured-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>




