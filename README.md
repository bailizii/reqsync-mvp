# 信同频 ReqSync MVP

业务科技需求共识治理与推进工作台。让需求从讨论变成可执行共识。

会议、访谈和讨论记录只是输入材料；产品核心是识别需求是否清楚、共识是否达成、风险是否暴露，并把人工确认结果沉淀为可追溯基线和行动责任。

本项目是根据《业务科技需求共识助手（MVP）开发需求说明》实现的本地 Web 原型。

## 它解决什么问题

需求沟通往往散落在多轮会议、访谈和讨论中。ReqSync 把每轮沟通先整理成可审核草稿，再由人确认形成版本化需求基线，帮助团队回答五个问题：当前共识是什么、发生了什么变化、依据在哪里、会影响什么、下一步由谁推进。

项目当前适合本地演示、产品验证和二次开发，不适合作为未经加固的生产系统直接部署。

当前版本严格控制 MVP 范围：不实现实时录音、语音识别、音频上传或外部会议平台接入。核心闭环是：

```text
创建需求协同项目 → 导入一轮沟通记录 → 生成共识诊断 → 人工确认生成 V1
→ 导入第二轮沟通记录 → 识别新增/确认/修改/否定/冲突/风险
→ 明确待决策事项与行动责任 → 人工确认生成 V2 → 导出共识报告
```

## 技术实现

- 后端：Python 标准库 HTTP 服务 + SQLite + Pydantic 校验（可用时启用）
- 前端：原生 HTML/CSS/JavaScript，无构建依赖；图谱使用本地 vendored Cytoscape.js
- 数据库：`backend/data/app.db`
- Mock 模式：默认开启，`MOCK_LLM=true`
- 需求记忆：业务事实库 + 语义证据库 + 需求关系与影响图谱

说明：当前机器未预装 FastAPI/SQLAlchemy/Uvicorn。为了保证原型无需联网安装依赖即可运行，本版本先使用 Python 标准库实现同等 API 与 SQLite 持久化；后续可在不改变前端接口的前提下替换为 FastAPI 适配层。

## 双库一图：需求知识工作区

项目详情的“需求记忆”视图采用“业务事实库 + 语义证据库 + 需求关系与影响图谱”的数据组织方式：

- 业务事实库：继续使用现有需求、问题、行动和基线表，人工确认结果仍是唯一权威事实。
- 语义证据库：把每轮沟通拆成稳定证据切片，保留说话人、时间、段落位置和上下文；当前尚未启用 Embedding 与向量检索。
- 需求关系与影响图谱：从人工确认基线派生目标、角色、功能、数据、规则、风险、决策和行动之间的业务关系；底层仍保留需求版本、变更事件、会议、基线和证据血缘，可从 V1/V2 履历回溯到原文。

派生图谱可以从事实与证据重建，不修改历史基线，也不把 AI 草稿直接当作正式关系。查询接口为：

```text
GET /api/projects/{project_id}/intelligence
```

“需求记忆”页不是数据库管理台，而是围绕演示价值提供三个互相联动的视图：

- 关系与影响图谱：默认展示稳定业务实体之间的集成关系网络，直接回答“依赖什么、受什么约束、变更会影响谁”；支持当前关系、变更影响、证据血缘三种模式。会议、基线和版本容器仅在证据血缘模式按 V1/V2 分栏展开。
- 业务事实库：查看当前需求、需求版本、确认基线和治理事项；每条需求显示业务关系数与证据数，并通过稳定需求 ID 定位图谱实体和详情面板。
- 语义证据库：查看全部证据切片、稳定地址、说话人与上下文；每条证据显示支撑的业务关系数，可通过证据切片 ID 直达关系详情或技术血缘。

核心数据模型通过白名单说明抽屉展示，不提供任意 SQL、原始 JSON 或通用数据库运维功能。桌面端采用确定性业务分区布局，小屏改为纵向关系链，避免为了单屏容纳而缩小实体文字。

