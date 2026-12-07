<template>
  <section class="script-flow-canvas" :class="{ 'is-story-mode': storyGroupActive }">
    <header class="sfc-head">
      <div class="sfc-head-main">
        <h2 class="sfc-title">{{ pageTitle }}</h2>
        <p class="sfc-sub">{{ pageDesc }}</p>
      </div>
      <div class="sfc-head-tools">
        <div class="sfc-meta">
          <span v-if="script" class="pill accent">{{ scriptVersionText(script.version) }} · {{ scriptStatusLabelText }}</span>
          <span class="pill" :title="episodeCountHint">{{ episodeCount }} 集</span>
          <span v-if="step !== 'task'" class="pill" title="按已排定的分镜统计：组数取自分镜所属场号，不等于正文已写场次">
            第 {{ ep }} 集 · 分镜 {{ shots.length }} 镜（{{ epScenes.length }} 个镜组）
          </span>
        </div>
        <div v-if="editableSteps.includes(step)" class="sfc-actions">
          <button type="button" class="sfc-action" @click="openManual()">手动编辑</button>
          <button
            type="button"
            class="sfc-action is-primary"
            title="按当前项目信息与已有内容拼一份草稿，不调用模型；要模型生成请用右侧「模型生成」"
            @click="openEditor('ai')"
          >
            {{ step === 'episode' ? '按模板补全' : step === 'story' ? '按模板补齐' : '按模板起草' }}
          </button>
        </div>
        <div v-else-if="step === 'script'" class="sfc-actions">
          <span class="sfc-hint">在「正文」页签直接写场次与对白；停止输入后自动保存，也可按顶部保存按钮立即落盘</span>
        </div>
        <div v-else-if="step === 'review' && script && !script.locked" class="sfc-actions">
          <button type="button" class="sfc-action is-primary" :disabled="!reviewGate.ok" :title="reviewGate.blockers.join('；')" @click="emit('review')">发起审核</button>
        </div>
        <div v-else-if="step === 'review' && script?.locked" class="sfc-actions">
          <span class="sfc-hint">本集剧本已锁定，正文与审核结论冻结；需要改稿先解冻。</span>
        </div>
        <div v-else-if="step === 'review'" class="sfc-actions">
          <span class="sfc-hint">本集还没有剧本版本：先在「分集剧本」写完场次与对白并保存版本，才能发起审核。</span>
        </div>
        <div v-if="hasImportedNovel && !entryRollback" class="sfc-actions">
          <button type="button" class="sfc-action" @click="openNovelSource">小说原稿</button>
          <button type="button" class="sfc-action" @click="copyDiagnostics">诊断信息</button>
          <button type="button" class="sfc-action" @click="startRollback">回撤改编</button>
        </div>
      </div>
    </header>

    <nav v-if="storyGroupActive" class="sfc-story-tabs" aria-label="故事方案目录">
      <span class="sfc-story-label">故事方案</span>
      <button
        v-for="(item, index) in storyTabs"
        :key="item.key"
        type="button"
        :class="{ 'is-on': item.key === step }"
        @click="emit('select', item.key)"
      >
        <span class="sfc-story-no">{{ String(index + 1).padStart(2, '0') }}</span>
        <b>{{ item.label }}</b>
        <small>{{ storyTabState(item.key) }}</small>
      </button>
      <button type="button" class="sfc-story-back" @click="emit('select', 'task')">← 返回六区总览</button>
    </nav>


    <!-- 01 创作首页：创作入口。新作品从零开始，已有内容从上次停下处继续 -->
    <div v-if="step === 'task'" class="sfc-board sfc-home">
      <CreationEntry
        v-if="!hasCreationBasics || entryRollback"
        :project-id="String(project?.recordId || project?.id || '')"
        :project-name="String(project?.name || '')"
        :restore-source="entryRollback"
        :initial-episodes="String(storyValues.targetEpisodes || '')"
        :initial-genre="String(storyValues.theme || '')"
        @submit="onEntrySubmit"
        @skip="openEpisodeScript(1)"
        @cancel="cancelRollback"
      />

      <template v-else>
        <article class="sfc-card sfc-resume">
          <header class="sfc-card-head">
            <div>
              <b>继续创作</b>
              <small>当前停在第 {{ ep }} 集；首页只负责进入，正文在分集剧本里写。</small>
            </div>
            <span class="sfc-tag">{{ homeNowState }}</span>
          </header>

          <div class="sfc-resume-body">
            <div class="sfc-resume-ep">
              <b>第 {{ ep }} 集<template v-if="homeEpisodeTitle"> · {{ homeEpisodeTitle }}</template></b>
              <small>{{ homeNowLine }}</small>
            </div>
            <div class="sfc-resume-meta">
              <span>全剧 {{ episodeWrittenCount }}/{{ episodeLedger.length }} 集已开稿</span>
              <span v-if="reviewedEpisodes">· {{ reviewedEpisodes }} 集已过审</span>
            </div>
            <div class="sfc-resume-actions">
              <button type="button" class="sfc-action" @click="emit('select', 'episode')">看分集规划</button>
              <button type="button" class="sfc-action is-primary" @click="emit('select', 'script')">继续写第 {{ ep }} 集</button>
            </div>
          </div>
        </article>

        <section class="sfc-entries" aria-label="创作起点">
          <article v-for="entry in homeEntries" :key="entry.key" class="sfc-entry">
            <header>
              <span class="sfc-entry-no">{{ entry.no }}</span>
              <b>{{ entry.title }}</b>
            </header>
            <p>{{ entry.desc }}</p>
            <small>{{ entry.state }}</small>
            <button type="button" class="sfc-action" @click="entry.go()">{{ entry.action }}</button>
          </article>
        </section>
      </template>
    </div>

    <!-- 02 故事构思 -->
    <div v-else-if="step === 'idea'" class="sfc-board is-story">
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
          <p v-else-if="storyValues.oneLine || storyValues.synopsis" class="sfc-empty">
            这个故事已经有方案（右栏生成或手动编辑），往下看「故事方案」卡即可；这里补一段创作简报，只是把创作初衷也留档。
          </p>
          <p v-else class="sfc-empty">还没有创作简报，点上方「手动编辑」写一段文字创意，或用「按模板起草」拼一份草稿。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>题材与卖点</b><small>故事构思要锁定的四项基础</small></div>
          </header>
          <div class="sfc-facts">
            <div><span>题材</span><b>{{ project?.genre || '—' }}</b></div>
            <div><span>目标受众</span><b>{{ project?.audience || '—' }}</b></div>
            <div class="is-wide"><span>核心卖点</span><b>{{ ideaValues.selling || storyValues.oneLine || chosenPlan?.selling || '—' }}</b></div>
            <div class="is-wide"><span>主题</span><b>{{ ideaValues.theme || storyValues.theme || chosenPlan?.theme || '—' }}</b></div>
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
    <div v-else-if="step === 'story'" class="sfc-board is-story">
      <!-- 故事方案：没有方案时也保留这张卡，让七项字段与「去补」入口始终可见。 -->
      <article class="sfc-card is-focus">
        <header class="sfc-card-head">
          <div><b>{{ chosenPlan?.title || '故事方案' }}</b><small>{{ storyHeadline }}</small></div>
          <div class="sfc-actions">
            <span class="sfc-badge">{{ content['story.confirm']?.confirmed ? '方案已确认' : '待确认' }}</span>
            <button type="button" class="sfc-action is-primary" :disabled="!storyGate.ok" :title="storyGate.blockers.join('；')" aria-describedby="story-gate-help" @click="emit('story-confirm')">{{ content['story.confirm']?.confirmed ? '重新确认故事方案' : '确认故事方案' }}</button>
          </div>
        </header>
        <div v-if="castImportNotice" class="sfc-flow-alert" :class="{ 'is-loading': castImportState?.status === 'loading' }" role="alert" aria-live="polite">
          <div>
            <b>{{ castImportState?.status === 'loading' ? '人物建档中' : '人物建档需要处理' }}</b>
            <p>{{ castImportNotice }}</p>
          </div>
          <div v-if="castImportState?.status !== 'loading'" class="sfc-flow-alert-actions">
            <button type="button" class="sfc-action" @click="emit('cast-retry')">重试建档</button>
            <button type="button" class="sfc-action" @click="emit('cast-create')">手工新增</button>
          </div>
        </div>
        <div class="sfc-story-gate">
          <template v-for="check in storyGate.checks" :key="check.key">
            <button
              v-if="!check.ok"
              type="button"
              class="sfc-gate-go"
              :aria-label="`去补：${check.label}`"
              :title="`去补：${check.note}`"
              @click="goStoryGate(check.key)"
            >{{ check.label }} · {{ check.note }} →</button>
            <span v-else class="is-ok">{{ check.label }} · {{ check.note }}</span>
          </template>
        </div>
        <p id="story-gate-help" class="sfc-gate-help" :class="{ 'is-ready': storyGate.ok }">
          {{ storyGate.ok ? '四项检查已通过，可以确认故事方案。' : `还不能确认：${storyGate.blockers.join('；')}。按左侧提示逐项补齐后再确认。` }}
        </p>
        <div class="sfc-facts">
          <div v-for="row in storyRows(['oneLine', 'synopsis', 'theme'])" :key="row.key" class="is-wide">
            <span>
              {{ row.label }}
              <button v-if="row.missing" type="button" class="sfc-fix" :aria-label="`去补：${row.label}`" @click="openStoryField(row.key)">去补</button>
              <em v-if="row.missing && row.source" class="sfc-src">现用{{ row.source }}</em>
            </span>
            <b :class="{ 'is-gap': row.missing }">{{ storyText(row) }}</b>
          </div>
          <div><span>影像风格</span><b>{{ storyValues.style || project?.style || '—' }}</b></div>
          <div><span>核心卖点</span><b>{{ storyValues.selling || chosenPlan?.selling || '—' }}</b></div>
        </div>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>世界观与背景</b><small>故事发生的地域、时代与影像基调</small></div></header>
          <div class="sfc-facts">
            <div><span>题材</span><b>{{ project?.genre || '—' }}</b></div>
            <div><span>语言</span><b>{{ project?.language || '—' }}</b></div>
            <div v-for="row in storyRows(['background'])" :key="row.key" class="is-wide">
              <span>
                {{ row.label }}
                <button v-if="row.missing" type="button" class="sfc-fix" :aria-label="`去补：${row.label}`" @click="openStoryField(row.key)">去补</button>
                <em v-if="row.missing && row.source" class="sfc-src">现用{{ row.source }}</em>
              </span>
              <b :class="{ 'is-gap': row.missing }">{{ storyText(row) }}</b>
            </div>
            <div class="is-wide"><span>影像风格</span><b>{{ project?.style || '—' }}</b></div>
            <div class="is-wide"><span>创作限制</span><b>{{ project?.constraints || '—' }}</b></div>
          </div>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>主线与结局</b><small>用同一套设定指导后续分集与剧本</small></div></header>
          <div class="sfc-facts">
            <div v-for="row in storyRows(['conflict', 'mainline', 'ending'])" :key="row.key" class="is-wide">
              <span>
                {{ row.label }}
                <button v-if="row.missing" type="button" class="sfc-fix" :aria-label="`去补：${row.label}`" @click="openStoryField(row.key)">去补</button>
                <em v-if="row.missing && row.source" class="sfc-src">现用{{ row.source }}</em>
              </span>
              <b :class="{ 'is-gap': row.missing }">{{ storyText(row) }}</b>
            </div>
            <div><span>集数</span><b>{{ storyValues.targetEpisodes || episodeRows.length }} 集</b></div>
            <div><span>单集时长</span><b>{{ project?.duration || '—' }}</b></div>
          </div>
        </article>
      </div>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>关键事件</b><small>按事件顺序检查因果与升级</small></div><span class="sfc-tag">{{ storyEvents.length }} 件</span></header>
          <ol v-if="storyEventLines.length" class="sfc-beats">
            <li v-for="(event, index) in storyEventLines" :key="index">
              <span class="sfc-beat-no">{{ String(index + 1).padStart(2, '0') }}</span>
              <div><b>{{ event.text }}</b><small v-if="event.episode">第 {{ event.episode }} 集</small></div>
            </li>
          </ol>
          <p v-else class="sfc-empty">还没有关键事件，手动编辑或智能补齐至少两件。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>创作规划</b><small>集数、时长、节奏与人物发展节点</small></div></header>
          <div class="sfc-facts">
            <div><span>目标集数</span><b>{{ storyValues.targetEpisodes || `${episodeRows.length} 集` }}</b></div>
            <div><span>单集时长</span><b>{{ storyValues.targetDuration || project?.duration || '—' }}</b></div>
            <div class="is-wide"><span>整体节奏</span><b>{{ storyValues.pace || '待补充整体节奏。' }}</b></div>
            <div class="is-wide"><span>人物发展节点</span><b>{{ storyValues.castArc || '待补充主角与对手的阶段变化。' }}</b></div>
          </div>
        </article>
      </div>
    </div>
    <div v-else-if="step === 'cast'" class="sfc-board is-story">
      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>人物档案</b><small>外观、服装与一致性约束</small></div>
            <div class="sfc-actions">
              <span class="sfc-tag">{{ displayCharacters.length }} 人</span>
              <button type="button" class="sfc-mini is-primary" @click="emit('cast-create')">+ 新增人物</button>
            </div>
          </header>
          <div class="sfc-cast-grid">
            <article
              v-for="person in displayCharacters"
              :key="person.id"
              class="sfc-cast"
              role="button"
              tabindex="0"
              @click="emit('cast', String(person.id))"
              @keydown.enter="emit('cast', String(person.id))"
            >
              <header><b>{{ person.name }}</b><span class="pill">{{ content[`cast.${person.id}`]?.identity || person.role || person.status }}</span></header>
              <p>{{ content[`cast.${person.id}`]?.personality || person.look }}</p>
              <small>目标：{{ content[`cast.${person.id}`]?.goal || content[`cast.${person.id}`]?.motivation || '待补充' }}</small>
              <small v-if="castGaps(person).length" class="sfc-cast-gap">
                档案缺 {{ castGaps(person).length }} 项：{{ castGaps(person).slice(0, 4).map((row) => row.label).join('、') }}{{ castGaps(person).length > 4 ? ' 等' : '' }}
              </small>
              <small v-else class="sfc-cast-ok">档案七项已齐</small>
              <small>{{ person.costume }} · {{ person.version }}</small>
              <footer>
                <span>{{ person.reuse }}</span>
                <span>{{ person.refs }} 张参考</span>
                <button type="button" class="sfc-cast-edit" :aria-label="`补档案：${person.name}`" @click.stop="openCastEditor(person)">补档案</button>
                <button type="button" class="sfc-cast-del" @click.stop="emit('cast-delete', String(person.id))">删除</button>
              </footer>
            </article>
          </div>
          <p v-if="!displayCharacters.length" class="sfc-empty">还没有人物档案，点击「新增人物」建立主角与核心关系人物。</p>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head">
            <div><b>人物关系</b><small>按关系变化的时间顺序保留，不只记录当前状态</small></div>
            <button type="button" class="sfc-mini" @click="emit('select', 'relations')">打开关系编辑器</button>
          </header>
          <div v-if="storyRelations.length" class="sfc-relations">
            <div v-for="(relation, index) in storyRelations" :key="relation.id">
              <span>{{ String(index + 1).padStart(2, '0') }}</span>
              <p>{{ relation.from }} → {{ relation.to }}：{{ relation.type || '关系待补' }}<em v-if="relation.startEp"> · 第 {{ relation.startEp }} 集起</em></p>
            </div>
          </div>
          <p v-else class="sfc-empty">还没有人物关系。进入「人物关系」按双方、类型与起始集次建立关系。</p>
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

    <!-- 04 人物关系 -->
    <div v-else-if="step === 'relations'" class="sfc-board is-story">
      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>关系结构</b><small>关系类型、起始集次与变化节点共同构成连续性依据</small></div>
          <div class="sfc-actions">
            <span class="sfc-tag">{{ storyRelationRows.length }} 条</span>
            <button type="button" class="sfc-mini is-primary" @click="addRelation">+ 新增关系</button>
          </div>
        </header>
        <div v-if="storyRelationRows.length" class="sfc-relation-list">
          <article v-for="(row, index) in storyRelationRows" :key="row.id" class="sfc-relation-card">
            <header>
              <span class="sfc-relation-no">关系 {{ String(index + 1).padStart(2, '0') }}</span>
              <button type="button" class="sfc-link is-danger" @click="removeRelation(index)">删除</button>
            </header>
            <div class="sfc-relation-grid">
              <label><span>人物甲</span><input :value="row.from" placeholder="例如 林默" @input="onRelationInput(index, 'from', $event)" /></label>
              <label><span>人物乙</span><input :value="row.to" placeholder="例如 周岚" @input="onRelationInput(index, 'to', $event)" /></label>
              <label><span>关系类型</span><input :value="row.type" placeholder="例如 旧友 / 对手" @input="onRelationInput(index, 'type', $event)" /></label>
              <label><span>起始集次</span><input :value="row.startEp" placeholder="例如 3" @input="onRelationInput(index, 'startEp', $event)" /></label>
              <label class="is-wide"><span>变化节点</span><input :value="row.change" placeholder="例如 第 8 集反目，第 15 集和解" @input="onRelationInput(index, 'change', $event)" /></label>
            </div>
            <p class="sfc-relation-summary">{{ row.from || '人物甲' }} → {{ row.to || '人物乙' }} · {{ row.type || '关系待补' }}{{ row.startEp ? ` · 第 ${row.startEp} 集起` : '' }}{{ row.change ? ` · ${row.change}` : '' }}</p>
          </article>
        </div>
        <p v-else class="sfc-empty">还没有人物关系。新增后按关系类型、起始集次与变化节点记录，后续审核会直接引用。</p>
      </article>

      <article class="sfc-card">
        <header class="sfc-card-head"><div><b>关系图</b><small>以人物为节点、关系为连线，快速检查关系闭环</small></div></header>
        <div v-if="relationNodes.length" class="sfc-relation-map">
          <div v-for="node in relationNodes" :key="node" class="sfc-relation-node">{{ node }}</div>
          <div v-for="row in storyRelations" :key="`edge-${row.id}`" class="sfc-relation-edge">
            <span>{{ row.from || '人物甲' }}</span><i aria-hidden="true">— {{ row.type || '关系' }} —</i><span>{{ row.to || '人物乙' }}</span>
          </div>
        </div>
        <p v-else class="sfc-empty">建立至少一条关系后，这里会生成人物节点与关系连线。</p>
      </article>
    </div>

    <!-- 05 关键事件 -->
    <div v-else-if="step === 'plot'" class="sfc-board is-story">
      <article class="sfc-card is-focus">
        <header class="sfc-card-head">
          <div><b>关键事件链</b><small>按时间顺序排：谁做了什么、因此什么变了；改动自动保存到故事方案</small></div>
          <div class="sfc-actions">
            <span class="sfc-tag">{{ eventRows.length }} 件</span>
            <button type="button" class="sfc-mini is-primary" @click="addStoryEvent">+ 新增事件</button>
          </div>
        </header>
        <div v-if="eventRows.length" class="sfc-event-list">
          <div v-for="(event, index) in eventRows" :key="index" class="sfc-event-row">
            <span class="sfc-beat-no">{{ String(index + 1).padStart(2, '0') }}</span>
            <select class="sfc-event-ep" :value="event.episode ?? ''" :aria-label="`第 ${index + 1} 件所属集`" @change="onStoryEventEpisode(index, $event)">
              <option value="">全剧</option>
              <option v-for="no in episodeNumbers" :key="no" :value="no">第 {{ no }} 集</option>
            </select>
            <input :value="event.text" :placeholder="`第 ${index + 1} 件：谁做了什么，因此什么变了`" @input="onStoryEventInput(index, $event)" />
            <div class="sfc-event-ops">
              <button type="button" class="sfc-icon-btn" :disabled="index === 0" :aria-label="`上移第 ${index + 1} 件`" title="上移" @click="moveStoryEvent(index, -1)">↑</button>
              <button type="button" class="sfc-icon-btn" :disabled="index === eventRows.length - 1" :aria-label="`下移第 ${index + 1} 件`" title="下移" @click="moveStoryEvent(index, 1)">↓</button>
              <button type="button" class="sfc-link is-danger" :aria-label="`删除第 ${index + 1} 件事件`" @click="removeStoryEvent(index)">删除</button>
            </div>
          </div>
        </div>
        <div v-if="eventUndo" class="sfc-undo" role="status">
          <span>{{ eventUndo.label }}</span>
          <button type="button" class="sfc-undo-run" @click="undoEventRemove">撤销</button>
          <button type="button" class="sfc-undo-x" aria-label="关闭撤销提示" title="关闭" @click="dismissEventUndo">×</button>
        </div>
        <p v-else-if="!eventRows.length" class="sfc-empty">
          还没有关键事件。点「新增事件」先写两件，或在右栏点「生成关键事件」按故事主线与结局排出 5 到 8 件。
        </p>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>事件接得住结局吗</b><small>最后一件要落在结局方向上</small></div></header>
          <div class="sfc-facts">
            <div class="is-wide"><span>结局方向</span><b>{{ storyValues.ending || '尚未写定结局，事件链先按主线推进。' }}</b></div>
            <div><span>事件条数</span><b>{{ storyEvents.length }} 件</b></div>
            <div>
              <span>判定</span>
              <b>{{ storyEvents.length >= 2 ? '够排：看得出升级与反转' : '偏少：至少两件才看得出因果' }}</b>
            </div>
          </div>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>这一页只管故事层</b><small>场次、镜组与时长在分集剧本里排</small></div></header>
          <p class="sfc-empty">
            关键事件回答「故事怎么往前走」；本集的场次、镜组与时长到「04 分集剧本」处理，同一件事不在两处各写一遍。
          </p>
        </article>
      </div>
    </div>

    <!-- 06 结局 -->
    <div v-else-if="step === 'ending'" class="sfc-board is-story">
      <article class="sfc-card is-focus">
        <header class="sfc-card-head">
          <div><b>结局方向</b><small>收束人物关系、回答核心悬念并回扣开场钩子</small></div>
          <span class="sfc-badge">{{ storyValues.ending ? '已定方向' : '待确定' }}</span>
        </header>
        <div class="sfc-facts">
          <div class="is-wide"><span>结局</span><b>{{ storyValues.ending || '尚未确定结局。先写清最后一场谁做了什么选择，再回扣开场。' }}</b></div>
          <div><span>结局集</span><b>{{ storyValues.finalEpisode || `${episodeRows.length} 集` }}</b></div>
          <div><span>收束方式</span><b>{{ storyValues.closingMode || '待补充' }}</b></div>
          <div class="is-wide"><span>回扣开场</span><b>{{ storyValues.closingHook || storyValues.hook || '待补充与开场钩子的呼应。' }}</b></div>
          <div class="is-wide"><span>余味</span><b>{{ storyValues.aftertaste || '待补充结局留给观众的问题或情绪。' }}</b></div>
        </div>
      </article>

      <div class="sfc-cols">
        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>结局检查</b><small>确认结局与人物目标、核心矛盾一致</small></div></header>
          <ul class="sfc-checks">
            <li :class="{ 'is-ok': Boolean(storyValues.ending) }"><span class="sfc-check-dot" aria-hidden="true" /><b>结局已写</b><small>{{ storyValues.ending ? '已确定收束方向' : '待补最后一场与人物选择' }}</small></li>
            <li :class="{ 'is-ok': storyRelations.length > 0 }"><span class="sfc-check-dot" aria-hidden="true" /><b>关系有收束</b><small>{{ storyRelations.length ? '可从关系变化推导结局' : '人物关系尚未建立' }}</small></li>
            <li :class="{ 'is-ok': storyEvents.length >= 2 }"><span class="sfc-check-dot" aria-hidden="true" /><b>事件能升级到结局</b><small>{{ storyEvents.length }} 件关键事件</small></li>
          </ul>
        </article>

        <article class="sfc-card">
          <header class="sfc-card-head"><div><b>最后三场</b><small>以当前分集结构的末段作为结局落点参考</small></div></header>
          <ol v-if="epScenes.length" class="sfc-beats">
            <li v-for="(scene, index) in epScenes.slice(-3)" :key="scene.no">
              <span class="sfc-beat-no">{{ String(index + 1).padStart(2, '0') }}</span>
              <div><b>第 {{ scene.no }} 场 · {{ scene.slug }}</b><p>{{ scene.ending || scene.keyAction }}</p></div>
            </li>
          </ol>
          <p v-else class="sfc-empty">本集还没有场次，结局落点将在分集剧本中确定。</p>
        </article>
      </div>
    </div>

    <!-- 07 创作规划 -->
    <div v-else-if="step === 'state'" class="sfc-board is-story">
      <div class="sfc-kpis">
        <article class="sfc-kpi"><small>目标集数</small><b>{{ storyValues.targetEpisodes || episodeRows.length }}<em>集</em></b><span>单集 {{ storyValues.targetDuration || project?.duration || '待定' }}</span></article>
        <article class="sfc-kpi"><small>已写正文</small><b>{{ writtenEpisodes }}<em>集</em></b><span>有待补场次的集</span></article>
        <article class="sfc-kpi"><small>已审核</small><b>{{ reviewedEpisodes }}<em>集</em></b><span>有效审核覆盖</span></article>
        <article class="sfc-kpi"><small>受阻断</small><b>{{ blockedEpisodes }}<em>集</em></b><span>需先处理连续性</span></article>
      </div>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>创作规划</b><small>集数、时长、节奏与人物发展节点</small></div>
          <button type="button" class="sfc-mini" @click="openEditor('manual', 'state')">编辑规划</button>
        </header>
        <div class="sfc-facts">
          <div><span>目标集数</span><b>{{ storyValues.targetEpisodes || `${episodeRows.length} 集` }}</b></div>
          <div><span>单集时长</span><b>{{ storyValues.targetDuration || project?.duration || '—' }}</b></div>
          <div class="is-wide"><span>整体节奏</span><b>{{ storyValues.pace || '待补充整体节奏。' }}</b></div>
          <div class="is-wide"><span>人物发展节点</span><b>{{ storyValues.castArc || '待补充主角与对手的阶段变化。' }}</b></div>
          <div class="is-wide"><span>阶段节点</span><b>{{ storyValues.nodes || '待补充阶段节点。' }}</b></div>
        </div>
      </article>

      <article class="sfc-card">
        <header class="sfc-card-head">
          <div><b>集次连续性</b><small>只核对剧本节点与阻断，不在剧本阶段重复资产与质检状态</small></div>
          <span class="sfc-tag">{{ episodeStateLine }}</span>
        </header>
        <div class="sfc-table-wrap">
          <table class="sfc-table">
            <thead><tr><th>集</th><th>当前节点</th><th>剧本</th><th>进度</th><th>状态</th></tr></thead>
            <tbody>
              <tr v-for="row in states" :key="row.record_id" :class="{ 'is-on': Number(row.no) === ep }">
                <td>{{ row.no }}</td>
                <td>{{ row.stepName || '—' }}</td>
                <td>{{ stepDone(row, 'script') ? '已锁' : '未锁' }}</td>
                <td>{{ row.progress || '—' }}</td>
                <td>{{ row.status || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="!states.length" class="sfc-empty">还没有分集状态，推进生产后由系统写入。</p>
        </div>
      </article>
    </div>

    <!-- 07 分集规划 -->
    <div v-else-if="step === 'episode'" class="sfc-board is-episode">
      <EpisodePlanBoard
        :content="content"
        :project="project"
        :episode-rows="episodeRows"
        :characters="characters"
        :ep="ep"
        :saving="Boolean(saving)"
        :gate="episodeGate"
        @select="emit('select', $event)"
        @episode="emit('episode', $event)"
        @apply="emit('apply', $event)"
        @confirm-plan="emit('episode-confirm')"
        @enter-script="emit('select', 'script')"
      />
      <EpisodeChainBoard :states="states" :ep="ep" @episode="emit('episode', $event)" />
    </div>

    <!-- 08 分集剧本 -->
    <div v-else-if="step === 'script'" class="sfc-board is-script">
      <article v-if="episodePlanLocked" class="sfc-plan-lock">
        <div>
          <b>分集规划尚未确认</b>
          <p>分集大纲有修改但还没有重新确认。确认前不进入分集剧本，避免按旧集序写作造成场次与审核范围错位。</p>
        </div>
        <button type="button" class="sfc-action is-primary" @click="emit('select', 'episode')">去确认分集规划</button>
      </article>
      <template v-else>
        <div class="sfc-ep-track" role="group" aria-label="分集剧本推进">
          <div class="sfc-ep-track-now">
            <b>第 {{ ep }} 集 <em class="sfc-ep-state" :class="`is-${homeNowTone}`">{{ homeNowState }}</em></b>
            <small>{{ epTrackNow }}</small>
          </div>
          <div class="sfc-ep-track-mid">
            <span
              class="sfc-ep-track-bar"
              role="progressbar"
              aria-valuemin="0"
              :aria-valuemax="track.total"
              :aria-valuenow="track.writtenCount"
              :aria-label="`全剧已写 ${track.writtenCount} 集，共 ${track.total} 集`"
            >
              <i :style="{ width: `${trackPercent}%` }" />
            </span>
            <small>{{ epTrackNote }}</small>
            <button type="button" class="sfc-track-toggle" :aria-expanded="ledgerOpen" @click="ledgerOpen = !ledgerOpen">
              {{ ledgerOpen ? '收起全剧稿件' : '查看全剧稿件' }}
            </button>
          </div>
          <div class="sfc-ep-track-actions">
            <button type="button" :disabled="ep <= 1" @click="goEpisode(ep - 1)">上一集</button>
            <button type="button" :disabled="ep >= track.total" @click="goEpisode(ep + 1)">下一集</button>
            <button
              type="button"
              class="is-primary"
              :disabled="track.complete || track.nextNo === ep"
              :title="track.complete ? '全剧正文已写完' : `第一个还没写正文的集：第 ${track.nextNo} 集`"
              @click="goEpisode(track.nextNo)"
            >
              {{ nextTrackLabel }}
            </button>
          </div>
        </div>

        <div v-if="ledgerOpen" class="sfc-ledger" role="region" aria-label="全剧稿件">
          <ul>
            <li v-for="row in episodeLedger" :key="row.no">
              <button
                type="button"
                :class="{ 'is-on': row.no === ep }"
                :aria-current="row.no === ep ? 'true' : undefined"
                :title="`第 ${row.no} 集 · ${row.title || '未命名'}`"
                :aria-label="`第 ${row.no} 集，${row.state}，切到该集`"
                @click="openEpisodeScript(row.no)"
              >
                <span class="sfc-ledger-no">{{ String(row.no).padStart(2, '0') }}</span>
                <b>{{ row.heading }}</b>
                <small>{{ row.note }}</small>
                <em :class="`is-${row.tone}`">{{ row.state }}</em>
              </button>
            </li>
          </ul>
        </div>

        <div
          class="sfc-tabs"
          role="tablist"
          aria-label="剧本编辑视图"
          @keydown.left.prevent="cycleScriptTab(-1)"
          @keydown.right.prevent="cycleScriptTab(1)"
        >
          <button
            v-for="tab in SCRIPT_TABS"
            :id="`script-tab-${tab.key}`"
            :key="tab.key"
            type="button"
            role="tab"
            :aria-selected="scriptTab === tab.key"
            :aria-controls="tab.panel"
            :tabindex="scriptTab === tab.key ? 0 : -1"
            :class="{ 'is-on': scriptTab === tab.key }"
            @click="scriptTab = tab.key"
          >
            {{ tab.label }}
          </button>
        </div>

        <div v-if="scriptTab === 'doc'" id="script-panel-doc" class="sfc-tabpanel" role="tabpanel" aria-labelledby="script-tab-doc" tabindex="0">
          <ScriptDocEditor
            ref="docEditor"
            :ep="ep"
            :doc="content[`script.${ep}`]?.doc"
            :shots="shots"
            :characters="characters"
            :locations="locations"
            :outline="scriptOutline"
            :persist="persistScriptDoc"
            :focus="focus"
            @dirty="emit('script-dirty', $event)"
            @structure-confirm="emit('structure-confirm')"
          />
        </div>
        <div v-else-if="scriptTab === 'proof'" id="script-panel-proof" class="sfc-tabpanel" role="tabpanel" aria-labelledby="script-tab-proof" tabindex="0">
          <div class="sfc-switch" role="group" aria-label="校对视图">
            <button type="button" :class="{ 'is-on': proofMode === 'scenes' }" :aria-pressed="proofMode === 'scenes'" @click="proofMode = 'scenes'">
              按场校对
            </button>
            <button type="button" :class="{ 'is-on': proofMode === 'lines' }" :aria-pressed="proofMode === 'lines'" @click="proofMode = 'lines'">
              按句校对
            </button>
          </div>
          <ScriptCanvas
            :shots="shots"
            :script="script"
            :ep="ep"
            :selected-id="selectedId"
            :step="proofMode"
            @select="emit('select-shot', $event)"
            @update="emit('update', $event)"
          />
        </div>
        <div v-else id="script-panel-ledger" class="sfc-tabpanel" role="tabpanel" aria-labelledby="script-tab-ledger" tabindex="0">
          <div class="sfc-switch" role="group" aria-label="版本与连续性视图">
            <button type="button" :class="{ 'is-on': ledgerMode === 'version' }" :aria-pressed="ledgerMode === 'version'" @click="ledgerMode = 'version'">
              版本台账
            </button>
            <button type="button" :class="{ 'is-on': ledgerMode === 'state' }" :aria-pressed="ledgerMode === 'state'" @click="ledgerMode = 'state'">
              连续性检查
            </button>
          </div>
          <ContinuityBoard
            v-if="ledgerMode === 'state'"
            :content="content"
            :ep="ep"
            :total-episodes="totalEpisodes"
            :characters="characters"
            :locations="locations"
            :property-rows="projectProps"
            :shots="allShots"
            @apply="emit('apply', $event)"
            @select="emit('episode', $event)"
          />
          <ScriptCanvas
            v-else
            :shots="shots"
            :script="script"
            :ep="ep"
            :selected-id="selectedId"
            step="version"
            @select="emit('select-shot', $event)"
            @update="emit('update', $event)"
          />
        </div>
      </template>
    </div>

    <!-- 09 剧本审核 -->
    <div v-else-if="step === 'review'" class="sfc-board">
      <div class="sfc-kpis">
        <article class="sfc-kpi"><small>全剧覆盖</small><b>{{ reviewedEpisodes }}<em>/{{ totalEpisodes }} 集</em></b><span>有效审核范围</span></article>
        <article class="sfc-kpi"><small>待处理问题</small><b>{{ allOpen }}<em>条</em></b><span>其中严重 {{ severeOpen }} 条</span></article>
        <article class="sfc-kpi"><small>审核结论</small><b>{{ conclusions.total }}<em>条</em></b><span>按轮次计 · 通过 {{ conclusions.passed }} · 退回 {{ conclusions.returned }}</span></article>
        <article class="sfc-kpi"><small>正文覆盖</small><b>{{ writtenEpisodes }}<em>/{{ totalEpisodes }} 集</em></b><span>已写场次与台词</span></article>
      </div>

      <ReviewBoard
        :content="content"
        :ep="ep"
        :total-episodes="totalEpisodes"
        :characters="characters"
        :locations="locations"
        :shots="allShots"
        :episodes="episodeRows"
        :states="states"
        :reviews="reviews"
        :script-version="script?.version"
        :saving="saving"
        :operator="session.shortName"
        @apply="emit('apply', $event)"
        @locate="emit('locate', $event)"
        @episode="emit('episode', $event)"
        @review="emit('review-round', $event)"
      />
    </div>

    <!-- 10 剧本定稿 -->
    <div v-else class="sfc-board">
      <FinalBoard
        :content="content"
        :ep="ep"
        :total-episodes="totalEpisodes"
        :characters="characters"
        :locations="locations"
        :property-rows="projectProps"
        :shots="allShots"
        :episodes="episodeRows"
        :states="states"
        :reviews="reviews"
        :script="script"
        :versions="versions"
        :project-name="String(project?.name ?? '')"
        :saving="saving"
        :operator="session.shortName"
        :dirty="scriptDirty"
        @apply="emit('apply', $event)"
        @version-save="emit('version-save', $event)"
        @version-restore="emit('version-restore', $event)"
        @need-save="saveNeedNote"
        @final-confirm="onFinalConfirm"
        @handoff-confirm="onHandoffConfirm"
        @locate="emit('locate', $event)"
        @check-go="emit('check-go', $event)"
        @need-go="emit('need-go', $event)"
      />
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
      :last-episode-title="lastEpisodeLabel"
      :ep="ep"
      :content="content"
      :start-cast-id="editorCastId || startCastId"
      :focus-key="editorFocus"
      @close="editorOpen = false"
      @apply="applyContent"
    />

    <NovelSourcePanel
      :open="novelSourceOpen"
      :source="novelSource"
      :fallback="novelMeta"
      :loading="novelSourceLoading"
      :issue="novelSourceIssue"
      @close="novelSourceOpen = false"
    />
  </section>
</template>

<script setup lang="ts">
/** 剧本阶段中央工作区：六个工作区共用同一份项目数据，只切换视图，不跳独立页面。 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import type { Row } from '../../../../services/types.ts'
import { castEditorKey, missingCastFields } from '../domain/cast-fields'
import ScriptCanvas from './ScriptCanvas.vue'
import ScriptDocEditor from './ScriptDocEditor.vue'
import CreationEditor from '../components/CreationEditor.vue'
import CreationEntry from '../components/CreationEntry.vue'
import NovelSourcePanel from '../components/NovelSourcePanel.vue'
import EpisodePlanBoard from '../components/EpisodePlanBoard.vue'
import EpisodeChainBoard from '../components/EpisodeChainBoard.vue'
import ReviewBoard from '../components/ReviewBoard.vue'
import FinalBoard from '../components/FinalBoard.vue'
import ContinuityBoard from '../components/ContinuityBoard.vue'
import { auditScriptFlow, auditStorySteps, type FlowAudit } from '../audit'
import { episodeStateText, stepDone } from '../../../../composables/episodeState'
import { buildReviewIssues, openIssueCount, reviewedEpisodeSet, writtenEpisodeSet } from '../review'
import { readStoryPlan, readStoryRelations, type StoryRelation } from '../domain/contracts'
import { buildStoryFieldViews, moveRow, readStoryEventLines, readStoryEvents, writeStoryEventLines, type StoryDraft, type StoryEventLine, type StoryFieldKey, type StoryFieldView } from '../domain/story-fields'
import { checkReviewGate, checkStoryGate, type GateResult } from '../domain/gates'
import { readReviewRounds, type ReviewRound } from '../domain/review-center'
import { countReviewConclusions } from '../domain/review-track'
import { readEpisodeBoard } from '../domain/episode-plan'
import type { EntryStartPayload } from '../domain/entry-draft'
import type { NovelCastProfile } from '../domain/novel-analysis'
import type { NovelImportMeta } from '../domain/novel-import'
import { readNovelSource, readNovelSourceIssue, type NovelSourceSnapshot } from '../domain/novel-source'
import { ensureStoryTrace, logStoryFlow, storyFlowText } from '../domain/story-flow'
import { parseScriptDoc, readScriptDoc, type ScriptOutline } from '../domain/episode-script'
import { scriptStatusLabel, scriptVersionText } from '../domain/script-status'
import { scriptTrack, scriptTrackNextLabel } from '../domain/script-progress'
import type { FinalCheckTarget, FinalRecord, HandoffSnapshot, NeedKey } from '../domain/final-cut'
import { useSessionStore } from '../../../../stores/session'
import type { ScriptVersionRecord } from '../versions'
import {
  secondsOf,
  stageOf,
  storyCreationSteps,
} from '../helpers'

const props = defineProps<{
  step: string
  project?: Row
  saving?: boolean
  content: Record<string, Record<string, string>>
  startCastId?: string
  /** 素材页点「去补档案」带过来的请求；at 变化就打开对应人物的编辑面板。 */
  openCastFor?: { id: string; at: number } | null
  script?: Row
  shots: Row[]
  allShots: Row[]
  ep: number
  selectedId: string
  episodeRows: Row[]
  states: Row[]
  reviews: Row[]
  characters: Row[]
  /** 小说分析人物建档状态；由主页面统一编排，画布只负责显示与阻断说明。 */
  castImportState?: {
    status: 'idle' | 'loading' | 'ready' | 'partial' | 'failed'
    done: number
    total: number
    failed: string[]
    message: string
  }
  locations: Row[]
  creativePlans: Row[]
  briefs: Row[]
  timeline?: Row
  audit?: FlowAudit
  versions: ScriptVersionRecord[]
  episodePlanLocked?: boolean
  /** 分集规划确认门禁：主页面按故事门禁同一口径算好，本页只负责显示与拦截。 */
  episodeGate: GateResult
  projectProps?: Row[]
  scriptDirty?: boolean
  focus?: { ep: number; scene?: string; block?: string; at: number } | null
}>()

const emit = defineEmits<{
  (event: 'select', key: string): void
  (event: 'apply', payload: { scope: string; id?: string; source: 'manual' | 'ai' | 'auto'; values: Record<string, string> }): void
  (event: 'entry-cast', cast: NovelCastProfile[]): void
  (event: 'notice', message: string): void
  (event: 'story-confirm'): void
  (event: 'episode-confirm'): void
  (event: 'cast-create'): void
  (event: 'cast-retry'): void
  (event: 'cast-delete', id: string): void
  (event: 'review'): void
  (event: 'review-round', payload: ReviewRoundPayload): void
  (event: 'locate', payload: { ep: number; scene?: string; block?: string }): void
  (event: 'check-go', target: FinalCheckTarget): void
  (event: 'need-go', group: NeedKey): void
  (event: 'episode', ep: number): void
  (event: 'cast', id: string): void
  (event: 'cast-fix-done'): void
  (event: 'select-shot', id: string): void
  (event: 'update', payload: { id: string; field: 'desc' | 'line'; value: string }): void
  (event: 'version-save', payload: { name: string; reason: string }): void
  (event: 'version-restore', id: string): void
  (event: 'final-confirm', payload: { at: string; record: FinalRecord }): void
  (event: 'handoff-confirm', payload: { at: string; note: string; snapshot: HandoffSnapshot }): void
  (event: 'script-dirty', value: boolean): void
  (event: 'structure-confirm'): void
}>()

/** 剧本状态：定稿后显示「已定稿」，其余原始状态统一翻成中文。 */
const scriptStatusLabelText = computed(() =>
  scriptStatusLabel(props.script, Boolean(props.content['final.confirm']?.confirmed)),
)

const scriptTab = ref<'doc' | 'proof' | 'ledger'>('doc')
/** 页签从五个收到三个：写作、校对、版本台账三类场景互不重叠，页内再用分段开关细化视图。 */
const proofMode = ref<'scenes' | 'lines'>('scenes')
const ledgerMode = ref<'version' | 'state'>('version')

/** 三个视图页签：面板编号固定，页签才有稳定的控制目标，读屏不至于读到一个空标签页列表。 */
const SCRIPT_TABS: Array<{ key: 'doc' | 'proof' | 'ledger'; label: string; panel: string }> = [
  { key: 'doc', label: '正文', panel: 'script-panel-doc' },
  { key: 'proof', label: '校对', panel: 'script-panel-proof' },
  { key: 'ledger', label: '版本与连续性', panel: 'script-panel-ledger' },
]

/** 左右方向键在页签间移动，符合标签页控件的键盘习惯。 */
function cycleScriptTab(delta: number) {
  const index = SCRIPT_TABS.findIndex((tab) => tab.key === scriptTab.value)
  const next = SCRIPT_TABS[(index + delta + SCRIPT_TABS.length) % SCRIPT_TABS.length]
  scriptTab.value = next.key
  void nextTick(() => document.getElementById(`script-tab-${next.key}`)?.focus())
}
const session = useSessionStore()

/** 审核定位到正文时，强制回到结构化正文页签，否则高亮落在看不见的页签里。 */
watch(
  () => props.focus?.at,
  () => {
    if (props.focus) scriptTab.value = 'doc'
  },
)

interface ReviewRoundPayload {
  scope: '全剧' | '单集'
  ep: number
  result: '通过' | '退回'
  note: string
  round: ReviewRound
}const VIEWS: Record<string, { title: string; desc: string }> = {
  task: { title: '剧本创作 · 创作首页', desc: '新作品从零开始选创作方式；已有内容从上次停下的集继续。' },
  idea: { title: '剧本创作 · 故事概述', desc: '用一句话、梗概、主题与背景确定故事要讲什么。' },
  story: { title: '剧本创作 · 故事主线', desc: '把主线、支线、冲突、转折与结局写成可分集的完整结构。' },
  cast: { title: '剧本创作 · 人物体系', desc: '人物档案、动机、关系变化与出场范围集中管理。' },
  relations: { title: '剧本创作 · 人物关系', desc: '按关系类型、起始集次与变化节点维护可追踪的人物关系。' },
  plot: { title: '剧本创作 · 关键事件', desc: '按事件时间顺序梳理关键动作、转折与高潮。' },
  ending: { title: '剧本创作 · 结局', desc: '确定收束方式、最后一场与回扣开场的余味。' },
  state: { title: '剧本创作 · 创作规划', desc: '确定集数、单集时长、整体节奏与人物发展节点。' },
  episode: { title: '剧本创作 · 分集规划', desc: '逐集确认集名、剧情目标、核心冲突与结尾悬念。' },
  script: { title: '剧本创作 · 分集剧本', desc: '按集 → 场次 → 动作与对白组织正文，改动进入保存队列。' },
  review: { title: '剧本创作 · 剧本审核', desc: '按故事、人物、分集、场次与内容质量定位问题并留下处理记录。' },
  deliver: { title: '剧本创作 · 剧本定稿', desc: '先过定稿前检查（本页确认定稿的操作条件），再确认定稿；六区进度按整块算，生产需求交接单独一张卡，不影响定稿结论。' },
}

const view = computed(() => VIEWS[props.step] ?? VIEWS.task)
const storyTabs = stageOf('script').steps.filter((item) => storyCreationSteps.includes(item.key))
const storyGroupActive = computed(() => storyCreationSteps.includes(props.step))
const activeStoryTab = computed(() => storyTabs.find((item) => item.key === props.step) ?? storyTabs[0])
const pageTitle = computed(() => (storyGroupActive.value ? '故事创作' : view.value.title))
const pageDesc = computed(() =>
  storyGroupActive.value ? `${activeStoryTab.value.label}：${view.value.desc}` : view.value.desc,
)
/**
 * 故事创作二级页签按自己的字段判状态：六区的 key 与页签 key 不是一套，直接查会全落到「待开始」。
 */
function storyTabState(key: string): string {
  const step = storySteps.value[key]
  if (step) {
    if (step.state === 'done') return '已成稿'
    return step.state === 'partial' ? '待完善' : '待开始'
  }
  const item = audit.value.items.find((row) => row.key === key)
  if (!item) return '待开始'
  if (item.state === 'done') return '已成稿'
  if (item.state === 'review') return '待确认'
  return item.state === 'partial' ? '待完善' : '待开始'
}

/** 手动编辑与按模板起草共用同一个右侧面板。 */
const editorOpen = ref(false)
const editorMode = ref<'manual' | 'ai'>('manual')
const editorStep = ref('')
const editorFocus = ref('')
const editableSteps = ['idea', 'story', 'cast', 'relations', 'plot', 'ending', 'state', 'episode']

function openEditor(mode: 'manual' | 'ai', target = props.step, focusKey = '') {
  editorStep.value = target
  editorMode.value = mode
  editorFocus.value = focusKey
  editorOpen.value = true
}

/** 顶栏「手动编辑」：关键事件步骤要编辑的是故事事件，不是某一集的场次。 */
function openManual() {
  if (props.step === 'plot') {
    openEditor('manual', 'story', 'events')
    return
  }
  openEditor('manual')
}

/** 编辑面板提交：关闭弹层后统一交给页面写入工作区内容。 */
function applyContent(payload: { scope: string; id?: string; source: 'manual' | 'ai' | 'auto'; values: Record<string, string> }) {
  editorOpen.value = false
  emit('apply', payload)
}

/** 结构化正文自动保存；直接写回本集内容，不经过编辑弹层。 */
async function persistScriptDoc(doc: string) {
  emit('apply', { scope: `script.${props.ep}`, source: 'auto', values: { doc } })
}

const docEditor = ref<{ flush?: () => Promise<boolean> } | null>(null)

/** 切集前由父级调用，先把未保存的正文写回工作区。 */
async function flushScript(): Promise<boolean> {
  if (!docEditor.value?.flush) return true
  return docEditor.value.flush()
}

defineExpose({ flushScript })

/** 本集大纲同时作为场次结构生成与逐场生成的上游依据。 */
const scriptOutline = computed<ScriptOutline>(() => {
  const plan = displayEpisodes.value.find((row) => row.no === props.ep)
  return {
    title: String(plan?.title ?? ''),
    goal: String(plan?.goal ?? ''),
    conflict: String(plan?.conflict ?? ''),
    events: String(plan?.events ?? ''),
    hook: String(plan?.hook ?? ''),
    characters: String(plan?.characters ?? ''),
  }
})

const episodeState = computed(() => props.states.find((row) => Number(row.no) === props.ep))
const episodeStateLine = computed(() => episodeStateText(episodeState.value))
const chosenPlan = computed(() => props.creativePlans.find((row) => row.chosen) ?? props.creativePlans[0])
const ideaValues = computed(() => props.content.idea ?? {})
const storyValues = computed(() => props.content.story ?? {})
const displayCharacters = computed(() =>
  props.characters.map((row) => ({ ...row, ...(props.content[`cast.${row.id}`] ?? {}) })),
)
const displayEpisodes = computed(() => readEpisodeBoard(props.content, props.episodeRows, Number(props.project?.episodes ?? 0)))
/** 故事结局要指全剧最后一集：以分集规划的最大集号为准，项目集数字段可能落后于实际集数。 */
const lastEpisodeLabel = computed(() => {
  const numbers = displayEpisodes.value.map((row) => Number(row.no)).filter((no) => Number.isFinite(no) && no > 0)
  const last = numbers.length ? Math.max(...numbers) : Number(props.project?.episodes ?? props.ep)
  return `第 ${last || props.ep} 集`
})
const activeEpisode = computed(() => {
  const plan = displayEpisodes.value.find((row) => row.no === props.ep)
  if (!plan) return undefined
  const sourceNo = plan.sourceNos[0] ?? plan.no
  const row = props.episodeRows.find((item) => Number(item.no) === sourceNo)
  return { ...(row ?? {}), ...plan, scenes: row?.scenes, shots: row?.shots, duration: row?.duration, timeline: row?.timeline, status: row?.status || plan.status }
})
/* 七项故事字段：正式值只认故事方案本身，方向与简报只作起草素材，不冒充已写。 */
const storyDrafts = computed<Partial<Record<StoryFieldKey, StoryDraft>>>(() => {
  const plan = chosenPlan.value
  const brief = String(props.briefs[0]?.note ?? '').trim()
  const titles = displayEpisodes.value
    .slice(0, 8)
    .map((row) => String(row.title ?? '').trim())
    .filter(Boolean)
  const last = displayEpisodes.value.at(-1)
  const lastTitle = last && String(last.title ?? '').trim() && String(last.title).trim() !== `第 ${last.no} 集` ? `《${String(last.title).trim()}》` : ''
  return {
    oneLine: { value: String(plan?.selling ?? ''), source: '创意方向的卖点' },
    synopsis: { value: brief, source: '创作简报' },
    theme: { value: String(plan?.theme ?? ideaValues.value.theme ?? ''), source: '创意方向的主题' },
    background: { value: brief, source: '创作简报' },
    mainline: { value: titles.length ? `前八集依次铺开：${titles.join('、')}` : '', source: '分集标题' },
    conflict: { value: String(plan?.risk ?? ''), source: '创意方向的风险项' },
    ending: { value: last ? `第 ${last.no} 集${lastTitle}收束全剧` : '', source: '分集规划' },
  }
})
const storyViews = computed(() => buildStoryFieldViews(storyValues.value, storyDrafts.value))
const storyMissing = computed(() => storyViews.value.filter((row) => row.missing).length)
/** 标题下的小字说真话：还差几项就直说，别写成「已写入故事方案」。 */
const storyHeadline = computed(() => {
  if (storyMissing.value) {
    const written = storyViews.value.length - storyMissing.value
    return `七项故事字段已写 ${written} 项，还差 ${storyMissing.value} 项；点字段旁的「去补」直接补写`
  }
  return chosenPlan.value ? `当前采用的创意方案 · 评分 ${chosenPlan.value.score}` : '七项故事字段已齐备'
})
function storyRows(keys: StoryFieldKey[]): StoryFieldView[] {
  return keys
    .map((key) => storyViews.value.find((row) => row.key === key))
    .filter((row): row is StoryFieldView => Boolean(row))
}
function storyText(row: { value: string; missing: boolean }) {
  if (!row.missing) return row.value
  return row.value ? `待补 · ${row.value}` : '待补'
}
function openStoryField(key: StoryFieldKey) {
  openEditor('manual', 'story', key)
}

/** 人物档案的缺口：与定稿页需求用同一份字段表，卡片上直接告诉人还缺哪几项。 */
function castGaps(person: Row) {
  return missingCastFields(person, props.content[`cast.${person.id}`] ?? {})
}
const editorCastId = ref('')
function openCastEditor(person: Row) {
  editorCastId.value = String(person.id)
  openEditor('manual', 'cast', castEditorKey(castGaps(person)[0]?.key ?? ''))
}
// 从素材页「去补档案」过来：切到人物体系后直接把这位人物的编辑面板打开。
watch(
  () => props.openCastFor?.at,
  () => {
    const request = props.openCastFor
    if (!request) return
    const person = props.characters.find((row) => String(row.id) === request.id)
    if (person) openCastEditor(person)
    else {
      editorCastId.value = request.id
      openEditor('manual', 'cast')
    }
    emit('cast-fix-done')
  },
  { immediate: true },
)

/** 门禁逐项给落点：缺字段就地开编辑面板，人物、关系、事件去各自页，不让红字只能看。 */
function goStoryGate(key: string) {
  if (key === 'story') {
    const first = storyViews.value.find((row) => row.missing)
    if (first) openStoryField(first.key as StoryFieldKey)
    return
  }
  if (key === 'cast') emit('select', 'cast')
  else if (key === 'relations') emit('select', 'relations')
  else if (key === 'events') emit('select', 'plot')
}

/** 正文写到第几集：分集记录为空但正文已有场次时，页头不能还显示 0 集。 */
const writtenThrough = computed(() => {
  let last = 0
  for (const [key, value] of Object.entries(props.content ?? {})) {
    const matched = /^script\.(\d+)$/.exec(key)
    if (!matched) continue
    if (parseScriptDoc(value?.doc).scenes.length) last = Math.max(last, Number(matched[1]))
  }
  return last
})
const episodeCount = computed(() => Math.max(props.episodeRows.length, writtenThrough.value))
const episodeCountHint = computed(() =>
  props.episodeRows.length >= writtenThrough.value
    ? `按项目分集记录统计，共 ${props.episodeRows.length} 集`
    : `分集记录 ${props.episodeRows.length} 集，正文已写到第 ${writtenThrough.value} 集，按正文口径显示`,
)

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
    shots: props.allShots,
    script: props.script,
    content: props.content,
    ep: props.ep,
  }),
)

