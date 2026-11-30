# 前后端对齐审计与治理（2026-11-30）

> 审计对象：`develop` 分支当前工作区（含本轮清理与对齐改动）。
> 目的：回答“前端与后端各做到哪一步、差在哪、哪些代码该删”，并把对齐从人工核对改成可执行门禁。

## 一、结论

1. **后端是当前的事实基线**：155 条 OpenAPI 路径、189 条路由声明、69 张表、迁移头 `0032_storyboard_unfreeze`，覆盖认证、组织与权限、项目、创作、资产、音频、合规、治理明细、生成队列、模型配置、工作流、质检、后期交付、成本、通知审计与运维。
2. **前端默认接真实后端**：`VITE_DATA_MODE` 不设即为 `real`；演示传输层只在 `vite build --mode e2e` 出包时按需加载，生产包不含演示数据与演示处理器。
3. **对齐已可度量**：前端 79 条调用路径全部命中后端运行时路由，演示专用接口清零。
4. **此前的“契约校验”曾经失效**：`scripts/export_runtime_contracts.py` 只扫 `web/src/api` 且只匹配 `apiGet/apiPost` 形式，页面改走 `services/` 之后盘点结果恒为 `0/0`。本轮把盘点范围扩到 `services` 与规格页，并改为方法 + 路径双重匹配。
5. **守卫与清理同步落地**：删除旧垂直切片、空占位包与演示接口，契约守卫改写为 6 条（含「演示接口已删除」一条），前端质量门禁全绿。

## 二、两侧开发阶段盘点

| 维度 | 后端 | 前端 |
|---|---|---|
| 代码量 | `src/app` 约 640 KB（19 个域） | `web/src` 约 1230 KB（45 个页面组件） |
| 接口/路由 | 155 条路径、189 条声明 | 47 条业务路由 + 9 条旧地址重定向 |
| 数据 | PostgreSQL + Alembic 28 个迁移 | 默认真实后端；演示传输层仅用于开发与端到端夹具 |
| 测试 | 域级接口测试 269 条 + 权限矩阵 + 7 条契约守卫 | 217 条单测、32 条端到端用例 |
| 完成度 | 业务闭环按 B-01…B-44 交付 | 页面、交互与取数通道均已就绪 |

一句话：**后端接口与权限体系完整，前端交互完整且请求路径已全部指向真实接口，规格页取数已全部指向真实接口，演示登记清零。**

## 三、接口差异矩阵

统计口径：`web/src/services/**` 与 `web/src/views/specs.ts` 中的 `http.*` 调用。演示传输层与真实后端共用同一组路径，一个调用点只算一条路径；**方法与路径同时命中**后端运行时路由才计为已对齐。

| 域 | 调用点 | 已对齐 | 缺口路径数 | 主要缺口 |
|---|---:|---:|---:|---|
| creation | 8 | 8 | 0 | 创意简报、方案生成与选定、空白剧本、剧本审核、人物档案与外观版本全部对齐 |
| post | 11 | 11 | 0 | 时间线、单集输出、批量输出、终审、交付与交付清单全部对齐 |
| quality | 8 | 8 | 0 | 报告、问题、等级、质检执行、人工确认与返工单全部对齐 |
| video | 6 | 6 | 0 | 任务列表、详情与尝试、重试、取消、调度推进与创建全部对齐 |
| projects | 6 | 6 | 0 | 摘要与工作流聚合已落地 |
| assets | 3 | 3 | 0 | 素材列表、分类字典、引用关系与文件上传全部对齐 |
| workspace | 4 | 4 | 0 | 首页聚合已落地 |
| orgs | 3 | 3 | 0 | 企业主体详情已对齐 |
| ops | 2 | 2 | 0 | 平台参数已对齐 |
| director | 1 | 1 | 0 | 镜头清单走项目级聚合 |
| access / analytics | 2 | 2 | 0 | 身份字典与分析聚合已对齐 |
| audio | 7 | 7 | 0 | 音色档案、音频资产与字幕轨全部对齐（B-34） |
| compliance | 1 | 1 | 0 | 权利与授权登记对齐（B-35） |
| costs | 1 | 1 | 0 | 预算调整落到项目级接口（B-35） |
| 规格页 `views/specs.ts` | 10 | 10 | 0 | 取数硬编码已全部指向后端路由；治理五页（调用流水、风险、能力接入、成员授权、离职移交）取数改由 `governance` 域承接（B-36） |
| 合计 | 73 | 73 | 0 | 已无演示专用调用 |

