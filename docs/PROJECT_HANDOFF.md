# Project Handoff

交接日期：2026-07-20

## 当前阶段状态

第一版 Demo 已基本完成。当前产品定位为“业务科技需求共识治理与推进工作台”，会议、访谈和讨论记录作为输入，核心产物是经人工确认的共识基线、待决策事项和行动责任。项目是一个可本地运行的 Web MVP，默认使用 `MOCK_LLM=true`，不依赖真实模型 Key，也不需要前端构建步骤。

首次启动会自动创建“基金推荐助手”合成演示项目；也可以通过页面或 `/api/demo/reset` 重建。真实沟通记录、模型响应和确认基线只保存在本地 SQLite 数据库中，数据库与 `.env` 均不得提交到版本库。

## 第一版已经实现的功能

- 项目列表、新建项目、项目详情。
- 内置演示项目和两轮模拟会议文字。
- 演示项目一键重置。
- 导入一轮需求沟通，支持粘贴会议、访谈或讨论文本以及上传 `.txt` / `.md`。
- 前端说话人解析、映射和文本预览。
- 后端会议文本标准化和说话人解析。
- Mock 分析模式，覆盖第一轮和第二轮演示结果。
- 分析进度页。
- 共识诊断结果页，包含推进判断、需求与变更、实现路径、风险与阻塞、行动闭环和证据原文。
- 分析草稿编辑和保存。
- 人工确认后生成需求基线版本。
- 第一轮生成 `V1`，第二轮生成 `V2`。
- 第二轮变化识别：新增、确认、修改、已解决。
- 需求维度覆盖率。
- 原文证据抽屉。
- 事实与 AI 建议区分：`is_ai_inference`。
- AI / 非 AI 实现方式分流：大模型、规则、结构化查询、人工复核、混合实现。
- Markdown 报告导出。
- OpenAI Compatible API 调用预留和 JSON 修复重试。
- 标准库 `unittest` 自动化测试，使用临时 SQLite 数据库，不修改演示数据库。
- HTTP API 路由契约测试，覆盖健康接口、统一错误结构、项目/会议校验、草稿更新确认和基线版本读取。
- `confirm_analysis` V1/V2 合并回归测试，覆盖历史快照、问题关闭、新增待确认项、证据落库和重复确认保护。
- 多格式会议转写解析测试。
- Markdown 完整报告快照测试，以及事实 / AI 建议区分测试。
- 真实模型连通性测试按钮与 `POST /api/llm/test`，使用小输出、DeepSeek 非思考请求，且不返回 API Key。
- 真实模型 Schema 提示补全；本地修复未转义双引号、漏逗号和尾逗号；归一化常见字段别名、枚举和覆盖率结构；校验仍失败时可再做一次只修字段结构的重试。
- 解析最终失败时仍保存原始响应和模型修复响应，避免只留下错误栈。
- DeepSeek 正式分析已迁移到 `/beta` 两阶段 Strict Tool Calling：阶段一生成核心事实、需求、决策、变化和覆盖率，阶段二生成问题、风险、待办和实现建议。
- 两个阶段分别使用完整严格的 JSON Schema、`strict:true` 和强制工具；最终仍合并为原有完整 `AnalysisResult`。
- DeepSeek V4 思考模式会拒绝强制 `tool_choice`；正式分析和连接测试均使用 `thinking=disabled`，保留强制工具以确保结构化结果。
- 阶段一、阶段二默认输出预算为 10000、6000；健康接口返回两项配置。
- Prompt 只负责语义规则，Strict Schema 负责结构，Pydantic 负责服务端终检；非 DeepSeek 服务保留 `json_object` 兼容模式。
- 模型连接测试依次使用正式分析的两份 Strict Schema，要求最小空结果并关闭思考模式，以较低成本验证两阶段 Beta strict 能力。
- 两个正式请求保持相同的“系统提示 + 会议文字 + 当前基线”消息前缀，帮助 DeepSeek 尽可能命中默认上下文缓存。
- 新增 `analysis_phases` 逐阶段持久化：阶段一成功立即写库；阶段二失败保留阶段一；重新发起会复用同一分析任务，只重试未完成阶段。
- 分析进度页读取后端真实阶段状态，不再使用模拟进度；阶段二失败时显示“只重试阶段二”。
- 分析结果页完成阅读优先的信息架构重构：默认摘要层、按需详情层、统一证据层，不再默认展示连续大型表单。
- 需求页改为可搜索/筛选的需求清单与右侧详情面板，支持紧凑/展开模式、单条编辑保存、复制和低频删除菜单。
- AI 适用性页改为统计总览与矩阵，支持适合 AI、AI 辅助、不建议纯 AI、待确认分类，以及矩阵/分类/展开模式。
- 风险和问题改为二级页签；问题支持筛选和全部展开/收起；风险、问题均通过详情抽屉单条编辑。
- 下一步待办改为紧凑表格与详情抽屉，支持状态、负责人、截止时间筛选和排序。
- 顶部一级页签、页内筛选栏支持吸顶，页签展示记录数量，统计卡可跳转。
- 首页完成产品表达重构：以“让需求从讨论变成可执行共识”为主张，使用共识基线、待决策事项和待推进任务替代会议总结式指标。
- 项目入口统一为“导入一轮沟通”，分析第一屏优先展示已形成共识、待决策事项、关键变更、推进风险和基线评审判断。
- 同一会议活动分析任务去重；页面对活动任务显示“查看进度”，避免重复消耗 Token。
- 服务重启时将活动任务和活动阶段标记为失败，避免永久卡在运行中；已完成阶段仍保留并可续跑。
- 新增“双库一图”需求知识工作区：复用现有业务事实表，建立 `semantic_evidence_chunks` 证据切片，并从人工确认基线派生完整事实血缘与业务关系投影。
- 项目详情“需求记忆”页提供三个互相联动的真实数据视图：需求关系与影响图谱、业务事实库和语义证据库。
- 图谱使用本地 Cytoscape.js，提供“当前关系 / 变更影响 / 证据血缘”三种模式。默认主图只展示目标、角色、功能、数据、规则、风险、决策和行动之间的业务网络；会议、基线、需求版本和原文证据仅在血缘模式按 V1/V2 分栏展开。
- 业务事实库展示当前需求、需求版本、基线和治理事项，并显示关系数和证据数；语义证据库展示稳定切片、上下文及支撑的业务关系数。二者通过稳定需求 ID、证据切片 ID 和图谱节点/边 ID 直接打开图谱详情。
- 核心表结构通过白名单数据模型抽屉展示，不提供任意 SQL、原始 JSON 或通用数据库管理功能。
- 图谱仅收录人工确认基线；AI 分析草稿不会直接进入正式图谱。Embedding 生成与向量检索尚未启用，页面明确显示当前状态。

