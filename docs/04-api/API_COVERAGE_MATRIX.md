# API 实际覆盖矩阵（develop 基线）

> 基线：本轮审计后的工作区；路由清单由 `scripts/export_runtime_contracts.py` 从路由装饰器导出，与运行时 OpenAPI 一致。
> 所有路径省略 `/api/v1` 前缀；`显式权限` 指路由函数上 `require_permission(...)` 的声明，服务内部还会做项目级二次校验。
> “存在”只说明路由已注册，不等于业务闭环；闭环状态见 `docs/04-api/FRONTEND-BACKEND-ALIGNMENT.md`。

## 一、规模

| 指标 | 数值 |
|---|---:|
| OpenAPI 路径 | 114 |
| 路由声明（方法 × 路径） | 144 |
| SQLAlchemy 表 | 61 |
| Alembic 迁移头 | `0019_model_config` |
| 前端 service 调用点 | 78 |
| 其中命中后端真实路由 | 30 |
| 后端路由尚无前端调用 | 详见导出产物 `backend_routes_without_api_client` |

## 二、路由清单

### Assets 资产

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| PUT | `/asset-uploads/{upload_id}/content` | — | `put_asset_upload_content` |
| GET | `/assets/{asset_id}` | `project.read` | `read_asset` |
| PATCH | `/assets/{asset_id}/authorization` | `asset.manage` | `update_asset_authorization` |
| GET | `/assets/{asset_id}/download` | `project.read` | `download_asset` |
| POST | `/assets/{asset_id}/formalize` | `asset.manage` | `formalize_asset` |
| POST | `/assets/{asset_id}/qc` | `asset.manage` | `run_asset_qc` |
| GET | `/assets/{asset_id}/references` | `project.read` | `list_asset_references` |
| POST | `/assets/{asset_id}/references` | `asset.manage` | `add_asset_reference` |
| DELETE | `/assets/{asset_id}/references/{reference_id}` | `asset.manage` | `delete_asset_reference` |
| POST | `/assets/{asset_id}/versions` | `creation.write` | `upload_asset_version` |
| POST | `/projects/{project_id}/asset-uploads` | `creation.write` | `create_asset_upload` |
| POST | `/projects/{project_id}/asset-uploads/{upload_id}/complete` | `creation.write` | `complete_asset_upload` |
| GET | `/projects/{project_id}/assets` | `project.read` | `list_assets` |
| POST | `/projects/{project_id}/assets` | `creation.write` | `upload_asset` |
| POST | `/projects/{project_id}/exports` | `creation.write` | `create_export` |

### Audit 审计

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/audit-logs` | `audit.read` | `list_audit_logs` |

### Auth 认证

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| POST | `/auth/bootstrap` | — | `bootstrap` |
| POST | `/auth/login` | — | `login` |
| POST | `/auth/logout` | — | `logout` |
| GET | `/auth/me` | — | `me` |
| POST | `/auth/me/revoke-all` | — | `revoke_all` |
| POST | `/auth/refresh` | — | `refresh` |

### Costs 成本预算

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/budgets` | `cost.read` | `list_budgets` |
| GET | `/costs` | `cost.read` | `list_costs` |
| GET | `/costs/summary` | `cost.read` | `cost_summary` |
| PATCH | `/projects/{project_id}/budget` | `cost.manage` | `update_budget` |
| GET | `/projects/{project_id}/costs` | `cost.read` | `project_costs` |

