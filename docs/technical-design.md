# 百源堂 · AI 获客工作台 MVP 开发技术文档

V2.0｜2026-12-08｜设计基线，非已实现报告

唯一业务规格：[需求文档 V2](<百源堂-面试演示MVP-需求文档.md>)。V1 的接口、样本数和状态名不再适用。审查依据见[重订审查记录](<百源堂-面试演示MVP-重订审查记录.md>)。

## 1. 总体决策

选择**模块化单体 + SQLite + 显式业务命令 + 可替换模型/发布边界**。目标是最少部署单元支撑真实本地闭环，不是用容器数、框架数证明架构水平。

| 决策 | 选择与理由 | 替代方案及采用条件 |
|---|---|---|
| 前端 | Vue3、TypeScript、Vite、Element Plus、Vue Router；表单/表格/抽屉完成交互 | React/Naive UI 同样可行，但切换无业务收益；不作未经实测的质量贬低 |
| 状态 | composable 管理当前 run/campaign；服务端数据每次命令成功后刷新 | 复杂离线编辑或跨页大量共享状态再引入 Pinia |
| 看板 | 数字卡片、表格下钻、简单 CSS 比例条 | 下钻不依赖 ECharts；趋势需求出现后再引入 |
| 后端 | Python 3.12、FastAPI、Pydantic 2、Uvicorn 单 worker | Django 的管理后台有价值，但本次不需要；Flask 也能实现，只是校验需另配 |
| 持久化 | SQLite + SQLAlchemy 2 同步会话；JSON 仅用于只读种子与规则 | JSON 不适合并发可变业务状态；PostgreSQL 需真实并发/部署需求再迁移 |
| 模型 | httpx 异步调用 OpenAI 兼容端点；Template/Remote 两个 Provider | 不引入 LangChain/LangGraph、向量库：当前没有复杂 Agent 循环或大知识库 |
| 检索 | 单产品、小规模事实片段，按标签和关键词召回；未知则转人工 | 文档量与改写召回实测不足后再加混合检索，不能先上向量库 |
| 规则 | 类型化事实槽位、有限规则集与人工复核 | 不用数字集合充当事实验证；不声称正则可完整识别广告违法 |
| 部署 | Docker 单运行容器：构建阶段产出前端，FastAPI 同源托管静态页面与 API | 双容器 Nginx 并非错误，但对离线演示收益小；逻辑分层不等于物理分容器 |
| 测试 | pytest/httpx、Vitest、Playwright | 单测不能替代实际浏览器与离线重置回归 |

Vue3 + FastAPI + Docker、可切换模型、Mermaid 三项用户决策保持不变。实现时选择相互兼容、仍受支持的依赖版本，提交 npm 锁文件、Python 精确依赖锁与镜像摘要；本设计不冒充已核实最新版本。Node 构建基线使用 24 LTS；若实际工具兼容性不同，记录变更并复测。

## 2. 架构图

```mermaid
flowchart TB
    User[演示操作员] --> Web[Vue3 TypeScript 工作台]
    Web --> API[FastAPI 同源 API]
    API --> Content[内容与审核模块]
    API --> CRM[咨询 线索 跟进 签约模块]
    API --> Metrics[只读指标聚合]
    API --> Demo[演示运行管理]
    Content --> Facts[资料版本与事实校验]
    CRM --> Facts
    Content --> Model[模型 Provider]
    CRM --> Model
    Model --> Template[离线模板]
    Model --> Remote[可选远程 LLM]
    Content --> Publish[发布模拟器]
    Content --> DB[(SQLite)]
    CRM --> DB
    Metrics --> DB
    Demo --> DB
    Facts --> DB
    Publish --> DB
```

模块共享数据库但不共享可随意写状态的接口。业务写入使用命令服务；审计和任务记录与状态变更同事务提交。LLM 无数据库写权限、无审批或发布工具。

```mermaid
flowchart LR
    Browser[浏览器 localhost:8080] --> App[Docker 单容器 FastAPI 静态资源与 API]
    App --> Volume[(持久卷 SQLite)]
    App -.仅 remote 模式.-> LLM[模型端点]
```

只绑定 `127.0.0.1:8080:8000`，不能把 `8000:8000` 称为“仅本机可见”。本地开发允许 Vite 代理 `/api`；交付采用同源静态产物，不现场运行构建器。

## 3. 统一领域模型与不变量

### 3.1 关联链

`run → campaign → product_version → content_version → publication → conversation → lead → followup / deal`