## 当前整体架构

```text
浏览器
  |
  | 静态页面 + fetch API
  v
frontend/index.html + frontend/src/app.js
  |
  | 同源请求 /api/*
  v
backend/app/server.py
  |
  | 服务层函数调用
  v
backend/app/services/*
  |
  | 事实写入 + 证据切片 + 图谱派生
  v
backend/data/app.db
```

后端使用 Python 标准库 `ThreadingHTTPServer` 同时托管静态前端和 JSON API。前端是单文件原生 JavaScript 路由，不使用 React/Vite 构建链。

## 主要页面

- `/projects`：项目列表、重置演示数据、新建项目入口。
- `/projects/new`：新建项目表单。
- `/projects/:id`：项目详情，包含共识总览、沟通轮次、共识基线、需求记忆、决策与行动。
- `/projects/:id/meetings/new`：导入一轮沟通，包含文本导入和参与角色映射。
- `/meetings/:id/analyzing?analysis_id=...`：共识诊断进度。
- `/meetings/:id/analysis?analysis_id=...`：共识诊断、草稿评审、确认基线、导出报告。

## 主要接口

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

## 主要数据结构

分析结果核心 JSON 结构在 `backend/app/schemas/analysis_schema.py` 中定义，主要字段包括：

- `meeting_overview`
- `requirements`
- `decisions`
- `changes`
- `open_questions`
- `risks`
- `action_items`
- `implementation_recommendations`
- `dimension_coverage`

需求维度固定为 12 类：

- `business_goal`
- `user_roles`
- `business_process`
- `scope_boundary`
- `functional_requirement`
- `business_rule`
- `data_requirement`
- `system_interface`
- `security_audit`
- `non_functional`
- `compliance_risk`
- `acceptance_criteria`

需求状态固定为：

- `proposed`
- `confirmed`
- `pending`
- `changed`
- `disputed`
- `rejected`
- `deprecated`

变化类型固定为：

- `new`
- `confirmed`
- `modified`
- `rejected`
- `conflict`
- `resolved`
- `unchanged`

实现方式固定为：