const storySteps = computed(() =>
  auditStorySteps({
    project: props.project,
    content: props.content,
    characters: props.characters,
  }),
)

const storyEvents = computed(() => readStoryEvents(storyValues.value.events))
const storyEventLines = computed(() => readStoryEventLines(storyValues.value.events))

/* 关键事件就地编辑：草稿保留空行，落库时再按行整理。 */
const eventDraft = ref<StoryEventLine[] | null>(null)
const eventRows = computed(() => eventDraft.value ?? storyEventLines.value)
function saveStoryEvents(rows: StoryEventLine[]) {
  eventDraft.value = rows
  emit('apply', { scope: 'story', source: 'auto', values: { events: writeStoryEventLines(rows) } })
}
function addStoryEvent() {
  saveStoryEvents([...eventRows.value, { episode: null, text: '' }])
}
function onStoryEventInput(index: number, event: Event) {
  const rows = [...eventRows.value]
  rows[index] = { ...rows[index], text: (event.target as HTMLInputElement).value }
  saveStoryEvents(rows)
}
function onStoryEventEpisode(index: number, event: Event) {
  const raw = (event.target as HTMLSelectElement).value
  const rows = [...eventRows.value]
  rows[index] = { ...rows[index], episode: raw ? Number(raw) : null }
  saveStoryEvents(rows)
}

