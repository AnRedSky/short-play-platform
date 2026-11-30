# 后端跟进待办（Mock → 真实 API）

当前前端只对接 mock 契约，页面与 `services/<domain>/index.ts` 已收敛。以下任务按依赖顺序推进，完成一项即可替换对应 service 内部实现，页面不改。

## 一、接口与契约

| ID | 任务 | 关键内容 | 验收 |
| --- | --- | --- | --- |
| B-01 | 项目域契约与 DTO（完成，本轮） | 页面 DTO：`record_id + id(=code) + name(=title) + brief + 状态/阶段 + owner + budgetState + 时间/版本`；列表/详情/创建/PATCH/迁移共用 `serialize_project()` | `ProjectRead` 字段齐备；项目与创作域 20 passed，后端全量 143 passed |
| B-02 | 状态机服务端化（完成 `85b095e`） | 15 状态、动作键、权限、原因校验；`POST /projects/{id}/transitions`；`PATCH` 禁止改 status；`Idempotency-Key` 落库 | `tests/domains/projects/test_transitions.py` 7 条通过，重复提交不双写 |
| B-03 | 身份与权限（完成 `85b095e`） | 36 个点号权限码、六身份模板；接口级 + 项目成员双重鉴权 | 6 身份 × 56 路由矩阵 336 项与前端快照一致 |
| B-04 | 剧本与审核（完成 `85b095e`） | 审核记录 + 剧本状态 + 项目状态迁移 + 审计同事务，版本唯一键禁止二次审核 | `tests/domains/creation/test_script_review.py` 3 条通过 |
| B-05 | 生成任务与队列（完成，本轮） | 入队/派发/退避重试/暂停恢复/取消/供应商回调/租约回收；`(task_id, callback_id)` 幂等；迁移 `0011` | 生成域 16 passed；乱序与重复回调不双写；详见 `docs/04-api/GENERATION-QUEUE.md` |
| B-05a | 项目设定持久化（完成，本轮） | PATCH 落库 `genre/audience/episodes/duration/ratio/language/style/constraints/budget`，未知字段 422 | `test_project_dto.py` 校验 PATCH 后重新读取仍保留全部 brief |
| B-06 | 成本与预算（完成，本轮） | `usage_records` 唯一台账：attempt 唯一键、成功/失败/回收均记账；预算 85% 预警 / 100% 拦截；`actual/estimated` 回写项目 DTO；迁移 `0012` | 成本域 5 passed；台账与每次 attempt 逐条对应；详见 `docs/04-api/COST-BUDGET.md` |
| B-07 | 质检（完成，本轮） | 4 层 16 条规则；单集/整剧级报告；FAIL 阻断同事务触发 `failQc` 回退后期；迁移 `0013` | 质检域 6 passed；阻断项必触发退回后期；详见 `docs/04-api/QUALITY-REPORTS.md` |
| B-08 | 后期与交付（完成，本轮） | 时间线版本冻结、分集成片引用冻结版本、终审与项目迁移同事务、确定性 ZIP 交付包与 sha256 校验；迁移 `0014` | 交付域 6 passed；交付后版本不可覆盖；详见 `docs/04-api/POST-DELIVERY.md` |
| B-09 | 资产与存储（完成，已提交 `74133cd`） | 签名直传会话（只存 token hash）、完成登记、版本草稿/正式/替代、质检与授权标记、正式版冻结、引用计数幂等与跨域接入；迁移 `0015` | 资产域 15 passed，后端全量 167 passed；登记→质检→授权→正式版闭环与旧正式版替代均可复现；详见 `docs/04-api/ASSET-STORAGE.md` |
| B-10 | 组织与授权（完成，本轮） | 部门负责人/软停用、成员详情与调部门、项目授权证据与 owner 唯一、角色即时撤销、离职交接与授权回收；停用账号同步回收成员关系/项目授权/角色/会话；迁移 `0016` | 新增组织治理 5 passed；全量 172 passed（测试侧规避本机 WMI/Argon2 内存环境问题，无产品代码改动）；同一 access token 在角色/项目授权撤销后立即 403，离职旧 token 401，无交接不产生部分变更；详见 `docs/04-api/ORG-GOVERNANCE.md` |
| B-11 | 通知与审计（完成，本轮） | 通知 `link` 字段定位处理页、单条/批量已读、同对象未读合并；项目门禁与生成任务终态失败自动生成待办；审计组织归属、页面字段（`result` 中文/`result_code` 原码）与 ORM + 行级触发器 + TRUNCATE 触发器三层只追加；迁移 `0017` | 新增 5 条验收：同对象合并计数、已读后新事件重开、剧本门禁自动通知可定位、ORM 拒绝改写/删除审计、直接 UPDATE/TRUNCATE 审计被 PostgreSQL 拒绝；全量 181 passed；详见 `docs/04-api/NOTIFICATIONS-AUDIT.md` |
| B-12 | 运维接口（完成，本轮） | 健康快照、队列深度与 P95、聚合日志查询、备份触发与结果；运维总览 5 个数据块全部来自数据库/Registry/Redis/文件系统；队列/任务/媒体/日志/事件/备份按组织隔离；迁移 `0018` | 新增 4 条验收：失败任务进入队列/事件/日志/总览、跨组织任务不可见、备份返回文件大小与 SHA-256 并可查询；全量 181 passed；详见 `docs/04-api/OPS-CONSOLE.md` |
| B-16 | 接入模型配置（完成，本轮） | 供应商配置（端点/认证/密钥密封/能力声明/启停/超时）、真实连通性测试、模型档案登记、16 能力族字典与主备路由、生成任务不可变模型快照；动态 Provider Registry 按组织装配，Mock 仅 CI/演示；迁移 `0019` | 新增 16 条验收（模型配置 9 + 适配器 7）：凭据只回掩码且可解密回原文、401 不泄露密钥、未验证供应商不能登记档案、视频等未接入能力 `implemented=false`、路由拒绝同模型与「不可作主生产」主模型、任务按路由快照并真实调用自建网关、密钥轮换后路由失效、租户间供应商不可见；详见 `docs/04-api/MODEL-CONFIG.md` |

