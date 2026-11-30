# 部署与运维规范

## 部署目标
企业 Linux + Docker Compose。服务包括 Nginx/Web、FastAPI API、Celery Worker（按队列拆 AI/Media 进程）、PostgreSQL、Redis；确有周期调度时启用 Celery Beat。FFmpeg 位于受控媒体 Worker 镜像。

## 配置
开发/测试/生产分离。配置按 `.env.example`（仓库内置默认）→ `.env` → `.env.{APP_ENV}` → 进程环境变量依次叠加，后层覆盖前层、前层缺失才回落；容器与生产环境只通过环境变量注入。本机开发复用已有 PostgreSQL/Redis 容器（6432/9770），需要独立实例时改到 `docker/docker-compose.infra.yml` 的 5432/6379。`API_PORT` 是端口唯一来源，`start_api.py`、项目 compose 的宿主机映射与 e2e 脚本共用它。环境变量包含 DATABASE_URL、REDIS_URL、CELERY_BROKER_URL、CELERY_RESULT_BACKEND、SECRET_KEY、STORAGE_ROOT、MAX_UPLOAD_SIZE、CORS_ORIGINS、PUBLIC_BASE_URL、LOG_LEVEL。真实密钥不得进入 Git、镜像或普通日志；通过企业密钥管理或受控环境注入。数据库迁移（`alembic upgrade head`）在目标库不存在时会自动创建该库。

## 持久化
PostgreSQL、必要的 Redis 数据、媒体存储、备份目录使用独立持久卷。备份包含数据库、媒体和必要配置；密钥恢复材料单独加密保管。明确 RPO/RTO 由部署方结合业务确定。

## 发布
检查版本/配置/备份 → 固定镜像摘要/代码版本 → Alembic upgrade → 有序重启 API/Worker → health check/冒烟/队列检查 → 观察错误率、队列、磁盘和 Provider → 记录发布。数据库迁移遵循向前兼容；失败时按兼容策略回滚应用，避免盲目降级数据。

## 运行
监控 CPU、内存、磁盘、PostgreSQL 连接、Redis、Celery 队列、API 延迟、任务耗时、Provider 延迟/错误率、FFmpeg 失败和存储增长。日志结构化、脱敏、轮转和保留。配置素材归档和清理策略。API、AI Worker、Media Worker 可独立限流和扩缩容。

## 验收
干净 Linux 主机可按文档部署；API/Worker 可独立重启；数据卷持久化；备份可恢复；密钥不在仓库/镜像；升级、健康检查和回滚步骤经过演练。

## 2026-11-30 初始化数据边界（写死，不得混用）

首次部署与演示数据是两条互不相交的路径：

| 场景 | 唯一入口 | 写入内容 | 禁止事项 |
| --- | --- | --- | --- |
| 生产首次初始化 | `POST /api/v1/auth/bootstrap`，或启动时 `BOOTSTRAP_ADMIN_*` 环境变量自动执行一次 | 一个管理员账号与一个组织；部门、成员、角色与项目由管理员在页面创建 | 不得在生产执行 `scripts/seed_db.py --demo` |
| 开发与验收环境 | `scripts/seed_db.py`（不带参数）或 `--demo` | 不带参数只同步权限目录与角色模板；`--demo` 追加示例组织、两个部门、三个账号、供应商与示例项目 `SP-10001` | 不得把示例账号口令用于生产 |

`--demo` 写入真实业务表里的正常数据，重复执行只补缺失项；它当前会补到 16 集、一份带场次的剧本、两个人物、一版已固化分镜与 8 条镜头，让开发与端到端从空库一步到可登录、可立项、可看分镜、可走完后期。生产的"从空到可用"由 bootstrap 加上管理员在页面上的操作完成，脚本不参与，也不会被启动流程自动调用。

生成能力不提供任何默认供应商：`PROVIDER_MOCK_ENABLED` 在示例配置与生产恒为 `false`，内置适配器只在测试环境或显式开启时可用。供应商未登记、未验证或未配主模型时，建任务会回 `PROVIDER_NOT_CONFIGURED`（409）并在回执里给出「登记供应商 → 验证连通性 → 登记模型档案 → 配置主模型」四步，前端弹窗会显示同一句提示。真实供应商验收用 `cd web && npm run test:e2e:provider`，配合 `PROVIDER_SMOKE_CODE` 指向已登记的供应商编号。

前端不再有演示数据模式：`VITE_DATA_MODE` 与 `src/mock` 已整体移除，生产包与验收包是同一份构建，页面数据只来自 FastAPI。端到端用真实后端跑（`web/scripts/run-real-e2e.mjs`：临时库 → 迁移 → 种子 → 接口服务 → 浏览器用例）。

## 2026-11-18 Provider 运行配置补充

真实 Mork Adapter 的凭据通过部署环境/受控密钥管理注入，不能提交到 `.env.example` 的真实值、镜像或日志。缺少 Mork 配置时生成接口应明确返回 PROVIDER_NOT_CONFIGURED；部署/开发环境不得通过任何默认成功路径掩盖配置缺失。部署目录和 Compose 服务沿用仓库现有文件，不进行目录重组。