/* 删除给八秒撤销，和写作区删块的口径一致；顺序改动直接生效，可再挪回来。 */
const eventUndo = ref<{ label: string; row: StoryEventLine; index: number } | null>(null)
let eventUndoTimer: ReturnType<typeof setTimeout> | undefined
function dismissEventUndo() {
  if (eventUndoTimer) clearTimeout(eventUndoTimer)
  eventUndoTimer = undefined
  eventUndo.value = null
}
function removeStoryEvent(index: number) {
  const row = eventRows.value[index]
  if (row === undefined) return
  saveStoryEvents(eventRows.value.filter((_, at) => at !== index))
  if (!row.text.trim()) return
  dismissEventUndo()
  const brief = row.text.trim().length > 16 ? `${row.text.trim().slice(0, 16)}…` : row.text.trim()
  eventUndo.value = { label: `已删除第 ${index + 1} 件：${brief}`, row, index }
  eventUndoTimer = setTimeout(() => {
    eventUndo.value = null
    eventUndoTimer = undefined
  }, 8000)
}
function undoEventRemove() {
  const item = eventUndo.value
  dismissEventUndo()
  if (!item) return
  const rows = [...eventRows.value]
  rows.splice(Math.min(item.index, rows.length), 0, item.row)
  saveStoryEvents(rows)
}
function moveStoryEvent(index: number, delta: number) {
  const rows = moveRow(eventRows.value, index, index + delta)
  if (rows === eventRows.value) return
  saveStoryEvents(rows)
  dismissEventUndo()
}
onBeforeUnmount(dismissEventUndo)
// 外部（例如右栏生成）改了事件时同步草稿；自己保存引起的回流不打断输入中的空行。
watch(
  () => storyValues.value.events,
  (value) => {
    const parsed = readStoryEventLines(value)
    const current = (eventDraft.value ?? []).filter((row) => row.text.trim())
    if (writeStoryEventLines(parsed) !== writeStoryEventLines(current)) eventDraft.value = parsed
  },
)
/** 关系编辑器要留住空行；故事卡、关系图与门禁只看双方都写了的关系。 */
const storyRelationRows = computed<StoryRelation[]>(() => readStoryRelations(props.content, { includeBlank: true }))
const storyRelations = computed<StoryRelation[]>(() => storyRelationRows.value.filter((row) => row.from && row.to))
const relationNodes = computed(() => [...new Set(storyRelations.value.flatMap((row) => [row.from, row.to]).filter(Boolean))])
/** 门禁只认正式故事字段：方向与简报能帮起草，但不能替方案过检。 */
const storyGateBase = computed(() =>
  checkStoryGate({
    story: readStoryPlan(props.content),
    characterCount: props.characters.length,
    relationCount: storyRelations.value.filter((row) => row.from && row.to).length,
    eventCount: storyEvents.value.length,
  }),
)
/** 小说人物建档是异步的：建档中或失败时不能把零人物说成“内容缺失”，要给出当前真实状态。 */
const storyGate = computed(() => {
  const base = storyGateBase.value
  const state = props.castImportState
  if (!state || state.status === 'idle' || state.status === 'ready') return base
  const castCheck = base.checks.find((check) => check.key === 'cast')
  if (!castCheck || castCheck.ok) return base
  const note = state.status === 'loading'
    ? `人物建档中 ${state.done}/${state.total || '—'}`
    : state.status === 'partial'
      ? state.message || '部分人物建档失败'
      : state.message || '人物建档失败，可重试或手工新增'
  const checks = base.checks.map((check) => (check.key === 'cast' ? { ...check, note } : check))
  const blockers = checks.filter((check) => !check.ok).map((check) => `${check.label}：${check.note}`)
  return { ok: blockers.length === 0, checks, blockers }
})
const castImportNotice = computed(() => {
  const state = props.castImportState
  if (!state || state.status === 'idle' || state.status === 'ready') return ''
  if (state.status === 'loading') return `正在按小说分析建立人物档案：${state.done}/${state.total || '—'}。故事方案已写入，人物建档完成后即可确认。`
  if (state.status === 'partial') return `部分人物建档失败：${state.failed.join('、')}。已成功的人物不会丢失，可重试失败人物或手工新增。`
  return state.message || '人物建档失败，故事方案仍保留；请重试建档或手工新增人物。'
})
watch(
  () => `${storyGate.value.ok}|${storyGate.value.blockers.join('|')}`,
  (value, previous) => {
    if (value === previous) return
    logStoryFlow('story.gate', {
      ok: storyGate.value.ok,
      checks: storyGate.value.checks.map((check) => `${check.key}:${check.ok ? '通过' : check.note}`),
      castStatus: props.castImportState?.status ?? 'idle',
    }, storyGate.value.ok ? 'info' : 'warn')
  },
)