演示传输层不再承载任何只有它能满足的接口：`POST /mock/reset` 与 `services/dev` 已删除，设置页不再有「重置数据」入口，前端调用 79 条路径与后端运行时路由 79 条全部对齐。规格页取数目标全部落在后端路由或路径重写上，真实模式不再出现「数据源尚未接入后端」的提示。

### 规格页取数通道（本轮收口）

规格页有 30 个二级页面，早期取数路径直接写演示数据集合。本轮把这条通道收口为「路径改写 + 后端校验」，规则只保留在 `web/src/services/spec/index.ts` 与同目录 `spec-endpoints.json`（原 `demo-endpoints.json` 已删除）：

| 情况 | 端点 | 处理 |
|---|---|---|
| 后端已有、需项目寻址 | `/shots`、`/characters`、`/locations`、`/storyboard-plans` | 改写成 `/projects/{项目}/shots`、`/projects/{项目}/characters`、`/projects/{项目}/locations`、`/projects/{项目}/storyboard-plans` |
| 后端前缀不同 | `/departments` | 改写为 `/organizations/departments` |
| 后端已有、直接可用 | `/projects`、`/providers`、`/capabilities`、`/model-profiles`、`/generation-tasks`、`/budgets`、`/costs`、`/deliveries`、`/audit-logs`、`/quality-reworks`、`/roles`、`/users`、`/voice-profiles`、`/audio-assets`、`/subtitles`、`/rights`、`/invocations`、`/risks`、`/video-capabilities`、`/orgs/grants`、`/orgs/handovers` | 原样调用；音频与版权回执经 `services/audio|compliance` 的 `contract.ts` 投影成页面行字段，治理五页与场地页回执字段与页面列名同构，无需投影 |
| 后端尚未建（读） | — | 登记表已清空，新增缺口由契约守卫强制登记 |
| 写操作 | — | 版权登记走 `POST /rights`，预算调整走 `PATCH /projects/{id}/budget`，规格页已无演示写入口 |

`spec-endpoints.json` 只保留 4 条项目寻址重写与 1 条前缀重写，不含任何演示接口；契约守卫读同一份文件，重写目标一旦不再是后端真实路径即失败。

### 本轮修正的错位调用

| 调用 | 修正前 | 修正后 |
|---|---|---|
| 导演页/助手发起生成任务 | `POST /generation/tasks`（不存在） | 复用视频域，`POST /projects/{id}/generation/tasks` + 幂等键 |
| 交付清单（审核页、交付页） | `GET /delivery-checklist`（不存在） | `GET /projects/{id}/delivery-checklist` |
| 终稿审核列表 | `GET /reviews?project=`（不存在） | `GET /projects/{id}/reviews` |
| 部门列表（组织页、立项弹窗） | `GET /departments`（不存在） | `GET /organizations/departments` |
| 设置页数据模式与重置入口 | 页面显示数据模式、直连 `http.post('/mock/reset')` | 两行说明与危险区整段删除，`services/dev` 一并删除，页面只陈述「数据来源：真实后端接口」 |
| 分集列表 | `GET /episodes?project=`（不存在） | `GET /projects/{id}/episodes` + 字段投影 |
| 时间线列表 | `GET /timelines?project=`（不存在） | `GET /projects/{id}/timelines` |
| 终稿审核创建 | `POST /reviews`（不存在） | `POST /projects/{id}/reviews`，只提交结论与说明 |
| 交付包创建 | `POST /deliveries`（不存在，且多传集数会被拒） | `POST /projects/{id}/deliveries`，只提交接收方与说明 |
| 素材库列表 | `GET /assets`（不存在） | `GET /projects/{id}/assets` + 字段投影（`kind → 分类`、`qc_status → PASS/FAIL`、`authorization_status → 授权口径`） |
| 素材分类字典 | `GET /asset-categories`（不存在，页面结果也未使用） | 旧调用删除；分类字典改由后端 `GET /assets/catalog` 下发（种类、来源、状态、质检与授权口径），页面不再自带一份中文标签 |
| 素材展示编号 | 直接展示内部标识（真实模式是 UUID） | 后端下发业务编号 `code`（迁移 `0023_asset_code`），页面展示与复制都用它，内部标识只用于跳转与接口寻址 |
| 素材引用关系 | `GET /assets/{id}/references` 按数组消费（真实返回 `items`），对象名靠编号前八位拼 | 解包 `items`；后端补项目编号与名称、引用类型中文名、对象中文描述与引用状态（对象已删除时标为「对象已缺失」） |
| 单集输出 | `POST /episodes/{n}/output`（不存在，只报集号） | `POST /projects/{id}/episodes/{n}/outputs`，绑定时间线记录编号与成片素材，人工选择渲染产物 |
| 素材引用关系 | `GET /assets/{id}/references` 按数组消费（真实返回 `items`） | 解包 `items` 并投影引用类型、对象编号与引用说明 |

