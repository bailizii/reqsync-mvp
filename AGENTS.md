# AGENTS.md

本文件记录本项目长期有效的开发约定。后续线程或协作者在修改代码前应先阅读本文、`README.md` 和 `docs/PROJECT_HANDOFF.md`。

## 项目目标

本项目是“需求显微镜 / Requirement Copilot”的本地 Web MVP 原型，目标是跑通业务科技需求共识闭环：

```text
创建需求项目 -> 上传会议文字 -> 结构化分析 -> 人工确认生成 V1
-> 上传第二轮会议文字 -> 识别新增/确认/修改/否定/冲突/已解决
-> 人工确认生成 V2 -> 导出 Markdown 报告
```

MVP 明确不做实时录音、语音识别、音频上传、外部会议平台接入、企业级账号权限或自动工单。

## 当前技术栈

- 后端：Python 标准库 `http.server` + `sqlite3`
- 数据库：SQLite，默认文件为 `backend/data/app.db`
- 前端：原生 HTML/CSS/JavaScript，无构建步骤；交互图谱使用本地 `frontend/vendor/cytoscape.min.js`
- Schema 校验：可用时使用 Pydantic v2；不可用时保留轻量 fallback
- 模型接口：OpenAI Compatible API 预留；默认使用 `MOCK_LLM=true`

说明：第一版没有使用 FastAPI/SQLAlchemy/Vite/React，是为了在无联网安装依赖的环境中保证 Demo 可运行。若后续迁移技术栈，必须保持现有 API 行为兼容。

## 前后端目录结构

```text
backend/
  app/
    core/                 # 配置、SQLite 初始化、JSON 工具
    schemas/              # 分析结果结构定义和校验
    services/             # 分析、Mock、LLM、基线、导出、演示数据
    main.py               # 后端启动入口
    server.py             # HTTP API 与静态资源托管
  data/
    app.db                # 本地 SQLite 数据库
frontend/
  index.html              # 前端 HTML 入口
  src/
    app.js                # 页面路由、API 调用和交互逻辑
    styles.css            # 全局样式
  vendor/                 # 本地前端运行依赖及许可证
scripts/
  run_dev.sh              # 本地启动脚本
tests/
  fixtures/               # Markdown 导出快照
  support.py              # 临时 SQLite 测试基类
  test_*.py               # 服务层自动化测试
docs/
  PROJECT_HANDOFF.md      # 当前阶段交接
  PROJECT_FILE_MAP.md     # 文件地图
```

## 启动命令

```bash
cp .env.example .env
bash scripts/run_dev.sh
```

默认访问地址：

```text
http://127.0.0.1:8765
```

如端口冲突，在 `.env` 中设置：

```env
APP_PORT=8766
```