const blockedEpisodes = computed(() => props.states.filter((row) => row.blocked).length)

const totalEpisodes = computed(() => {
  // 草稿态项目记录常还是 4 集，创作规划与集纲已定到 20 集：取最大值，审核页才看得到全剧的集。
  const digits = (value: unknown) => Number(String(value ?? '').replace(/[^\d]/g, '')) || 0
  const board = readEpisodeBoard(props.content, props.episodeRows, Number(props.project?.episodes ?? 0))
  return Math.max(
    1,
    Number(props.project?.episodes ?? 0),
    Number(props.script?.episodes ?? 0),
    props.episodeRows.length,
    digits(props.content.story?.targetEpisodes),
    digits(props.content['episode.board']?.targetCount),
    board.length,
  )
})
/** 事件标集号时不让人选择还不存在的集，最多列出 30 集。 */
const episodeNumbers = computed(() => Array.from({ length: Math.min(totalEpisodes.value, 30) }, (_, at) => at + 1))
const reviewIssues = computed(() =>
  buildReviewIssues({
    project: props.project,
    content: props.content,
    episodes: props.episodeRows,
    shots: props.allShots,
    states: props.states,
    reviews: props.reviews,
    characters: props.characters,
    totalEpisodes: totalEpisodes.value,
  }),
)
const reviewedEpisodes = computed(() => reviewedEpisodeSet(props.reviews, totalEpisodes.value, props.content).length)
const writtenEpisodes = computed(() =>
  writtenEpisodeSet({ episodes: props.episodeRows, content: props.content }).length,
)