## 二、切换与治理

| ID | 任务 | 关键内容 | 验收 |
| --- | --- | --- | --- |
| B-13 | 数据源切换收口（完成，本轮） | `video/contract.ts` 映射中文状态与 `ep/shot/kind → capability/parameters`；`projects/registry.ts` 缓存 `code → record_id`；任务号缓存回 UUID；页面不改 | 前端单测 21 passed；`check`/`test:e2e`/`check:size` 全绿；详见 `docs/04-api/WEB-SWITCH-CONTRACT.md` |
| B-14 | 契约测试（完成，本轮） | `service-contract.test.ts` 覆盖 13 个 service 模块 / 58 个函数；mock 与 real 分支共用请求与响应断言，结构快照落 `.snap`；后端新增 `test_service_surface_contract.py` 校验 real 分支依赖的路由 | 前端契约 2 passed（含通知 POST 回归）；后端 surface 1 passed；`npm run check` / `npm test` 全绿；详见 `docs/04-api/SERVICE-CONTRACT.md` |
| B-15 | 迁移与种子数据 | 真实库初始化：部门、角色、权限、能力字典、供应商；演示项目可导入 | 空库可一键初始化并跑通闭环 |
| B-17 | 前后端对齐与冗余清理（完成，本轮） | 修复失效的契约盘点（改扫 `web/src/services`）；修正生成任务、交付清单、终审、部门等八处错位调用，并切流分集、时间线、终审、交付、素材库、单集输出与素材按集归属；新增 `tests/contracts/test_frontend_api_contract.py`，待建接口登记收敛到 29 条；删除旧项目概览垂直切片、空占位包与零调用分类字典 | `pytest tests/contracts` 5 passed；后端全量 203 passed；导出产物 35/65 命中；详见 `docs/04-api/FRONTEND-BACKEND-ALIGNMENT.md` |
| B-18 | 素材按集归属（完成，本轮） | 迁移 `0020_asset_episode` 为 `media_assets` 增加 `episode_number` 与索引；上传表单、列表查询、服务层与仓储层统一支持按集过滤，非正整数直接拒绝；素材读取回传集号，成片输出可优先匹配本集 | 新增 1 条验收（上传带集号后回读、按集过滤只回本集、集号 0 报 422）；迁移在临时容器库升级到 head 后跑通全量 203 条 |
| B-19 | 直传三步链路补齐集号（完成，本轮） | 直传会话新增 `episode_number`（迁移 `0021`），签发、回执与完成登记全链路透传，直传与同步上传口径一致；素材读取补授权到期日（迁移 `0022`）与版本数，读取投影统一走 `serialize_asset`；项目信息更新接口声明改为管理权限，与服务层一致 | 新增 3 条验收（直传带集号后回读与按集过滤、版本数随版本递增、授权到期日可写入且拒绝过期日期）；后端全量 206 passed |
| B-20 | 素材业务编号与分类字典（完成，本轮） | 新增迁移 `0023_asset_code`：`media_assets.code` 由库内序列生成、唯一且历史素材按入库顺序补号，三个入库路径（同步上传、直传完成、渲染产出）统一在仓储层取号；新增 `GET /assets/catalog` 下发种类、来源、素材状态、质检与授权口径；前端展示、搜索与复制改用业务编号，分类标签改为从字典取，取不到时退回内置表 | 新增 2 条验收（编号前缀与单调递增、字典口径）；后端全量 215 passed；契约导出 118 路径 / 148 路由 |
| B-23 | 素材引用关系投影（完成，本轮） | `GET /assets/{id}/references` 与素材详情一并回传项目编号与名称、引用类型中文名、对象中文描述（单集输出带集号与输出状态、导出任务带执行状态）、引用状态（对象缺失标为「对象已缺失」）；前端引用行不再拼接编号片段 | 新增 1 条验收（导出任务引用带项目、对象与状态）；页面引用区块随之切真实 |
| B-24 | 批量输出编排（完成，本轮） | 新增 `POST /projects/{id}/episodes/outputs/batch`：一次提交多集，未指定时间线与素材时由后端按集配对（本集成片优先、其次未归属分集，正式版优先），逐集落在独立保存点，回执 `items/created/failed` 与每集失败原因；前端批量按钮改为直接提交并列出未输出的集 | 新增 4 条验收（按集配对与部分失败、重复输出不影响其他集、缺素材原因、空清单 422）；后端全量 220 passed |
| B-25 | 人物档案闭环（完成，本轮） | `characters` 补角色/年龄/外观/服装/目标/状态（迁移 `0024_character_profile`）；`POST /projects/{id}/characters` 改为专用结构并拒绝重名，新增 `DELETE /characters/{id}`（记录审计）；项目摘要下发人物列表，创作工作台建人、删人与人物画像走真实数据 | 新增 3 条验收（档案往返、重名 409、删除与再次删除 404、非成员删除 403）；前端契约用例覆盖创建映射 |
| B-26 | 质检闭环（完成，本轮） | 迁移 `0025_quality_closure`：`quality_reports` 补 `accepted_at/accepted_by_user_id/accept_note`，新增返工台账 `quality_reworks`。新增 `POST /quality-reports/{code}/accept`（重复确认 409、有未关闭阻断项拒绝确认）、`POST /projects/{id}/quality/reworks`（轮次按项目 + 对象累计、同对象仅一单进行中、第 3 轮转人工）与 `GET /quality-reworks` | 新增 4 条验收（确认与重复确认、阻断项未关闭、轮次递增与转人工、台账过滤）；后端全量 233 passed |
| B-27 | 镜头模型字段扩充（完成，本轮） | 迁移 `0030_shot_grammar` 给 `shots` 补时长（秒）、机位、运镜与提示词四个字段；创建镜头的入参与回执同步透传，项目镜头清单按页面列名给出「时长 / 机位 / 运镜」，缺省值统一显示为「—」；既有镜头按默认值补齐，不改变契约载荷 | 新增 2 条验收（字段往返与镜头清单投影、缺省值口径）；后端全量 257 passed；前端 216 单测、32 端到端；契约导出 148 paths / 68 tables / 182 routes |
| B-28 | 身份、企业主体与平台参数（完成，本轮） | 新增 `identity` 域：`GET /identities` 聚合组织内有效成员 + 角色 + 生效权限；`GET /orgs/enterprise` 聚合成员、部门、项目与预算；`ops` 域新增 `GET /ops/config`，只下发真实生效的运行参数与保留策略 | 新增 3 条验收；平台类页面在真实模式不再 404 |
| B-29 | 产能与成本分析（完成，本轮） | 新增 `analytics` 域 `GET /analytics/{scope}`：企业/个人两个口径，指标只保留可核验项（在制项目、成片集数、成本合计），并给出项目产能、阶段分布与任务构成；未知口径返回空结果并提示支持范围 | 新增 3 条验收；分析页真实模式有数据 |
| B-30 | 镜头清单与轨道字典（完成，本轮） | `GET /projects/{id}/shots` 每集只取最新分镜版本并映射景别中文；`delivery` 域新增 `GET /tracks` 轨道类型字典 | 新增 2 条验收 |
| B-31 | 时间线重建（完成，本轮） | `POST /timelines/{ref}/rebuild` 按轨道内容重算轨道数、片段数、失效素材引用与校验和，仅编辑中版本可用（冻结后 409 `TIMELINE_NOT_DRAFT`） | 新增 1 条验收（重建计数与失效引用、冻结后拒绝） |
| B-32 | 跨项目任务列表（完成，本轮） | `GET /generation-tasks` 按可访问项目收口，支持项目引用、状态、能力族与 `limit`；越权项目返回 404 | 新增 1 条验收 |
| B-33 | 创作闭环与传输层收敛（完成，本轮） | 新增迁移 `0026_creative_closure` 建 `creative_briefs` 与 `creative_plans`；`POST /briefs` 写简报（项目内递增业务号）、`POST /creative-plans/generate` 按简报与创意规则拼装三套方向（`meta.engine` 标注生成方式，同一输入可复现）、`POST /creative-plans/{code}/select` 换选时把旧方案置为已作废；`POST /scripts/blank` 在指定集或第一集创建剧本与首版（无分集时自动建集）、`POST /scripts/{id}/review` 把“通过/退回”映射为既有审核决策并复用 `review_script_version`；项目摘要下发 `creativePlans`。全局素材创建 `/assets` 与 `creationApi.reviews` 按死代码删除。随后把创作、导演、质检、后期、生成五个域的演示专用路径统一到真实路径，演示层按同路径回放，登记项压到 1 条 | 新增 2 条验收（简报与方案口径、摘要下发与换选、空白剧本审核与重复 409）；后端全量 235 passed；前端 216 单测、32 端到端；契约导出 54 个调用点 53 个对齐，登记项仅 `/mock/reset` |
| B-34 | 音频域：音色档案、音频资产与字幕（完成，本轮） | 新增音频域与迁移 `0027_audio_closure`：`voice_profiles`（唯一 `code`，同项目同角色同语言唯一）、`audio_assets`（唯一 `code`）、`subtitle_tracks`（同项目同集同版本唯一），业务号 `VO-%04d`/`AU-%04d` 由库内序列生成；落地 `GET|POST /voice-profiles`、`PATCH /voice-profiles/{code}`、`GET|POST /audio-assets`、`PATCH /audio-assets/{code}`、`GET /subtitles`，读 `project.read`、写 `production.write`，写操作落审计。授权到期必须晚于今天（`rights_expiry_in_past`），重名 409（`voice_profile_exists`），回执直接给 `rights_blocked`；补授权未显式改状态时自动回「待审核」。前端新增 `services/audio` 并把三页取数与四处写操作切到真实接口 | 新增 4 条验收（列表与重名 409、过期授权 422 与续期、资产登记与续期、字幕按项目收口与未知项目 404）；后端全量 242 passed；前端 216 单测、32 端到端；契约导出 140 paths / 67 tables / 173 routes，74 条调用路径 71 条对齐；`demo-endpoints.json` 17 → 10 条 |
| B-35 | 版权台账与预算调整（完成，本轮） | 新增合规域与迁移 `0028_rights_ledger`：`rights_records` 业务号 `RT-%04d` 由库内序列生成，「项目 + 对象 + 类型」唯一；落地 `GET|POST /rights`，读 `compliance.read`、写 `compliance.write`，登记落审计；到期日早于今天时回执与 `status=已过期` 过滤统一判为已过期。预算调整不再新增接口：前端改为「选项目 + 总额 + 原因」调既有 `PATCH /projects/{id}/budget`，`GET /budgets` 回执补 `id` 供表格行键使用 | 新增 4 条验收（登记与按项目/编号查询、重名 409、过期判定与状态过滤、未知项目 404 与非法类型 422）；后端全量 246 passed；前端 216 单测、32 端到端；契约导出 141 paths / 68 tables / 175 routes，74 条调用路径 73 条对齐；`demo-endpoints.json` 10 → 7 条 |
| B-36 | 平台治理明细读接口（完成，本轮） | 新增只读聚合域 `governance`（不建表、不加迁移）：`GET /invocations` 由用量台账联尝试的供应商任务号与任务请求里的提示词；`GET /risks` 由过期授权、未关闭阻断项、预算已用尽三类事实派生（`RK-{授权编号}` / `RK-{报告编号}-{规则码}` / `RK-BUDGET-{项目编号}`）；`GET /video-capabilities` 由能力路由联模型档案给出已接入 / 未接入 / 主模型停用；`GET /orgs/grants` 由项目成员联项目与账号、角色映射中文；`GET /orgs/handovers` 由离职移交单联账号。权限按域收口为 `cost.read`、`compliance.read`、`platform.read`、`enterprise.read`×2，项目范围沿用可访问项目收口；成员授权回执补行键「项目:成员」 | 新增 5 条验收（空态五通道、过期授权与预算超限派生及等级过滤、调用流水投影、项目负责人授权可见、越权项目 404）；后端全量 251 passed；前端 216 单测、32 端到端；契约导出 146 paths / 68 tables / 180 routes，74 条调用路径 73 条对齐；`demo-endpoints.json` 7 → 2 条 |
| B-37 | 场地档案与场景编号（完成，本轮） | 迁移 `0029_scene_location` 给 `scenes` 补业务编号 `SC-%04d`（库内序列，历史场景按入库顺序补号）、内外景、空间布局、光线、色彩、道具、授权口径、参考图（JSONB）与状态，场景创建由后端取号；落地 `GET /projects/{项目}/locations`（读 `project.read`），回执给编号、场景、内外景、光线、色彩、参考图数量、最新版本号与状态 | 新增 2 条验收（编号与档案字段往返、项目范围拒绝未知项目）；后端全量 253 passed；前端 216 单测、32 端到端；契约导出 147 paths / 68 tables / 181 routes；`demo-endpoints.json` 2 → 1 条 |
| B-38 | 镜头计划版本模型（完成，本轮） | 不新增表：约定「计划 = 某集分镜的某个版本」，计划编号由集号与版本组成；固化以该分镜下全量镜头契约齐备为准，固化时间取最晚契约创建时间，任务数按任务载荷里的镜头编号归属统计；落地 `GET /projects/{项目}/storyboard-plans`（读 `project.read`），回执给编号、版本、范围、镜头数、任务数、固化时间与状态（固化口径已由 B-39 改为固化事件） | 新增 2 条验收（契约齐备前后状态与任务计数、多版本排序与未知项目 404）；后端全量 255 passed；前端 216 单测、32 端到端；契约导出 148 paths / 68 tables / 182 routes；`demo-endpoints.json` 1 → 0 条 |
| B-39 | 分镜计划固化事件（完成，本轮） | 迁移 `0031_storyboard_lock` 给 `storyboards` 补固化时间与操作人外键，固化从派生改为一次性事件：`POST /storyboards/{id}/freeze`（写 `production.write`）要求镜头全部具备契约，缺契约 422 `shot_contract_incomplete`、空分镜 422 `storyboard_empty`、重复固化 409 `storyboard_already_locked`，成功后落审计 `storyboard.frozen`；计划行补记录标识与契约数量，固化时间只读事件时间；前端计划页对未固化版本给出「固化计划」动作，演示层同路径回放但种子计划均已固化，故该动作只在真实模式可用 | 新增 3 条验收（缺契约拒绝与固化后状态与重复固化、空分镜与未知版本、多版本排序）；后端全量 258 passed；前端 216 单测、32 端到端；契约导出 149 paths / 68 tables / 183 routes，75 条调用路径 74 条对齐 |
| B-40 | 计划派发准入与版本派生（完成，本轮） | 派发准入下沉到生成队列：带镜头的任务在入队时校验所属计划版本已固化，未固化 409 `plan_not_frozen`，与页面动作同一口径；计划行补“已备契约 / 缺契约镜头号”（缺号取前 8 个，无缺口显示“—”）；新增 `POST /storyboards/{id}/versions`（`production.write`），只允许以已固化版本为底派生下一版，复制镜头（含场景、景别、时长、机位、运镜、提示词）与每镜头最新契约，不复制生成任务，成功后落审计 `storyboard.version_created` | 新增 4 条验收（缺契约拒绝与固化后状态、空分镜与未知版本、固化后派生下一版与计划排序、未固化派发拒绝与固化后入队成功）；后端全量 260 passed；前端 216 单测、32 端到端；契约导出 150 paths / 68 tables / 184 routes，76 条调用路径 75 条对齐 |
| B-41 | 计划版本对比与派发版本固痕（完成，本轮） | 新增 `GET /storyboards/{id}/diff?base=`（`project.read`）：同集两版按镜头号对齐，给出新增 / 删除 / 字段变更（景别、画面、时长、机位、运镜、提示词各算一项）、契约新增 / 变更 / 删除 / 缺号，并附一句中文摘要；跨集版本对比 422 `plan_version_mismatch`。带镜头的任务在载荷里写入 `storyboard_id` 与 `plan_version`，计划升版后仍可追溯派发时的固化版本 | 新增 2 条验收（版本对比含镜头增改与契约缺号、跨集对比拒绝；派发载荷版本固痕）；后端全量 261 passed；前端 216 单测、32 端到端；契约导出 151 paths / 68 tables / 185 routes，77 条调用路径 76 条对齐 |
| B-42 | 契约批量补齐（完成，本轮） | 新增 `POST /storyboards/{id}/contracts/backfill`（`production.write`）：对缺契约镜头补草稿，优先复制同集上一版同镜头号的最新契约载荷，上一版没有该镜头号时用当前镜头的时长、机位、运镜生成最小草稿；已固化版本拒绝补契约 409 `plan_already_frozen`；回执给新增数、沿用上一版数、最小草稿数与剩余缺号，并落审计 `storyboard.contracts_backfilled` | 新增 1 条验收（沿用上一版与最小草稿、补齐后计划缺口清零与可固化、固化后补契约拒绝）；后端全量 262 passed；前端 216 单测、32 端到端；契约导出 152 paths / 68 tables / 186 routes，78 条调用路径 77 条对齐 |
| B-43 | 计划解冻审批（完成，本轮） | 迁移 `0032_storyboard_unfreeze` 建 `storyboard_unfreeze_requests`（理由、状态、申请人、审批人与审批时间）：新增 `POST /storyboards/{id}/unfreeze-requests`（`production.write`）要求理由至少 4 字、同一版本仅一条待审批（重复 409 `unfreeze_pending`）、未固化版本不可申请；新增 `POST /storyboard-unfreeze-requests/{id}/decision`（`project.manage`）通过即清空固化事件与操作人、版本回到编排中，驳回保留固化，重复审批 409 `unfreeze_closed`；计划行补解冻状态与申请标识 | 新增 2 条验收（理由校验与重复申请与通过解冻、驳回保留固化）；后端全量 264 passed；前端 216 单测、32 端到端；契约导出 154 paths / 69 tables / 188 routes，80 条调用路径 79 条对齐 |
| B-44 | 计划版本费用聚合（完成，本轮） | 计划行补“本版费用”：以任务载荷里的分镜标识关联生成任务，再联用量台账汇总 `estimated_amount`，金额按人民币千分位显示，未产生费用显示“—”；不新增表、不加接口，随 `GET /projects/{id}/storyboard-plans` 一并下发，回答“这一版跑了多少任务、花了多少” | 扩展既有验收（派发后写入一条用量记录，计划行任务数与费用同步为 1 条 / ¥3.50）；后端全量 264 passed；前端 216 单测、32 端到端；契约导出 154 paths / 69 tables / 188 routes，80 条调用路径 79 条对齐 |
| B-21 | 项目摘要与工作流聚合（完成） | 新增 `GET /projects/{id}/summary`（实体、分集/时间线/输出/素材/审核/交付/质检计数、成片进度、指标、最近产出）与 `GET /projects/{id}/workflow`（七段阶段链、十五状态定义、当前身份可执行治理动作），状态与阶段字典由聚合下发；生命周期页改为消费两个聚合接口，删除 `/project-states`、`/stage-pipeline` 两个零调用字典调用与演示路由 | 新增 3 条验收；后端全量 209 passed |
| B-22 | 首页聚合（完成，本轮） | 新增 `GET /workspace/home`，按登录身份返回指标（在制项目/运行任务/待处理/预算）、在制项目列表、运行中生成任务（含业务编号与集号）、未读通知与最近审计；前端新增首页契约投影，项目与任务在真实模式落到页面字段；首页不再依赖演示传输层 | 新增 3 条验收（空态指标与集合、在制项目与运行任务与未读通知计数、无项目读取权限 403）；后端全量 212 passed；待建路径 27 → 26 |