- 一次 run 是一轮独立演示，重置产生新 run，不把之前数据叠加。
- campaign 有目标金额、业务日期范围；内容版本和线索都属于 campaign。
- publication 必须绑定已审核的 content_version；conversation 必须关联 publication 或显式 unknown 来源。
- lead 按 `(run_id, campaign_id, contact_key)` 唯一。raw_touch 保留每次留资，重复记录不等于重复线索。
- 一个 lead 可有多个会话和签约记录；成交客户数按 lead 去重，签约金额按有效 deal 合计。
- 每次校验、审批与任务执行都是独立记录，不能用一对一关系丢掉历史。

### 3.2 核心表（实现所需约束）

| 表 | 主字段与约束 |
|---|---|
| runs | id, seed_version, demo_clock, status；全局最多一个 ACTIVE |
| campaigns | id, run_id, name, target_amount_cents, start/end |
| product_versions | id, product_id, run_id, version, facts_json, digest；版本只追加 |
| content_versions | id, content_id, campaign_id, product_version_id, brief_json, blocks_json, rendered_text, digest, provider_meta；只追加 |
| reviews | id, content_version_id, rule_version, evidence_digest, verdict, findings_json, approver_session_id, approved_at；允许多次检查，审批不得修改内容 |
| publications | id, content_version_id, review_id, idempotency_key, status, simulated=true, receipt_json；内容版本+目标渠道唯一 |
| conversations / messages | 会话关联 publication、lead；消息有 client_message_id、原文、来源与模式；会话内消息 ID 唯一 |
| raw_touches / leads | 原始触点关联会话；lead 有 contact_key、需求摘要、有效性及来源 publication；保留无效主体 |
| followups | id, lead_id, kind, state, consent_revision；(lead_id,kind) 唯一，不重复生成首轮任务 |
| deals | id, lead_id, amount_cents, signed_at, status, idempotency_key；作废不删除 |
| expenses | id, campaign_id, category, amount_cents；仅样本费用台账 |
| task_runs | id, run_id, logical_key, kind, mode, status, human_modified, automation_eligible；logical_key 唯一，重试不新增分母 |
| audit_events | id, run_id, entity_id, action, actor_id, before/after_json, created_at, request_id；业务 API 仅追加 |
| idempotency_requests | run_id, command, key, payload_hash, response_json；联合唯一 |

不用独立指标快照/明细表复制业务数字。小数据直接查询即可，结果携带 calculation_version。SQLite 开启外键、WAL、busy_timeout；每请求独立 session，不共享全局连接。

审计“仅追加”是应用约束，不是防数据库管理员篡改。无 WORM 或外部签名，不宣传法律意义不可篡改。

## 4. 内容与事实校验：从数字白名单改为有类型的引用

### 4.1 事实输入

事实数据例：`fact_id=moq, value=100, unit=bottle, display=100瓶, source=synthetic-card, status=demo, product_version=pv1`。

内容块分为：
- `copy`：标题、痛点、过渡、行动引导，不允许未经声明的功效、价格、数量事实。
- `fact_ref`：只携带事实 ID，服务端按允许模板渲染规格、起订量等句子。
- `review_text`：人工自由编辑或模型自由事实语句，标记待复核，不自动认证。

模型声明引用某事实只是一项待核输入，不能作为证据本身。服务端解析引用、检查产品归属与版本，并渲染事实句。类型不符在资料输入端返回 422，不等生成后才发现字段错误。

### 4.2 最小检查策略

1. Pydantic 校验输出结构、文本长度、引用 ID 与单位。
2. 检查事实插槽与允许字段关系，未知 ID/单位错配 BLOCK。
3. 对最终渲染文本扫描已知风险表达、裸露数量/金额/功效等候选；无法判断的自由声明 REVIEW。
4. 存储原文与规则版本摘要；PASS 仅说明未命中既定规则，最终仍需人工批准。
5. 人工编辑、自动修正、资料更新都生成新版本；旧审核证据不能复用。

对“100 瓶→100%”“500 mL→500 元”“无毒无害”“三分钟见效”“最近一次咨询”建立正反测试。中文数字、否定语境与同义改写不能完全靠正则解决；无法可靠归类时复核，不宣称漏检率为零。

## 5. 审批、版本与发布

内容状态与发布状态分开。新版本默认 DRAFT，检查后 BLOCKED 或 REVIEW_PENDING；操作者确认后 APPROVED。发布任务为 CREATED/SENDING/SIMULATED_SUCCESS/FAILED/UNKNOWN。