## 四、本轮删除的冗余与过时代码

| 对象 | 判定依据 |
|---|---|
| `web/src/presentation/pages/project-overview/ProjectOverviewPage.vue` | 旧“项目概览 · 重建版”页面，已并入工作台与创作工作台；仅 `/studio/projects` 可达，导航无入口 |
| `web/src/application/project/{overview,governance}.ts` | 只服务上述页面，页面删除后整条链路悬空 |
| `web/src/domain/project/{stage,types,repository}.ts` | 同一垂直切片的领域层，与 `services/projects` 重复表达项目状态 |
| `web/src/infrastructure/mock/{projectRepository,seed}.ts` | 该切片的本地仓储与种子，数据与 `mock/seed.json` 重复 |
| `web/tests/unit/rebuild-project-stage.test.ts`、`web/tests/e2e/rebuild-project-overview.spec.ts` | 仅覆盖已删除页面 |
| `src/app/packages/__init__.py` | 空占位包，零引用，无打包配置依赖 |
| `scripts/export_runtime_contracts.py` 中 `_permission_codes`、旧前端盘点逻辑 | 死函数 / 已失效实现 |
| `web/tests/unit/service-contract.test.ts` 中 `realHeaders`、`mockHeaders` | 声明但从未断言的死字段 |
| `web/src/mock/routes.json` 的 `studio/projects` 条目、`/studio/projects` 页面路由 | 随页面下线，改为重定向到 `/workspace/home` |
| `services/creation` 的 11 个方法（简报列表、模式字典、方案列表、简报更新、剧本列表、版本差异、剧本创建/改编/生成/更新、审核清单） | 页面零调用，且后端不存在对应路由，属于只为 mock 存在的假契约 |
| `services/projects` 的 4 个方法（项目时间线、分集动作、批次试运行、批次打包） | 页面零调用，后端无对应路由；批次能力由 mock 处理器独占 |
| `services/assets.categories` 与 mock 的 `/asset-categories` 处理器 | 页面结果从未使用；分类字典后来改由后端 `GET /assets/catalog` 下发，前端不再持有第二份标签 |
| `services/assets.create`、mock 的 `POST /assets` 处理器与 `createAsset` | 全局素材登记只在演示分支可达，真实模式早已改走文件上传；删方法、删登记项、删演示处理器与表单校验器 |
| `composables/assetGate` 的 `assetRegisterBlockReason` 及两条单测 | 唯一调用方是已删除的演示登记弹窗，校验口径随表单一并下线 |
| `services/creation.reviews` 与 `/reviews` 登记项 | 全仓零调用；后续需要审核清单时走项目级终审或剧本级审核接口，不再保留假契约 |
| `mock/server.ts` 的 `createAsset` | 处理器删除后成为死函数，一并清理 |
| `mock/server.ts` 的 `POST /quality/run`、`POST /rework`、`POST /episodes/{n}/output` 三个处理器 | 调用方已改走项目级真实路径，三个演示专用端点零引用；底层构造器保留给新路径复用 |
| `video` 服务里的 `isMockMode` 路径三元表达式 | 演示与真实共用任务、尝试、调度、创建四组路径，演示层改按同路径回放 |
| 规格页的 `POST /characters` 与 `POST /storyboard-plans` 写入 | 人物版本改调 `POST /characters/{id}/versions`；镜头计划固化只写演示集合、无任何读取方，功能随之撤下 |
| 规格页两处 `characterSnapshot` / `versionedId` / `nowStamp` 拼装 | 后端只收外观要点与提示词，版本号由后端递增，前端不再自带一套版本规则 |
| `mock/server.ts` 的 `createTask`、`POST /generation/tasks` 处理器、`GET /generation/tasks/{id}/attempts` 处理器 | 任务创建统一走项目级路径，尝试明细由任务详情下发，三个演示入口零引用 |
| `mock` 集合里的 `/shots` 条目 | 规格页镜头清单改走项目级真实路径，演示层由 `projectShots` 回放 |