## 三、顺序与依赖

`B-01 → B-02 → B-03 → B-04 → B-05 → B-06/B-07 → B-08 → B-09 → B-10 → B-11/B-12 → B-13 → B-14 → B-16 → B-15 → B-17 → B-18 → B-19 → B-21 → B-22 → B-20 → B-23 → B-24 → B-25 → B-26 → B-28 → B-29 → B-30 → B-31 → B-32 → B-33 → B-34 → B-35 → B-36 → B-37 → B-38 → B-39 → B-40 → B-41 → B-42 → B-43 → B-44 → B-27`。

B-03 是其余任务的前置；B-13/B-14 可与 B-05 之后并行准备。每项完成需更新本表状态，并在 `docs/WEB-DELIVERY-BACKLOG.md` 记录对应前端联调任务。

- B-17 前后端对齐审计（完成，本轮更新）：前端 74 条调用路径中 73 条已对齐真实路由，唯一未对齐的是 `POST /mock/reset`（开发态能力，真实模式显式拒绝）；音频、版权、预算与治理五页已随 B-34/B-35/B-36 切真实接口，规格页写操作全部走真实路由，规格页演示登记已清零。
- 规格页读接口不再走演示态：30 个页面的取数目标全部落在后端路由或项目级重写上，登记表为空；新增缺口仍由契约守卫强制登记。