```mermaid
sequenceDiagram
    actor U as 操作员
    participant API as 命令服务
    participant P as Provider
    participant DB as SQLite
    participant Pub as 发布模拟器
    U->>API: 生成当前简报内容
    API->>DB: 读取资料快照
    API->>P: generate(brief,facts)
    P-->>API: 候选块与来源模式
    API->>API: 结构与事实校验
    API->>DB: 保存新内容版本与检查记录
    U->>API: 批准指定版本
    API->>DB: 检查摘要和当前资料版本并保存审批
    U->>API: 模拟发布(idempotency_key)
    API->>DB: 短事务校验版本 审批 幂等键并建立发布记录
    alt 版本过期或未通过
        API-->>U: 409，无外部动作
    else 可执行
        API->>Pub: submit(publication_id)
        Pub-->>API: 模拟回执或UNKNOWN
        API->>DB: 短事务保存结果与审计
        API-->>U: simulated状态与回执
    end
```

- 无公开任意 `transition(to_state)` 接口；只提供检查、批准、发布等业务命令。
- 发布验证内容 digest、资料版本、规则版本和批准快照；审批后改任一字段须重审。
- 外部调用不持有数据库事务。模拟器按 publication_id 返回稳定回执；同一幂等键不同载荷返回 409。
- UNKNOWN 先通过 status 查询核对，不能自动当失败重新提交；重启时未决发送任务转 UNKNOWN，由核对命令恢复。
- 真实平台接入未来仍需权限、授权 token、上传、异步审核、限流、回调验证、撤回与对账，不是“只换一个类即可上线”。Adapter 仅缩小影响范围。

## 6. 模型、客服与人工接管

### 6.1 Provider 契约

`async generate(request: GenerationRequest) -> GenerationResult`

request 包含 purpose(content/reply/summary)、brief、允许 facts、有限会话历史；result 包含结构化 blocks、provider_mode、model、prompt_version、latency_ms、fallback_reason。所有 LLM 调用由服务端执行，Key 只在环境配置，永不下发前端。

- 模板为默认模式，明确标识非模型生成。远程模式需操作者显式选择且服务端已配置允许的 endpoint。
- 超时总预算 8 秒；无自动连续重试。非 2xx、解析失败、结构越界和未知引用降级或转人工，并显示原因。
- 远程只发送合成产品信息与必要消息，去掉联系标识；UI 不允许随意指定 URL，防止 SSRF。
- 不流式展示未经校验的回复；验证后一次展示，避免先播出错误承诺再拦截。
- 降级模板是安全模板，不注入风险负例。无可用知识时降级为人工待办，不能“模板补答案”。

```mermaid
sequenceDiagram
    actor U as 客户模拟输入
    participant API as 咨询服务
    participant KB as 本地事实库
    participant LLM as 可选模型
    participant DB as SQLite
    U->>API: 自由问题和client_message_id
    API->>DB: 保存消息并读取接管状态
    alt WAITING_HUMAN或HUMAN
        API-->>U: 已记录，等待人工，无机器人回复
    else BOT
        API->>API: 高风险与信息缺口检查
        API->>KB: 检索当前产品事实
        alt 高风险或无依据
            API->>DB: 建人工待办，置WAITING_HUMAN
            API-->>U: 转人工说明
        else 可答
            API->>LLM: 模型模式下生成受限回答
            LLM-->>API: 答案块或异常
            API->>API: 校验或安全模板降级
            API->>DB: 事务重读会话状态，仅BOT时保存机器人回复
            API-->>U: 回答 来源 模式
        end
    end
```

模型运行中人工接管的竞态：返回时再次读取会话版本；版本变更则丢弃自动回复，保留取消记录。价格不是全局高风险词；由产品报价策略决定，多个意图含赔付/账期请求则人工处理。摘要引用 message_id，用户确认后才能写入线索字段。

## 7. 线索、任务、签约与指标同源

```mermaid
sequenceDiagram
    actor O as 操作员
    participant API as 业务命令
    participant DB as SQLite
    participant M as 指标查询
    O->>API: 确认留资和联系许可
    API->>DB: 原始触点追加，按contact_key归并线索
    O->>API: 确认有效线索
    API->>DB: 同事务更新有效性 创建唯一跟进任务 写审计
    O->>API: 完成跟进并录入模拟签约
    API->>DB: 幂等保存deal与任务状态
    O->>M: 查询当前活动指标
    M->>DB: 同一读取快照聚合并查明细
    DB-->>M: T E D C S G A N
    M-->>O: 比率 分子分母 明细与计算版本
```

