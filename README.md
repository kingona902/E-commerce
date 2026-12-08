# 百源堂 · AI 获客工作台

面向内容运营、客服与销售的本地业务工作台。流程：资料 → 内容 → 审核 → 模拟发布 → 咨询 → 线索 → 跟进 → 模拟签约 → 同源指标。

> **合成数据 / 非生产系统**：不连接真实社交平台，不发送私域消息，不产生真实交易。模板生成与模型生成分别标识。实际数据不应导入这个面试版本。

## 技术栈

Vue3 + TypeScript + Element Plus；FastAPI + SQLAlchemy + SQLite；Docker 单容器。同源交付，默认离线模板，远程模型可选。

## Docker 启动

需要预先安装并启动 Docker Desktop（Linux 容器）。首次构建需网络下载镜像与依赖：

```powershell
Copy-Item .env.example .env
# 可编辑 .env 中的本地访问码；不要提交密钥
 docker compose up --build -d
 docker compose ps
```

打开 http://127.0.0.1:8080 。默认本地访问码 `demo-2026`。只映射到127.0.0.1，不要改成公网监听。

```powershell
docker compose logs --tail 100 app
docker compose stop
```

数据在 named volume 中持久保存，普通重启不重置；工作台内的“恢复演示基线”会创建新演示运行，不影响源码。

## 不使用 Docker

需要 Python3.12/3.13、Node24。依赖首次安装需要网络：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
cd web
npm ci
npm run build
cd ..
.\scripts\start-local.ps1
```

默认同样打开 http://127.0.0.1:8080 。默认本地SQLite位于api/data（已忽略，不入Git）。

## 可选真实模型

`.env` 配置 `MODEL_API_BASE`、`MODEL_API_KEY`、`MODEL_NAME`，Docker Compose读取。宿主直接启动时需将这三个值设为进程环境变量。选择远程模型模式后，内容生成和支持的客服问答会使用远程端点；未配置时模板始终可用。

使用OpenAI兼容的chat-completions服务。只输入合成资料，不填真实客户信息。Key不能写入前端、截图或Git。无Key不妨碍主线演示；真实模型可用性须用自己的端点另行验证。

## 建议演示顺序

1. 登录，确认页面模式与合成数据标识。
2. 内容工作台：查看产品资料，修改客户画像，生成正常内容，阅读事实来源，人工批准，再模拟发布。
3. 从发布记录进入咨询。问起订量、报价等；选择既有演示客户 `contact-demo-05` 关联需求。
4. 确认有效线索，完成跟进，录入模拟签约3,000元。
5. 查看指标与明细：基线T13/E4/D1；确认后E5；新签约后D2、签约总金额5,000元。
6. 独立加载风险样例，观察拦截；或改资料后尝试复用旧审批，观察服务端拒绝。
7. 演示下一轮前恢复基线。重复命令不会重复记账，作废签约会回退指标。

## 经营分析与 Power BI

从左侧导航打开「经营分析」，查看业务阶段、渠道贡献、任务执行和待跟进事项。点击「导出 Power BI 数据包」，下载八张 CSV 表与快照元数据。参见 [Power BI Desktop 导入与对账指南](docs/power-bi.md)。

## 验证

```powershell
.\scripts\verify.ps1
```

见 [验证记录](docs/verification.md)。

## Git 版本管理

本地 `main` 分阶段提交，无远端推送。规格基线、实现、测试和交付说明均纳入Git。`.env`、数据库、node_modules、虚拟环境与构建输出不纳入版本库。

```powershell
git status
git log --oneline --decorate
```
