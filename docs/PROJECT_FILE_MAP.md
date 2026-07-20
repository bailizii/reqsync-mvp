# Project File Map

## 主要目录用途

```text
.
├── backend/              # Python 后端、SQLite 数据和服务逻辑
├── frontend/             # 静态前端页面、样式和浏览器端 JS
├── scripts/              # 本地启动脚本
├── tests/                # 标准库 unittest 自动化测试与导出快照
├── docs/                 # 阶段交接和项目说明
├── outputs/              # 本地生成物目录，不进入版本库
├── work/                 # 本地临时目录，不进入版本库
├── README.md             # 面向使用者的启动和验收说明
├── AGENTS.md             # 面向后续开发线程的长期约定
├── .env.example          # 环境变量模板
└── .gitignore            # 忽略本地配置、数据库和缓存
```

## 核心文件用途

### 后端

- `backend/app/main.py`：后端主入口，调用 `server.run()`。
- `backend/app/server.py`：HTTP 服务、静态资源托管、全部 API 路由。
- `backend/app/core/config.py`：读取 `.env`，定义路径和运行配置。
- `backend/app/core/database.py`：SQLite 连接、建表、JSON 序列化工具。
- `backend/app/schemas/analysis_schema.py`：分析结果结构、枚举、标签和 Pydantic 校验。
- `backend/app/services/transcript_parser.py`：会议文本标准化、说话人和时间戳解析。
- `backend/app/services/mock_llm.py`：内置 Mock 分析结果，支撑“基金推荐助手”两轮演示。
- `backend/app/services/llm_client.py`：OpenAI Compatible API 调用、DeepSeek 两阶段 Strict Tool Calling Schema、两阶段 strict 连通性测试，以及 `json_object` 兼容修复路径。
- `backend/app/services/analysis_service.py`：两阶段分析状态与续跑、草稿保存、人工确认、V1/V2 基线生成、问题关闭、证据写入。
- `backend/app/services/intelligence_service.py`：沟通证据切片、双库一图派生同步、基于确认事实的业务关系投影、证据覆盖与未决影响指标、完整血缘节点/关系、跨版本需求履历和项目需求记忆查询。
- `backend/app/services/export_service.py`：Markdown 报告导出。
- `backend/app/services/demo_seed.py`：演示项目和两轮会议文字初始化/重置。
- `backend/requirements.txt`：当前仅声明 `pydantic>=2.0`。

### 前端

- `frontend/index.html`：浏览器入口，加载样式、本地 Cytoscape.js 和 `app.js`。
- `frontend/src/app.js`：单页应用路由、API 调用、需求共识工作台、沟通导入、共识诊断与基线页面、双库一图数据浏览、当前关系/变更影响/证据血缘三模式图谱、稳定 ID 跨视图定位、关系与实体详情、真实阶段进度与重试、导出入口。
- `frontend/src/styles.css`：全局视觉样式、首页需求推进驾驶舱、诊断判断区、双库一图工作区、确定性业务关系布局、纵向移动端图谱、数据表、抽屉和响应式规则。
- `frontend/vendor/cytoscape.min.js`：本地 Cytoscape.js 3.33.1 运行文件，避免演示时依赖 CDN。
- `frontend/vendor/cytoscape.LICENSE`：Cytoscape.js MIT 许可证。

### 脚本与配置

- `scripts/run_dev.sh`：选择 bundled Python 或系统 Python，启动 `backend.app.main`。
- `.env.example`：本地配置模板。
- `.gitignore`：忽略 `.env`、本地数据库、真实输入、导出物、缓存和机器专用交接材料。

### 自动化测试

- `tests/support.py`：把数据库连接切换到临时目录，初始化结构并构造 Mock 分析任务。
- `tests/test_analysis_schema.py`：覆盖真实模型常见字段别名、枚举、空值和覆盖率对象的本地归一化。
- `tests/test_analysis_service.py`：覆盖 V1/V2 基线确认、两阶段持久化与失败续跑、需求合并、历史快照、问题关闭、证据引用和重复确认保护。
- `tests/test_intelligence_service.py`：覆盖证据切片、未确认/已确认边界、V1/V2 需求时序履历、变更关系和 quote 回退定位。
- `tests/test_transcript_parser.py`：覆盖换行标准化、时间戳在前、说话人单行和说话人/正文双行格式。
- `tests/test_export_service.py`：覆盖 Markdown 完整快照、会议事实与 AI 建议区分、会议不存在错误。
- `tests/test_llm_client.py`：覆盖 DeepSeek Beta 两阶段 strict 请求、强制工具选择、两份 Schema 约束、真实 / Mock 连通性测试和 `json_object` 容错。
- `tests/test_http_api.py`：覆盖健康接口、统一错误结构、项目/会议校验、分析草稿更新确认、基线版本读取和演示项目删除保护。
- `tests/fixtures/fund_demo_round_2.md`：第二轮演示报告的稳定快照。

### 文档

- `README.md`：启动、Mock 演示、API 清单、验收路径。
- `AGENTS.md`：长期开发约定、兼容性要求、验证要求。
- `docs/PROJECT_HANDOFF.md`：当前阶段实现、架构、验证结果、已知问题、下一步建议。
- `docs/PROJECT_FILE_MAP.md`：当前文件地图。

## 前端入口

```text
frontend/index.html
frontend/src/app.js
```

浏览器访问任意非 API 路径时，`backend/app/server.py` 会回退到 `frontend/index.html`，前端再根据 `location.pathname` 渲染页面。

## 后端入口

```text
backend/app/main.py
backend/app/server.py
scripts/run_dev.sh
```

推荐启动：

```bash
bash scripts/run_dev.sh
```

## 数据库文件位置

```text
backend/data/app.db
```

这是本地 SQLite 数据库。它会保存演示项目、会议、分析草稿、逐阶段结果、基线版本、问题、待办、证据引用，以及可重建的语义证据切片、业务关系投影与完整图谱血缘索引。

`backend/data/` 已在 `.gitignore` 中忽略。不要把真实沟通数据、模型输出或人工确认基线提交到版本库。

## 配置文件位置

```text
.env.example
.env
backend/app/core/config.py
```

`.env` 不应提交。`.env.example` 是模板，新增环境变量时必须同步更新。

## 不建议随意修改的文件

- `backend/app/core/database.py`：表结构是现有数据库和服务逻辑的基础，修改前要考虑迁移。
- `backend/app/schemas/analysis_schema.py`：前后端和 Mock/LLM 输出都依赖枚举和字段结构。
- `backend/app/services/analysis_service.py`：基线版本、需求合并、问题关闭和证据写入集中在这里，改动风险高。
- `backend/app/services/mock_llm.py`：现场演示依赖内置两轮结果，修改后必须完整跑通 V1/V2。
- `frontend/src/app.js`：当前所有页面和交互都在这里，改动容易影响多个页面。
- `backend/data/app.db`：本地运行状态文件，不建议手工编辑；需要恢复演示数据时用 `/api/demo/reset`。

## 当前测试已覆盖的文件

- `backend/app/services/analysis_service.py`
- `backend/app/services/intelligence_service.py`
- `backend/app/services/transcript_parser.py`
- `backend/app/services/export_service.py`
- `backend/app/services/mock_llm.py`（通过 V1/V2 演示结果间接覆盖）