### Models 模型配置

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/capabilities` | — | `list_capabilities` |
| GET | `/capabilities/{capability}/impact` | — | `capability_impact` |
| POST | `/capabilities/{capability}/route` | — | `update_capability_route` |
| GET | `/model-profiles` | — | `list_model_profiles` |
| POST | `/model-profiles` | — | `create_model_profile` |
| PATCH | `/model-profiles/{profile_code}` | — | `update_model_profile` |
| GET | `/providers` | — | `list_providers` |
| POST | `/providers` | — | `create_provider` |
| POST | `/providers/test-all` | — | `test_all_providers` |
| PATCH | `/providers/{provider_code}` | — | `update_provider` |
| POST | `/providers/{provider_code}/test` | — | `test_provider` |

### Creation 创作

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/characters/{character_id}` | `project.read` | `read_character` |
| POST | `/characters/{character_id}/versions` | `creation.write` | `create_character_version` |
| GET | `/episodes/{episode_id}` | `project.read` | `read_episode` |
| POST | `/episodes/{episode_id}/scripts` | `creation.write` | `create_script` |
| POST | `/episodes/{episode_id}/storyboards` | `creation.write` | `create_storyboard` |
| GET | `/projects/{project_id}/characters` | `project.read` | `list_characters` |
| POST | `/projects/{project_id}/characters` | `creation.write` | `create_character` |
| GET | `/projects/{project_id}/episodes` | `project.read` | `list_episodes` |
| POST | `/projects/{project_id}/episodes` | `creation.write` | `create_episode` |
| GET | `/projects/{project_id}/props` | `project.read` | `list_props` |
| POST | `/projects/{project_id}/props` | `creation.write` | `create_prop` |
| GET | `/projects/{project_id}/scenes` | `project.read` | `list_production_scenes` |
| POST | `/projects/{project_id}/scenes` | `creation.write` | `create_production_scene` |
| GET | `/projects/{project_id}/stories` | `project.read` | `list_stories` |
| POST | `/projects/{project_id}/stories` | `creation.write` | `create_story` |
| GET | `/projects/{project_id}/story-bibles` | `project.read` | `list_story_bibles` |
| POST | `/projects/{project_id}/story-bibles` | `creation.write` | `create_story_bible` |
| POST | `/props/{prop_id}/versions` | `creation.write` | `create_prop_version` |
| POST | `/scenes/{scene_id}/versions` | `creation.write` | `create_scene_version` |
| POST | `/script-scenes/{scene_id}/dialogues` | `creation.write` | `create_dialogue` |
| POST | `/script-versions/{version_id}/reviews` | `script.review` | `review_script_version` |
| GET | `/script-versions/{version_id}/scenes` | `project.read` | `list_script_scenes` |
| POST | `/script-versions/{version_id}/scenes` | `creation.write` | `create_script_scene` |
| GET | `/scripts/{script_id}/reviews` | `script.review` | `list_script_reviews` |
| GET | `/scripts/{script_id}/versions` | `project.read` | `list_script_versions` |
| POST | `/scripts/{script_id}/versions` | `creation.write` | `create_script_version` |
| GET | `/shots/{shot_id}/contracts` | `project.read` | `list_shot_contracts` |
| POST | `/shots/{shot_id}/contracts` | `creation.write` | `create_shot_contract` |
| GET | `/storyboards/{storyboard_id}/shots` | `project.read` | `list_shots` |
| POST | `/storyboards/{storyboard_id}/shots` | `creation.write` | `create_shot` |