## 测试和检查命令

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall backend/app
node --check frontend/src/app.js
curl -s http://127.0.0.1:8765/api/health
sqlite3 backend/data/app.db ".tables"
```

启动脚本验证可使用临时端口：

```bash
APP_PORT=8766 bash scripts/run_dev.sh
curl -s http://127.0.0.1:8766/api/health
```

启动验证完成后关闭临时服务，避免占用端口。

## 环境变量与配置方式

配置从项目根目录 `.env` 读取；`.env.example` 是模板。

```env
APP_HOST=127.0.0.1
APP_PORT=8765
MOCK_LLM=true
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
LLM_TIMEOUT_SECONDS=120
LLM_MAX_OUTPUT_TOKENS=16384
LLM_CORE_MAX_OUTPUT_TOKENS=10000
LLM_GOVERNANCE_MAX_OUTPUT_TOKENS=6000
LLM_STRUCTURED_MODE=auto
```

约定：

- 默认保持 `MOCK_LLM=true`，确保没有模型 Key 也能演示。
- 不得把模型地址、模型名或 API Key 写死进代码。
- `LLM_BASE_URL` 应兼容 OpenAI `/chat/completions` 风格接口。
- `LLM_STRUCTURED_MODE=auto` 时 DeepSeek 使用 `/beta` Strict Tool Calling，其他服务使用 `json_object`；也可显式设置 `strict_tool` 或 `json_object`。
- DeepSeek V4 正式 strict 分析必须使用 `thinking=disabled`：思考模式虽支持工具调用，但不接受用于强制唯一结果工具的 `tool_choice` 参数。
- DeepSeek strict 正式分析固定拆为 `core` 和 `governance` 两阶段；默认输出预算分别为 10000 和 6000，调整时同时考虑会议长度、输出精炼约束和费用上限。
- 两阶段请求应保持相同的“系统提示 + 会议文字 + 当前基线”消息前缀，便于 DeepSeek 尽可能命中上下文缓存。

## 编码规范

- 保持无构建、低依赖特性，新增依赖前必须有明确收益。
- 默认使用 UTF-8；中文文案可保留。
- 后端 API 返回 JSON 时继续使用统一错误结构：`{"error": {"code": "...", "message": "..."}}`。
- 数据写入统一使用 `backend/app/core/database.py` 中的 `connect`、`json_dumps`、`json_loads`。
- 分析结果必须先进入 `analysis_runs` 草稿，只有用户确认后才能更新正式基线。
- 阶段结果写入 `analysis_phases`；`core` 成功后必须立即落库，`governance` 失败不得清除或重新生成已成功的 `core`。
- 重要结论必须尽量携带 evidence；不能编造负责人、截止时间、数据来源和已确认结论。
- 不要把 AI 建议混同为会议事实；保留 `is_ai_inference`。
- 前端继续避免构建步骤；如引入框架，需要同步更新 README、AGENTS 和交接文档。
- 需求时序图谱优先使用确定性布局；默认演进模式不得直接展示全部关系造成不可读的节点团。
- 事实库、证据库与图谱之间的定位必须使用稳定需求 ID、证据切片 ID 和图谱节点 ID，不以标题字符串作为唯一关联键。

## 不允许破坏的接口和兼容性要求

以下接口是当前前端和演示流程依赖的稳定契约，修改时必须保持兼容或同步迁移前端与文档：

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

必须保持：

- `MOCK_LLM=true` 无模型 Key 可跑通；
- 真实模型模式可通过 `/api/llm/test` 做小请求连通性测试，响应不得泄露 API Key；
- DeepSeek 连通性测试必须分别验证正式分析使用的 `core`、`governance` 两份 strict 工具 Schema，而不只是普通聊天请求；
- DeepSeek strict 连通性测试与正式分析必须使用相同的非思考、强制工具组合，避免测试与正式请求能力不一致；
- 同一会议存在 `queued` / `running` 分析时不得重复创建模型请求；
- 阶段二失败后，重新分析必须复用同一个 `analysis_runs`，只重试未完成阶段；
- 最终对外仍返回完整 `AnalysisResult`，不得破坏确认基线、V1/V2 或 Markdown 导出契约；
- 业务事实表和人工确认基线仍是权威来源；语义证据与时序图谱是可重建派生索引，不得把未确认 AI 草稿写成正式图谱关系；
- 语义证据必须保留会议、段落、说话人和原文定位；旧数据段落号不可靠时必须同时校验 quote；
- 演示项目“基金推荐助手”可一键恢复；
- 第一轮可确认生成 `V1`；
- 第二轮可确认生成 `V2`，并展示变化类型；
- 历史基线版本不可直接覆盖；
- Markdown 导出包含项目概况、会议摘要、变更、当前基线、AI 适用性、风险/问题、待办和证据索引。

## 每次修改完成后的验证要求

每次修改后至少运行：

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall backend/app
node --check frontend/src/app.js
curl -s http://127.0.0.1:8765/api/health
```

涉及分析、基线、导出、Mock、数据库或前端流程时，还必须验证：

```bash
curl -s -X POST http://127.0.0.1:8765/api/demo/reset
```

然后在页面或 API 中跑通：

1. 第一轮会议分析；
2. 确认生成 `V1`；
3. 第二轮会议分析；
4. 确认生成 `V2`；
5. 查看 `/api/projects/{id}/baseline/versions`；
6. 导出 `/api/meetings/{id}/export?format=markdown`。

完成修改后同步更新 `README.md`、`docs/PROJECT_HANDOFF.md` 或相关文档中的验证记录。