- `llm_ai`
- `rule_engine`
- `structured_query`
- `workflow_automation`
- `traditional_system`
- `human_review`
- `hybrid`

## SQLite 数据表和版本逻辑

数据库文件位置：

```text
backend/data/app.db
```

建表逻辑在 `backend/app/core/database.py`。

当前表：

- `projects`：项目基础信息。
- `meetings`：会议原文、标准化文本、说话人映射和分析状态。
- `analysis_runs`：分析任务和分析草稿，保存结构化结果和原始输出。
- `analysis_phases`：`core` / `governance` 阶段状态、阶段结果、原始输出和错误；同一任务同一阶段唯一。
- `requirement_items`：当前有效需求项。
- `requirement_versions`：需求项历史版本记录。
- `project_baselines`：项目基线快照，保存 `V1`、`V2` 等整体版本。
- `open_questions`：待确认问题。
- `action_items`：待办事项。
- `evidence_refs`：证据引用索引。
- `semantic_evidence_chunks`：按沟通段落切分的证据记忆，保留来源定位和后续向量字段。
- `knowledge_nodes`：项目、轮次、基线、稳定需求、需求版本、变更事件、治理事项和证据节点。
- `knowledge_edges`：进入基线、跨版本修改/确认/沿用、影响和证据支持等有向关系。

版本逻辑：

1. `POST /api/meetings/{meeting_id}/analyze` 创建 `analysis_runs`，状态从 `queued` 到 `running` 到 `succeeded` 或 `failed`。
2. Strict 模式依次执行 `core`、`governance`；每个阶段状态和结果写入 `analysis_phases`。
3. 阶段一完成后先在 `analysis_runs.result_json` 保存可校验的部分草稿；阶段二失败时仍可恢复。
4. 用户重新分析时，如果最近失败任务已有成功的 `core`，复用同一任务并只调用 `governance`。
5. 两阶段完成后合并为完整分析草稿，不修改正式基线。
6. `POST /api/analysis-runs/{analysis_id}/confirm` 才会写入正式数据。
7. 确认时计算下一个版本号：已有最大 `Vn` 后生成 `V(n+1)`。
8. 确认时更新或新增 `requirement_items`，插入 `requirement_versions`，并写入 `project_baselines.snapshot_json`。
9. `meetings.baseline_updated=1` 后，同一会议不能再次确认更新基线。
10. 历史基线保存在 `project_baselines`，不直接覆盖。
11. 确认事务内同步语义证据和图谱派生索引；服务启动时可从全部事实与基线重建。

当前基线合并逻辑在 `analysis_service.py`：

- 优先根据 `changes.baseline_requirement_id` 和分类匹配更新旧需求。
- 对“产品库更新频率和责任人”这类新增待确认项保持新增，不覆盖“统一产品库作为产品数据来源”。
- 旧问题关闭逻辑会结合变化内容和证据 quote 判断。

## MOCK_LLM=true 的演示方式

默认 `.env.example`：

```env
MOCK_LLM=true
```

演示流程：

1. 启动服务：`bash scripts/run_dev.sh`。
2. 打开 `http://127.0.0.1:8765`。
3. 点击“重置演示数据”。
4. 打开“基金推荐助手”。
5. 进入会议记录，分析第一轮会议。
6. 在分析结果页确认更新基线，生成 `V1`。
7. 回到会议记录，分析第二轮会议。
8. 查看第二轮变化：使用对象确认、推荐能力修改、产品数据确认、对客展示问题解决、新增产品库更新频率待确认。
9. 确认生成 `V2`。
10. 在需求基线页查看历史版本，并在分析页导出 Markdown。

## 已验证通过的功能

最近一次验证日期：2026-07-20。

实际运行结果：