/** 单集正文统量：场次、对白与字数直接从结构化正文读，与编辑器里的内容同源。 */
function episodeDocStats(no: number) {
  const doc = readScriptDoc(props.content, no)
  let dialogue = 0
  let words = 0
  for (const scene of doc.scenes) {
    for (const block of scene.blocks) {
      if (block.type === 'dialogue') dialogue += 1
      words += String(block.text ?? '').replace(/\s/g, '').length
    }
  }
  return { scenes: doc.scenes.length, dialogue, words }
}

/** 系统生成的「第 N 集」占位名不当作集名，避免标题、列表与集号重复。 */
function cleanEpisodeTitle(title: unknown, no: number) {
  const text = String(title ?? '').trim()
  return text === `第 ${no} 集` ? '' : text
}

/** 集纲目标常带「第 N 集《…》：」前缀，当行标题时先剥掉这层壳。 */
function goalBrief(goal: unknown, no: number) {
  return String(goal ?? '')
    .trim()
    .replace(new RegExp(`^第\\s*${no}\\s*集\\s*(《[^》]*》)?\\s*[：:]\\s*`), '')
    .replace(/^[「『"“]\s*/, '')
    .replace(new RegExp(`^第\\s*${no}\\s*集\\s*[」』"”]\\s*`), '')
    .trim()
}

/**
 * 创作首页的稿件台账：只按集记录「正文写到哪」，
 * 不再复用六区完成度，避免首页与左侧导航各自解释一套进度。
 */
const episodeLedger = computed(() => {
  const total = Math.max(1, totalEpisodes.value)
  const reviewed = new Set(reviewedEpisodeSet(props.reviews, total, props.content))
  return Array.from({ length: total }, (_, index) => {
    const no = index + 1
    const plan = displayEpisodes.value.find((row) => row.no === no)
    const record = props.episodeRows.find((row) => Number(row.no) === no)
    const stats = episodeDocStats(no)
    const passed = reviewed.has(no)
    const title = cleanEpisodeTitle(plan?.title || record?.title, no)
    const goal = goalBrief(plan?.goal, no)
    return {
      no,
      title,
      /** 没有集名时用例纲开头当行标题：四集都写「未命名」等于没信息。 */
      heading: title || (goal ? `集纲：${goal.slice(0, 24)}` : '集纲还没写'),
      note: stats.scenes
        ? `${stats.scenes} 场 · ${stats.dialogue} 段对白 · 约 ${stats.words} 字`
        : title && goal
          ? `集纲：${goal.slice(0, 24)}`
          : '正文还没开稿',
      state: passed ? '已过审' : stats.scenes ? '写作中' : '未开稿',
      tone: passed ? 'done' : stats.scenes ? 'active' : 'idle',
      written: stats.scenes > 0,
    }
  })
})
const episodeWrittenCount = computed(() => episodeLedger.value.filter((row) => row.written).length)

const homeNow = computed(() => episodeDocStats(props.ep))
/** 集名等于「第 N 集」时是系统占位，标题里不再重复一遍。 */
const homeEpisodeTitle = computed(() => cleanEpisodeTitle(activeEpisode.value?.title, props.ep))
const homeNowLine = computed(() =>
  homeNow.value.scenes
    ? `本集正文 ${homeNow.value.scenes} 场、${homeNow.value.dialogue} 段对白，约 ${homeNow.value.words} 字。`
    : '本集还没有正文；分集规划已定集纲，可以从第一场写起。',
)

/** 本集状态与色调直接取台账同一行，首页、分集剧本与台账不各算一套。 */
const homeNowRow = computed(() => episodeLedger.value.find((row) => row.no === props.ep))
const homeNowState = computed(() => homeNowRow.value?.state ?? '未开稿')
const homeNowTone = computed(() => homeNowRow.value?.tone ?? 'idle')

const plannedEpisodeCount = computed(() =>
  displayEpisodes.value.filter((row) => String(row.goal ?? '').trim()).length,
)
const storyLineReady = computed(() => Boolean(String(storyValues.value.oneLine || ideaValues.value.premise || '').trim()))

/** 三个创作起点：故事、分集、正文。只负责带路，不在首页展开表单。 */
const homeEntries = computed(() => [
  {
    key: 'story',
    no: '01',
    title: '从故事开始',
    desc: '先把故事说成一句话，再立人物与关键事件；后面每一集的正文都从这里取素材。',
    state: `一句话${storyLineReady.value ? '已写' : '未写'} · 人物 ${displayCharacters.value.length} 位`,
    action: '进入故事创作',
    go: () => emit('select', 'story'),
  },
  {
    key: 'episode',
    no: '02',
    title: '先定分集',
    desc: '定总集数，再逐集写目标、核心冲突与结尾悬念；正文才知道每一集写到哪为止。',
    state: `已定 ${plannedEpisodeCount.value}/${episodeLedger.value.length} 集集纲`,
    action: '进入分集规划',
    go: () => emit('select', 'episode'),
  },
  {
    key: 'script',
    no: '03',
    title: '直接写正文',
    desc: '不先补设定，从第一集第一场写起；写过的集会留在分集剧本的全剧稿件里。',
    state: episodeWrittenCount.value ? `已开稿 ${episodeWrittenCount.value} 集` : '还没有开稿的集',
    action: episodeWrittenCount.value ? `继续第 ${props.ep} 集` : '写第 1 集',
    go: () => openEpisodeScript(episodeWrittenCount.value ? props.ep : 1),
  },
])
const ledgerOpen = ref(false)

/** 是否已有创作底子：一句话、梗概、集纲或正文任一存在，就不再显示「从零开始」。 */
const hasCreationBasics = computed(
  () =>
    storyLineReady.value ||
    Boolean(String(storyValues.value.synopsis ?? '').trim()) ||
    plannedEpisodeCount.value > 0 ||
    episodeWrittenCount.value > 0,
)

/** 导入来源：只存章节标题、字数与摘要，用于原稿按钮与跨设备降级提示。 */
const novelMeta = computed<NovelImportMeta | null>(() => {
  const row = props.content['novel.import']
  if (!row) return null
  try {
    const chapters = JSON.parse(row.chapters || '[]') as NovelImportMeta['chapters']
    if (!Array.isArray(chapters) || !chapters.length) return null
    return {
      fileName: String(row.fileName ?? ''),
      fileType: String(row.fileType ?? ''),
      charCount: Number(row.charCount) || 0,
      chapterCount: Number(row.chapterCount) || chapters.length,
      chapters,
      importedAt: String(row.importedAt ?? ''),
    }
  } catch {
    return null
  }
})
const hasImportedNovel = computed(() => Boolean(novelMeta.value))
const novelSourceOpen = ref(false)
const novelSourceLoading = ref(false)
const novelSourceIssue = ref('')
const novelSource = ref<NovelSourceSnapshot | null>(null)
const entryRollback = ref(false)
const rollbackReturn = ref('task')

function currentProjectId(): string {
  return String(props.project?.recordId || props.project?.id || '')
}

async function openNovelSource() {
  novelSourceOpen.value = true
  novelSourceIssue.value = readNovelSourceIssue(currentProjectId())
  if (novelSource.value) return
  novelSourceLoading.value = true
  try {
    novelSource.value = await readNovelSource(currentProjectId())
    if (!novelSource.value && !novelSourceIssue.value) {
      novelSourceIssue.value = '本机没有找到这份原稿的全文；故事内容不受影响，可回到改编入口重新导入。'
    }
  } finally {
    novelSourceLoading.value = false
  }
}

async function copyDiagnostics() {
  const text = storyFlowText(currentProjectId())
  try {
    await navigator.clipboard.writeText(text)
    emit('notice', '已复制故事链路诊断信息')
  } catch {
    emit('notice', '浏览器未允许自动复制，请打开控制台查看“故事链路”日志')
  }
}

/** 回撤只回入口，不立刻清空已有故事；重新提交时才覆盖方案与分集建议。 */
function startRollback() {
  rollbackReturn.value = props.step || 'task'
  entryRollback.value = true
  emit('select', 'task')
}

function cancelRollback() {
  entryRollback.value = false
  emit('select', rollbackReturn.value || 'task')
}

watch(
  () => props.project?.recordId || props.project?.id,
  () => {
    novelSource.value = null
    novelSourceIssue.value = ''
    novelSourceOpen.value = false
    entryRollback.value = false
  },
)

/**
 * 从零开始：入口组件只负责校验与导入，这里把故事起点与分集规划一次写入。
 * 目标集数必须同时落故事与分集规划，否则分集规划会继续按项目建档集数显示。
 */
function onEntrySubmit(payload: EntryStartPayload) {
  entryRollback.value = false
  const projectId = currentProjectId()
  ensureStoryTrace(projectId)
  logStoryFlow('story.apply', {
    scope: 'entry.submit',
    method: payload.method,
    storyFields: Object.keys(payload.story ?? {}).length,
    characters: payload.cast?.length ?? 0,
    relations: payload.relationRows?.length ?? 0,
    boardItems: payload.boardItems ? payload.boardItems.length : 0,
    goStep: payload.goStep,
  })
  const values: Record<string, string> = {
    ...(payload.story ?? {}),
    targetEpisodes: String(payload.targetEpisodes),
  }
  if (payload.theme) values.theme = payload.theme
  if (payload.oneLine) values.oneLine = payload.oneLine
  if (payload.synopsis) values.synopsis = payload.synopsis
  if (!values.targetDuration && props.project?.duration) values.targetDuration = String(props.project.duration)
  emit('apply', { scope: 'story', source: 'manual', values })
  logStoryFlow('story.apply', { scope: 'story', fields: Object.keys(values).length })

  if (payload.relationRows?.length) {
    emit('apply', {
      scope: 'story.relationships',
      source: 'auto',
      values: { items: JSON.stringify(payload.relationRows) },
    })
    logStoryFlow('story.apply', { scope: 'story.relationships', fields: payload.relationRows.length })
  }

  const board: Record<string, string> = { targetCount: String(payload.targetEpisodes) }
  if (payload.boardItems) board.items = payload.boardItems
  emit('apply', { scope: 'episode.board', source: 'manual', values: board })

  if (payload.importMeta) {
    try {
      const meta = JSON.parse(payload.importMeta) as Record<string, unknown>
      emit('apply', {
        scope: 'novel.import',
        source: 'manual',
        values: {
          fileName: String(meta.fileName ?? ''),
          fileType: String(meta.fileType ?? ''),
          charCount: String(meta.charCount ?? ''),
          chapterCount: String(meta.chapterCount ?? ''),
          chapters: JSON.stringify(meta.chapters ?? []),
          importedAt: String(meta.importedAt ?? ''),
        },
      })
    } catch {
      emit('apply', { scope: 'novel.import', source: 'manual', values: { meta: payload.importMeta } })
    }
  }
  emit('entry-cast', payload.cast ?? [])
  if (payload.analysisSummary) emit('notice', payload.analysisSummary)
  logStoryFlow('story.apply', { scope: 'select', step: payload.goStep, cast: payload.cast?.length ?? 0 })
  emit('select', payload.goStep)
}

/** 点集号：先切到该集，再进入分集剧本，两件事合成一个动作。 */
function openEpisodeScript(no: number) {
  if (no !== props.ep) emit('episode', no)
  emit('select', 'script')
}

/**
 * 分集剧本推进轨道：本集体量、全剧已写几集、下一待写集。
 * 二十集逐集写作时，这一页只知道自己停在第几集，看不到全剧还剩哪些集没写。
 */
/**
 * 轨道集数取「项目集数 / 创作规划目标 / 集纲目标 / 已排集纲行数」最大值：
 * 项目记录常常还是草稿集数（4 集），而创作规划已经定到 20 集，只按项目记录算会显示 4 集。
 */
const trackTotal = computed(() => {
  const digits = (value: unknown) => Number(String(value ?? '').replace(/[^\d]/g, '')) || 0
  const board = readEpisodeBoard(props.content, props.episodeRows, Number(props.project?.episodes ?? 0))
  return Math.max(totalEpisodes.value, digits(props.content.story?.targetEpisodes), digits(props.content['episode.board']?.targetCount), board.length)
})
const track = computed(() =>
  scriptTrack({
    total: trackTotal.value,
    written: writtenEpisodeSet({ episodes: props.episodeRows, content: props.content }),
    ep: props.ep,
  }),
)
const trackPercent = computed(() => Math.round((track.value.writtenCount / Math.max(1, track.value.total)) * 100))
const nextTrackLabel = computed(() => scriptTrackNextLabel(track.value, props.ep))
const epTrackNow = computed(() => {
  const doc = readScriptDoc(props.content, props.ep)
  if (!doc.scenes.length) return '本集还没写正文'
  const lines = doc.scenes.reduce(
    (sum, scene) => sum + scene.blocks.filter((block) => block.type === 'dialogue' && block.text.trim()).length,
    0,
  )
  const scenes = doc.scenes.filter((scene) => scene.blocks.some((block) => block.text.trim())).length
  return `已写 ${scenes} 场 · ${lines} 句台词`
})
const epTrackNote = computed(() => {
  if (track.value.complete) return `全剧 ${track.value.total} 集正文已写完，可以进入剧本审核`
  return `全剧 ${track.value.total} 集，已写 ${track.value.writtenCount} 集 · 下一待写：第 ${track.value.nextNo} 集`
})

function goEpisode(no: number) {
  const target = Math.trunc(Number(no) || 0)
  if (target < 1 || target > track.value.total || target === props.ep) return
  emit('episode', target)
}
const severeOpen = computed(() => openIssueCount(reviewIssues.value, '严重'))
const allOpen = computed(() => openIssueCount(reviewIssues.value))
/** 审核结论：后端记录与本机轮次合并，页头与面板不再各说各的。 */
const localRounds = computed(() => readReviewRounds(props.content))
const conclusions = computed(() =>
  countReviewConclusions(
    props.reviews.map((row) => row.result as string | undefined),
    localRounds.value.map((row) => row.result),
  ),
)
const reviewGate = computed(() =>
  checkReviewGate({
    story: readStoryPlan(props.content),
    characterCount: props.characters.length,
    totalEpisodes: totalEpisodes.value,
    writtenCount: writtenEpisodes.value,
    issues: reviewIssues.value.filter((row) => row.id !== 'review-coverage'),
  }),
)

/** 定稿页需求描述与补充说明：落在 final.need.<id>，不改动剧本正文。 */
function saveNeedNote(payload: { id: string; values: Record<string, string> }) {
  emit('apply', { scope: `final.need.${payload.id}`, source: 'manual', values: payload.values })
}

function onFinalConfirm(payload: { at: string; record: FinalRecord }) {
  emit('final-confirm', payload)
}

function onHandoffConfirm(payload: { at: string; note: string; snapshot: HandoffSnapshot }) {
  emit('handoff-confirm', payload)
}

/**
 * 关系只提交结构化副本。
 * 以前再提交一份「甲 → 乙」纯文本，主页面又会拿这份文本反推结构：新增的那一行还是空的，
 * 摘要里只剩占位文字，刚点出来的空行立刻被反推覆盖掉，看起来像「新增关系没反应」。
 * 现在由结构化数据一处写，纯文本由主页面按完整关系同步生成。
 */
function saveRelations(rows: StoryRelation[]) {
  emit('apply', { scope: 'story.relationships', source: 'auto', values: { items: JSON.stringify(rows) } })
}

function addRelation() {
  const rows: StoryRelation[] = [
    ...storyRelationRows.value,
    { id: `relation-${Date.now()}`, from: '', to: '', type: '', startEp: '1', change: '' },
  ]
  saveRelations(rows)
}

function onRelationInput(index: number, key: keyof StoryRelation, event: Event) {
  const rows = storyRelationRows.value.map((row, at) => (at === index ? { ...row, [key]: (event.target as HTMLInputElement).value } : row))
  saveRelations(rows)
}

function removeRelation(index: number) {
  saveRelations(storyRelationRows.value.filter((_, at) => at !== index))
}
</script>

<style scoped>
.script-flow-canvas { display: flex; flex-direction: column; gap: var(--space-2); min-height: 0; }
.sfc-head { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.sfc-head-main { min-width: 0; }
.sfc-title { margin: 0; font-size: 16px; font-weight: 650; color: var(--ds-text-primary); }
.sfc-sub { margin: 4px 0 0; font-size: 12px; line-height: 1.6; color: var(--ds-text-muted); }
.sfc-plan-lock { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; padding: 14px; background: var(--ds-warning-soft); border: 1px solid var(--ds-warning-line, var(--ds-border)); border-radius: var(--radius-m); }
.sfc-plan-lock b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-plan-lock p { margin: 6px 0 0; font-size: 11px; line-height: 1.65; color: var(--ds-text-muted); max-width: 620px; }
/* 故事创作：左侧编号目录 + 中央编辑区，右侧助手由外层工作区提供，形成三栏。 */
.script-flow-canvas.is-story-mode { display: grid; grid-template-columns: 186px minmax(0, 1fr); gap: var(--space-2) 14px; align-items: start; }
.script-flow-canvas.is-story-mode > .sfc-head { grid-column: 1 / -1; }
.script-flow-canvas.is-story-mode > .sfc-story-tabs { position: sticky; top: 0; align-self: start; max-height: calc(100vh - 150px); overflow: auto; }
/* 故事页中央区在目录让位后变窄，内部卡片改为单列，避免人物与关系被压成竖排。 */
.script-flow-canvas.is-story-mode .sfc-board.is-story .sfc-cols { grid-template-columns: minmax(0, 1fr); }
.script-flow-canvas.is-story-mode .sfc-cast-grid { grid-template-columns: minmax(0, 1fr); }
.script-flow-canvas.is-story-mode .sfc-cast header b { font-size: 14px; }
.sfc-story-tabs { display: flex; align-items: center; gap: 5px; min-width: 0; padding: 5px 7px; overflow-x: auto; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
@media (min-width: 861px) {
  .sfc-story-tabs { flex-direction: column; align-items: stretch; gap: 2px; padding: 8px; overflow: visible; }
  .sfc-story-label { padding: 3px 8px 7px; }
  .sfc-story-tabs button { display: grid; grid-template-columns: 26px minmax(0, 1fr); align-items: center; gap: 4px 8px; padding: 8px; text-align: left; }
  .sfc-story-tabs button small { grid-column: 2; }
  .sfc-story-tabs button.is-on { border-color: var(--ds-interactive-line); box-shadow: inset 2px 0 0 var(--ds-interactive); }
}
.sfc-story-no { font-family: var(--mono); font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-story-tabs button.sfc-story-back { display: block; margin-top: 4px; padding: 7px 8px; font-size: 10.5px; color: var(--ds-text-muted); text-align: left; cursor: pointer; background: transparent; border: 0; border-top: 1px solid var(--ds-border); }
.sfc-story-tabs button.sfc-story-back:hover { color: var(--ds-interactive); }
.sfc-story-gate { display: flex; flex-wrap: wrap; gap: 6px 8px; padding-top: 8px; border-top: 1px dashed var(--ds-border); }
.sfc-story-gate span { font-size: 10px; color: var(--ds-warning); }
.sfc-story-gate span.is-ok { color: var(--ds-success); }
.sfc-gate-go { min-height: 24px; padding: 2px 8px; font-size: 11px; line-height: 1.4; text-align: left; color: var(--ds-warning); cursor: pointer; background: transparent; border: 1px dashed var(--ds-warning-line); border-radius: var(--radius-s); }
.sfc-gate-go:hover { background: var(--ds-warning-soft); text-decoration: underline; }
.sfc-gate-go:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-gate-help { margin: 7px 0 0; font-size: 10.5px; line-height: 1.55; color: var(--ds-warning); }
.sfc-gate-help.is-ready { color: var(--ds-success); }
.sfc-flow-alert { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 8px; margin-top: 8px; padding: 9px 10px; color: var(--ds-text-primary); background: var(--ds-warning-soft); border: 1px solid var(--ds-warning-line); border-radius: var(--radius-s); }
.sfc-flow-alert.is-loading { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-flow-alert b { display: block; font-size: 11.5px; }
.sfc-flow-alert p { margin: 3px 0 0; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-secondary); }
.sfc-flow-alert-actions { display: flex; flex-wrap: wrap; gap: 6px; }
.sfc-flow-alert-actions .sfc-action { min-height: 28px; }
.sfc-cast-del { padding: 2px 7px; font-size: 10px; color: var(--ds-danger); cursor: pointer; background: transparent; border: 1px solid var(--ds-danger-line, var(--ds-border)); border-radius: var(--radius-s); }
.sfc-cast-del:hover { background: var(--ds-danger-soft); }
.sfc-cast-gap { color: var(--ds-warning); }
.sfc-cast-ok { color: var(--ds-success); }
.sfc-cast-edit { min-height: 24px; padding: 0 8px; font-size: 10px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.sfc-cast-edit:hover { background: var(--ds-interactive-soft); }
.sfc-cast-edit:focus-visible, .sfc-cast-del:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-relation-list { display: flex; flex-direction: column; gap: 8px; }
.sfc-event-list { display: flex; flex-direction: column; gap: 6px; }
.sfc-event-row { display: grid; grid-template-columns: 24px 76px minmax(0, 1fr) auto; gap: 8px; align-items: center; padding: 6px 8px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-event-ep { height: 32px; padding: 0 4px; font-size: 11px; color: var(--ds-text-secondary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-event-ep:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-event-row input { height: 32px; padding: 0 9px; font-size: 12px; color: var(--ds-text-primary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-event-row input:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-event-ops { display: flex; align-items: center; gap: 4px; }
.sfc-icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; padding: 0; font-size: 12px; line-height: 1; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-icon-btn:hover:not(:disabled) { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sfc-icon-btn:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-icon-btn:disabled { color: var(--ds-text-muted); cursor: not-allowed; opacity: 0.45; }
.sfc-undo { display: flex; align-items: center; gap: 8px; margin-top: 8px; padding: 6px 10px; font-size: 11px; color: var(--ds-text-secondary); background: var(--ds-surface-3); border: 1px solid var(--ds-border-strong); border-radius: var(--radius-m); }
.sfc-undo span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-undo-run { min-height: 24px; padding: 0 8px; font-size: 11px; color: var(--ds-interactive); cursor: pointer; background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: var(--radius-s); }
.sfc-undo-run:hover { background: var(--ds-interactive-soft); }
.sfc-undo-run:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-undo-x { min-width: 24px; min-height: 24px; padding: 0; font-size: 13px; color: var(--ds-text-muted); cursor: pointer; background: transparent; border: 0; border-radius: var(--radius-s); }
.sfc-undo-x:hover { color: var(--ds-text-primary); }
.sfc-undo-x:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-relation-card { display: flex; flex-direction: column; gap: 8px; padding: 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-relation-card header { display: flex; align-items: center; justify-content: space-between; }
.sfc-relation-no { font-size: 10px; color: var(--ds-text-muted); }
.sfc-relation-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.sfc-relation-grid label { display: grid; gap: 3px; }
.sfc-relation-grid label.is-wide { grid-column: 1 / -1; }
.sfc-relation-grid span { font-size: 10px; color: var(--ds-text-muted); }
.sfc-relation-grid input { height: 28px; padding: 0 8px; font-size: 11px; color: var(--ds-text-primary); background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-relation-summary { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-relation-map { display: flex; flex-wrap: wrap; gap: 8px; }
.sfc-relation-node { padding: 6px 12px; font-size: 11.5px; color: var(--ds-text-primary); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sfc-relation-edge { display: flex; align-items: center; gap: 6px; padding: 5px 9px; font-size: 10.5px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-relation-edge i { font-style: normal; color: var(--ds-interactive); }
.sfc-story-label { flex: none; padding: 0 6px; font-size: 9.5px; color: var(--ds-text-muted); white-space: nowrap; }
.sfc-story-tabs button { display: flex; align-items: baseline; gap: 5px; flex: none; padding: 5px 9px; cursor: pointer; background: transparent; border: 1px solid transparent; border-radius: var(--radius-s); }
.sfc-story-tabs button:hover { background: var(--ds-surface-1); border-color: var(--ds-border); }
.sfc-story-tabs button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-story-tabs b { font-size: 11px; font-weight: 600; color: var(--ds-text-secondary); }
.sfc-story-tabs button.is-on b { color: var(--ds-interactive); }
.sfc-story-tabs small { font-size: 8.5px; color: var(--ds-text-muted); }
.sfc-meta { display: flex; align-items: center; gap: var(--space-1); flex-wrap: wrap; }
.sfc-head-tools { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
.sfc-actions { display: flex; align-items: center; gap: 6px; }
.sfc-action { height: 28px; padding: 0 10px; font-size: 11px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-action:hover { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sfc-action.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.sfc-hint { font-size: 10px; color: var(--ds-text-muted); }
.sfc-board { display: flex; flex-direction: column; gap: var(--space-2); flex: 1; min-height: 0; }
.sfc-board.is-script { gap: 8px; }
.sfc-home { gap: var(--space-2); }
.sfc-boot { gap: 14px; border-color: var(--ds-interactive-line); }
.sfc-methods { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.sfc-methods button { display: grid; gap: 4px; padding: 10px 12px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-methods button:hover { border-color: var(--ds-border-strong); }
.sfc-methods button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-methods button:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-methods b { font-size: 12px; font-weight: 600; color: var(--ds-text-primary); }
.sfc-methods small { font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-field { display: grid; gap: 5px; }
.sfc-field > span { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-field textarea,
.sfc-field input { width: 100%; padding: 8px 10px; font-family: inherit; font-size: 12px; line-height: 1.6; color: var(--ds-text-primary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-field textarea { resize: vertical; }
.sfc-field textarea:focus,
.sfc-field input:focus { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-boot-row { display: grid; grid-template-columns: minmax(0, 1fr) 140px; gap: 8px; }
.sfc-boot-error { margin: 0; font-size: 11px; color: var(--ds-danger); }
.sfc-boot-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 10px; border-top: 1px solid var(--ds-border); }
.sfc-boot-foot small { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-boot-actions { display: flex; align-items: center; gap: 8px; }
.sfc-resume { gap: 12px; border-color: var(--ds-interactive-line); }
.sfc-resume-body { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 8px 16px; }
.sfc-resume-ep { display: grid; gap: 4px; min-width: 0; }
.sfc-resume-ep b { font-size: 15px; font-weight: 640; color: var(--ds-text-primary); }
.sfc-resume-ep small { font-size: 11.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sfc-resume-meta { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--ds-text-secondary); }
.sfc-resume-actions { grid-column: 1 / -1; display: flex; justify-content: flex-end; gap: 8px; padding-top: 10px; border-top: 1px solid var(--ds-border); }
.sfc-entries { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-entry { display: flex; flex-direction: column; gap: 8px; padding: 16px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 10px; }
.sfc-entry header { display: flex; align-items: baseline; gap: 8px; }
.sfc-entry-no { font-family: var(--mono); font-size: 10.5px; color: var(--ds-interactive); }
.sfc-entry b { font-size: 14px; font-weight: 640; color: var(--ds-text-primary); }
.sfc-entry p { flex: 1; margin: 0; font-size: 11.5px; line-height: 1.65; color: var(--ds-text-muted); }
.sfc-entry small { font-size: 10.5px; color: var(--ds-text-secondary); }
.sfc-entry .sfc-action { align-self: flex-start; }
.sfc-ledger { max-height: 240px; overflow: auto; padding: 6px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-ledger ul { list-style: none; display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; }
.sfc-ledger button { display: grid; grid-template-columns: 26px minmax(0, 1fr) auto; grid-template-rows: auto auto; align-items: center; gap: 2px 8px; width: 100%; padding: 6px 8px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid transparent; border-radius: var(--radius-s); }
.sfc-ledger button:hover { border-color: var(--ds-border-strong); }
.sfc-ledger button.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-ledger button:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 1px; }
.sfc-ledger-no { grid-column: 1; grid-row: 1 / span 2; font-family: var(--mono); font-size: 10px; color: var(--ds-text-muted); }
.sfc-ledger b { grid-column: 2; grid-row: 1; overflow: hidden; font-size: 11.5px; font-weight: 580; color: var(--ds-text-primary); text-overflow: ellipsis; white-space: nowrap; }
.sfc-ledger small { grid-column: 2; grid-row: 2; overflow: hidden; font-size: 10px; color: var(--ds-text-muted); text-overflow: ellipsis; white-space: nowrap; }
.sfc-ledger em { grid-column: 3; grid-row: 1 / span 2; padding: 2px 7px; font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-ledger em.is-active { color: var(--ds-interactive); border-color: var(--ds-interactive-line); }
.sfc-ledger em.is-done { color: var(--ds-success); border-color: color-mix(in srgb, var(--ds-success) 35%, var(--ds-border)); }
.sfc-ep-state { margin-left: 6px; padding: 1px 6px; font-size: 9.5px; font-style: normal; font-weight: 500; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-ep-state.is-active { color: var(--ds-interactive); border-color: var(--ds-interactive-line); }
.sfc-ep-state.is-done { color: var(--ds-success); border-color: color-mix(in srgb, var(--ds-success) 35%, var(--ds-border)); }
.sfc-track-toggle { align-self: flex-start; padding: 0; font-size: 10px; color: var(--ds-interactive); cursor: pointer; background: none; border: 0; }
.sfc-track-toggle:hover { text-decoration: underline; }
@media (max-width: 860px) {
  .sfc-entries { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 620px) {
  .sfc-resume-body { grid-template-columns: minmax(0, 1fr); }
  .sfc-resume-actions { justify-content: flex-start; flex-wrap: wrap; }
  .sfc-methods,
  .sfc-boot-row { grid-template-columns: minmax(0, 1fr); }
  .sfc-boot-foot { align-items: flex-start; flex-direction: column; }
  .sfc-boot-actions { flex-wrap: wrap; }
}
.sfc-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-kpi { display: grid; gap: 3px; padding: 12px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-kpi small { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-kpi b { font-size: 22px; font-weight: 620; color: var(--ds-text-primary); }
.sfc-kpi em { margin-left: 3px; font-size: 10.5px; font-style: normal; font-weight: 400; color: var(--ds-text-muted); }
.sfc-kpi span { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-card { display: flex; flex-direction: column; gap: 12px; padding: 16px; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: 10px; }
.sfc-card.is-focus { border-color: var(--ds-interactive-line); }
.sfc-card.is-quiet { background: var(--ds-surface-2); }
.sfc-card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.sfc-card-head b { font-size: 14px; font-weight: 650; letter-spacing: -0.01em; color: var(--ds-text-primary); }
.sfc-card-head small { display: block; margin-top: 3px; font-size: 11.5px; line-height: 1.6; color: var(--ds-text-muted); }
.sfc-tag { flex: none; padding: 2px 7px; font-size: 10px; color: var(--ds-text-muted); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-badge { flex: none; padding: 2px 7px; font-size: 10px; color: var(--ds-interactive); background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); border-radius: 999px; }
.sfc-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.sfc-facts div { display: grid; gap: 2px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-facts .is-wide { grid-column: 1 / -1; }
.sfc-facts span { font-size: 10px; color: var(--ds-text-muted); }
.sfc-facts b { font-size: 12px; line-height: 1.55; color: var(--ds-text-secondary); }
.sfc-facts b.is-gap { color: var(--ds-text-muted); }
.sfc-fix { min-height: 24px; margin-left: 6px; padding: 0 7px; font-size: 9.5px; cursor: pointer; color: var(--ds-interactive); background: transparent; border: 1px solid var(--ds-interactive-line); border-radius: 4px; }
.sfc-fix:hover { background: var(--ds-interactive-soft); }
.sfc-fix:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 2px; }
.sfc-src { margin-left: 6px; font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.sfc-card-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: auto; padding-top: 8px; border-top: 1px solid var(--ds-border); }
.sfc-card-foot span { font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-link { display: inline-flex; align-items: center; min-height: 24px; flex: none; padding: 4px 0; font-size: 11px; line-height: 1.2; color: var(--ds-interactive); cursor: pointer; background: none; border: 0; }
.sfc-link:hover { text-decoration: underline; }
.sfc-link.is-danger { color: var(--ds-danger); }
.sfc-link:focus-visible { outline: 2px solid var(--ds-focus-ring); outline-offset: 2px; }
.sfc-mini { flex: none; padding: 3px 8px; font-size: 10.5px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-mini:hover { border-color: var(--ds-border-strong); color: var(--ds-text-primary); }
.sfc-empty { margin: 0; padding: 12px 0; font-size: 11.5px; color: var(--ds-text-muted); }
.sfc-briefs { display: flex; flex-direction: column; gap: 8px; }
.sfc-brief { display: grid; gap: 5px; padding: 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-brief.is-local { background: var(--ds-interactive-soft); border: 1px solid var(--ds-interactive-line); }
.sfc-brief.is-local .pill { color: var(--ds-interactive); }
.sfc-turn { font-size: 10px; color: var(--ds-warning); }
.sfc-brief-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sfc-brief-top b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-brief p { margin: 0; font-size: 12px; line-height: 1.65; color: var(--ds-text-secondary); }
.sfc-brief small { font-size: 10px; color: var(--ds-text-muted); }
.sfc-plan-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-2); }
.sfc-plan { display: flex; flex-direction: column; gap: 8px; padding: 12px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-plan.is-chosen { border-color: var(--ds-interactive-line); background: var(--ds-interactive-soft); }
.sfc-plan header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sfc-plan header b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-plan p { margin: 0; font-size: 12px; color: var(--ds-text-secondary); }
.sfc-plan dl { display: grid; gap: 5px; margin: 0; }
.sfc-plan dl div { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 8px; }
.sfc-plan dt { font-size: 10px; color: var(--ds-text-muted); }
.sfc-plan dd { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-plan footer { display: flex; align-items: center; justify-content: space-between; margin-top: auto; padding-top: 6px; border-top: 1px solid var(--ds-border); font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cast-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.sfc-cast { display: flex; flex-direction: column; gap: 5px; padding: 10px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-cast:hover { border-color: var(--ds-border-strong); }
.sfc-cast header { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.sfc-cast header b { font-size: 13px; color: var(--ds-text-primary); }
.sfc-cast p { margin: 0; font-size: 11px; line-height: 1.5; color: var(--ds-text-secondary); }
.sfc-cast small { font-size: 10.5px; color: var(--ds-text-muted); }
.sfc-cast footer { display: flex; justify-content: space-between; margin-top: auto; padding-top: 5px; border-top: 1px solid var(--ds-border); font-size: 10px; color: var(--ds-text-muted); }
.sfc-relations { display: flex; flex-direction: column; gap: 5px; }
.sfc-relations > div { display: flex; gap: 8px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-relations span { flex: none; font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); }
.sfc-relations p { margin: 0; font-size: 10.5px; line-height: 1.55; color: var(--ds-text-secondary); }
.sfc-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.sfc-chip { padding: 3px 9px; font-size: 11px; color: var(--ds-text-secondary); background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: 999px; }
.sfc-beats { list-style: none; display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; }
.sfc-beats li { display: flex; gap: 9px; padding: 8px 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-beat-no { flex: none; font-family: var(--mono); font-size: 10.5px; color: var(--ds-interactive); }
.sfc-beats div { display: grid; gap: 2px; }
.sfc-beats b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-beats p { margin: 0; font-size: 10.5px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-beats small { font-size: 10px; color: var(--ds-text-muted); }
.sfc-turns { display: flex; flex-direction: column; gap: 6px; }
.sfc-turns div { display: flex; gap: 9px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-turns span { flex: none; font-family: var(--mono); font-size: 10px; color: var(--ds-text-muted); }
.sfc-turns b { font-size: 11.5px; color: var(--ds-text-secondary); }
.sfc-turns small { display: block; margin-top: 2px; font-size: 10px; color: var(--ds-text-muted); }
.sfc-table-wrap { overflow: auto; }
.sfc-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.sfc-table th { padding: 7px 8px; text-align: left; font-weight: 500; color: var(--ds-text-muted); border-bottom: 1px solid var(--ds-border); white-space: nowrap; }
.sfc-table td { padding: 7px 8px; color: var(--ds-text-secondary); border-bottom: 1px solid var(--ds-border); white-space: nowrap; }
.sfc-table tr.is-on td { background: var(--ds-interactive-soft); color: var(--ds-text-primary); }
.sfc-table .is-muted { color: var(--ds-text-muted); }
.sfc-ep-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; }
.sfc-ep-card { display: flex; flex-direction: column; gap: 3px; padding: 9px 10px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-ep-card:hover { border-color: var(--ds-border-strong); }
.sfc-ep-card.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-ep-no { font-family: var(--mono); font-size: 10px; color: var(--ds-interactive); }
.sfc-ep-card b { font-size: 11.5px; color: var(--ds-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-ep-card small { font-size: 10px; color: var(--ds-text-muted); }
.sfc-ep-status { margin-top: auto; font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-tabs { display: inline-flex; align-items: center; gap: 2px; padding: 2px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); align-self: flex-start; }
.sfc-ep-track { display: flex; align-items: center; gap: 12px; padding: 8px 10px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-m); }
.sfc-ep-track-now { display: grid; gap: 2px; flex: none; }
.sfc-ep-track-now b { font-size: 12px; color: var(--ds-text-primary); }
.sfc-ep-track-now small { font-size: 10px; color: var(--ds-text-secondary); }
.sfc-ep-track-mid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; flex: 1; min-width: 0; }
.sfc-ep-track-bar { display: block; width: 100%; height: 4px; background: var(--ds-surface-3); border-radius: 999px; overflow: hidden; }
.sfc-ep-track-bar i { display: block; height: 100%; background: var(--ds-interactive); border-radius: inherit; transition: width 160ms ease; }
.sfc-ep-track-mid small { font-size: 10.5px; color: var(--ds-text-secondary); }
.sfc-ep-track-actions { display: flex; gap: 4px; flex: none; }
.sfc-ep-track-actions button { padding: 5px 9px; font-size: 11px; color: var(--ds-text-secondary); cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-ep-track-actions button:hover:not(:disabled) { color: var(--ds-text-primary); border-color: var(--ds-border-strong); }
.sfc-ep-track-actions button.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.sfc-ep-track-actions button.is-primary:hover:not(:disabled) { filter: brightness(1.06); }
.sfc-ep-track-actions button:disabled { cursor: not-allowed; opacity: .45; }
@media (prefers-reduced-motion: reduce) { .sfc-ep-track-bar i { transition: none; } }
.sfc-tabs button { padding: 6px 12px; font-size: 12px; color: var(--ds-text-muted); cursor: pointer; background: none; border: 0; border-radius: 4px; }
.sfc-tabs button:hover { color: var(--ds-text-secondary); }
.sfc-tabs button.is-on { color: var(--ds-text-primary); background: var(--ds-surface-1); box-shadow: var(--shadow-1); }
/* 页签合并后的页内分段开关：位置固定在面板顶部，切换不改变列表滚动位置。 */
.sfc-switch { display: inline-flex; align-items: center; gap: 2px; align-self: flex-start; margin-bottom: 8px; padding: 2px; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-switch button { padding: 4px 10px; font-size: 11.5px; color: var(--ds-text-muted); cursor: pointer; background: none; border: 0; border-radius: 4px; }
.sfc-switch button:hover { color: var(--ds-text-secondary); }
.sfc-switch button.is-on { color: var(--ds-text-primary); background: var(--ds-surface-1); box-shadow: var(--shadow-1); }
/* 面板只承担语义，不改变原有排版：去掉这层容器会让组件的 flex 高度塌陷。 */
.sfc-tabpanel { display: flex; flex-direction: column; flex: 1; min-height: 0; }
.sfc-tabpanel:focus-visible { outline: 2px solid var(--ds-interactive); outline-offset: 2px; border-radius: var(--radius-m); }
.sfc-checks { list-style: none; display: flex; flex-direction: column; gap: 7px; margin: 0; padding: 0; }
.sfc-checks li { display: flex; align-items: center; gap: 8px; padding: 7px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-check-dot { flex: none; width: 7px; height: 7px; border-radius: 50%; background: var(--ds-warning); }
.sfc-checks li.is-ok .sfc-check-dot { background: var(--ds-success); }
.sfc-checks b { font-size: 11.5px; color: var(--ds-text-primary); }
.sfc-checks small { margin-left: auto; font-size: 10px; color: var(--ds-text-muted); text-align: right; }
.sfc-mini.is-primary, .sfc-action.is-primary { color: var(--ds-on-interactive); background: var(--ds-interactive); border-color: var(--ds-interactive); }
.sfc-mini:disabled, .sfc-action:disabled { opacity: .5; cursor: not-allowed; }
.sfc-card.is-review { gap: 12px; }
.sfc-review-layout { display: grid; grid-template-columns: 136px minmax(0, 1fr) minmax(0, .92fr); gap: 8px; min-height: 280px; }
.sfc-review-scope { display: flex; flex-direction: column; gap: 4px; padding: 10px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-review-scope > b { margin-bottom: 3px; font-size: 11px; color: var(--ds-text-primary); }
.sfc-review-scope > button { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 5px 7px; text-align: left; cursor: pointer; background: var(--ds-surface-1); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-review-scope > button:hover { border-color: var(--ds-border-strong); }
.sfc-review-scope > button.is-on { color: var(--ds-interactive); background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-review-scope span { font-size: 10.5px; }
.sfc-review-scope em { font-size: 9.5px; font-style: normal; color: var(--ds-text-muted); }
.sfc-scope-checks { display: flex; flex-direction: column; gap: 3px; margin-top: 7px; padding-top: 7px; border-top: 1px solid var(--ds-border); }
.sfc-scope-checks span { font-size: 9px; line-height: 1.5; color: var(--ds-warning); }
.sfc-scope-checks span.is-ok { color: var(--ds-success); }
.sfc-issue-list { display: flex; flex-direction: column; gap: 5px; min-width: 0; max-height: 420px; overflow: auto; }
.sfc-issue-list > header { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; padding-bottom: 3px; }
.sfc-issue-list > header b { font-size: 11.5px; color: var(--ds-text-primary); }
.sfc-issue-list > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-issue { display: grid; grid-template-columns: 38px minmax(0, 1fr); gap: 2px 7px; padding: 7px 8px; text-align: left; cursor: pointer; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-left: 3px solid var(--ds-warning); border-radius: var(--radius-s); }
.sfc-issue.is-on { background: var(--ds-interactive-soft); border-color: var(--ds-interactive-line); }
.sfc-issue.is-severe { border-left-color: var(--ds-danger); }
.sfc-issue.is-done { opacity: .65; border-left-color: var(--ds-success); }
.sfc-issue-level { align-self: center; padding: 1px 4px; font-size: 9px; text-align: center; color: var(--ds-warning); background: var(--ds-warning-soft); border-radius: 3px; }
.sfc-issue.is-severe .sfc-issue-level { color: var(--ds-danger); background: var(--ds-danger-soft); }
.sfc-issue-text { font-size: 11px; font-weight: 550; color: var(--ds-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sfc-issue-pos { grid-column: 2; font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-issue-handle { grid-column: 2; font-size: 9px; color: var(--ds-text-muted); }
.sfc-issue-detail { display: flex; flex-direction: column; gap: 7px; min-width: 0; padding: 10px; overflow-wrap: anywhere; background: var(--ds-surface-2); border: 1px solid var(--ds-border); border-radius: var(--radius-s); }
.sfc-issue-detail > header { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.sfc-issue-detail > header small { font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-issue-detail > b { font-size: 12px; line-height: 1.45; color: var(--ds-text-primary); }
.sfc-issue-detail > p { margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--ds-text-secondary); }
.sfc-issue-tip { padding: 7px 8px; font-size: 10px; line-height: 1.55; color: var(--ds-text-muted); background: var(--ds-surface-1); border-radius: var(--radius-s); }
.sfc-issue-tip span { margin-right: 5px; color: var(--ds-interactive); }
.sfc-issue-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: auto; }
.sfc-version-list { display: flex; flex-direction: column; gap: 6px; }
.sfc-version { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; padding: 8px 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-version > div { min-width: 0; }
.sfc-version b { font-size: 11.5px; color: var(--ds-text-primary); }
.sfc-version small { display: block; margin-top: 1px; font-size: 9.5px; color: var(--ds-text-muted); }
.sfc-version p { margin: 3px 0 0; font-size: 10px; line-height: 1.45; color: var(--ds-text-muted); }
.sfc-needs { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.sfc-needs section { display: flex; flex-direction: column; gap: 5px; padding: 9px; background: var(--ds-surface-2); border-radius: var(--radius-s); }
.sfc-needs header { display: flex; flex-direction: column; gap: 1px; }
.sfc-needs header b { font-size: 11.5px; color: var(--ds-text-primary); }
.sfc-needs header small { font-size: 9px; line-height: 1.45; color: var(--ds-text-muted); }
.sfc-needs ul { list-style: none; display: flex; flex-direction: column; gap: 3px; margin: 0; padding: 0; }
.sfc-needs li { font-size: 10px; line-height: 1.5; color: var(--ds-text-muted); }
.sfc-needs li.is-empty { color: var(--ds-text-muted); }

@media (max-width: 1100px) {
  /* 中等宽度把七项目录收回横向，中央编辑区优先保留可读宽度。 */
  .script-flow-canvas.is-story-mode { grid-template-columns: minmax(0, 1fr); }
  .script-flow-canvas.is-story-mode > .sfc-story-tabs { position: static; flex-direction: row; align-items: center; max-height: none; overflow-x: auto; }
  .script-flow-canvas.is-story-mode .sfc-story-tabs button { display: flex; align-items: baseline; gap: 5px; padding: 5px 9px; }
  .script-flow-canvas.is-story-mode .sfc-story-tabs button small { grid-column: auto; }
}
@media (max-width: 1100px) {
  .sfc-review-layout { grid-template-columns: 140px minmax(0, 1fr); }
  .sfc-issue-detail { grid-column: 2; }
  .sfc-needs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 1100px) {
  .sfc-ep-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
@media (max-width: 860px) {
  .sfc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sfc-cols, .sfc-plan-grid, .sfc-cast-grid { grid-template-columns: minmax(0, 1fr); }
  .sfc-review-layout, .sfc-needs { grid-template-columns: minmax(0, 1fr); }
  .sfc-issue-detail { grid-column: auto; }
  .sfc-ep-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}

/* 可读性下限：画布是长时间停留的主工作区，
   9–10px 的说明字在 1440 宽度下已经低于舒适阅读阈值，统一抬到 11px 以上；
   同时把可点击控件抬到 28px 以上，避免密集小按钮误触。 */
.sfc-sub { font-size: 12.5px; }
.sfc-hint { font-size: 11px; }
.sfc-action { height: 30px; padding: 0 12px; font-size: 11.5px; }
.sfc-story-tabs b { font-size: 12px; }
.sfc-story-tabs small { font-size: 10px; }
.sfc-story-no { font-size: 10.5px; }
</style>