删除后 `/studio/projects` 保留重定向，旧链接不会 404；权限矩阵快照同步去掉该路由。被删方法的 mock 处理器暂留，待对应后端接口落地时随功能一起接回。

## 五、本轮新增的对齐门禁

1. **`scripts/frontend_api_scan.py`**：解析 `services` 层与 `views/specs.ts` 的调用点，归一化模板串与路径参数；演示与真实同路径时只记一条；**方法与路径同时命中**才算对齐，避免“后端只有读接口、前端却在写”的错位混过。
2. **`tests/contracts/test_frontend_api_contract.py`**（6 条断言）：
   - `services` 层出现后端不存在的调用必须失败（除非显式登记为待建）；
   - 规格页出现后端不存在的接口必须失败；
   - 演示登记表与演示重置服务必须已删除，`MOCK_ONLY_ENDPOINTS` 必须为空；
   - 规格页 `endpoint:` 取数端点必须落在后端已有接口或重写规则上，重写规则不得残留无页面使用的端点；
   - 重写目标必须是后端真实路径；
   - 核心闭环（项目、生成任务、交付清单、质检执行、部门）必须已对齐。
3. **`scripts/export_runtime_contracts.py`**：前端盘点覆盖 `services` 与规格页，CI 产物 `frontend-api-map.json` 恢复真实含义（当前 79 条调用路径全部对齐，演示专用接口为 0）。
4. **`web/scripts/check-routes.mjs`**：白名单显式化并对不一致退出非零，不再只打印。
5. **`web/scripts/check-layering.mjs`**：设置页直连 `api/client` 的违规已修复，分层检查恢复通过。
6. **`web/scripts/run-e2e.mjs`**：端到端改为先构建再起预览服务（`E2E_SKIP_BUILD=1` 可跳过）。此前预览服务只读 `dist`，改动不重新构建就会拿旧包跑用例，权限与路由修复全部失效。

### 提交前门禁（本轮固化，防回退）

两条曾靠人工核对的结论改为脚本判定，任一不过即退出非零：

| 门禁 | 命令 | 判定内容 |
| --- | --- | --- |
| 生产包不含演示数据 | `cd web && npm run check`（含 `check-demo-boundary`）；发布前 `npm run check:demo` | 扫描 `dist` 中的演示项目编号、演示持久化键、演示兜底文案与演示错误类型；再按压缩产物里的 `/api/v1` 常量确认数据源为 `real`；发布模式要求 `dist` 必须存在 |
| 前端调用与后端全量对齐 | `PYTHONPATH=src python scripts/verify_release_gate.py` | 逐条比对前端调用与后端运行时路由，输出未对齐调用与重复方法路径；`dist` 存在时同时复查演示标记 |

两条门禁实跑结果：107 个产物文件无演示标记、79/79 调用对齐、无重复方法路径。

### 本轮修掉的校验缺陷

| 缺陷 | 后果 | 处理 |
|---|---|---|
| 权限矩阵测试硬编码「56 条路由 / 336 次判定」 | 页面合并后路由降到 47 条，后端域级测试长期红 | 数量从 `routes.json` 推导，并额外断言快照路径集合与路由表完全一致 |
| 权限矩阵用例用 `history.pushState` 后立刻读地址 | 守卫是异步的，拦截尚未完成就记成「放行」，快照把无权限页记成可达 | 改为逐条整页进入目标地址，等地址稳定后再判定 |
| 剧本工作台的权限声明挂在旧别名 `/creation/studio` 上 | 别名重定向后守卫不再评估，实际页面 `/workspace/create` 对所有身份开放 | 权限声明移到真实页面路径，别名退回纯重定向，快照重算后只有项目负责人与制作员工可达 |

## 六、验证结果

| 项目 | 命令 | 结果 |
|---|---|---|
| 前端类型检查 | `cd web && npm run typecheck` | 通过 |
| 前端质量门禁 | `cd web && npm run check` | 通过（路由 47/47、规格 30/30、分层通过） |
| 前端单测 | `cd web && npm test` | 217 passed |
| 前端端到端 | `cd web && E2E_PORT=3100 npm run test:e2e` | 32 passed（构建走 `--mode e2e`，显式启用演示夹具） |
| 后端对齐守卫 | `pytest tests/contracts` | 7 passed |
| 后端全量测试 | `TEST_DATABASE_URL=... pytest` | 263 passed（用临时容器库，迁移到 `0032_storyboard_unfreeze`） |
| 后端静态检查 | `ruff check src tests scripts` | 通过 |
| 契约导出 | `PYTHONPATH=src python scripts/export_runtime_contracts.py --output-dir out` | 155 paths / 69 tables / 189 routes / 79 条调用路径全部对齐 |