## 项目结构

```text
backend/
  app/
    core/                 # 配置、SQLite 初始化
    schemas/              # 分析结果结构校验
    services/             # Mock/LLM、分析、基线、导出、演示数据
    server.py             # HTTP API 与静态资源服务
    main.py
  data/                   # SQLite 数据库
frontend/
  index.html
  src/
    app.js
    styles.css
scripts/
  run_dev.sh
tests/
  fixtures/              # Markdown 导出快照
  support.py             # 临时 SQLite 测试基类
  test_*.py              # 服务层与 HTTP 路由自动化测试
.env.example
README.md
```

## 本地运行

建议使用 Python 3.12（当前验证版本为 3.12.13）。Pydantic 是可选增强依赖；没有安装时，项目仍可使用内置轻量校验器运行。

```bash
cp .env.example .env
bash scripts/run_dev.sh
```

启动后打开：

```text
http://127.0.0.1:8765
```

如端口被占用，可在 `.env` 中修改：

```env
APP_PORT=8766
```

如果只想临时验证启动脚本，也可以直接指定端口：

```bash
APP_PORT=8766 bash scripts/run_dev.sh
```

然后访问：

```text
http://127.0.0.1:8766
```

## Mock 演示模式

默认 `.env.example` 中：

```env
MOCK_LLM=true
```

开启后系统使用内置两轮“基金推荐助手”会议分析结果，仍完整展示分析进度、草稿编辑、确认基线、V1/V2 版本、证据引用、AI/非 AI 分流和报告导出。

演示数据会在首次启动时自动初始化，也可在项目列表页点击“重置演示数据”。

也可以用 API 重置：

```bash
curl -s -X POST http://127.0.0.1:8765/api/demo/reset
```

## 真实模型配置

如需调用 OpenAI Compatible API：

```env
MOCK_LLM=false
LLM_BASE_URL=https://your-compatible-endpoint/v1
LLM_API_KEY=your-key
LLM_MODEL=your-model
LLM_TIMEOUT_SECONDS=120
LLM_MAX_OUTPUT_TOKENS=16384
LLM_CORE_MAX_OUTPUT_TOKENS=10000
LLM_GOVERNANCE_MAX_OUTPUT_TOKENS=6000
LLM_STRUCTURED_MODE=auto
```

`LLM_STRUCTURED_MODE=auto` 会对 DeepSeek 自动使用 Strict Tool Calling，并将正式分析请求发送到 `/beta/chat/completions`；其他 OpenAI Compatible 服务继续使用 `json_object`。也可显式设置为 `strict_tool` 或 `json_object`。

DeepSeek 正式分析使用两个连续的 Strict Tool Calling 请求：

1. 阶段一生成会议概览、需求、决策、基线变化和维度覆盖，成功后立即写入 `analysis_phases`。
2. 阶段二基于阶段一生成待确认问题、风险、待办和实现建议。

两个请求分别使用独立的严格 JSON Schema，并保持相同的“系统提示 + 会议文字 + 当前基线”消息前缀，帮助 DeepSeek 尽可能复用默认上下文缓存。Prompt 负责事实准确性、证据和 AI 建议边界，Strict Schema 负责字段结构，Pydantic 负责服务端终检。

阶段一和阶段二的默认输出预算分别由 `LLM_CORE_MAX_OUTPUT_TOKENS=10000`、`LLM_GOVERNANCE_MAX_OUTPUT_TOKENS=6000` 控制。由于 DeepSeek V4 思考模式不接受强制 `tool_choice`，两个阶段和页面右上角“测试模型连接”均使用 `thinking=disabled`。连接测试会分别验证两份正式 Strict Schema，不创建项目、会议或分析任务。

阶段二失败时，阶段一结果和原始输出仍保存在数据库中。用户点击“只重试阶段二”会复用同一个 `analysis_runs` 任务，不重新调用阶段一；全部成功后再合并为原有完整 `AnalysisResult`，确认基线、V1/V2 和导出接口保持不变。

