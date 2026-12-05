# 接入模型配置（模型 API 接入 / 自定义模型接入）

对应前端页面：`/models/providers`、`/models/profiles`、`/models/capabilities`。后端域：`src/app/domains/models`，迁移 `0019_model_config`。

## 1. 路由

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/api/v1/providers` | `models.manage` | 供应商列表；凭据仅返回掩码 |
| POST | `/api/v1/providers` | `models.manage` | 新建供应商（自定义模型接入入口） |
| PATCH | `/api/v1/providers/{code}` | `models.manage` | 改名、换端点、轮换密钥、启停、能力声明 |
| POST | `/api/v1/providers/{code}/test` | `models.manage` | 真实连通性测试（GET `/models`） |
| POST | `/api/v1/providers/test-all` | `models.manage` | 批量测试，停用项跳过并回传名单 |
| GET | `/api/v1/model-profiles` | `models.manage` | 模型档案列表；`capability`/`status` 过滤 |
| POST | `/api/v1/model-profiles` | `models.manage` | 登记模型（供应商必须已启用且已验证） |
| PATCH | `/api/v1/model-profiles/{code}` | `models.manage` | 启停、限制、单价、许可、默认参数 |
| GET | `/api/v1/capabilities` | `models.manage` | 16 个能力族 + 档案数 + 主/备路由 + 变更人 |
| GET | `/api/v1/capabilities/{cap}/impact` | `models.manage` | 该能力族的在途任务数 |
| POST | `/api/v1/capabilities/{cap}/route` | `models.manage` | 更新主/备模型与降级策略；写审计 |

`{cap}` 同时接受能力码（`text_generation`）与中文名（`文本生成`）。

## 2. 凭据与端点安全

- API Key 只以 Fernet 令牌落库（`credential_ciphertext`），接口只回传掩码（如 `sk-••••••1234`），审计不写明文。
- 主密钥取 `PROVIDER_CREDENTIAL_KEY`；为空时以 `SECRET_KEY` 作 HKDF 派生，便于本地开发。轮换主密钥会使既有密文不可解密，需同步重录密钥。
- 端点只接受 `http(s)`，拒绝 URL 内嵌账号密码；`PROVIDER_ALLOWED_HOSTS` 非空时主机必须在白名单内；生产环境禁止回环/内网地址，且每次调用前重新校验 DNS 结果（防 DNS rebinding）。
- 响应体按 `PROVIDER_MAX_RESPONSE_BYTES` 截断，超限即失败，避免大响应拖垮进程。

## 3. 模型 API 接入（OpenAI 兼容）

适配器 `infrastructure/providers/openai_compatible.py`，配置即接入，无需改代码：

| 能力 | 调用 | 输出 |
|---|---|---|
| 文本生成 / 推理 | `POST {base}/chat/completions` | `kind=text`，用量 `token` |
| 图像生成 / 图像编辑 | `POST {base}/images/generations`（要求 `b64_json`） | 内联 PNG，由生成域落盘为 `storage_key` |
| 语音合成 | `POST {base}/audio/speech` | 内联音频，用量 `character` |

端点填法：填到版本根，例如 `https://gateway.example.com/v1`；如需特殊路径，用供应商 `extra_config.paths` 覆盖 `models/chat/images/speech`。

错误映射：`429 → PROVIDER_RATE_LIMITED`（可重试）、`401/403 → PROVIDER_AUTH_FAILED`、`5xx → PROVIDER_UNAVAILABLE`（可重试）、其余 4xx → `VALIDATION_ERROR`。

尚未接入真实适配器的能力族（视频生成/视频编辑/语音识别/音乐生成/音效/口型/数字人/视觉理解/审核/视频处理/转码）在能力字典中 `implemented=false`，既不能登记档案也不能配置路由；Mock 适配器只在 CI 与显式演示环境注册，生产不出现。

## 4. 自定义模型接入步骤

1. `POST /providers` 声明 `adapter=openai_compatible`、`base_url`、`api_key`、`capabilities`（如 `["文本生成","图像生成"]`）。
2. `POST /providers/{code}/test` → `verifyStatus=已验证`。换端点或换密钥会自动回落 `未验证`。
3. `POST /model-profiles` 登记模型：`provider`、`model`、可选 `status` 与 `note`；分类由后端按供应商能力声明与模型名自动识别，无需提交 `cap`。
4. `POST /capabilities/{cap}/route` 设主模型/备选/降级策略；备注选填，可写切换原因、验收依据或回滚方式。
5. 新建生成任务时服务端解析路由并写入不可变 `model_snapshot`（`profile/provider/adapter/model/configVersion/license`）；后续改配置只影响新任务。

## 5. 校验规则

- 供应商编号唯一且不可用 `mock` 前缀；能力声明必须被所选适配器支持。
- 同一供应商下模型标识唯一，不把能力族作为重复键；档案的 `provider/model` 不可原地修改，需新建。
- 模型分类由系统识别：先取供应商声明且适配器可执行的能力范围，再按模型名特征判定嵌入式、语音、图像、视频等；无法命中时回落到文本生成。
- 主模型必须 `启用`、供应商 `启用` 且 `已验证`，许可含 `不可作主生产` 的模型只能做备选。
- 备选必须与主模型不同、同能力族且同样启用可用。
- 路由对所有任务只影响后续新建任务；在途任务保留原快照。
- 路由备注选填，最长 2000 字；未填写按空字符串写入审计与切换记录。

## 6. 测试

- `tests/domains/models/test_router.py`：凭据密封与掩码、连通性验证、档案前置条件、能力接入判定、路由约束、任务快照与真实调用、密钥轮换失效、租户隔离。
- `tests/infrastructure/test_provider_adapter.py`：出站校验、错误映射、文本/图像/语音协议映射、未声明能力拒绝。