- Python 3.12.13 下 `python -m unittest discover -s tests -v`：31 项测试通过。
- 新增需求记忆测试：覆盖未确认时只有证据记忆、V1/V2 稳定需求身份、跨版本修改关系、业务关系投影、关键价值指标和证据 quote 回退定位。
- 当前演示项目回填 15 条证据切片；需求记忆 API 返回 7 个稳定需求、17 条业务关系、100% 正式需求证据覆盖率，以及 V1/V2 时序履历。
- “需求记忆”页已在 1440×900 和 390×844 视口检查；当前关系采用确定性业务分区，小屏采用纵向关系链，节点和关系文字可读。
- 已实际检查当前关系、变更影响、证据血缘切换，事实到实体定位、证据搜索、证据到关系定位、关系推导依据、版本履历和原文证据抽屉。
- `python -m compileall backend/app`：通过。
- `node --check frontend/src/app.js`：通过。
- `curl -s http://127.0.0.1:8765/api/health`：Mock 服务返回 `ok=true`、`mock_llm=true`。
- 新增无端口 HTTP 路由测试：覆盖 `/api/health`、缺失路由错误结构、项目与会议创建校验、`PATCH /api/analysis-runs/{id}`、`POST /api/analysis-runs/{id}/confirm`、基线版本读取和演示项目删除保护。
- 当前数据库共有 13 张表，包含 `analysis_phases`、语义证据切片和知识图谱节点/关系表。
- 经 API 重置演示项目后，两轮分析状态均为 `succeeded`，每轮 `core`、`governance` 均独立落库为 `succeeded`，依次确认生成 `V1` 和 `V2`。
- `GET /api/projects/10/baseline/versions`：返回 `V1` 和 `V2`。
- `GET /api/meetings/19/export?format=markdown`：成功返回包含 9 个章节的 Markdown 报告。
- `/tmp` Mock 副本在 8766 验证健康接口、两阶段持久化、V1/V2 确认、版本列表和 9 章节导出均通过。
- 产品表达改造后已实际检查首页、沟通导入和共识诊断页面；默认桌面视口及 390px 移动视口均无横向溢出。
- 使用脱敏压力数据在 1440×900 下验证概览和需求页：默认无大型输入框，需求清单、详情面板、吸顶筛选和单条编辑/取消正常。
- “实现路径”“风险与阻塞”“行动闭环”和证据原文继续复用原有数据与交互契约，本轮仅调整前端信息层级和产品文案。
- 回归测试模拟阶段二截断：阶段一结果保留，重新分析复用原 `analysis_runs.id`，且只调用阶段二。
- 公开发布前已确认 `.env`、本地数据库、导出物和机器专用交接材料由 `.gitignore` 排除。
- 导出报告包含项目概况、会议摘要、关键结论、需求变更、当前需求基线、AI 适用性建议、风险与待确认事项、下一步待办、原文证据索引。
- 公开发布副本不包含 `.env`、SQLite 数据库、真实输入、内部交接材料或导出物；本地非演示会议长文本片段与发布文件交叉检查无命中。
- 发布副本使用 `MOCK_LLM=true` 在临时端口启动成功，健康检查和演示数据重置接口均返回成功。

2026-07-02 真实模型联调记录：

- `deepseek-v4-pro` 请求已成功返回，说明 Base URL、API Key 和模型名配置有效。
- 首次真实会议分析因模型对 `decisions`、`changes`、`risks`、`action_items` 使用了不同字段名，触发 14 个 Pydantic 校验错误；任务已正确标记为 `failed`，不是接口连接超时。
- 第二次调用实际仍由未重启的旧服务处理，因 `planned` 状态、字段别名和对象形式覆盖率触发 18 个校验错误。
- 已针对这些实际输出补充本地字段归一化，覆盖 `planned → proposed`、`item → content`、`assigned_to → owner`、标题 / 内容别名、空截止日期和覆盖率对象转换；无需额外模型 Token。
- 第三次调用由新服务处理，但原始输出与模型格式修复输出均在同一位置产生非法 JSON（缺逗号或字符串双引号未转义）；已增加标准库本地 JSON 容错，并保证失败响应落库。
- 随后将 DeepSeek 正式分析主路径改为 Strict Tool Calling，`json_object` 降为兼容模式；需在真实环境点击“测试模型连接”验证 DeepSeek Beta 对完整 Schema 的接受情况。
- 首次 strict 连通性测试通过，但正式请求因使用 `thinking=enabled + tool_choice` 返回 400；已按官方兼容要求将正式请求改为与测试一致的非思考强制工具组合。
- 非思考 strict 请求随后成功进入工具输出，但在 `completion_tokens=8194` 时以 `finish_reason=length` 截断。
- 针对截断，正式分析已拆成两阶段并分别限制输出预算；两阶段、持久化和续跑已在自动化与 Mock V1/V2 中验证，仍需重启本地真实模型服务后点击“测试模型连接”并重新进行一次真实会议分析。

## 当前已知问题