兼容 `json_object` 模式仍保留本地 JSON 语法修复、字段归一化和 Schema 修复重试。即使最终解析失败，原始响应和修复响应也会保存到分析任务，便于排查。

同一会议已有 `queued` / `running` 任务时，重复点击不会再次调用模型，而是返回原任务。服务若在分析完成前退出，重启时会把活动阶段标记为失败；已经完成的阶段仍可在用户重新发起后续跑。

## 检查命令

自动化测试：

```bash
python3 -m unittest discover -s tests -v
```

后端语法/编译检查：

```bash
python3 -m compileall backend/app
```

前端 JS 语法检查：

```bash
node --check frontend/src/app.js
```

服务健康检查：

```bash
curl -s http://127.0.0.1:8765/api/health
```

数据库表检查：

```bash
sqlite3 backend/data/app.db ".tables"
```

## 已完成阶段

- 阶段一：工程骨架、配置、SQLite 建表、README 与运行脚本
- 阶段二：项目列表、新建项目、项目详情、演示项目与两轮会议文字
- 阶段三：会议文字粘贴/上传、说话人解析、映射和预览
- 阶段四：Mock 分析、分析草稿编辑、人工确认生成 V1 基线
- 阶段五：第二轮多轮对比、变化展示、确认生成 V2、基线历史查看
- 阶段六：OpenAI Compatible API 预留、JSON 校验、错误提示
- 阶段七：Markdown 报告导出、覆盖率、AI/非 AI 分流、证据抽屉
- 阶段八：服务层与 HTTP 路由自动化测试，覆盖 V1/V2 基线确认、转写解析、Markdown 导出快照和关键 API 契约
- 阶段九：真实模型两阶段 Strict Tool Calling、逐阶段持久化和失败续跑
- 阶段十：产品表达重构，强化共识诊断、待决策事项、基线治理和行动闭环
- 阶段十一：双库一图第一阶段，增加语义证据切片、需求时序图谱、V1/V2 需求履历和项目“需求记忆”视图
- 阶段十二：双库一图可视化，增加交互式时序图谱、事实/证据数据浏览、核心数据模型说明和跨视图定位
- 阶段十三：图谱价值重构，以跨需求业务关系和变更影响为默认主图，将会议、基线、版本与原文收敛为按需展开的证据血缘，并打通双库到关系详情的稳定 ID 定位

## 验收路径

1. 打开项目列表，进入“基金推荐助手”演示项目。
2. 在“沟通轮次”中为第一轮记录生成共识诊断。
3. 查看“共识诊断”，确认沟通事实与 AI 建议区分、清晰度诊断和待决策事项。
4. 点击“确认并生成新基线”，生成 V1。
5. 回到“沟通轮次”，诊断第二轮沟通记录。
6. 查看新增、确认、修改、已解决问题和 AI/查询/规则/人工分流。
7. 点击确认，生成 V2，并在“共识基线”查看历史版本。
8. 在结果页点击“导出共识报告”下载 Markdown。

## 共识诊断结果页信息架构

结果页采用“推进判断优先、评审确认其次、证据追溯兜底”的结构：

- 判断层：优先展示已形成共识、待决策事项、关键变更、推进风险，以及是否可进入基线评审。
- 治理层：需求与变更、实现路径、风险与阻塞、行动闭环默认以紧凑清单或矩阵展示。
- 详情层：点击记录后在右侧详情面板或抽屉查看完整内容，并可单条编辑、保存或取消。
- 证据层：统一通过“证据 X 条”打开沟通原文抽屉。

“需求与变更”支持关键词、分类、状态、变更类型和来源筛选；“实现路径”支持矩阵、分类和展开模式；“风险与阻塞”区分推进风险与待决策事项；“行动闭环”使用紧凑表格，并支持状态、负责人、截止时间和排序筛选。一级页签和页内筛选栏均支持滚动吸顶。