## 七、后续路线（按投入产出排序）

**已完成（本轮切流，后端已有接口）**

1. 分集列表：`/projects/{id}/episodes` + 字段投影（`episode_number → 集数`、`draft → 筹备中`），质检结论缺失时按“未开始”处理，避免误放行输出。
2. 时间线列表：`/projects/{id}/timelines`，后端 DTO 已含版本、轨道、过期片段与状态，无需映射。
3. 终稿审核创建：`POST /projects/{id}/reviews`，只提交结论与说明，空说明兜底为企业终审确认。
4. 交付包创建：`POST /projects/{id}/deliveries`，只提交接收方与说明，集数由后端按项目聚合。
5. 素材库列表：`GET /projects/{id}/assets` + 投影；质检结论按 `PASS/FAIL` 口径映射，保证页面放行判断照旧生效。
6. 单集输出：`POST /projects/{id}/episodes/{n}/outputs`，输出前在真实模式弹出成片素材选择，提交时间线记录编号与素材编号；没有渲染产物时直接阻断；批量走第 17 条的聚合接口。
7. 素材按集归属：后端 `media_assets` 新增 `episode_number`（迁移 `0020_asset_episode`，带索引），上传表单与列表查询都接受该参数并校验为正整数；前端素材库透出「第 N 集 / 未归属分集」，卡片、详情、筛选与搜索均按集消费，单集输出只列「本集 + 未归属」的成片素材并把本集排在前。
8. 素材真实上传：真实模式下「登记资产」改为选择文件直达 `POST /projects/{id}/assets`，文件类型由后端判定素材种类，集号随表单提交；演示模式没有文件体，服务层显式报错而不是伪造成功。
9. 直传三步链路集号：直传会话新增 `episode_number`（迁移 `0021_upload_episode`），签发时声明、完成登记时写入素材行，签发回执也回显集号，直传与同步上传口径一致。
10. 素材读取补字段：素材行新增授权到期日（迁移 `0022_asset_auth_expiry`，授权更新可写入且拒绝过期日期）；读取投影统一走 `serialize_asset`，额外统计版本数；前端授权到期日与版本数不再占位，过期素材按既有放行规则直接阻断。
11. 项目信息更新权限口径：接口声明由只读改为管理，与服务层一致，避免“声明允许、提交被拒”的分裂。
12. 项目摘要聚合：`GET /projects/{id}/summary` 一次返回项目实体、分集/时间线/输出/素材/审核/交付/质检计数、成片进度、指标与最近产出，替代前端并发三个接口拼装；演示传输层同口径补齐同样字段。
13. 项目工作流聚合：`GET /projects/{id}/workflow` 返回阶段链（七段，含当前段与阻断段）、十五个状态定义（含义/进入条件/出口动作，全部由状态机推导）与当前身份可执行的治理动作；生命周期页据此去掉两次字典接口调用，`/project-states`、`/stage-pipeline` 退出登记。
14. 首页聚合：`GET /workspace/home` 按登录身份返回指标（在制项目、运行任务、待处理、预算）、在制项目列表、运行中生成任务、未读通知与最近审计，项目与任务在真实模式经统一行映射落到页面字段；首页不再依赖演示传输层。
15. 素材业务编号与分类字典：`media_assets` 新增业务编号 `code`（迁移 `0023_asset_code`，库内序列生成并唯一，历史素材按入库顺序补号），页面展示、搜索与复制都用它；新增 `GET /assets/catalog` 下发种类、来源、状态、质检与授权口径，前端标签统一从字典取，取不到时退回内置表，不阻断列表。
16. 素材引用关系投影：`GET /assets/{id}/references` 与素材详情一并回传项目编号与名称、引用类型中文名、对象中文描述（单集输出带集号与输出状态、导出任务带执行状态）与引用状态，对象已被删除时明确标为「对象已缺失」，页面不再拼接编号片段。
17. 批量输出：`POST /projects/{id}/episodes/outputs/batch` 一次提交多集，未指定时间线与素材时由后端按集配对（本集成片优先、其次未归属分集，正式版优先），逐集落在独立保存点并回执失败原因；前端批量按钮不再提示「逐集绑定」，改为直接提交并列出未输出的集与原因。
18. 人物档案闭环：`characters` 补角色、年龄、外观、服装、目标与状态字段（迁移 `0024_character_profile`）；创建改为 `POST /projects/{id}/characters` 专用结构（重名 409），新增 `DELETE /characters/{id}`；项目摘要一并下发人物列表，创作工作台建人、删人与人物画像全部走真实数据。
19. 质检闭环：`quality_reports` 补确认字段（迁移 `0025_quality_closure`），新增 `POST /quality-reports/{code}/accept`（重复确认 409；存在未关闭阻断项时拒绝确认）与返工台账 `quality_reworks`（轮次按项目 + 对象累计、同一对象仅允许一单进行中、第 3 轮自动转人工）；列表 `GET /quality-reworks` 支持项目与状态过滤，规格页返工台账改调同路径。
20. 平台治理读取：新增 `GET /identities`（组织内有效成员 + 角色 + 生效权限）、`GET /orgs/enterprise`（成员/部门/项目/预算按库内聚合）、`GET /ops/config`（只下发真实生效的运行参数与保留策略）、`GET /analytics/{scope}`（企业/个人产能与成本，指标只保留可核验项），新增 `identity`、`analytics` 两个域。
21. 镜头与时间线：`GET /projects/{id}/shots` 每集只取最新分镜版本；`GET /tracks` 下发轨道类型字典；`POST /timelines/{ref}/rebuild` 按轨道内容重算轨道数、片段数、失效片段引用与校验和（仅编辑中版本，冻结后 409）。
22. 生成任务跨项目列表：`GET /generation-tasks` 按可访问项目收口，支持项目引用、状态、能力族与 `limit` 取数；手工改单在真实模式仍落到“推进一次调度”，后端不允许人工改写任务终态。

