# Web 重建 · 任务推进规范与看板

基线：`develop` 最新提交（mock 传输层、47 条业务路由、45 个页面组件 + SpecPage 13 组）。本文件是后续整改的唯一任务源，新增任务先登记再开工。

## 一、推进规则

1. 一任务一提交，Conventional Commits：`feat|fix|refactor|chore(web): <范围> <结果>`；只提交 `develop`。
2. 目录硬约束：域主入口 `views/<domain>/index.vue`；域内子页 `views/<domain>/<page>/index.vue`；域私有组件/逻辑放 `<domain>/components|composables`，跨域才进 `components/ui|shell`。
3. 分层硬约束：页面不直连 `api/client`、不出现 `http.*`，一律走 `services/<domain>/index.ts`；`npm run check:layering` 必须通过。
4. 完成定义（DoD）：`npm run check` 全绿（typecheck + 路由 56/56 + 规格 33/33 + 分层）→ `npm run test:e2e` 全绿（3 条用例）→ 浏览器冒烟目标页无控制台报错 → 清理临时脚本/空目录/测试产物 → 提交并在本看板更新状态。
5. 不接真实 API；接口差异只改 service 内部，页面与 mock 契约保持稳定。
6. 每轮交付固定两段：**完成任务**（含提交号/验证结果）+ **后续推进**（下一项任务 ID 与验收点）。

## 二、任务看板

| ID | 任务 | 状态 | 验收标准 |
| --- | --- | --- | --- |
| S-01 | 页面按域内聚（index.vue） | 完成 `df57895` | 24 页全部域级入口，路由 56/56 |
| S-02 | 数据访问收敛 services/<domain> | 完成 `df57895` | 页面 0 处 `http.*`，12 域 service |
| S-03 | 清理重构空目录与旧壳残留 | 完成 | `src` 下空目录数 = 0 |
| S-04 | 统一质量门禁 `npm run check` | 完成 | 4 项检查串联通过 |
| P-01 | 跳转/弹窗规范落地：跨页用路由、查看/编辑用抽屉、不可逆用 confirm | 完成（本轮） | 24 页核对完毕；`window.prompt` 清零，终止/交付/归档为危险确认 |
| P-02 | SpecPage 规格页瘦身：同构页按域合并，目标 ≤15 条 | 完成（本轮） | 33 条规格归为 13 个域组，组内标签切换，56 路由覆盖不变 |
| P-03 | 域内 composables 抽取（项目范围、权限、列表筛选） | 完成（本轮） | 3 个共享 composable：useProjectScope / usePermission / useTableQuery，3 个页面已接入 |
| P-04 | 交互文案与空态统一（按钮主次、空态、危险色） | 完成（本轮） | 24 页走查完成，清单见 `docs/PAGE-CONTENT-AUDIT.md`；16 处裸空态收敛到 EmptyState；交付/终止/归档/退回/取消为危险确认 |
| F-01 | 全流程 E2E：立项→创意→剧本→镜头→生产→后期→质检→交付 | 完成（本轮） | 新建项目从三步表单走完 10 个关卡至交付；存量项目后期→质检→终审→交付闭环；`npm run test:e2e` 退出码 0 |
| F-02 | 权限矩阵快照测试：各身份可访问路由 | 完成（本轮） | 6 身份 × 56 路由快照生成并可回归；owner 41、staff 35、admin 31、dept 24、auditor 21、ops 6 |
| F-03 | mock 契约字段映射（为将来真实 API 预留） | 完成 `2125f74` | `services/projects/contract.ts` 收敛 `code/title ↔ id/name`、UUID `record_id`、旧状态回填与请求载荷映射；页面 0 改动；4 条单测通过 |
| F-04 | 项目 DTO 与设定字段映射 | 完成（本轮） | `contract.ts` 对齐 `record_id/id/name + brief + owner/budgetState/版本`；创建/更新白名单透传；未知字段由后端 422；单测 5 条 |
| F-05 | 生成任务契约映射 | 完成（本轮） | 页面中文状态、`project/ep/shot/kind` 与后端 `capability/parameters` 的映射在 `services/video/contract.ts` 收敛；任务号/UUID 缓存；页面 0 改动；7 条单测 |
| Q-01 | CI 接入 `npm run check` + 构建 + E2E | 完成（本轮） | `frontend-quality` 串联 check/lint/test/build/check:size；mock E2E 与真实 API 验收拆为独立 job；ESLint 51 errors → 0 |
| Q-02 | 性能预算：主包 ≤450KB，SpecPage 独立 chunk | 完成（本轮） | 入口包 469.51KB → 23.00KB；vendor-vue 102.89KB、mock 343.92KB 独立；`npm run check:size` 在 CI 阻断超预算 |