- 自动化测试已覆盖核心服务层和第一批 HTTP 路由契约；前端交互仍主要依靠 API/页面验收。
- 前端是单个 `app.js` 文件，已经较长；继续增加页面会变得难维护。
- 当前前端编辑能力只覆盖主要草稿字段，不是完整的富编辑器。
- 待办、风险和问题的页面状态作为分析草稿 JSON 的额外字段保存；确认基线时 `action_items.status` 仍按既有逻辑写为 `open`，尚未形成完整任务流转契约。
- 证据补充功能在 UI 上主要是查看，手工补充证据能力尚不完整。
- `requirement_items` 的合并逻辑依赖 Mock 结果中的标题、分类、关键词和 `baseline_requirement_id`，对真实模型输出仍需更多防御。
- `action_items` 确认时会追加新待办，暂未做跨轮去重。
- 当前服务无账号体系、权限控制和 CSRF 防护，仅适合本地 Demo。
- 当前数据库迁移没有版本化工具；表结构变化需要手工兼容旧库。
- `__pycache__` 文件存在于工作区中，但 `.gitignore` 已忽略。

## 技术债

- 后端应逐步拆分 `server.py` 中的路由处理，或者迁移到 FastAPI。
- 前端应拆分 `app.js` 为 API、路由、页面、组件模块。
- 自动化测试仍需继续扩展 HTTP API 边界路径、真实 LLM 输出容错和前端关键交互。
- 真实 LLM 已确认接口可连接并返回内容，但新的两阶段 strict 完整分析与人工确认闭环仍需重启服务后再次实测。
- Pydantic fallback 只做最小字段存在检查，严格性低于真实 Pydantic。

## 尚未完成的事项

- 实时录音、语音识别、外部会议平台接入：明确不属于本期。
- 完整用户权限、组织和账号体系：未做。
- 完整需求编辑器和证据人工补充工作流：未完全实现。
- 业务关系当前由确认事实的需求类别、共享证据和确定性关系模型派生；尚未提供人工关系编辑、审批或独立图数据库存储。
- 完整自动化测试：已覆盖核心服务层和第一批 HTTP 路由，前端交互仍待补充。
- 数据库迁移体系：未做。
- 生产部署脚本：未做。
- 两阶段真模型端到端联调：代码和连接测试已就绪，仍需使用本机 API Key 重启服务后验证。
- 更完整的冲突识别演示：Mock 中保留结构，当前两轮主要体现确认、修改、已解决和新增待确认。

## 下一阶段建议开发顺序

1. 为语义证据库增加可插拔 Embedding Provider 和向量索引，不依赖当前 DeepSeek Chat 模型是否提供 Embedding。
2. 在向量能力可用后增加混合检索：结构化过滤、向量召回、图谱邻接扩展和证据去重。
3. 增加数据库迁移机制，保护已有 `app.db` 及新增派生表。
4. 拆分前端 `app.js`，不改变 UI 行为和 API，并为需求记忆的纯函数补测试。
5. 继续扩展 HTTP API 自动化测试，补充导出、实体 PATCH、LLM 连通性失败和更多边界路径。
6. 使用真实 DeepSeek 完成一次两阶段分析、失败续跑和人工确认验证，记录两个阶段的 token 用量与耗时。
7. 拆分 `server.py`，再考虑迁移后端到 FastAPI，保持现有 API 兼容。

## 重要设计决策及原因

- 使用 Python 标准库 HTTP 服务：当前环境无 FastAPI/SQLAlchemy/Uvicorn，标准库方案保证离线可运行。
- 使用原生前端：避免构建链和 npm 依赖，让 Demo 一键启动。
- 默认 Mock 模式：比赛或演示现场不能依赖模型服务稳定性。
- 分析草稿和基线分离：AI 输出不能直接变成正式需求，必须人工确认。
- `project_baselines.snapshot_json` 保存整体快照：便于快速查看历史版本，避免历史展示受当前表状态影响。
- `requirement_items` 保存当前有效需求：便于项目详情和当前基线读取。
- 证据以 JSON 和 `evidence_refs` 双存：当前 UI 直接使用 JSON，未来可用 `evidence_refs` 做检索和跨对象索引。
- 真实 LLM 使用 OpenAI Compatible API：便于适配不同厂商，不写死模型和地址。
- 两阶段 strict 输出：降低单次工具参数长度和截断风险，并让已成功阶段可持久化、可续跑。

## 新线程注意事项

新线程继续开发时，先阅读：

1. `README.md`
2. `AGENTS.md`
3. `docs/PROJECT_HANDOFF.md`
4. `docs/PROJECT_FILE_MAP.md`

不要直接扩展实时音频、语音识别或外部会议平台。下一步优先补测试和整理结构。