- 同活动 contact_key 唯一，不加武断的“90 天重新算新客”；跨活动去重不在本期。
- 无 contact_key 的咨询保留 conversation，不进入留资分母；拒绝触达与有效性是两个字段。
- 确认有效要求 contact_verified=true、need_present=true、in_scope=true。操作者不得靠改一个等级绕过。
- 撤销有效资格有签约时返回 409，要求先处理签约；保证 D 始终为 E 的子集。
- 作废签约只改状态与审计；金额统计剔除已作废记录。
- task_runs 对应逻辑任务而不是 HTTP 次数；失败、人工接管、人工改写都留在自动化分母，取消触达任务另列，不冒充成功。

指标函数：`compute_metrics(session, run_id, campaign_id) -> MetricBundle`。直接计算 PRD 的 T/E/D/C/S/G/A/N，金额整数分，比例未舍入原值返回，显示端四舍五入两位。summary 与 detail 使用同一计算函数与过滤条件；响应含 data_revision，明细打开时若数据变化明确刷新，不拼旧总数新列表。

来源：首次有效留资关联的 publication；不把发布模拟器伪造的曝光数据作为线索来源。全局记录数量不是经营增长证据。

## 8. API 与安全边界

统一 `/api/v1`；成功返回 `{data,meta:{run_id,data_revision,demo:true}}`；失败返回 `{error:{code,message,request_id}}`。写接口带 `Idempotency-Key`；可编辑资源带 expected_version。校验错误 422、未授权 401、冲突/过期 409、依赖不可用 503。

| 接口 | 关键入参 / 结果 |
|---|---|
| GET /demo | 模式、活动、seed_version、健康与当前 run |
| POST /demo/reset | 确认串和expected_run_id；新 run；只能本地操作会话调用 |
| GET /products/current；POST /products/versions | 类型化事实；追加资料版本 |
| POST /contents | brief、product_version_id、provider_mode；内容版本与检查结果 |
| POST /contents/{id}/versions | 编辑块、expected_version；旧审批失效 |
| POST /contents/{id}/checks | 指定内容版本；检查结果与证据摘要 |
| POST /contents/{id}/approval | 检查ID、意见；服务端会话记录审批人 |
| POST /publications | 内容版本、review_id、channel；创建模拟发布 |
| GET /publications/{id}；POST /publications/{id}/reconcile | 当前状态与核对结果 |
| POST /conversations | publication_id；新会话 |
| POST /conversations/{id}/messages | client_message_id、text；受控答案与来源 |
| POST /conversations/{id}/handoff | 接管/恢复动作，期望版本 |
| POST /conversations/{id}/capture | contact_key、许可、经确认摘要；触点与线索 |
| GET /leads；POST /leads/{id}/qualification | 条件确认、理由；有效状态及跟进任务 |
| POST /leads/{id}/consent | 同意/撤回；撤回取消待办 |
| GET /followups；POST /followups/{id}/complete | 完成结果与期望状态 |
| POST /leads/{id}/deals；POST /deals/{id}/void | 金额分、业务日期；签约/作废 |
| GET /metrics；GET /metrics/{metric}/details | 活动范围、同源数值与分页明细 |
| GET /audit | 当前 run 的操作历史 |

### 不能把 actor=human 当认证

单人本地演示不实现企业 RBAC。启动生成随机演示访问码，经本地登录建立 HttpOnly、SameSite=Strict 会话；服务端按会话生成 actor_id，写请求验证会话与 CSRF token/Origin，模型调用路径无操作员凭证。前端传入 actor、approver 或任意状态一律拒收。

这隔离模型执行与操作员命令，但不证明操作者一定是真人，也不是企业身份认证。拥有本机与演示会话的人仍能通过 API 操作。不可宣称“actor 字段验证证明人工不可伪造”。

静态内容按文本渲染，不用不可信 v-html；导出的 Markdown 不执行脚本。限制问题 2,000 字、内容 10,000 字、镜头 5 个，拒绝过大输入；日志隐藏 Key 与原始联系字段。

## 9. 重置、种子与离线运行