## 三、推进顺序

`F-01 → F-02 → P-04 → Q-01 → Q-02 → F-03`；后端按 `docs/BACKEND-FOLLOWUP.md` 的 B-01 → B-03 并行启动，前端以 mock 契约先行为准。

## 四、后端跟进

真实 API 待办独立登记在 `docs/BACKEND-FOLLOWUP.md`（B-01 契约 → B-02 状态机 → B-03 权限 → 生成/成本/质检/交付/资产/组织/通知/运维 → 数据源切换）。前端只在 service 内部替换实现，页面不改。

- B-16 模型配置后端已就绪（`/providers`、`/model-profiles`、`/capabilities`，见 `docs/04-api/MODEL-CONFIG.md`）；前端待补 `services/models` 真实分支，把 `/models/providers|profiles|capabilities` 三页从 mock 切到真实 API，并补契约测试。
- B-17 前后端对齐审计（完成，本轮更新）：前端 74 条调用路径中 73 条已对齐真实路由；唯一未对齐的是演示数据重置 `POST /mock/reset`，规格页写操作已全部走真实路由，规格页读接口已全部切真实，演示登记清零。演示层按真实路径回放，页面不再感知数据源。
- B-33 创作闭环与传输层收敛（前端已切）：创意简报、方案生成、方案选定、空白剧本与剧本审核五条路径改调真实接口，方案对比改由项目摘要的 `creativePlans` 驱动；素材页「登记资产」在演示模式不再伪造登记，真实模式直接上传文件；同时删除零调用的 `assetApi.create`、`creationApi.reviews` 与随之失效的登记校验器、演示处理器；创作、导演、质检、后期、生成五域的演示专用路径改为与真实后端同路径，演示服务器按路径回放，`MOCK_ONLY_ENDPOINTS` 只剩 `/mock/reset`。
- B-26/B-28 至 B-32 平台、质检与导演后期（前端已切）：身份字典、企业主体、平台参数、产能分析、项目镜头清单、轨道字典、时间线重建、跨项目任务列表全部改调真实路由；镜头清单在真实模式走 `/projects/{id}/shots`，规格页返工台账端点改为 `/quality-reworks`（演示层同步补同路径集合，两端共用一份取数口径），服务契约用例的镜头真实路径一并更新。
- B-20/B-23 素材编号、分类字典与引用投影（前端已切）：素材卡片、详情、搜索与复制改用后端业务编号（`code`），卡片上的内部标识只用于跳转；分类标签改从 `GET /assets/catalog` 取，失败退回内置表且不阻断列表；引用区块直接用后端的项目编号与名称、类型中文名、对象中文描述与引用状态，`services/assets` 新增字典调用并纳入服务契约用例。
- B-24/B-25 批量输出与人物档案（前端已切）：后期分集页「批量输出」改为一次提交全部未输出分集，后端按集配对时间线与成片素材，页面只展示成功集数与未输出集的原因；创作工作台的建人、删人与人物画像改用项目级人物接口，人物列表随项目摘要一并下发，字段差异（`appearance ↔ look`）收敛在 `services/creation/contract.ts`。
- B-34 音频三页（前端已切）：音色档案、配乐与音效、字幕与口型三页的取数与四处写操作改调 `services/audio` 的真实接口，页面行字段由 `contract.ts` 统一投影（演示行与后端回执共用一套投影，不再按运行模式分支）；`demo-endpoints.json` 删掉 7 条音频登记项，剩 10 条。
- B-35 版权台账与预算（前端已切）：版权页取数与「登记授权」改调 `POST /rights`，页面只提交对象、类型、权利人、授权依据，编号与到期判定交给后端；预算页「调整预算」改为选项目 + 总额 + 原因调 `PATCH /projects/{id}/budget`，`PATCH /budgets/{scope}` 假契约与页面里的区域、期限、商用常量一并删除，`demo-endpoints.json` 再删 3 条，剩 7 条。
- B-36 治理五页（前端已切）：调用流水、风险与异常、能力接入、项目成员授权、离职与移交五页改调治理域真实回执，回执字段与页面列名同构，无需投影；成员授权表格行键从项目改为「项目:成员」，一项目多人不再被判为重复行；`demo-endpoints.json` 再删 5 条，剩 2 条。
- B-37 场地页（前端已切）：导演世界页取数改走 `/projects/{项目}/locations`，编号、内外景、光线、色彩、参考图数量、版本与状态全部来自场景档案；场景创建仍走既有项目级接口并由后端取号；演示层补同路径回放，`demo-endpoints.json` 再删 1 条，剩 `storyboard-plans`。
- B-38 镜头计划页（前端已切）：导演镜头生产计划页取数改走 `/projects/{项目}/storyboard-plans`，计划编号、版本、范围、镜头数、任务数、固化时间与状态全部来自后端派生；固化口径改为「全量镜头契约齐备」，演示层补同路径回放并删除两条已无调用方的集合路由，登记表清空。
- B-46 演示层与生产包解耦（前端已收口）：行类型抽到 `services/types`，路由表、导航与插件目录迁到 `config`，阶段链迁到 `domain/workflow`；演示层只在模拟模式按需加载，生产包不再包含演示处理器与种子数据；项目上下文去掉写死编号，规格页授权与预算下拉取真实项目。
- B-45 删除演示专用接口（前端已收口）：页面默认接真实后端，设置页移除数据模式说明与「重置数据」危险区，`services/dev` 与 `spec/demo-endpoints.json` 删除；规格页取数规则只留 `spec-endpoints.json`；端到端改用 `vite build --mode e2e` 单独出包，32 条用例照常运行。
- B-44 计划版本费用（前端已接）：计划表新增“本版费用”列，金额与任务数同源来自后端聚合，未产生费用显示“—”
- B-43 计划解冻审批（前端已接）：已固化行给出「申请解冻」，填理由后调真实接口；待审批行给出「审批解冻」，选择通过或驳回并填意见。计划表新增解冻状态列，演示层无审批台账时明确拒绝。
- B-42 契约批量补齐（前端已接）：计划行存在缺契约镜头时给出「补齐契约」，二次确认后调 `POST /storyboards/{记录标识}/contracts/backfill`，提示沿用上一版与最小草稿各几条并重载；已固化行不再显示该动作，演示层无镜头级台账时明确拒绝。
- B-41 计划版本对比（前端已接）：计划表对 v2 及以后的版本给出「对比上一版」，按同集上一版调 `GET /storyboards/{记录标识}/diff?base=`，回执摘要直接进提示；演示数据没有同集多版本镜头明细，演示模式会明确提示切真实后端。
- B-40 计划派发准入与版本派生（前端已切）：计划表新增“已备契约 / 缺契约镜头”两列，缺口直接显示镜头号；已固化行给出「新建版本」，调 `POST /storyboards/{记录标识}/versions` 派生下一版并重载；未固化行保持「固化计划」。带镜头的任务入队由后端校验计划已固化，前端提示与后端拒绝口径一致。
- B-39 分镜计划固化（前端已切）：计划页对未固化版本提供「固化计划」动作，二次确认后调 `POST /storyboards/{记录标识}/freeze`，成功提示并重载列表；固化校验（契约齐备、空分镜、重复固化）全部由后端判定，前端不再自行推断状态。演示层同路径回放，但种子计划均已固化，该动作只在真实模式可见。
- B-27 镜头语法（后端已补，页面无需改契约）：镜头清单已回传时长、机位与运镜，编排与预览页直接显示后端字段，缺省值为「—」；镜头创建表单提交的提示词写入镜头行，不再只存在契约载荷里。

## 五、状态更新约定

- 开工：状态改「进行中」，写清本轮范围与不改动项。
- 阻塞：在看板对应行标注阻塞原因与所需输入，不跨任务硬推。
- 完成：补提交号 + `npm run check` 结果 + 冒烟页面清单，再进入下一 ID。

## 六、测试门禁

- 单元/静态门禁：`cd web && npm run check`。
- 全链路：`cd web && npm run test:e2e`，由 `scripts/run-e2e.mjs` 构建后启动 4173 预览并在结束时回收，不留下常驻进程。若本机 4173 落在 Hyper-V 保留端口段（Windows 上 `listen EACCES`），用 `E2E_PORT=3000` 覆盖，配置与脚本会一起切换。
- 权限基线：`tests/e2e/__snapshots__/permission-matrix.spec.ts/permission-matrix.json`；仅权限规则有意变更时执行 `npx playwright test tests/e2e/permission-matrix.spec.ts --update-snapshots`，并在提交说明中解释差异，CI 禁止自动更新。
- E2E 只依赖 mock；新增页面若改权限或主流程，必须同步更新快照或用例断言。