待办、风险和问题的工作流状态目前作为分析草稿 JSON 的兼容扩展字段保存。确认基线时，既有 `action_items` 表仍按原逻辑创建 `open` 状态，不等同于完整的任务流转系统。

## 当前验证记录

最近一次验证日期：2026-07-20。已在临时 SQLite 测试库和 Mock 模式下完成本地验证：

- Python 3.12.13 下标准库 `unittest` 自动化测试 31 项通过；
- `python -m compileall backend/app` 通过；
- `node --check frontend/src/app.js` 通过；
- `GET /api/health` 返回 `ok=true`，Mock 副本返回 `mock_llm=true`；
- 首页 `/` 可正常返回静态页面；
- 演示项目可重置；
- 第 1 轮会议可分析并确认生成 `V1`；
- 第 2 轮会议可基于 `V1` 输出确认、修改、已解决和新增待确认，并确认生成 `V2`；
- 两轮分析的 `core`、`governance` 阶段均独立记录为 `succeeded`；
- 回归测试确认阶段二失败后保留阶段一，重试时不再次调用阶段一；
- `GET /api/projects/{id}/baseline/versions` 返回 `V1` 与 `V2`；
- `GET /api/meetings/{id}/export?format=markdown` 可导出 Markdown 报告；
- 首页、共识诊断页和“需求记忆”页已完成浏览器实际检查；当前关系、变更影响、证据血缘、事实/证据切换、关系详情和节点证据追溯正常，1440×900 与 390×844 视口均可读；
- 演示项目已回填 15 条证据切片，并从 V1/V2 生成 7 个稳定需求、17 条业务关系、需求版本、跨版本关系和变更事件；
- 无模型 Key 时 `MOCK_LLM=true` 可完整跑通。

## 数据与密钥安全

- `.env` 仅用于本机配置，已被 Git 忽略；仓库只提供不含密钥的 `.env.example`。
- `backend/data/` 下的 SQLite 文件会保存导入的沟通原文、模型输出和人工确认基线，默认不会进入版本库。
- `uploads/`、`private/`、`local-data/` 和 `outputs/` 也被忽略，适合存放本地输入与生成物。
- 公开代码只包含“基金推荐助手”合成演示数据，不包含真实案例聊天记录。
- 不要在 Issue、日志或截图中粘贴 API Key；如果 Key 曾经被提交，应立即在服务商后台撤销并重新生成。

## 交接文档

- `AGENTS.md`：后续开发约定和必须保持兼容的接口。
- `docs/PROJECT_HANDOFF.md`：当前阶段状态、架构、已验证结果、已知问题和下一阶段建议。
- `docs/PROJECT_FILE_MAP.md`：主要目录、核心文件和不建议随意修改的文件。

## API 清单

```text
GET    /api/health
POST   /api/llm/test

GET    /api/projects
POST   /api/projects
GET    /api/projects/{project_id}
PATCH  /api/projects/{project_id}
DELETE /api/projects/{project_id}
GET    /api/projects/{project_id}/intelligence

GET    /api/projects/{project_id}/meetings
POST   /api/projects/{project_id}/meetings
GET    /api/meetings/{meeting_id}

POST   /api/meetings/{meeting_id}/analyze
GET    /api/analysis-runs/{analysis_id}
PATCH  /api/analysis-runs/{analysis_id}
POST   /api/analysis-runs/{analysis_id}/confirm

GET    /api/projects/{project_id}/baseline
GET    /api/projects/{project_id}/baseline/versions
GET    /api/projects/{project_id}/baseline/versions/{version}

PATCH  /api/requirements/{requirement_id}
PATCH  /api/questions/{question_id}
PATCH  /api/action-items/{action_item_id}

GET    /api/meetings/{meeting_id}/export?format=markdown
POST   /api/demo/reset
```