- seed_version=v2.0，包含 PRD 全部基线明细：15 触点、13 线索、4 有效、1 笔 2,000 元签约、1,200 元费用、10 条可自动任务（6 成功无人改）、3 人工节点。
- 种子导入同事务校验关系及金额；失败回滚，不留下半个演示场景。重复启动不重复导入。
- reset 在无写任务进行时创建新 run，旧 run 归档；前端旧 run 请求返回 409。LLM 在 reset 前启动、之后返回时禁止写入新 run。
- 真实操作时间用 UTC 存储；业务日期使用固定演示时钟，以 Asia/Shanghai 显示。
- 镜像和依赖必须在面试前联网准备。离线运行不意味着全新机器能离线下载 Docker 镜像或 npm 包。
- 交付含预构建镜像、镜像校验值、本地数据卷、启动/健康检查/重置说明；Docker 不可用时的 Python + 静态产物方案也须提前装好依赖并实测。
- 内置 CSS、字体后备方案与脚本不依赖 CDN；Swagger 默认外部资源不作为离线验收入口，必要时本地托管。
- 镜像内用非 root 用户；非 debug；文件卷权限启动自检。连接数据库失败显示失败，不悄悄切内存库。

## 10. 开发组织与测试门槛

建议目录（计划路径，尚未创建）：

```text
baiyuantang-demo/
  api/app/main.py
  api/app/content/        # schemas, service, checks, repository
  api/app/crm/            # chat, lead, followup, deal
  api/app/metrics/        # aggregation and drilldown
  api/app/demo/           # seeds, runs, reset, local session
  api/app/adapters/       # template, remote_llm, mock_publish
  api/app/db.py
  api/tests/
  web/src/features/      # content, conversations, followups, metrics
  web/src/api/            # typed client and error mapping
  web/tests/
  tests/e2e/
  fixtures/              # synthetic data and labelled risk cases
  Dockerfile
  compose.yaml
```

不创建通用 Agent 平台、通用审批引擎、通用事件总线或超大万能 Repository。数据库迁移要有 schema_version；换 PostgreSQL 时仍需检验锁、SQL 方言、事务与部署，不能承诺只改一个类。

### 分阶段交付

| 阶段 | 工作 | 出门条件 |
|---|---|---|
| S1 业务骨架 | 种子、run、内容版本、咨询关联、线索与签约、同源指标 | 用模板跑通从内容到成交，数值可复算 |
| S2 AI 与校验 | Provider、事实引用、内容检查、审核、接管 | 自由输入与现场改字段可用，模型失败可控 |
| S3 加固与演示 | 幂等、未知结果、重置、浏览器测试、Docker | AC01–AC10 通过，离线演示连续三次可完成 |

先每个业务规则写失败测试，再实现最小逻辑，再做页面；每阶段独立复核。未通过 S1 不投入大型图表和动画。

### 必测矩阵（与 PRD 对齐）

| 测试 | 不可省的断言 |
|---|---|
| AC01 内容版本 | 100→200 后新文案200、旧文案100；旧审批不能发布 |
| AC02 事实 | 100瓶不支持100%；500mL不支持500元；未知无毒宣称需复核；“最近”不按“最”误拦 |
| AC03 权限与版本 | 未校验/未批准直调发布拒绝；actor伪造字段拒收；无操作会话不能审批 |
| AC04 发布 | 双击同键一条记录；不同载荷同键409；UNKNOWN核对不重复提交 |
| AC05 客服 | 新问法、价格+赔付、无依据、接管竞态、恢复接待分别测试 |
| AC06 线索 | 重复触点15→主体13；同名不合并；无许可不新增触达任务；撤回取消待办 |
| AC07 签约 | 重复确认不重复任务；签约幂等、作废回退、成交客户按主体去重 |
| AC08 指标 | T13/E4/D1/C120000分/S200000分/G1000000分；确认后E5；签约后D2/S500000分；0分母null |
| AC09 Provider | 超时、非法JSON、未知fact_id、提示注入、超长输入不泄密不越权；降级来源可见 |
| AC10 复现 | 重启保留数据；重置复原基线；旧run与迟到回复拒收；离线无CDN请求 |

测试命令约定：后端 `python -m pytest`；前端 `npm run typecheck && npm run test`；浏览器 `npx playwright test`（浏览器预装）。同时保存真实测试输出；目前仅是验收设计，不声称已通过。

Mermaid 图在支持 Mermaid 的 Markdown 工具中渲染；本轮仅提供图代码，未声称完成图片渲染验证。

## 11. 实现前只剩的外部条件

- 面试日期/可投入工时尚未知：影响 P1 与双渠道模板，不改变闭环核心。
- 具体模型、Key 与端点尚未确定：默认模板模式开工，不需在聊天里提交 Key；真实模型演示需实现时实测。
- Docker 运行条件尚未检查：实现前验证虚拟化、内存、端口及镜像缓存，不承诺任意机器三分钟首启。

这些不是技术方案里的空白接口，而是交付准备事项。未拿到答案也可以完成本地模板闭环；不得把其假设写成已经验证的事实。