**P1 补齐创作闭环（本轮完成）**

23. 创意简报与创意方案：新增 `creative_briefs`、`creative_plans` 两张表（迁移 `0026_creative_closure`），`POST /briefs` 按项目编号递增业务号，`POST /creative-plans/generate` 按简报与创意规则拼装三套方向（回执 `meta.engine` 明示“规则拼装”，同一输入结果可复现），`POST /creative-plans/{code}/select` 换选时把旧方案置为已作废；项目摘要一并下发 `creativePlans`，创作工作台的方向对比直接消费摘要，`chosen` 与评分由后端补齐。
24. 剧本编辑闭环：`POST /scripts/blank` 在指定集（缺省第一集、无分集时自动建集）创建剧本与首个版本；`POST /scripts/{id}/review` 把工作台的“通过/退回”映射为既有审核决策，复用 `review_script_version` 的审核行、版本状态与项目状态迁移，重复审核仍 409。
25. 全局素材创建 `/assets`：确认为死代码，删 `assetApi.create`、登记项、演示处理器与随表单下线的校验器；素材入库统一走项目级文件上传。`creationApi.reviews` 零调用，一并删除。

**P1 演示传输层收敛（本轮完成）**

26. 路径统一：创作、导演、质检、后期、生成五个域删掉 `isMockMode ? 演示路径 : 真实路径` 的分支，全部改调后端真实路径——任务列表/详情/尝试/重试/取消/调度推进、镜头清单、人物创建与删除、质检执行与返工单、单集与批量输出。演示服务器 `mock/server.ts` 新增对应真实路径处理器，把演示行转成后端 DTO 回放（任务 `request_payload.parameters` 带业务编号与集号，调度按“先结束运行中、再启动排队”推进），三个已无调用方的演示端点处理器删除。`MOCK_ONLY_ENDPOINTS` 由 10 条压到 1 条。页面无感：`VITE_DATA_MODE` 只切换数据来源，不再改变请求地址。

**P1 规格页通道收口（本轮完成）**

27. 规格页动作切流：任务尝试/重试/取消改走 `videoApi`，任务列举与发起改走项目级任务接口，镜头清单改走 `directorApi.shots`，人物换装与外观版本改调 `POST /characters/{id}/versions`，部门创建改调 `POST /organizations/departments`；镜头计划“固化”只写演示集合、无读取方，整段撤下。演示层同步补上项目级人物列表、外观版本与部门路径处理器，删掉不再有调用方的任务构造器与尝试明细端点。
28. 规格页取数通道：`services/spec` 承担端点重写，30 个页面的取数目标都能追溯到后端路由；早期用于登记演示接口的 `demo-endpoints.json` 已在 B-45 删除，缺口改为「先补后端」。契约守卫保留端点维度断言，重写目标必须命中后端真实路径。

**P1 音频域闭环（本轮完成）**