### Post-production 后期与交付

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/deliveries` | `delivery.read` | `list_deliveries` |
| GET | `/deliveries/{package_id}` | `delivery.read` | `read_delivery` |
| GET | `/deliveries/{package_id}/download` | `delivery.read` | `download_delivery` |
| POST | `/projects/{project_id}/deliveries` | `delivery.execute` | `create_delivery` |
| GET | `/projects/{project_id}/delivery-checklist` | `delivery.read` | `delivery_checklist` |
| GET | `/projects/{project_id}/episode-outputs` | `project.read` | `list_outputs` |
| POST | `/projects/{project_id}/episodes/{episode_number}/outputs` | `post.write` | `create_output` |
| GET | `/projects/{project_id}/reviews` | `project.read` | `list_reviews` |
| POST | `/projects/{project_id}/reviews` | `final.review` | `create_review` |
| GET | `/projects/{project_id}/timelines` | `project.read` | `list_timelines` |
| POST | `/projects/{project_id}/timelines` | `post.write` | `create_timeline` |
| GET | `/timelines/{timeline_id}` | `project.read` | `read_timeline` |
| POST | `/timelines/{timeline_id}/freeze` | `post.write` | `freeze_timeline` |

### Generation 生成任务

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| POST | `/generation/providers/{provider_code}/callbacks` | `platform.config` | `provider_callback` |
| POST | `/generation/queue/dispatch` | `platform.config` | `dispatch_queue` |
| POST | `/generation/queue/recover` | `platform.config` | `recover_queue` |
| GET | `/generation/tasks/{task_id}` | `project.read` | `read_generation_task` |
| POST | `/generation/tasks/{task_id}/cancel` | `creation.write` | `cancel_generation_task` |
| POST | `/generation/tasks/{task_id}/pause` | `task.operate` | `pause_generation_task` |
| POST | `/generation/tasks/{task_id}/resume` | `task.operate` | `resume_generation_task` |
| POST | `/generation/tasks/{task_id}/retry` | `task.operate` | `retry_generation_task` |
| GET | `/models/providers` | `project.read` | `list_providers` |
| GET | `/projects/{project_id}/generation/tasks` | `task.read` | `list_generation_tasks` |
| POST | `/projects/{project_id}/generation/tasks` | `creation.write` | `create_generation_task` |

### Health 健康检查

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/health` | — | `health` |
| GET | `/health/ready` | — | `readiness` |

### Notifications 通知

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/notifications` | `notify.handle` | `list_notifications` |
| POST | `/notifications/read-all` | `notify.handle` | `read_all_notifications` |
| POST | `/notifications/{notification_id}/read` | `notify.handle` | `read_notification` |

### Ops 运维

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/ops/backups` | `platform.read` | `list_backups` |
| POST | `/ops/backups` | `platform.config` | `trigger_backup` |
| GET | `/ops/health` | `platform.read` | `ops_health` |
| GET | `/ops/logs` | `platform.read` | `ops_logs` |
| GET | `/ops/overview` | `platform.read` | `ops_overview` |
| GET | `/ops/queues` | `platform.read` | `ops_queues` |

### Organizations 组织

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/organizations` | `org.read` | `list_organizations` |
| GET | `/organizations/departments` | `org.read` | `list_departments` |
| POST | `/organizations/departments` | `org.manage` | `create_department` |
| DELETE | `/organizations/departments/{department_id}` | `org.manage` | `delete_department` |
| GET | `/organizations/departments/{department_id}` | `org.read` | `read_department` |
| PATCH | `/organizations/departments/{department_id}` | `org.manage` | `update_department` |
| GET | `/organizations/members` | `org.read` | `list_members` |
| GET | `/organizations/members/{user_id}` | `org.read` | `read_member` |
| PATCH | `/organizations/members/{user_id}` | `org.manage` | `update_member` |
| POST | `/organizations/members/{user_id}/offboard` | `org.manage` | `offboard_member` |
| GET | `/organizations/offboarding` | `org.read` | `list_offboarding` |
| GET | `/organizations/{organization_id}` | `org.read` | `read_organization` |

### Projects 项目

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/projects` | `project.read` | `list_projects` |
| POST | `/projects` | `project.create` | `create_project` |
| GET | `/projects/{project_id}` | `project.read` | `read_project` |
| PATCH | `/projects/{project_id}` | `project.read` | `update_project` |
| GET | `/projects/{project_id}/members` | `project.read` | `list_project_members` |
| POST | `/projects/{project_id}/members` | `project.manage` | `add_project_member` |
| DELETE | `/projects/{project_id}/members/{user_id}` | `project.manage` | `remove_project_member` |
| PATCH | `/projects/{project_id}/members/{user_id}` | `project.manage` | `update_project_member` |
| POST | `/projects/{project_id}/transitions` | `project.read` | `transition_project` |

### Quality 质检

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| POST | `/projects/{project_id}/quality/runs` | `quality.operate` | `run_quality` |
| GET | `/quality-issues` | `quality.read` | `list_issues` |
| GET | `/quality-levels` | `quality.read` | `quality_levels` |
| GET | `/quality-reports` | `quality.read` | `list_reports` |
| GET | `/quality/rules` | `quality.read` | `quality_rules` |

