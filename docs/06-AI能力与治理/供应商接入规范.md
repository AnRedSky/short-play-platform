# AI Provider 接入规范

## 能力契约
TextGeneration、ImageGeneration、VideoGeneration、TTS、ASR、MusicGeneration 独立定义请求/结果 Schema。统一能力标识、超时、错误模型、任务状态、取消能力、用量摘要和健康检查。同步图片和异步视频最终都映射为 GenerationTask。

## 责任边界
Provider 负责 HTTP/SDK 协议适配、请求响应转换、供应商状态映射、错误归一化和健康检查。Provider 不写业务数据库、不创建资产、不判断项目权限、不修改剧本/镜头状态。应用服务负责策略、任务、Attempt、资产、用量和审计。

## Registry / Capability Catalog / Router / Policy
Registry 注册适配器；Capability Catalog 声明模型能力、输入要求、限制和计价单位；Router 根据任务能力、输入兼容、项目策略、预算、健康状态和管理员优先级选择模型；Policy 校验数据分类、授权、供应商区域/合同、预算和外发策略。Fallback 只能在策略允许的候选集内执行。

## 凭据与网络安全
API Key 应用层加密；加密主密钥通过安全渠道注入且不入库/Git；日志只记录凭据 ID 和脱敏摘要。Base URL 仅管理员配置；限制协议/域名，校验 DNS/IP、重定向和 TLS。下载外部结果限制私网/loopback/链路本地/元数据地址，校验大小、MIME、时长和校验和。请求有连接/读取超时、速率、并发和响应体限制。

## 任务与用量
GenerationTask 保存能力、模型、Provider、参数、Prompt 版本/摘要、输入快照、幂等键和状态；TaskAttempt 保存供应商 task ID、请求/响应摘要、错误码、时间和耗时。敏感内容按分类与保留策略存储。用量区分供应商账单、接口返回 usage 和平台估算。

## 实施顺序
P0 contracts + Mock Text/Image/Video/TTS；P0 Registry/Router/Policy；P0 Generation Application Service；P1 首个真实 LLM/Image/Video/TTS Provider 按需接入；P1 用量、预算、健康和回退。Mock 是 CI 默认路径，真实 API 测试仅在受控环境运行。

## 验收
Mock 与真实 Provider 可替换而不修改业务模块；错误/超时/限流归一；异步任务可查询；凭据不泄露；每次调用有 Attempt、审计和用量记录；故障切换不绕过数据外发策略。

## 2026-11-18 默认 Provider 决策

MVP 默认适配器为 Mork。Adapter 负责 Mork API 鉴权、请求/响应 Schema 转换、异步任务状态映射、错误归一、超时和限流处理。具体模型 ID、能力、价格和参数必须来自供应商文档/受控实测/管理员配置；未知值标记 unknown，不得推测。

配置至少包含 provider_key、base_url（受域名白名单约束）、secret_ref、model_id、capabilities、timeout、rate_limit、enabled 和配置版本。密钥通过安全环境/密钥管理注入或加密引用，不进入 Git、日志或前端。

Mork 未配置或凭据无效时返回 `PROVIDER_NOT_CONFIGURED` 或明确的凭据错误；禁止静默 fallback 到 Mock 或其他供应商。Mock 仅供 CI 和显式标识的演示环境。Provider 不写业务数据库；Generation Application Service 负责 Task/Attempt、资产产物、用量和审计。

## 2026-11-29 实现进度（B-16）

- 已实现 OpenAI 兼容适配器（`infrastructure/providers/openai_compatible.py`）：文本/推理 `chat/completions`、图像 `images/generations`（`b64_json`）、语音 `audio/speech`；其余能力族（视频/音乐/语音识别/数字人等）在能力字典中标记未接入，不登记档案、不配置路由。
- 供应商配置落库 `model_providers`（端点、认证方式、能力、配额备注、启停、超时、配置版本）；API Key 以 Fernet 加密只存密文，接口只回掩码，轮换密钥即回落「未验证」。
- 出站校验：仅 `http(s)`、禁 URL 内嵌账号、可选主机白名单、生产禁回环/内网、每次调用前重解析 DNS（防 rebinding）、响应体大小上限。
- 运行时 Registry 由「内置 Mock（仅 CI/演示）+ 组织内已启用且已验证的供应商」组成，按组织装配，租户隔离；生产不注册 Mock。
- 生成任务创建时解析能力路由，写入不可变 `model_snapshot`（档案/供应商/适配器/模型/配置版本/许可），后续改配置只影响新任务。
- Mork 适配器仍待官方协议与凭据；在此之前 Mork 能力不可路由，明确返回 `PROVIDER_NOT_CONFIGURED`，不静默回退 Mock。