29. 音频三页切真实接口：新增音频域（`voice_profiles`、`audio_assets`、`subtitle_tracks` 三张表，迁移 `0027_audio_closure`，业务号 `VO-%04d` / `AU-%04d` 由库内序列生成），落地 `GET|POST /voice-profiles`、`PATCH /voice-profiles/{code}`、`GET|POST /audio-assets`、`PATCH /audio-assets/{code}`、`GET /subtitles` 七条路由，读权限 `project.read`、写权限 `production.write`，写操作落审计。授权有效期判定收进后端：到期日必须晚于今天，否则 `rights_expiry_in_past`；同项目同角色同语言重复返回 409 `voice_profile_exists`；回执直接给 `rights_blocked`，前端不再自算。前端新增 `services/audio`，页面行字段由 `contract.ts` 统一投影（同时兼容演示行与回执两种形状，不再按运行模式分支），`specs.ts` 的音色档案、音频资产、字幕与口型三页取数与四处写操作全部改调真实接口，`demo-endpoints.json` 随之删除 7 条登记项（剩 10 条）。

**P1 合规与预算闭环（本轮完成）**

30. 权利台账与预算调整：新增合规域与迁移 `0028_rights_ledger`，`rights_records` 建唯一业务号 `RT-%04d`（库内序列）与「项目 + 对象 + 类型」唯一约束，落地 `GET|POST /rights`（读 `compliance.read`、写 `compliance.write`，登记落审计）；到期判定收进后端，`expires_on` 早于今天时回执与 `status=已过期` 过滤都按已过期处理。前端新增 `services/compliance`，版权页取数与登记切真实接口，登记只提交用户填的事实，区域、期限、商用口径由后端默认值补齐，页面不再伪造常量。预算页的 `PATCH /budgets/{scope}` 假契约下线，改为「选项目 + 总额 + 原因」调 `PATCH /projects/{id}/budget`，企业合计退回汇总口径；`GET /budgets` 回执补 `id`，表格行键从 `scope` 改为 `id`，不再因同名层级串行。

**P1 治理明细读接口（本轮完成）**

31. 治理五页切真实接口：新增只读聚合域 `governance`（不建表、不加迁移，全部读既有事实），落地 `GET /invocations`（`usage_records` + 尝试的供应商任务号 + 任务请求里的提示词）、`GET /risks`（过期授权、未关闭阻断项、预算已用尽三类事实派生，`id` 分别形如 `RK-{授权编号}` / `RK-{报告编号}-{规则码}` / `RK-BUDGET-{项目编号}`）、`GET /video-capabilities`（`capability_routes` 联 `model_profiles`，状态为已接入 / 未接入 / 主模型停用）、`GET /orgs/grants`（项目成员联项目与账号，角色映射中文）、`GET /orgs/handovers`（离职移交单联账号，项目列显示「已移交 / 总数」）。权限按域收口：`cost.read`、`compliance.read`、`platform.read`、`enterprise.read`×2；项目范围沿用可访问项目收口，成员授权的行键改为「项目:成员」，不再因一项目多人而被表格判为重复行。前端规格页五页取数改走真实回执（字段与列名同构，无需投影），`demo-endpoints.json` 删除 5 条登记项（剩 `/locations`、`/storyboard-plans` 2 条）。

**P1 场地档案（本轮完成）**

32. 场地页切真实接口：迁移 `0029_scene_location` 给 `scenes` 补业务编号（`SC-%04d`，库内序列，历史场景按入库顺序补号）、内外景、空间布局、光线、色彩、道具、授权口径、参考图（JSONB）与状态；场景创建时由后端取号，避免编号与台账脱节。落地 `GET /projects/{项目}/locations`（读权限 `project.read`，项目范围沿用既有准入），回执按页面列名给出编号、场景、内外景、光线、色彩、参考图数量、版本（取最新场景版本号）与状态，`refs` 由参考图列表长度派生。前端规格页把 `/locations` 加入项目级重写，导演世界页取数改走真实回执，演示层同步补同路径回放，`demo-endpoints.json` 删除最后一条场地登记（剩 `/storyboard-plans` 1 条）。

**P1 镜头计划（本轮完成）**

33. 镜头计划页切真实接口：不新增表，按「计划即某集分镜的某个版本」定模型，落地 `GET /projects/{项目}/storyboard-plans`（读 `project.read`），计划编号为「集号 + 版本」，固化的判定条件是该分镜下每个镜头都有契约，固化时间取最晚一份契约的创建时间，任务数按任务请求载荷里的镜头编号归属统计。前端把 `/storyboard-plans` 加入项目级重写，导演镜头生产计划页改走真实回执；演示层补同路径回放并删除两条已无调用方的集合路由，`demo-endpoints.json` 登记表清空。