### Workflow 工作流

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/projects/{project_id}/workflow-runs` | `project.read` | `list_workflow_runs` |
| POST | `/projects/{project_id}/workflow-runs` | `creation.write` | `start_workflow_run` |
| GET | `/projects/{project_id}/workflows` | `project.read` | `read_workflow_definition` |
| GET | `/workflow-runs/{run_id}` | `project.read` | `read_workflow_run` |
| POST | `/workflow-runs/{run_id}/cancel` | `creation.write` | `cancel_workflow_run` |
| POST | `/workflow-runs/{run_id}/recover` | `creation.write` | `recover_workflow_run` |

### Roles 角色

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/roles` | `grant.manage` | `list_roles` |
| POST | `/roles` | `grant.manage` | `create_role` |
| GET | `/roles/{role_id}` | `grant.manage` | `read_role` |
| POST | `/roles/{role_id}/assignments` | `grant.manage` | `assign_role` |
| DELETE | `/roles/{role_id}/assignments/{user_id}` | `grant.manage` | `unassign_role` |

### Users 用户

| 方法 | 路径 | 显式权限 | 处理函数 |
|---|---|---|---|
| GET | `/users` | `org.read` | `list_users` |
| POST | `/users` | `org.manage` | `create_user` |
| GET | `/users/{user_id}` | `org.read` | `read_user` |
| PATCH | `/users/{user_id}` | `org.manage` | `update_user` |

## 三、有路由但未闭环的能力

| 能力 | 现状 | 缺口 |
|---|---|---|
| 剧本编辑 | 有版本、场次、对白、审核接口 | 无剧本正文更新、生成、改编接口 |
| 创意阶段 | 只有故事与故事圣经 | 创意简报、创意方案候选与选定未建 |
| 时间线 | 有创建、查询、冻结 | 无片段级编辑与重建接口 |
| 导出 | `/projects/{id}/exports` 生成当前成片 | 无导出任务列表、取消与验证报告 |
| 质检 | 规则、报告、问题、执行 | 报告人工确认与返工单未建 |
| 分析报表 | 只有成本维度 | 企业/个人分析聚合未建 |
| 平台配置 | 有运维接口 | 业务配置（`/ops/config`）未建 |

## 四、已知偏差

1. 部分写接口的声明权限偏宽，实际由服务层二次校验：例如 `PATCH /projects/{id}` 声明 `project.read`，服务内部要求 `project.manage`。声明与实现需要统一，避免权限文档误导。
2. 生成任务创建在已有队列路径之外，仍保留同步执行分支，长任务超时风险需在网关层限制。
3. `Mock Provider` 仅在 CI/演示环境注册，生产未配置供应商时返回 `PROVIDER_NOT_CONFIGURED`。
4. 前端默认 `VITE_DATA_MODE=mock`，未切流前所有页面数据不代表后端真实结果。
5. 资产目前没有删除接口，删除权限的越权用例无法覆盖。

## 五、统一接口规则

- 所有项目资源接口在服务端校验认证用户、项目成员权限与资源 `project_id` 一致，不信任请求体里的 `project_id`。
- 所有资产必须归属项目，引用只能发生在同项目内。
- 生成、工作流、导出等长任务创建后返回 `task_id`/`run_id`，查询快照是最终事实，通知仅为提醒。
- 质检结果只允许 `PASS`、`REVIEW_REQUIRED`、`FAIL`；`FAIL` 与退回后期在同一事务内完成。
- 时间线媒体时间只用整数 PTS 加有理数 `time_base`，冻结后不可覆盖。
- 每个新增/修改路由必须同步 OpenAPI、权限声明、错误码、契约测试与页面交互说明。

## 六、维护

- 每次改动 router/schema/service，运行 `PYTHONPATH=src python scripts/export_runtime_contracts.py --output-dir <目录>` 更新清单与本文件。
- 前端可切流的判断标准：`pytest tests/contracts` 中对应缺口登记项消失。
- 本节清单以代码为准；目标接口以统一实施基线与功能交互规范为准，两者必须分开表述。

