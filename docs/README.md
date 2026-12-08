# 正式方案文档

本目录是项目当前唯一生效的方案与工程规范入口。文档按领域拆分，具体模块规范不得与总体方案冲突；发生冲突时，以已接受的 ADR 和对应领域规范为准，并同步修订总体方案。

## 产品业务方案（唯一生效入口）

- [项目业务方案（V3.0）](项目业务方案（V3.0）.md)：产品定位与边界、组织与权限、业务对象与归属、制作链路、任务调度、资源与成本、统计口径、实施阶段与验收的唯一业务基准。

V3.0 已合并并替代《完整项目业务方案（V1.0）》与《项目业务方案 v2》。两份历史稿已移至 [archive/](archive/)，只作追溯，不再作为操作入口，也不接受修订；如需变更业务规则，直接修订 V3.0。

## 目标态功能设计

- [AI 辅助短剧制作全流程设计包](design/README.md)：立项到导出八节点的目标态功能设计，含需求分析、功能架构、剧本双路径、交互规范、技术路径与验收标准；用于研发拆解与验收，不替代 V3.0 的业务规则。

## 文档分层与归档

本目录只保留三类文档，其余一律归档：

1. **业务基准**：V3.0，回答产品规则与边界。
2. **目标态设计**：`design/` 包，回答目标态功能怎么设计。
3. **工程规范**：`00`–`16` 编号目录，回答当前工程怎么做。

一次性审计与评估报告、完成后的任务基准与进度流水、旧版原型说明，统一移入 [archive/](archive/README.md)，只作追溯；引用时须标注「已归档」。2026-12-08 清理移出的清单见 [archive/2026-12/README.md](archive/2026-12/README.md)。

## 00 项目总览
- [总体方案](00-overview/MASTER_PROJECT_PLAN.md)：产品边界、生产闭环、架构、数据、工作流、质量、交付、运营和实施总纲。
- [项目章程](00-overview/PROJECT_CHARTER.md)：目标、非目标、用户和成功标准。

## 01–10 工程规范
- [系统架构](01-architecture/SYSTEM_ARCHITECTURE.md)
- [产品范围与 MVP](02-requirements/PRODUCT_SCOPE_AND_MVP.md)
- [数据模型规范](03-database/DATA_MODEL_GUIDELINES.md)
- [API 规范](04-api/API_CONVENTIONS.md)
- [API 实际覆盖矩阵](04-api/API_COVERAGE_MATRIX.md)：当前已注册路由、缺失接口和代码偏差。
- [组织与授权治理](04-api/ORG-GOVERNANCE.md)：部门、成员、项目授权、角色撤销、离职交接与即时失效。
- [通知收件箱与审计只追加](04-api/NOTIFICATIONS-AUDIT.md)：同对象合并、已读、处理页 link 与不可改写审计。
- [运维接口](04-api/OPS-CONSOLE.md)：健康、队列深度、日志查询、备份触发与结果。
- [Service 契约测试](04-api/SERVICE-CONTRACT.md)：58 个前端 service 函数的请求/响应快照、mock/real 共用断言与真实路由缺口。
- [AI Provider 规范](05-ai-provider/PROVIDER_SPEC.md)
- [工作流与任务](06-workflow/WORKFLOW_AND_TASKS.md)
- [安全基线](07-security/SECURITY_BASELINE.md)
- [部署与运维](08-deployment/DEPLOYMENT.md)
- [测试与质量门禁](09-testing/TEST_STRATEGY.md)
- [开发规范](10-development/DEVELOPMENT.md)
- [分支管理与交付规范](10-development/BRANCHING_STRATEGY.md)
- [文档规范](10-development/DOCUMENTATION.md)
- [任务跟踪](10-development/WORK_TRACKING.md)
- [实施路线图](10-development/ROADMAP.md)

## 11–14 生产域规范
- [镜头合同](11-production/SHOT_CONTRACT.md)
- [视觉连续性](11-production/VISUAL_CONTINUITY.md)
- [质量门禁与返工](11-production/QUALITY_GATES.md)
- [时间线编辑](12-editor/TIMELINE_SPEC.md)
- [媒体导出](12-editor/EXPORT_SPEC.md)
- [模型能力注册](13-ai-governance/MODEL_CAPABILITY_SPEC.md)
- [工作流引擎决策](13-ai-governance/WORKFLOW_ENGINE_DECISION.md)
- [第三方软件与许可证治理](14-compliance/THIRD_PARTY_LICENSES.md)

## 原型与竞品调研
- [V9 静态原型](../prototype/v9/README.md)：真实前端之前的最后一版静态原型，仍由 `prototype-quality` 流水线校验；V1 至 V8 已移除，历史见 git 记录。
- [通用静态原型开发规范](../prototype/通用静态原型开发规范.md)：原型目录结构与编码约定。
- [短剧平台开源竞品分析清单](15-competitor/COMPETITOR_ANALYSIS.md)：GitHub 主流项目三组对照、五维归纳、与基线能力矩阵及机会点映射。

## 规范性约定
- MUST/必须：交付必须满足的要求；SHOULD/建议：默认采用，例外需记录理由；MAY/可选：按阶段启用。
- 所有设计状态、开发状态、测试状态和发布状态分开记录。
- 本仓库不维护并行“最新版”副本。已被取代的方案统一移入 `archive/` 并在此处标注，不继续作为当前操作入口。

## 统一实施基线（2026-11-18）

- [项目统一实施基线](01-architecture/IMPLEMENTATION_BASELINE.md)：当前唯一实施方案，包含产品范围、技术选型、模块边界、数据/API 约束、当前代码实现矩阵、依赖和阶段 DoD。
- [功能页面与交互流程规范](02-requirements/FEATURE_INTERACTION_SPEC.md)：页面信息架构、页面现状、目标操作流程、通用状态和前端实施顺序。

任何领域文档与以上基线冲突时，先修订冲突文档再开始对应功能开发；目标能力不得标记为已实现，除非有代码和测试证据。