**P1 镜头语法（本轮完成）**

34. 镜头字段补齐：迁移 `0030_shot_grammar` 给 `shots` 补时长（秒）、机位、运镜与提示词，创建镜头的入参与回执同步透传；项目镜头清单按页面列名给出「时长 / 机位 / 运镜」，缺省值统一显示为「—」，不再让编排与预览页的这几列长期空白。镜头契约载荷仍保持自由字典，待字段口径稳定后再收紧。

35. 计划固化事件：迁移 `0031_storyboard_lock` 给 `storyboards` 补固化时间与操作人，固化从「契约齐备即派生」改为一次显式动作 `POST /storyboards/{id}/freeze`（`production.write`，落审计）；缺契约 422、空分镜 422、重复固化 409，计划行的固化时间只读事件时间，另给记录标识与契约数量供页面判断动作是否可用。

36. 计划派发准入与版本派生：带镜头的生成任务在入队时校验所属计划已固化（未固化 409 `plan_not_frozen`），把“先固化再派发”从页面提示变成后端硬约束；计划行补“已备契约 / 缺契约镜头号”，缺口提示落到具体镜头；新增 `POST /storyboards/{id}/versions` 以已固化版本为底派生下一版，复制镜头与最新契约、不复制任务，版本号由分集内序号续接。

37. 计划版本对比与派发版本固痕：`GET /storyboards/{id}/diff?base=` 按镜头号对齐同集两版，分别统计镜头增删改（六个语法字段各算一项）与契约新增 / 变更 / 删除 / 缺号，跨集对比直接 422；带镜头的生成任务在载荷里固化 `storyboard_id` 与 `plan_version`，计划升版后仍能追溯到派发时使用的版本。

38. 契约批量补齐：`POST /storyboards/{id}/contracts/backfill` 给缺契约镜头补草稿，优先复制同集上一版同镜头号的最新载荷，没有上一版可借的镜头用当前镜头的时长、机位、运镜生成最小草稿；已固化版本不允许再补，回执给新增数、沿用数、草稿数与剩余缺号，把“缺契约镜头”从提示变成一键可补。

39. 计划解冻审批：固化后要改计划只能先提解冻申请（理由至少 4 字、同版本仅一条待审批），由具备项目管理权限的人审批；通过即清空固化事件回到编排中，驳回保留固化，审批与申请都落审计。计划行显示解冻状态与申请标识，页面按状态给出「申请解冻」或「审批解冻」。

40. 计划版本费用：计划行直接给“本版费用”，由任务载荷里的分镜标识联用量台账求和，任务数与费用同源；不新增表与接口，避免为一次读再开一条聚合通道。

41. 删除演示专用接口与演示登记：删除 `services/dev`（`resetMock`）、`spec/demo-endpoints.json`，设置页移除数据模式说明与「重置数据」危险区；`spec-endpoints.json` 只留项目寻址与前缀重写；`VITE_DATA_MODE` 默认改为真实后端，端到端改用 `vite build --mode e2e` 单独出包；契约守卫新增「演示接口已删除」断言。

42. 演示层与生产包解耦：`Row`、`StageRow`、`GateAction` 等行类型抽到 `services/types`，94 处引用改为依赖类型层；路由表、导航与插件目录迁到 `src/config`，阶段链与迁移动作迁到 `src/domain/workflow`；演示层只在模拟模式下按需 `import()`，生产构建不再包含演示处理器与种子数据（产物内 `SP-26031`、内存库键与演示报错文案命中为 0）；项目默认值不再写死演示编号，改由后端首个可见项目兜底。

每完成一项：删除登记 → 前端守卫自动失败提示 → 补 service 真实分支与契约用例 → 守卫转绿。

## 八、维护约定

- 新增页面数据必须经 `services/<domain>`；`npm run check:layering` 拦截直连。
- 新增 service 调用或规格页端点若后端未提供，先补后端路由；确需临时占位才登记 `MOCK_ONLY_ENDPOINTS`，并在本文第三节补一行，禁止“先埋路径后补文档”。
- 后端新增路由后执行 `pytest tests/contracts`，失败即为“前端可以切流”的信号。
- 演示传输层只服务开发与端到端夹具（`vite build --mode e2e`），不得再承载只有它能满足的业务规则，也不再提供重置类开发接口。

