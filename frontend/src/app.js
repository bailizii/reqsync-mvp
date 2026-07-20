const app = document.querySelector("#app");
const drawer = document.querySelector("#drawer");
const drawerBackdrop = document.querySelector("#drawerBackdrop");
let health = { mock_llm: true, labels: { dimensions: {}, statuses: {}, implementations: {} } };
let activeAnalysis = null;
let memoryGraph = null;
let memoryGraphResizeObserver = null;
const memoryUiState = {
  projectId: null,
  view: "graph",
  graphMode: "relations",
  focusRequirementId: "",
  focusNodeId: "",
  focusEdgeId: "",
  factGroup: "requirements",
  evidenceMeeting: "all",
  evidenceQuery: "",
};
const analysisUiState = {
  requirements: {
    selected: 0,
    editing: null,
    query: "",
    category: "all",
    status: "all",
    change: "all",
    source: "all",
    view: "compact",
  },
  implementation: { filter: "all", view: "matrix" },
  risks: {
    section: "risks",
    severity: "all",
    priority: "all",
    questionStatus: "all",
    role: "all",
    expanded: new Set([0]),
  },
  actions: {
    status: "all",
    owner: "all",
    due: "all",
    sort: "default",
    view: "compact",
  },
};

const statusLabels = {
  proposed: "候选方案",
  confirmed: "已确认",
  pending: "待决策",
  changed: "已变更",
  disputed: "有争议",
  rejected: "已否定",
  deprecated: "已失效",
};

const dimensionLabels = {
  business_goal: "业务背景与目标",
  user_roles: "用户与角色",
  business_process: "使用场景与业务流程",
  scope_boundary: "范围与边界",
  functional_requirement: "功能需求",
  business_rule: "业务规则",
  data_requirement: "数据需求",
  system_interface: "系统与接口",
  security_audit: "权限、安全与审计",
  non_functional: "非功能需求",
  compliance_risk: "合规与风险",
  acceptance_criteria: "验收标准",
};

const implLabels = {
  llm_ai: "大模型 / AI",
  rule_engine: "规则引擎",
  structured_query: "结构化查询",
  workflow_automation: "流程自动化",
  traditional_system: "传统系统能力",
  human_review: "人工复核",
  hybrid: "混合实现",
};

const memoryRelationLabels = {
  introduced: "首次提出",
  confirmed: "确认",
  modified: "修改",
  rejected: "否定",
  conflict: "冲突",
  resolved: "已解决",
  unchanged: "未变化",
  carried_forward: "沿用",
  realized_by: "由其实现",
  uses: "使用",
  supports_process: "支撑流程",
  scoped_by: "受范围约束",
  depends_on: "依赖",
  integrates_with: "系统衔接",
  constrained_by: "受规则约束",
  secured_by: "受安全约束",
  quality_constrained_by: "受质量约束",
  governed_by: "受合规约束",
  validated_by: "由其验收",
  related_to: "关联",
  threatens: "带来风险",
  blocks: "阻塞",
  advances: "推进",
  decision_supports: "决策支持",
};

const memoryChangeLabels = {
  new: "新增",
  confirmed: "确认",
  modified: "修改",
  rejected: "否定",
  conflict: "冲突",
  resolved: "已解决",
  unchanged: "未变化",
};

const PRODUCT = {
  name: "信同频",
  englishName: "ReqSync",
  fullName: "信同频 ReqSync",
  positioning: "业务科技需求共识治理与推进工作台",
  slogan: "让需求从讨论变成可执行共识。",
  promise: "识别未决问题、关键变更与推进风险，把人工确认结果沉淀为可追溯基线和行动责任。",
};

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function jsonForScript(value) {
  return JSON.stringify(value || []).replaceAll("<", "\\u003c");
}

function qs(name) {
  return new URLSearchParams(location.search).get(name);
}

function nav(path) {
  if (drawer.classList.contains("open")) closeDrawer();
  history.pushState(null, "", path);
  render();
}

async function api(path, options = {}) {
  const opts = {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  if (opts.body && typeof opts.body !== "string") opts.body = JSON.stringify(opts.body);
  const res = await fetch(path, opts);
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    throw new Error(payload.error?.message || `请求失败：${res.status}`);
  }
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) return res.json();
  return res.text();
}

function toast(message) {
  const node = document.querySelector("#toast");
  node.innerHTML = `<div class="toast">${esc(message)}</div>`;
  setTimeout(() => (node.innerHTML = ""), 2400);
}

function shell(content) {
  const liveModelName = health.llm?.model || "真实模型";
  document.title = `${PRODUCT.fullName}｜${PRODUCT.positioning}`;
  app.innerHTML = `
    <div class="shell">
      <header class="topbar">
        <a data-nav href="/projects" class="brand">
          <span>${esc(PRODUCT.name)} <em>${esc(PRODUCT.englishName)}</em></span>
          <small>${esc(PRODUCT.positioning)}</small>
        </a>
        <div class="row">
          ${health.mock_llm ? '<span class="mock-badge">小型演示模式 MOCK_LLM=true</span>' : `<span class="mock-badge">真实模型：${esc(liveModelName)}</span>`}
          ${health.mock_llm ? "" : '<button class="btn ghost" type="button" id="testModelConnection">测试模型连接</button>'}
          <a data-nav class="btn ghost" href="/projects">项目列表</a>
        </div>
      </header>
      <main class="container">${content}</main>
    </div>
  `;
  const testButton = document.querySelector("#testModelConnection");
  if (testButton) {
    testButton.onclick = async () => {
      testButton.disabled = true;
      testButton.textContent = "测试中…";
      try {
        const result = await api("/api/llm/test", { method: "POST" });
        testButton.textContent = `连接成功 · ${result.latency_ms}ms`;
        toast(`模型 ${result.model} 连接成功（${result.structured_mode || "基础模式"}）`);
      } catch (error) {
        testButton.textContent = "连接失败，点击重试";
        toast(`模型连接失败：${error.message}`);
      } finally {
        testButton.disabled = false;
      }
    };
  }
}

function tag(value, labels = statusLabels) {
  return `<span class="tag ${esc(value)}">${esc(labels[value] || value || "未设置")}</span>`;
}

function StatusTag(value, labels = statusLabels) {
  return tag(value, labels);
}

function PriorityTag(value) {
  return tag(value, { high: "高优先级", medium: "中优先级", low: "低优先级" });
}

function metric(label, value, suffix = "", href = "") {
  const content = `<strong>${esc(value)}${suffix}</strong><span class="muted">${esc(label)}</span>`;
  return href
    ? `<a data-nav class="card metric metric-link" href="${esc(href)}">${content}<span class="metric-arrow">查看 →</span></a>`
    : `<div class="card metric">${content}</div>`;
}

function SummaryList(content, className = "") {
  return `<div class="summary-list ${esc(className)}">${content}</div>`;
}

function FilterBar(content, suffix = "") {
  return `<div class="filter-bar"><div class="filter-controls">${content}</div>${suffix}</div>`;
}

function ViewModeSwitch(name, modes, active) {
  return `<div class="view-switch" aria-label="查看模式">${modes
    .map(
      ([value, label]) =>
        `<button type="button" class="${active === value ? "active" : ""}" data-view-switch="${esc(name)}" data-value="${esc(value)}">${esc(label)}</button>`
    )
    .join("")}</div>`;
}

function EditableField({ label, name, value = "", type = "text", options = [], rows = 4 }) {
  if (type === "select") {
    return `<div class="field"><label>${esc(label)}</label><select data-edit-field="${esc(name)}">${options
      .map(
        ([optionValue, optionLabel]) =>
          `<option value="${esc(optionValue)}" ${String(value) === String(optionValue) ? "selected" : ""}>${esc(optionLabel)}</option>`
      )
      .join("")}</select></div>`;
  }
  if (type === "textarea") {
    return `<div class="field"><label>${esc(label)}</label><textarea rows="${rows}" data-edit-field="${esc(name)}">${esc(value)}</textarea></div>`;
  }
  return `<div class="field"><label>${esc(label)}</label><input type="${esc(type)}" data-edit-field="${esc(name)}" value="${esc(value)}" /></div>`;
}

function EvidenceButton(source, index, evidences = []) {
  return `<button type="button" class="text-action evidence-trigger" data-evidence-source="${esc(source)}" data-evidence-index="${Number(index)}">证据 ${evidences.length} 条</button>`;
}

function coveragePercent(coverage = []) {
  const total = coverage.reduce((sum, item) => sum + Number(item.score || 0), 0);
  return Math.round((total / 12) * 100);
}

function renderCoverage(coverage = []) {
  if (!coverage.length) return `<div class="empty">尚无需求清晰度数据。该诊断仅提示关键信息是否齐全，不代表项目完成度。</div>`;
  return `
    <div class="stack">
      <p class="muted">清晰度诊断用于暴露尚未说明的需求维度，不代表需求质量或项目完成度。</p>
      <div class="coverage-grid">
        ${coverage
          .map((item) => {
            const score = Number(item.score || 0);
            return `<div class="coverage-item">
              <div class="row between"><strong>${esc(dimensionLabels[item.dimension] || item.dimension)}</strong><span>${score}</span></div>
              <div class="bar"><span style="width:${Math.max(0, Math.min(100, score * 100))}%"></span></div>
              <p class="muted">${esc(item.reason || "")}</p>
            </div>`;
          })
          .join("")}
      </div>
    </div>
  `;
}

function DetailDrawer({ eyebrow = "详情", title = "", body = "", actions = "", onReady = null }) {
  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
  drawerBackdrop.classList.add("open");
  drawerBackdrop.setAttribute("aria-hidden", "false");
  document.body.classList.add("drawer-open");
  drawer.innerHTML = `
    <div class="drawer-head">
      <div>
        <div class="eyebrow">${esc(eyebrow)}</div>
        <h2>${esc(title)}</h2>
      </div>
      <button class="icon-btn" type="button" id="closeDrawer" aria-label="关闭详情">×</button>
    </div>
    <div class="drawer-body">${body}</div>
    ${actions ? `<div class="drawer-actions">${actions}</div>` : ""}
  `;
  document.querySelector("#closeDrawer").onclick = closeDrawer;
  if (onReady) onReady(drawer);
}

function EvidenceDrawer(evidences = []) {
  DetailDrawer({
    eyebrow: "证据层",
    title: `沟通原文证据（${evidences.length}）`,
    body: evidences.length
      ? `<div class="evidence-list">${evidences
          .map(
            (ev, index) => `<article class="evidence-item">
              <div class="evidence-meta">
                <span class="record-index">${String(index + 1).padStart(2, "0")}</span>
                <strong>${esc(ev.speaker || "未知说话人")}</strong>
                <span>${esc(ev.timestamp || `段落 ${ev.paragraph_no || "-"}`)}</span>
              </div>
              ${ev.context_before ? `<p class="context">上文：${esc(ev.context_before)}</p>` : ""}
              <blockquote>${esc(ev.quote || "")}</blockquote>
              ${ev.context_after ? `<p class="context">下文：${esc(ev.context_after)}</p>` : ""}
            </article>`
          )
          .join("")}</div>`
      : '<div class="empty">暂无证据。可以在草稿中补充。</div>',
  });
}

function showEvidence(evidences = []) {
  EvidenceDrawer(evidences);
}

function closeDrawer() {
  drawer.classList.remove("open");
  drawer.setAttribute("aria-hidden", "true");
  drawerBackdrop.classList.remove("open");
  drawerBackdrop.setAttribute("aria-hidden", "true");
  document.body.classList.remove("drawer-open");
}

drawerBackdrop.onclick = closeDrawer;
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && drawer.classList.contains("open")) closeDrawer();
});

function parseSpeakers(text) {
  const speakers = new Set();
  const lines = text.split(/\r?\n/);
  const re1 = /^\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*([^：:]+)[：:]/;
  const re2 = /^(.{1,30}?)\s+\d{1,2}:\d{2}(?::\d{2})?\s*$/;
  for (const line of lines) {
    const trimmed = line.trim();
    const match = trimmed.match(re1) || trimmed.match(re2);
    if (match) speakers.add(match[1].trim());
  }
  return Array.from(speakers);
}

async function renderProjects() {
  const data = await api("/api/projects");
  const projects = data.projects || [];
  const baselineCount = projects.filter((project) => project.metrics?.baseline_version).length;
  const pendingTotal = projects.reduce((sum, project) => sum + Number(project.metrics?.pending_questions || 0), 0);
  const actionTotal = projects.reduce((sum, project) => sum + Number(project.metrics?.open_actions || 0), 0);
  shell(`
    <section class="project-hero">
      <div class="hero-copy">
        <span class="hero-kicker">REQSYNC · DEMAND CONSENSUS OS</span>
        <h1 class="page-title">${esc(PRODUCT.fullName)}</h1>
        <p class="subtitle product-slogan">${esc(PRODUCT.slogan)}</p>
        <p class="hero-promise">${esc(PRODUCT.promise)}</p>
        <a data-nav class="hero-primary-action" href="/projects/new">
          <span class="hero-action-icon" aria-hidden="true">+</span>
          <span class="hero-action-copy"><strong>新建需求协同项目</strong><small>建立共识空间并导入第一轮沟通记录</small></span>
          <span class="hero-action-arrow" aria-hidden="true">→</span>
        </a>
      </div>
      <div class="hero-panel">
        <div class="hero-node active"><span></span><strong>沟通输入</strong><small>会议 · 访谈 · 讨论</small></div>
        <div class="hero-line"></div>
        <div class="hero-node"><span></span><strong>共识诊断</strong><small>明确 · 未决 · 变更</small></div>
        <div class="hero-line short"></div>
        <div class="hero-node"><span></span><strong>确认推进</strong><small>基线 · 风险 · 行动</small></div>
      </div>
    </section>
    <section class="insight-strip">
      <div><span>在管需求项目</span><strong>${projects.length}</strong><small>持续沉淀项目共识</small></div>
      <div><span>已确认共识基线</span><strong>${baselineCount}</strong><small>个项目进入版本治理</small></div>
      <div><span>待决策事项</span><strong>${pendingTotal}</strong><small>需要明确责任并关闭</small></div>
      <div><span>待推进任务</span><strong>${actionTotal}</strong><small>需要落实责任与交付</small></div>
    </section>
    <div class="section-head project-list-head">
      <div>
        <div class="eyebrow">推进驾驶舱</div>
        <h2>需求共识与行动全景</h2>
      </div>
      <div class="project-list-tools">
        <span class="muted">跟踪每个项目的未决问题、基线版本与下一步责任</span>
        <button class="btn ghost compact-btn" id="resetDemo">恢复演示数据</button>
      </div>
    </div>
    <div class="grid projects">
      ${projects
        .map(
          (p) => `<article class="card project-card tech-card">
            <div class="project-card-head">
              <div>
                <span class="project-code">PROJECT · ${String(p.id).padStart(2, "0")}</span>
                <h3>${esc(p.name)}</h3>
              </div>
              ${p.is_demo ? '<span class="tag confirmed">演示</span>' : ""}
            </div>
            <p class="muted project-description">${esc(p.description || "暂无简介")}</p>
            <div class="coverage-item coverage-module">
              <div class="row between"><span>需求清晰度</span><strong>${p.metrics.coverage}%</strong></div>
              <div class="bar"><span style="width:${p.metrics.coverage}%"></span></div>
              <small>用于暴露尚未说明的需求维度，不代表项目完成度。</small>
            </div>
            <div class="project-meta">
              <span>${tag(p.status, { active: "进行中" })}</span>
              <span>${p.metrics.meetings_count} 轮沟通</span>
              <span>${p.metrics.baseline_version ? `共识基线 ${p.metrics.baseline_version}` : "尚无共识基线"}</span>
            </div>
            <div class="project-card-footer">
              <div><strong>${p.metrics.pending_questions}</strong><span>待决策</span></div>
              <div><strong>${p.metrics.open_actions}</strong><span>待推进</span></div>
              <a data-nav class="btn primary" href="/projects/${p.id}">进入工作台</a>
            </div>
          </article>`
        )
        .join("")}
    </div>
  `);
  document.querySelector("#resetDemo").onclick = async () => {
    await api("/api/demo/reset", { method: "POST" });
    toast("演示数据已恢复");
    renderProjects();
  };
}

function renderProjectNew() {
  shell(`
    <div class="page-head">
      <div>
        <h1 class="page-title">新建需求协同项目</h1>
        <p class="subtitle">建立持续演进的需求共识空间，再导入第一轮会议、访谈或讨论记录。</p>
      </div>
    </div>
    <section class="panel">
      <form class="form" id="projectForm">
        <div class="field"><label>项目名称</label><input name="name" required placeholder="例如：基金推荐助手" /></div>
        <div class="field"><label>项目背景</label><textarea name="description" placeholder="简要说明业务背景和目标"></textarea></div>
        <div class="grid two">
          <div class="field"><label>业务负责人</label><input name="business_owner" /></div>
          <div class="field"><label>科技负责人</label><input name="tech_owner" /></div>
        </div>
        <div class="row"><button class="btn primary" type="submit">创建并导入沟通记录</button><a data-nav class="btn ghost" href="/projects">取消</a></div>
      </form>
    </section>
  `);
  document.querySelector("#projectForm").onsubmit = async (event) => {
    event.preventDefault();
    const payload = Object.fromEntries(new FormData(event.currentTarget).entries());
    const project = await api("/api/projects", { method: "POST", body: payload });
    nav(`/projects/${project.id}/meetings/new`);
  };
}

async function renderProjectDetail(projectId) {
  const tabName = qs("tab") || "overview";
  const [project, meetingsData, baselineData, intelligenceData] = await Promise.all([
    api(`/api/projects/${projectId}`),
    api(`/api/projects/${projectId}/meetings`),
    api(`/api/projects/${projectId}/baseline`),
    tabName === "memory" ? api(`/api/projects/${projectId}/intelligence`) : Promise.resolve(null),
  ]);
  const latestCoverage = baselineData.baseline?.dimension_coverage || [];
  const tabHtml = {
    overview: renderProjectOverview(project, meetingsData.meetings, baselineData),
    meetings: renderMeetings(projectId, meetingsData.meetings),
    baseline: renderBaseline(baselineData),
    memory: renderProjectMemory(intelligenceData),
    tasks: renderTasksAndQuestions(baselineData.baseline),
  }[tabName];
  shell(`
    <div class="page-head">
      <div>
        <h1 class="page-title">${esc(project.name)}</h1>
        <p class="subtitle">${esc(project.description || "暂无项目简介")}</p>
      </div>
      <a data-nav class="btn primary" href="/projects/${projectId}/meetings/new">导入一轮沟通</a>
    </div>
    <div class="grid metrics">
      ${metric("需求清晰度", project.metrics.coverage, "%")}
      ${metric("已进入基线", project.metrics.confirmed_requirements)}
      ${metric("待决策事项", project.metrics.pending_questions)}
      ${metric("待推进任务", project.metrics.open_actions)}
    </div>
    <nav class="tabs">
      ${[
        ["overview", "共识总览"],
        ["meetings", "沟通轮次"],
        ["baseline", "共识基线"],
        ["memory", "需求记忆"],
        ["tasks", "决策与行动"],
      ]
        .map(([key, label]) => `<a data-nav class="btn tab ${tabName === key ? "active" : ""}" href="/projects/${projectId}?tab=${key}">${label}</a>`)
        .join("")}
    </nav>
    ${tabHtml}
  `);
  bindMeetingButtons();
  bindVersionSelector(projectId);
  bindMemoryEvidence(intelligenceData);
}

function renderProjectOverview(project, meetings, baselineData) {
  const coverage = baselineData.baseline?.dimension_coverage || [];
  return `
    <div class="grid two">
      <section class="panel stack">
        <h2>当前共识基线</h2>
        ${
          baselineData.baseline
            ? `<p>${esc(baselineData.baseline.overview?.summary || "已生成共识基线。")}</p>
              <div class="row">${tag("confirmed", { confirmed: baselineData.baseline.version })}<span class="muted">最近一次沟通：${esc(project.metrics.latest_meeting_date || "暂无")}</span></div>`
            : '<div class="empty">尚未形成经人工确认的共识基线。请先导入一轮需求沟通并完成共识诊断。</div>'
        }
      </section>
      <section class="panel stack">
        <h2>共识推进轨迹</h2>
        ${meetings
          .map(
            (m) => `<div class="row between">
              <span>第 ${m.meeting_no} 轮：${esc(m.title)}</span>
              <span>${tag(m.analysis_status || "not_started", { not_started: "未诊断", queued: "排队中", running: "诊断中", succeeded: "已诊断", failed: "诊断失败" })}</span>
            </div>`
          )
          .join("") || '<div class="empty">尚未导入沟通记录。</div>'}
      </section>
    </div>
    <section class="panel" style="margin-top:16px">
      <h2>需求清晰度诊断</h2>
      ${renderCoverage(coverage)}
    </section>
  `;
}

function renderMeetings(projectId, meetings) {
  return `
    <section class="panel stack">
      <div class="row between"><div><div class="eyebrow">多轮共识演进</div><h2>沟通轮次</h2></div><a data-nav class="btn primary" href="/projects/${projectId}/meetings/new">导入一轮沟通</a></div>
      ${
        meetings.length
          ? `<table class="table"><thead><tr><th>轮次</th><th>沟通主题</th><th>日期</th><th>诊断状态</th><th>基线状态</th><th>操作</th></tr></thead><tbody>
            ${meetings
              .map(
                (m) => `<tr>
                  <td>第 ${m.meeting_no} 轮</td>
                  <td>${esc(m.title)}</td>
                  <td>${esc(m.meeting_date || "-")}</td>
                  <td>${tag(m.analysis_status || "not_started", { not_started: "未诊断", queued: "排队中", running: "诊断中", succeeded: "已诊断", failed: "诊断失败" })}</td>
                  <td>${m.baseline_updated ? tag("confirmed", { confirmed: "已更新" }) : tag("pending", { pending: "未更新" })}</td>
                  <td><button class="btn primary meeting-action" data-id="${m.id}" data-status="${esc(m.analysis_status)}">${
                    m.analysis_status === "succeeded"
                      ? "查看共识诊断"
                      : ["queued", "running"].includes(m.analysis_status)
                        ? "查看进度"
                        : m.analysis_status === "failed"
                          ? "重新诊断"
                          : "生成共识诊断"
                  }</button></td>
                </tr>`
              )
              .join("")}
          </tbody></table>`
          : '<div class="empty">尚未导入沟通记录。会议、访谈和需求讨论文字都可以作为共识诊断输入。</div>'
      }
    </section>
  `;
}

function renderBaseline(baselineData) {
  const baseline = baselineData.baseline;
  const requirements = baselineData.requirements || [];
  return `
    <section class="panel stack">
      <div class="row between">
        <div><div class="eyebrow">人工确认的项目事实</div><h2>共识基线 ${baseline?.version || ""}</h2></div>
        <select id="versionSelect">
          <option value="">对比历史基线</option>
          ${(baselineData.versions || []).map((v) => `<option value="${esc(v.version)}">${esc(v.version)} · ${esc(v.created_at)}</option>`).join("")}
        </select>
      </div>
      ${
        requirements.length
          ? `<table class="table"><thead><tr><th>维度</th><th>标题</th><th>状态</th><th>事实/建议</th><th>说明</th></tr></thead><tbody>
            ${requirements
              .map(
                (r) => `<tr>
                  <td>${esc(dimensionLabels[r.category] || r.category)}</td>
                  <td>${esc(r.title)}</td>
                  <td>${tag(r.status)}</td>
                  <td>${r.is_ai_inference ? tag("ai", { ai: "AI 推断" }) : tag("confirmed", { confirmed: "沟通事实" })}</td>
                  <td>${esc(r.description)}</td>
                </tr>`
              )
              .join("")}
          </tbody></table>`
          : '<div class="empty">尚无共识基线。只有经过人工评审确认的需求事实才会进入版本基线。</div>'
      }
      <div id="versionPreview"></div>
    </section>
  `;
}

function renderProjectMemory(data) {
  if (!data) return "";
  if (memoryUiState.projectId !== data.project?.id) {
    memoryUiState.projectId = data.project?.id;
    memoryUiState.view = "graph";
    memoryUiState.graphMode = "relations";
    memoryUiState.focusRequirementId = "";
    memoryUiState.focusNodeId = "";
    memoryUiState.focusEdgeId = "";
    memoryUiState.factGroup = "requirements";
    memoryUiState.evidenceMeeting = "all";
    memoryUiState.evidenceQuery = "";
  }
  return `<div id="memoryRoot">${renderMemoryRoot(data)}</div>`;
}

function renderMemoryRoot(data) {
  const facts = data.facts || {};
  const semantic = data.semantic || {};
  const graph = data.graph || {};
  const business = graph.business_view || {};
  return `
    <section class="memory-command-bar">
      <div>
        <div class="eyebrow">REQSYNC DEMAND MEMORY</div>
        <h2>双库一图 · 需求知识工作区</h2>
        <p>事实有版本，关系有影响，结论有证据。</p>
      </div>
      <div class="memory-trust-state"><span></span><strong>正式关系投影</strong><small>仅使用人工确认基线</small></div>
    </section>
    <section class="memory-asset-strip" aria-label="需求记忆数据状态">
      <div><span>业务事实库</span><strong>${esc(facts.requirements || 0)} 项正式需求</strong><small>${esc(facts.latest_baseline || "未形成基线")}</small></div>
      <div><span>语义证据库</span><strong>${esc(semantic.linked_chunks || 0)} / ${esc(semantic.chunks || 0)} 条可追溯</strong><small>证据覆盖率 ${esc(business.evidence_coverage || 0)}%</small></div>
      <div><span>关系与影响图谱</span><strong>${esc(business.relationship_count || 0)} 条业务关系</strong><small>${esc(business.changed_requirement_count || 0)} 项变化 · ${esc(business.unresolved_impact_count || 0)} 项未决影响</small></div>
    </section>
    <nav class="memory-view-tabs" aria-label="双库一图视图">
      ${[
        ["graph", "关系与影响"],
        ["facts", "业务事实库"],
        ["evidence", "语义证据库"],
      ]
        .map(([key, label]) => `<button type="button" class="${memoryUiState.view === key ? "active" : ""}" data-memory-view="${key}">${label}</button>`)
        .join("")}
    </nav>
    <div class="memory-workspace">${renderMemoryWorkspace(data)}</div>
  `;
}

function renderMemoryWorkspace(data) {
  if (memoryUiState.view === "facts") return renderBusinessFacts(data);
  if (memoryUiState.view === "evidence") return renderSemanticEvidence(data);
  return renderTemporalGraph(data);
}

function memoryVersions(data) {
  return Array.from(
    new Set((data.graph?.timeline || []).flatMap((item) => (item.versions || []).map((version) => version.version)))
  ).sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)));
}

function memoryFocusTimeline(data) {
  const timeline = data.graph?.timeline || [];
  const selected = timeline.find((item) => String(item.requirement_id) === String(memoryUiState.focusRequirementId));
  if (selected) return selected;
  const priority = ["conflict", "modified", "resolved", "confirmed", "introduced", "carried_forward"];
  for (const relation of priority) {
    const match = timeline.find((item) => (item.versions || []).some((version) => version.relation_from_previous === relation));
    if (match) return match;
  }
  return timeline[0] || null;
}

function renderTemporalGraph(data) {
  const graph = data.graph || {};
  const business = graph.business_view || {};
  const requirements = (business.nodes || []).filter((node) => node.node_type === "requirement");
  const latest = business.latest_version || "当前基线";
  const previous = business.previous_version || "上一版";
  return `
    <section class="memory-view-head">
      <div><div class="eyebrow">REQUIREMENT RELATION & IMPACT GRAPH</div><h2>需求关系与影响图谱</h2><p>看清一项需求依赖什么、受什么约束、变更会影响谁。</p></div>
      <button type="button" class="btn ghost compact" data-memory-schema="graph">查看图模型</button>
    </section>
    <section class="graph-value-band">
      <div><span>关键发现</span><strong>${esc(business.key_insight || "确认需求基线后，系统将生成可追溯关系网络。")}</strong></div>
      <dl><div><dt>业务关系</dt><dd>${esc(business.relationship_count || 0)}</dd></div><div><dt>跨版变化</dt><dd>${esc(business.changed_requirement_count || 0)}</dd></div><div><dt>未决影响</dt><dd>${esc(business.unresolved_impact_count || 0)}</dd></div><div><dt>证据覆盖</dt><dd>${esc(business.evidence_coverage || 0)}%</dd></div></dl>
    </section>
    <section class="memory-graph-stage">
      <div class="memory-graph-toolbar">
        <div class="memory-segmented" aria-label="图谱模式">
          ${[
            ["relations", "当前关系"],
            ["impact", `变更影响 ${previous} → ${latest}`],
            ["lineage", "证据血缘"],
          ]
            .map(([key, label]) => `<button type="button" class="${memoryUiState.graphMode === key ? "active" : ""}" data-graph-mode="${key}">${label}</button>`)
            .join("")}
        </div>
        <div class="memory-graph-toolbar-actions">
          <select data-graph-focus aria-label="聚焦需求实体"><option value="">全部核心关系</option>${requirements.map((node) => `<option value="${esc(node.id)}" ${String(memoryUiState.focusNodeId) === String(node.id) ? "selected" : ""}>${esc(node.label)}</option>`).join("")}</select>
          <div class="memory-graph-tools" aria-label="图谱缩放">
            <button type="button" title="放大" aria-label="放大图谱" data-graph-tool="zoom-in">+</button>
            <button type="button" title="缩小" aria-label="缩小图谱" data-graph-tool="zoom-out">−</button>
            <button type="button" title="适应画布" aria-label="适应画布" data-graph-tool="fit">⌗</button>
          </div>
        </div>
      </div>
      <div class="memory-graph-layout full">
        <div class="memory-graph-canvas-wrap">
          <div class="graph-mode-context"><strong>${memoryUiState.graphMode === "relations" ? `${latest} 当前业务关系` : memoryUiState.graphMode === "impact" ? `${previous} → ${latest} 变化及上下游` : "选中实体的事实与证据血缘"}</strong><span>${memoryUiState.graphMode === "lineage" ? "会议和基线仅在追溯时展开" : "点击实体或关系，在右侧查看事实、版本和原文证据"}</span></div>
          <div id="memoryGraphCanvas" class="memory-graph-canvas" role="img" aria-label="可交互需求关系与影响图谱"></div>
          <div class="memory-graph-hint">点击实体查看上下游 · 点击关系查看依据 · 拖动画布探索</div>
        </div>
      </div>
      <div class="memory-graph-footer">
        ${memoryUiState.graphMode === "lineage"
          ? '<div class="memory-graph-legend"><span><i class="capability"></i>稳定需求</span><span><i class="change"></i>历史版本</span><span><i class="baseline"></i>确认基线</span><span><i class="meeting"></i>沟通轮次</span><span><i class="evidence"></i>原文证据</span></div>'
          : '<div class="memory-graph-legend"><span><i class="objective"></i>目标</span><span><i class="capability"></i>功能</span><span><i class="data"></i>数据</span><span><i class="rule"></i>规则与合规</span><span><i class="governance"></i>风险与行动</span></div>'}
        <span>${esc(latest)} · 关系由人工确认事实结构化推导 · 底层 ${esc(graph.node_count || 0)} 节点 / ${esc(graph.edge_count || 0)} 关系可追溯</span>
      </div>
    </section>
  `;
}

function renderGraphEntityNavigator(data, focus) {
  const timeline = data.graph?.timeline || [];
  return `<aside class="memory-graph-navigator"><div><span>需求实体</span><small>${esc(timeline.length)} 项</small></div><div class="graph-entity-list">${timeline
    .map((item) => {
      const current = (item.versions || []).at(-1) || {};
      const relation = current.relation_from_previous || "introduced";
      return `<button type="button" class="${String(item.requirement_id) === String(focus?.requirement_id) ? "active" : ""}" data-graph-requirement="${esc(item.requirement_id)}"><span>REQ-${esc(String(item.requirement_id).padStart(3, "0"))} · ${esc(dimensionLabels[item.category] || item.category || "需求")}</span><strong>${esc(item.title)}</strong><small><i class="${esc(relation)}"></i>${esc(memoryRelationLabels[relation] || relation)} · ${esc((item.versions || []).length)} 个版本</small></button>`;
    })
    .join("") || '<div class="empty compact-empty">尚无已确认需求实体。</div>'}</div></aside>`;
}

function renderGraphFocusStrip(focus) {
  if (!focus) return "";
  const current = (focus.versions || []).at(-1) || {};
  const relation = current.relation_from_previous || "introduced";
  return `<div class="graph-focus-strip"><div><span>当前实体</span><strong>${esc(focus.title)}</strong></div><span class="memory-relation ${esc(relation)}"><i></i>${esc(memoryRelationLabels[relation] || relation)}</span><small>蓝色边表示跨版本演进关系</small>${current.node_id ? `<button type="button" class="text-action" data-focus-node="${esc(current.node_id)}">查看实体详情</button>` : ""}</div>`;
}

function renderBusinessFacts(data) {
  const facts = data.facts || {};
  const records = facts.records || {};
  const counts = facts.entity_counts || {};
  return `
    <section class="memory-view-head">
      <div><div class="eyebrow">SOURCE OF TRUTH</div><h2>业务事实库</h2><p>保存当前需求、历史版本、确认基线与推进事项，作为项目正式事实来源。</p></div>
      <button type="button" class="btn ghost compact" data-memory-schema="facts">查看数据模型</button>
    </section>
    <section class="memory-record-surface">
      <div class="memory-record-metrics">
        <div><strong>${esc(counts.requirements || 0)}</strong><span>当前需求</span></div><div><strong>${esc(counts.baselines || 0)}</strong><span>确认基线</span></div>
        <div><strong>${esc((counts.decisions || 0) + (counts.risks || 0))}</strong><span>决策与风险</span></div><div><strong>${esc((counts.questions || 0) + (counts.actions || 0))}</strong><span>问题与行动</span></div>
      </div>
      <div class="memory-record-toolbar">
        <div class="memory-segmented">
          ${[
            ["requirements", "当前需求"],
            ["versions", "需求版本"],
            ["baselines", "共识基线"],
            ["governance", "治理事项"],
          ]
            .map(([key, label]) => `<button type="button" class="${memoryUiState.factGroup === key ? "active" : ""}" data-fact-group="${key}">${label}</button>`)
            .join("")}
        </div>
        <span class="memory-source-note">数据来源：人工确认结果</span>
      </div>
      ${renderFactTable(data, records)}
    </section>
  `;
}

function renderFactTable(data, records) {
  if (memoryUiState.factGroup === "versions") {
    const rows = (data.graph?.timeline || []).flatMap((item) => (item.versions || []).map((version) => ({ ...version, requirement_id: item.requirement_id })));
    return `<div class="memory-table-wrap"><table class="memory-table"><thead><tr><th>版本记录</th><th>需求内容</th><th>变化</th><th>来源</th><th></th></tr></thead><tbody>${rows
      .map((row) => `<tr><td><strong>${esc(row.version)}</strong><small>REQ-${esc(String(row.requirement_id).padStart(3, "0"))}</small></td><td><strong>${esc(row.title)}</strong><p>${esc(row.description)}</p></td><td><span class="memory-relation ${esc(row.relation_from_previous)}"><i></i>${esc(memoryRelationLabels[row.relation_from_previous] || row.relation_from_previous)}</span></td><td>第 ${esc(row.source_meeting_no || "-")} 轮<small>${esc(row.evidence_count || 0)} 条证据</small></td><td><button type="button" class="text-action" data-locate-requirement="${esc(row.requirement_id)}">定位图谱</button></td></tr>`)
      .join("") || '<tr><td colspan="5"><div class="empty">尚无需求版本。</div></td></tr>'}</tbody></table></div>`;
  }
  if (memoryUiState.factGroup === "baselines") {
    return `<div class="memory-table-wrap"><table class="memory-table"><thead><tr><th>基线</th><th>确认摘要</th><th>纳入资产</th><th>来源</th></tr></thead><tbody>${(records.baselines || [])
      .map((row) => `<tr><td><strong>${esc(row.version)}</strong><small>${esc(row.created_at || "")}</small></td><td><p>${esc(row.summary || "未填写摘要")}</p></td><td>${esc(row.requirement_count)} 项需求<small>${esc(row.change_count)} 项变更 · ${esc(row.risk_count)} 项风险</small></td><td>第 ${esc(row.meeting_no || "-")} 轮<small>${esc(row.meeting_title || "")}</small></td></tr>`)
      .join("") || '<tr><td colspan="4"><div class="empty">尚无确认基线。</div></td></tr>'}</tbody></table></div>`;
  }
  if (memoryUiState.factGroup === "governance") return renderGovernanceFactTable(records);
  return `<div class="memory-table-wrap"><table class="memory-table"><thead><tr><th>需求身份</th><th>当前事实</th><th>状态</th><th>关系与证据</th><th></th></tr></thead><tbody>${(records.requirements || [])
    .map((row) => `<tr><td><strong>REQ-${esc(String(row.id).padStart(3, "0"))}</strong><small>${esc(dimensionLabels[row.category] || row.category)}</small></td><td><strong>${esc(row.title)}</strong><p>${esc(row.description)}</p></td><td>${tag(row.status)}<small>${esc(row.current_version || "-")}</small></td><td>${esc(row.relation_count || 0)} 条业务关系<small>${esc(row.evidence_count || 0)} 条原文证据</small></td><td><button type="button" class="text-action" data-locate-requirement="${esc(row.id)}">查看关系</button></td></tr>`)
    .join("") || '<tr><td colspan="5"><div class="empty">尚无已确认需求。</div></td></tr>'}</tbody></table></div>`;
}

function renderGovernanceFactTable(records) {
  const rows = [
    ...(records.decisions || []).map((item) => ({ type: "决策", title: item.title, detail: item.content, state: "已确认", evidence: item.evidence || [] })),
    ...(records.risks || []).map((item) => ({ type: "风险", title: item.title, detail: item.description, state: item.severity || "待关注", evidence: item.evidence || [] })),
    ...(records.questions || []).map((item) => ({ type: "待决策", title: item.question, detail: item.reason, state: item.status, source: item.source_meeting_no, evidence: item.evidence || [] })),
    ...(records.actions || []).map((item) => ({ type: "行动", title: item.content, detail: item.deliverable, state: item.status, source: item.source_meeting_no, owner: item.owner, evidence: item.evidence || [] })),
  ];
  return `<div class="memory-table-wrap"><table class="memory-table"><thead><tr><th>类型</th><th>治理内容</th><th>状态 / 责任</th><th>证据</th></tr></thead><tbody>${rows
    .map((row, index) => `<tr><td><span class="governance-type ${esc(row.type)}">${esc(row.type)}</span></td><td><strong>${esc(row.title || "-")}</strong><p>${esc(row.detail || "")}</p></td><td>${esc(row.state || "-")}<small>${esc(row.owner || (row.source ? `第 ${row.source} 轮` : "最新基线"))}</small></td><td><button type="button" class="text-action" data-governance-evidence="${index}">${esc(row.evidence.length)} 条</button><script type="application/json">${jsonForScript(row.evidence)}</script></td></tr>`)
    .join("") || '<tr><td colspan="4"><div class="empty">尚无治理事项。</div></td></tr>'}</tbody></table></div>`;
}

function renderSemanticEvidence(data) {
  const semantic = data.semantic || {};
  const records = semantic.records || [];
  const meetings = Array.from(new Map(records.map((item) => [item.meeting_no, item.meeting_title])).entries()).sort((a, b) => a[0] - b[0]);
  const filtered = records.filter((item) => memoryUiState.evidenceMeeting === "all" || String(item.meeting_no) === String(memoryUiState.evidenceMeeting));
  return `
    <section class="memory-view-head">
      <div><div class="eyebrow">EVIDENCE MEMORY</div><h2>语义证据库</h2><p>每段沟通原文都有稳定地址、说话人和上下文，可被事实与图谱关系引用。</p></div>
      <button type="button" class="btn ghost compact" data-memory-schema="evidence">查看数据模型</button>
    </section>
    <section class="memory-record-surface">
      <div class="memory-record-metrics evidence-metrics">
        <div><strong>${esc(semantic.chunks || 0)}</strong><span>证据切片</span></div><div><strong>${esc(semantic.meetings || 0)}</strong><span>沟通轮次</span></div>
        <div><strong>${esc(semantic.linked_chunks || 0)}</strong><span>已关联图谱</span></div><div><strong>未启用</strong><span>向量索引</span></div>
      </div>
      <div class="memory-record-toolbar evidence-toolbar">
        <select data-evidence-meeting aria-label="按沟通轮次筛选"><option value="all">全部沟通轮次</option>${meetings.map(([no, title]) => `<option value="${esc(no)}" ${String(memoryUiState.evidenceMeeting) === String(no) ? "selected" : ""}>第 ${esc(no)} 轮 · ${esc(title)}</option>`).join("")}</select>
        <input type="search" data-evidence-query value="${esc(memoryUiState.evidenceQuery)}" placeholder="搜索说话人或原文" aria-label="搜索证据" />
        <span class="memory-source-note"><b data-evidence-visible-count>${esc(filtered.length)}</b> 条可见</span>
      </div>
      <div class="memory-table-wrap"><table class="memory-table evidence-table"><thead><tr><th>证据地址</th><th>说话人</th><th>沟通原文</th><th>事实引用</th><th></th></tr></thead><tbody>${filtered
        .map((row) => `<tr data-evidence-row data-search="${esc(`${row.speaker} ${row.content}`.toLowerCase())}"><td><strong>R${esc(row.meeting_no)} · P${esc(row.paragraph_no)}</strong><small>${esc(row.timestamp || "")}</small></td><td><strong>${esc(row.speaker || "未标注")}</strong><small>${esc(row.meeting_title)}</small></td><td><p>${esc(row.content)}</p></td><td><span class="evidence-link-state ${row.linked_to_graph ? "linked" : ""}">${row.relationship_reference_count ? `支持 ${esc(row.relationship_reference_count)} 条业务关系` : row.linked_to_graph ? "已关联正式事实" : "尚未引用"}</span></td><td><div class="table-actions"><button type="button" class="text-action" data-evidence-detail="${esc(row.id)}">查看上下文</button><button type="button" class="text-action" data-locate-evidence="${esc(row.id)}">${row.relationship_reference_count ? "查看关系" : "查看血缘"}</button></div></td></tr>`)
        .join("") || '<tr><td colspan="5"><div class="empty">尚未导入沟通证据。</div></td></tr>'}</tbody></table></div>
      <div class="memory-index-note"><span>当前已完成稳定切片、内容哈希和图谱引用。</span><span>向量检索尚未启用，界面不把关键词检索包装成语义检索。</span></div>
    </section>
  `;
}

function refreshMemoryRoot(data) {
  if (memoryGraph) {
    memoryGraph.destroy();
    memoryGraph = null;
  }
  if (memoryGraphResizeObserver) {
    memoryGraphResizeObserver.disconnect();
    memoryGraphResizeObserver = null;
  }
  const root = document.querySelector("#memoryRoot");
  if (!root) return;
  root.innerHTML = renderMemoryRoot(data);
  bindMemoryEvidence(data);
}

function bindMemoryEvidence(data) {
  if (!data) return;
  document.querySelectorAll("[data-memory-view]").forEach((button) => {
    button.onclick = () => {
      memoryUiState.view = button.dataset.memoryView;
      refreshMemoryRoot(data);
    };
  });
  document.querySelectorAll("[data-graph-mode]").forEach((button) => {
    button.onclick = () => {
      memoryUiState.graphMode = button.dataset.graphMode;
      memoryUiState.focusEdgeId = "";
      refreshMemoryRoot(data);
    };
  });
  const graphFocus = document.querySelector("[data-graph-focus]");
  if (graphFocus) graphFocus.onchange = () => {
    memoryUiState.focusNodeId = graphFocus.value;
    memoryUiState.focusEdgeId = "";
    refreshMemoryRoot(data);
  };
  document.querySelectorAll("[data-graph-requirement]").forEach((button) => {
    button.onclick = () => {
      memoryUiState.focusRequirementId = button.dataset.graphRequirement;
      memoryUiState.focusNodeId = "";
      refreshMemoryRoot(data);
    };
  });
  document.querySelectorAll("[data-fact-group]").forEach((button) => {
    button.onclick = () => {
      memoryUiState.factGroup = button.dataset.factGroup;
      refreshMemoryRoot(data);
    };
  });
  document.querySelectorAll("[data-locate-requirement]").forEach((button) => {
    button.onclick = () => {
      const stableNode = (data.graph?.nodes || []).find(
        (node) => node.node_type === "requirement" && String(node.source_id) === String(button.dataset.locateRequirement)
      );
      memoryUiState.view = "graph";
      memoryUiState.graphMode = "relations";
      memoryUiState.focusRequirementId = button.dataset.locateRequirement;
      memoryUiState.focusNodeId = stableNode ? String(stableNode.id) : "";
      memoryUiState.focusEdgeId = "";
      refreshMemoryRoot(data);
    };
  });
  document.querySelectorAll("[data-governance-evidence]").forEach((button) => {
    button.onclick = () => showEvidence(JSON.parse(button.nextElementSibling?.textContent || "[]"));
  });
  const meetingFilter = document.querySelector("[data-evidence-meeting]");
  if (meetingFilter) meetingFilter.onchange = () => {
    memoryUiState.evidenceMeeting = meetingFilter.value;
    refreshMemoryRoot(data);
  };
  const evidenceQuery = document.querySelector("[data-evidence-query]");
  if (evidenceQuery) evidenceQuery.oninput = () => {
    memoryUiState.evidenceQuery = evidenceQuery.value;
    const query = evidenceQuery.value.trim().toLowerCase();
    let visible = 0;
    document.querySelectorAll("[data-evidence-row]").forEach((row) => {
      row.hidden = query && !row.dataset.search.includes(query);
      if (!row.hidden) visible += 1;
    });
    const count = document.querySelector("[data-evidence-visible-count]");
    if (count) count.textContent = visible;
  };
  document.querySelectorAll("[data-evidence-detail]").forEach((button) => {
    button.onclick = () => showMemoryEvidence(data, button.dataset.evidenceDetail);
  });
  document.querySelectorAll("[data-locate-evidence]").forEach((button) => {
    button.onclick = () => {
      const chunk = (data.semantic?.records || []).find((item) => String(item.id) === String(button.dataset.locateEvidence));
      const reference = chunk?.relationship_references?.[0];
      const node = (data.graph?.nodes || []).find((item) => item.node_type === "evidence" && String(item.source_id) === String(button.dataset.locateEvidence));
      memoryUiState.view = "graph";
      memoryUiState.graphMode = reference ? "relations" : "lineage";
      memoryUiState.focusNodeId = reference ? String(reference.target_node_id) : node ? String(node.id) : "";
      memoryUiState.focusEdgeId = reference ? String(reference.edge_id) : "";
      refreshMemoryRoot(data);
    };
  });
  document.querySelectorAll("[data-memory-schema]").forEach((button) => {
    button.onclick = () => showMemorySchema(button.dataset.memorySchema);
  });
  if (memoryUiState.view === "graph") initMemoryGraph(data);
}

function shortGraphLabel(value, limit = 28) {
  const text = String(value || "").replace(/\s+/g, " ").trim();
  return text.length > limit ? `${text.slice(0, limit - 1)}…` : text;
}

function wrappedGraphLabel(value, limit = 34, lineLength = 15) {
  const text = shortGraphLabel(value, limit);
  if (text.length <= lineLength) return text;
  const lines = [];
  for (let index = 0; index < text.length; index += lineLength) lines.push(text.slice(index, index + lineLength));
  return lines.join("\n");
}

function graphEntityKind(node) {
  if (["decision", "risk", "question", "action"].includes(node.node_type)) return "governance";
  const category = node.properties?.category || "";
  if (category === "business_goal") return "objective";
  if (["user_roles", "business_process", "scope_boundary"].includes(category)) return "role";
  if (category === "functional_requirement") return "capability";
  if (["data_requirement", "system_interface"].includes(category)) return "data";
  if (["business_rule", "security_audit", "non_functional", "compliance_risk", "acceptance_criteria"].includes(category)) return "rule";
  return node.node_type === "evidence" ? "evidence" : node.node_type;
}

function businessGraphPositions(nodes) {
  const positions = new Map();
  const groups = { objective: [], role: [], capability: [], data: [], rule: [], governance: [] };
  nodes.forEach((node) => (groups[graphEntityKind(node)] || groups.governance).push(node));
  if (window.innerWidth < 700) {
    let y = 70;
    ["objective", "role", "capability", "data", "rule", "governance"].forEach((kind) => {
      groups[kind].forEach((node) => {
        positions.set(Number(node.id), { x: 180, y });
        y += 96;
      });
      if (groups[kind].length) y += 20;
    });
    return positions;
  }
  const lanes = {
    objective: { x: 520, y: 70, dx: 230, dy: 90, columns: 2 },
    role: { x: 120, y: 205, dx: 0, dy: 112, columns: 1 },
    capability: { x: 500, y: 220, dx: 0, dy: 120, columns: 1 },
    data: { x: 285, y: 455, dx: 190, dy: 108, columns: 2 },
    rule: { x: 670, y: 455, dx: 190, dy: 108, columns: 2 },
    governance: { x: 980, y: 195, dx: 0, dy: 104, columns: 1 },
  };
  Object.entries(groups).forEach(([kind, items]) => {
    const lane = lanes[kind];
    items.forEach((node, index) => {
      const column = index % lane.columns;
      const row = Math.floor(index / lane.columns);
      positions.set(Number(node.id), { x: lane.x + column * lane.dx, y: lane.y + row * lane.dy });
    });
  });
  return positions;
}

function lineageGraphPositions(nodes, edges, focusId) {
  const positions = new Map();
  const nodeById = new Map(nodes.map((node) => [Number(node.id), node]));
  const versionEdges = edges.filter((edge) => edge.relation_type === "has_version" && Number(edge.source_node_id) === Number(focusId));
  const versionNodes = versionEdges
    .map((edge) => nodeById.get(Number(edge.target_node_id)))
    .filter(Boolean)
    .sort((a, b) => String(a.baseline_version || "").localeCompare(String(b.baseline_version || ""), "zh-CN", { numeric: true }));
  if (window.innerWidth < 700) {
    positions.set(Number(focusId), { x: 180, y: 70 });
    let blockY = 190;
    versionNodes.forEach((versionNode) => {
      const versionId = Number(versionNode.id);
      positions.set(versionId, { x: 180, y: blockY });
      const baselineEdge = edges.find((edge) => edge.relation_type === "included_in" && Number(edge.source_node_id) === versionId);
      if (baselineEdge) {
        const baselineId = Number(baselineEdge.target_node_id);
        positions.set(baselineId, { x: 180, y: blockY + 82 });
        const meetingEdge = edges.find((edge) => edge.relation_type === "produced_baseline" && Number(edge.target_node_id) === baselineId);
        if (meetingEdge) positions.set(Number(meetingEdge.source_node_id), { x: 180, y: blockY + 164 });
      }
      edges
        .filter((edge) => edge.relation_type === "supported_by" && Number(edge.source_node_id) === versionId)
        .forEach((edge, index) => positions.set(Number(edge.target_node_id), { x: 180, y: blockY + 258 + index * 78 }));
      blockY += 480;
    });
    return positions;
  }
  const laneXs = versionNodes.length === 1
    ? [540]
    : versionNodes.map((_, index) => 310 + index * Math.min(470, 940 / Math.max(1, versionNodes.length - 1)));
  const focusX = laneXs.length ? (laneXs[0] + laneXs[laneXs.length - 1]) / 2 : 540;
  positions.set(Number(focusId), { x: focusX, y: 68 });
  versionNodes.forEach((versionNode, versionIndex) => {
    const versionId = Number(versionNode.id);
    const laneX = laneXs[versionIndex];
    positions.set(versionId, { x: laneX, y: 205 });
    const baselineEdge = edges.find((edge) => edge.relation_type === "included_in" && Number(edge.source_node_id) === versionId);
    if (baselineEdge) {
      const baselineId = Number(baselineEdge.target_node_id);
      positions.set(baselineId, { x: laneX - 118, y: 350 });
      const meetingEdge = edges.find((edge) => edge.relation_type === "produced_baseline" && Number(edge.target_node_id) === baselineId);
      if (meetingEdge) positions.set(Number(meetingEdge.source_node_id), { x: laneX - 118, y: 505 });
    }
    edges
      .filter((edge) => edge.relation_type === "supported_by" && Number(edge.source_node_id) === versionId)
      .forEach((edge, index) => positions.set(Number(edge.target_node_id), { x: laneX + 150, y: 340 + index * 104 }));
  });
  nodes.forEach((node, index) => {
    if (!positions.has(Number(node.id))) positions.set(Number(node.id), { x: focusX, y: 590 + index * 70 });
  });
  return positions;
}

function buildMemoryGraphModel(data) {
  const graph = data.graph || {};
  const allNodes = graph.nodes || [];
  const allEdges = graph.edges || [];
  const business = graph.business_view || {};
  let nodes = business.nodes || [];
  let selectedEdges = business.edges || [];
  let positions = businessGraphPositions(nodes);
  let layout = { name: "preset", fit: true, padding: 54 };
  const focusNodeIds = new Set();
  const focusEdgeIds = new Set();

  if (memoryUiState.graphMode === "lineage") {
    const evolutionTypes = new Set(["introduced", "modified", "confirmed", "resolved", "carried_forward", "conflict", "rejected"]);
    const fallback = (business.nodes || []).find((node) => graphEntityKind(node) === "capability")
      || (business.nodes || []).find((node) => node.node_type === "requirement");
    const focusId = Number(memoryUiState.focusNodeId || fallback?.id || 0);
    const versionEdges = allEdges.filter((edge) => edge.relation_type === "has_version" && Number(edge.source_node_id) === focusId);
    const versionIds = new Set(versionEdges.map((edge) => Number(edge.target_node_id)));
    const baselineEdges = allEdges.filter((edge) => edge.relation_type === "included_in" && versionIds.has(Number(edge.source_node_id)));
    const baselineIds = new Set(baselineEdges.map((edge) => Number(edge.target_node_id)));
    const meetingEdges = allEdges.filter((edge) => edge.relation_type === "produced_baseline" && baselineIds.has(Number(edge.target_node_id)));
    const evidenceEdges = [];
    versionIds.forEach((versionId) => {
      evidenceEdges.push(...allEdges.filter((edge) => edge.relation_type === "supported_by" && Number(edge.source_node_id) === versionId).slice(0, 3));
    });
    const evolutionEdges = allEdges.filter(
      (edge) => evolutionTypes.has(edge.relation_type) && versionIds.has(Number(edge.source_node_id)) && versionIds.has(Number(edge.target_node_id))
    );
    selectedEdges = [...versionEdges, ...baselineEdges, ...meetingEdges, ...evidenceEdges, ...evolutionEdges]
      .filter((edge, index, items) => items.findIndex((candidate) => Number(candidate.id) === Number(edge.id)) === index);
    const selectedNodeIds = new Set(focusId ? [focusId] : []);
    selectedEdges.forEach((edge) => {
      selectedNodeIds.add(Number(edge.source_node_id));
      selectedNodeIds.add(Number(edge.target_node_id));
    });
    nodes = allNodes.filter((node) => selectedNodeIds.has(Number(node.id)));
    positions = lineageGraphPositions(nodes, selectedEdges, focusId);
    layout = { name: "preset", fit: true, padding: 46 };
  } else {
    const changedNodeIds = new Set(
      nodes
        .filter((node) => node.node_type === "requirement" && !["carried_forward", "unchanged"].includes(node.properties?.relation_from_previous))
        .map((node) => Number(node.id))
    );
    if (memoryUiState.graphMode === "impact") {
      changedNodeIds.forEach((id) => focusNodeIds.add(id));
      selectedEdges.forEach((edge) => {
        if (changedNodeIds.has(Number(edge.source_node_id)) || changedNodeIds.has(Number(edge.target_node_id))) {
          focusEdgeIds.add(Number(edge.id));
          focusNodeIds.add(Number(edge.source_node_id));
          focusNodeIds.add(Number(edge.target_node_id));
        }
      });
    }
    if (memoryUiState.focusNodeId) {
      const focusId = Number(memoryUiState.focusNodeId);
      focusNodeIds.clear();
      focusEdgeIds.clear();
      focusNodeIds.add(focusId);
      selectedEdges.forEach((edge) => {
        if (Number(edge.source_node_id) === focusId || Number(edge.target_node_id) === focusId) {
          focusEdgeIds.add(Number(edge.id));
          focusNodeIds.add(Number(edge.source_node_id));
          focusNodeIds.add(Number(edge.target_node_id));
        }
      });
    }
    if (memoryUiState.focusEdgeId) {
      const edge = selectedEdges.find((item) => String(item.id) === String(memoryUiState.focusEdgeId));
      if (edge) {
        focusNodeIds.clear();
        focusEdgeIds.clear();
        focusEdgeIds.add(Number(edge.id));
        focusNodeIds.add(Number(edge.source_node_id));
        focusNodeIds.add(Number(edge.target_node_id));
      }
    }
  }

  const hasFocus = focusNodeIds.size > 0;
  const nodeElements = nodes.map((node) => {
    const changeType = node.properties?.relation_from_previous || "";
    const displayLabel = node.node_type === "requirement_version" && node.baseline_version ? `${node.baseline_version} · ${node.label}` : node.label;
    const classes = [
      focusNodeIds.has(Number(node.id)) ? "is-focus" : "",
      hasFocus && !focusNodeIds.has(Number(node.id)) ? "is-muted" : "",
      changeType ? `change-${changeType}` : "",
      node.status ? `status-${node.status}` : "",
    ].filter(Boolean).join(" ");
    return {
      data: {
        id: `n${node.id}`,
        originalId: Number(node.id),
        label: wrappedGraphLabel(displayLabel, memoryUiState.graphMode === "lineage" ? 32 : 38, memoryUiState.graphMode === "lineage" ? 14 : 16),
        nodeType: node.node_type,
        entityKind: graphEntityKind(node),
        category: node.properties?.category || "",
        status: node.status,
        version: node.baseline_version || node.properties?.current_version || "",
        changeType,
      },
      ...(positions.get(Number(node.id)) ? { position: positions.get(Number(node.id)) } : {}),
      classes,
    };
  });
  const edgeElements = selectedEdges.map((edge) => ({
    data: {
      id: `e${edge.id}`,
      originalId: Number(edge.id),
      source: `n${edge.source_node_id}`,
      target: `n${edge.target_node_id}`,
      label: edge.label || memoryRelationLabels[edge.relation_type] || edge.relation_type,
      relationType: edge.relation_type,
      edgeStatus: edge.status,
    },
    classes: `${focusEdgeIds.has(Number(edge.id)) ? "is-focus" : ""} ${hasFocus && !focusEdgeIds.has(Number(edge.id)) ? "is-muted" : ""}`,
  }));
  return { elements: [...nodeElements, ...edgeElements], layout };
}

function initMemoryGraph(data) {
  const container = document.querySelector("#memoryGraphCanvas");
  if (!container) return;
  if (!window.cytoscape) {
    container.innerHTML = '<div class="empty">图谱组件未加载，请刷新页面。</div>';
    return;
  }
  const model = buildMemoryGraphModel(data);
  if (!model.elements.length) {
    container.innerHTML = '<div class="empty graph-empty">完成一次人工确认后，这里将生成需求关系与证据血缘。</div>';
    return;
  }
  memoryGraph = window.cytoscape({
    container,
    elements: model.elements,
    layout: model.layout,
    minZoom: 0.22,
    maxZoom: 2.2,
    wheelSensitivity: 0.18,
    style: [
      { selector: "node", style: { width: 200, height: 58, shape: "round-rectangle", "background-color": "#ffffff", "border-width": 1.6, "border-color": "#8ea0b6", label: "data(label)", color: "#183153", "font-size": 12, "font-weight": 750, "text-wrap": "wrap", "text-max-width": 174, "text-valign": "center", "text-halign": "center", padding: 8, "overlay-opacity": 0 } },
      { selector: "node[nodeType = 'meeting']", style: { width: 170, height: 54, "background-color": "#eef1f5", "border-color": "#a8b2c1", color: "#425066" } },
      { selector: "node[nodeType = 'baseline']", style: { width: 176, height: 54, "background-color": "#17233c", "border-color": "#17233c", color: "#ffffff", "font-size": 12 } },
      { selector: "node[nodeType = 'requirement']", style: { width: 220, height: 66, "font-size": 12 } },
      { selector: "node[nodeType = 'requirement_version']", style: { height: 62 } },
      { selector: "node[nodeType = 'evidence']", style: { width: 176, height: 72, "background-color": "#def3ef", "border-color": "#3d9d8f", color: "#174d47" } },
      { selector: "node[nodeType = 'risk']", style: { width: 86, height: 86, shape: "diamond", "background-color": "#fff0f0", "border-color": "#c65252", color: "#7f1d1d", "text-max-width": 74 } },
      { selector: "node[nodeType = 'decision']", style: { width: 150, shape: "round-hexagon", "background-color": "#fff4d8", "border-color": "#c6922e", color: "#6d4b08" } },
      { selector: "node[nodeType = 'question']", style: { width: 158, "background-color": "#fff7e8", "border-color": "#d19a42", color: "#6f4b12" } },
      { selector: "node[nodeType = 'action']", style: { width: 158, "background-color": "#e4f4e8", "border-color": "#4b9a63", color: "#215b33" } },
      { selector: "node[nodeType = 'change_event']", style: { width: 170, height: 66, "background-color": "#f2ebff", "border-color": "#8b6cc4", color: "#4c3478" } },
      { selector: "node[nodeType = 'project']", style: { width: 190, height: 58, "background-color": "#15203a", "border-color": "#15203a", color: "#ffffff" } },
      { selector: "node[entityKind = 'objective']", style: { "background-color": "#173f5f", "border-color": "#173f5f", color: "#ffffff" } },
      { selector: "node[entityKind = 'role']", style: { "background-color": "#fff3d6", "border-color": "#c9942e", color: "#61470f" } },
      { selector: "node[entityKind = 'capability']", style: { width: 238, height: 74, "background-color": "#e5efff", "border-width": 2.4, "border-color": "#2563b8", color: "#153f78" } },
      { selector: "node[entityKind = 'data']", style: { "background-color": "#e2f3ed", "border-color": "#2f8d75", color: "#185b4b" } },
      { selector: "node[entityKind = 'rule']", style: { "background-color": "#f1eafa", "border-color": "#8061ad", color: "#4d3473" } },
      { selector: "node[entityKind = 'governance']", style: { width: 184, height: 62, "background-color": "#fff0e8", "border-color": "#c96b3b", color: "#743619" } },
      { selector: "node.status-pending, node.status-proposed, node.status-disputed", style: { "border-style": "dashed", "border-width": 3, "border-color": "#d18928" } },
      { selector: "node.change-modified", style: { "border-width": 3, "border-color": "#7c3aed" } },
      { selector: "node.change-confirmed, node.change-resolved", style: { "border-width": 3, "border-color": "#0f766e" } },
      { selector: "node.change-introduced", style: { "border-width": 3, "border-color": "#2563eb" } },
      { selector: "edge", style: { width: 1.55, "line-color": "#98a8ba", "target-arrow-color": "#98a8ba", "target-arrow-shape": "triangle", "arrow-scale": 0.8, "curve-style": "bezier", label: "data(label)", color: "#526277", "font-size": 10, "font-weight": 750, "text-background-color": "#f9fbfd", "text-background-opacity": 0.96, "text-background-padding": 3, "overlay-opacity": 0 } },
      { selector: "edge[relationType = 'depends_on'], edge[relationType = 'constrained_by'], edge[relationType = 'governed_by']", style: { width: 2.1, "line-color": "#526f98", "target-arrow-color": "#526f98", color: "#314e75" } },
      { selector: "edge[relationType = 'blocks'], edge[relationType = 'threatens']", style: { width: 2.2, "line-color": "#b34d3e", "target-arrow-color": "#b34d3e", color: "#8b3428" } },
      { selector: "edge[relationType = 'advances'], edge[relationType = 'decision_supports']", style: { width: 2.1, "line-color": "#27836f", "target-arrow-color": "#27836f", color: "#1b6656" } },
      { selector: "edge[relationType = 'related_to']", style: { "line-style": "dashed" } },
      { selector: "edge[relationType = 'modified']", style: { width: 2.4, "line-color": "#7c5ac7", "target-arrow-color": "#7c5ac7", color: "#5c3e9a" } },
      { selector: "edge[relationType = 'confirmed']", style: { width: 2.2, "line-color": "#16867a", "target-arrow-color": "#16867a", color: "#11645d" } },
      { selector: "edge[relationType = 'conflict'], edge[relationType = 'rejected']", style: { width: 2.2, "line-color": "#bb4141", "target-arrow-color": "#bb4141", color: "#8b2525" } },
      { selector: ".is-focus", style: { opacity: 1, "border-width": 3, "border-color": "#126ee8", "z-index": 10 } },
      { selector: "edge.is-focus", style: { width: 3, opacity: 1, "line-color": "#126ee8", "target-arrow-color": "#126ee8", "z-index": 9 } },
      { selector: ".is-muted", style: { opacity: 0.3 } },
      { selector: ":selected", style: { "border-width": 4, "border-color": "#0b63ce", "line-color": "#0b63ce", "target-arrow-color": "#0b63ce" } },
    ],
  });
  memoryGraph.on("tap", "node", (event) => {
    const originalId = event.target.data("originalId");
    if (originalId) showGraphNodeDetails(data, originalId);
  });
  memoryGraph.on("tap", "edge", (event) => showGraphEdgeDetails(data, event.target.data("originalId")));
  if (memoryUiState.focusNodeId) {
    const focused = memoryGraph.getElementById(`n${memoryUiState.focusNodeId}`);
    if (focused.length) {
      focused.select();
      if (memoryUiState.graphMode === "lineage") memoryGraph.fit(undefined, 46);
      else memoryGraph.animate({ center: { eles: focused }, zoom: Math.max(memoryGraph.zoom(), 0.75) }, { duration: 260 });
      showGraphNodeDetails(data, memoryUiState.focusNodeId);
    }
  }
  if (memoryUiState.focusEdgeId) {
    const focusedEdge = memoryGraph.getElementById(`e${memoryUiState.focusEdgeId}`);
    if (focusedEdge.length) {
      focusedEdge.select();
      showGraphEdgeDetails(data, memoryUiState.focusEdgeId);
    }
  }
  document.querySelectorAll("[data-graph-tool]").forEach((button) => {
    button.onclick = () => {
      if (!memoryGraph) return;
      if (button.dataset.graphTool === "fit") memoryGraph.fit(undefined, 34);
      if (button.dataset.graphTool === "zoom-in") memoryGraph.zoom({ level: Math.min(2.2, memoryGraph.zoom() * 1.18), renderedPosition: { x: container.clientWidth / 2, y: container.clientHeight / 2 } });
      if (button.dataset.graphTool === "zoom-out") memoryGraph.zoom({ level: Math.max(0.22, memoryGraph.zoom() / 1.18), renderedPosition: { x: container.clientWidth / 2, y: container.clientHeight / 2 } });
    };
  });
  const focusButton = document.querySelector("[data-focus-node]");
  if (focusButton) focusButton.onclick = () => showGraphNodeDetails(data, focusButton.dataset.focusNode);
  memoryGraphResizeObserver = new ResizeObserver(() => memoryGraph?.resize());
  memoryGraphResizeObserver.observe(container);
}

function evidencePayload(chunk) {
  return {
    speaker: chunk.speaker,
    timestamp: chunk.timestamp,
    quote: chunk.content,
    paragraph_no: chunk.paragraph_no,
    context_before: chunk.context_before,
    context_after: chunk.context_after,
  };
}

function showMemoryEvidence(data, evidenceId) {
  const chunk = (data.semantic?.records || []).find((item) => String(item.id) === String(evidenceId));
  if (chunk) showEvidence([evidencePayload(chunk)]);
}

function graphNodeEvidence(data, node) {
  if (!node) return [];
  if (node.node_type === "evidence") {
    const chunk = (data.semantic?.records || []).find((item) => String(item.id) === String(node.source_id));
    return chunk ? [evidencePayload(chunk)] : [];
  }
  const sourceIds = new Set([Number(node.id)]);
  if (node.node_type === "requirement") {
    (data.graph?.edges || []).filter((edge) => edge.relation_type === "has_version" && Number(edge.source_node_id) === Number(node.id)).forEach((edge) => sourceIds.add(Number(edge.target_node_id)));
  }
  const evidenceNodeIds = new Set(
    (data.graph?.edges || [])
      .filter((edge) => edge.relation_type === "supported_by" && sourceIds.has(Number(edge.source_node_id)))
      .map((edge) => Number(edge.target_node_id))
  );
  const chunkIds = (data.graph?.nodes || [])
    .filter((item) => evidenceNodeIds.has(Number(item.id)) && item.node_type === "evidence")
    .map((item) => String(item.source_id));
  const linked = (data.semantic?.records || []).filter((chunk) => chunkIds.includes(String(chunk.id))).map(evidencePayload);
  const embedded = (node.properties?.evidence || []).map((item) => ({ ...item }));
  return [...linked, ...embedded].filter((item, index, items) => items.findIndex((candidate) => candidate.quote === item.quote && candidate.timestamp === item.timestamp) === index);
}

function showGraphNodeDetails(data, nodeId) {
  const node = (data.graph?.nodes || []).find((item) => String(item.id) === String(nodeId));
  if (!node) return;
  const typeLabels = { project: "项目", meeting: "沟通轮次", baseline: "共识基线", requirement: "稳定需求", requirement_version: "需求版本", change_event: "变更事件", decision: "决策", risk: "风险", question: "待决策事项", action: "行动", evidence: "沟通证据" };
  const evidences = graphNodeEvidence(data, node);
  const properties = node.properties || {};
  const changeDetail = node.node_type === "change_event" ? `<div class="graph-change-detail"><span>变更前</span><p>${esc(properties.previous_content || "无")}</p><span>变更后</span><p>${esc(properties.current_content || node.summary || "无")}</p><span>原因</span><p>${esc(properties.reason || node.summary || "未记录")}</p></div>` : "";
  const businessRelations = (data.graph?.business_view?.edges || []).filter(
    (edge) => Number(edge.source_node_id) === Number(node.id) || Number(edge.target_node_id) === Number(node.id)
  );
  const relationList = businessRelations.length
    ? `<section class="drawer-section"><div class="drawer-section-head"><strong>关系与影响</strong><span>${esc(businessRelations.length)} 条</span></div><div class="drawer-relation-list">${businessRelations.map((edge) => {
        const outgoing = Number(edge.source_node_id) === Number(node.id);
        return `<div><span>${outgoing ? "指向" : "来自"}</span><strong>${esc(outgoing ? edge.target_label : edge.source_label)}</strong><b>${esc(edge.label || edge.relation_type)}</b></div>`;
      }).join("")}</div></section>`
    : "";
  const history = node.node_type === "requirement"
    ? (data.graph?.timeline || []).find((item) => String(item.requirement_id) === String(node.source_id))?.versions || []
    : [];
  const historyHtml = history.length
    ? `<section class="drawer-section"><div class="drawer-section-head"><strong>版本履历</strong><span>${esc(history.length)} 个版本</span></div><div class="drawer-version-list">${history.map((item) => `<article><span>${esc(item.version)}</span><div><strong>${esc(memoryRelationLabels[item.relation_from_previous] || item.relation_from_previous)}</strong><p>${esc(item.description || item.title)}</p><small>第 ${esc(item.source_meeting_no || "-")} 轮 · ${esc(item.evidence_count || 0)} 条证据</small></div></article>`).join("")}</div></section>`
    : "";
  DetailDrawer({
    eyebrow: typeLabels[node.node_type] || node.node_type,
    title: node.label,
    body: `<div class="drawer-fact-summary"><p>${esc(node.summary || "暂无补充说明")}</p></div>${changeDetail}<dl class="detail-grid"><div><dt>节点类型</dt><dd>${esc(typeLabels[node.node_type] || node.node_type)}</dd></div><div><dt>状态</dt><dd>${esc(statusLabels[node.status] || node.status || "-")}</dd></div><div><dt>当前版本</dt><dd>${esc(properties.current_version || node.baseline_version || node.valid_from_version || "-")}</dd></div><div><dt>业务维度</dt><dd>${esc(dimensionLabels[properties.category] || properties.category || "-")}</dd></div><div><dt>来源轮次</dt><dd>${properties.source_meeting_no ? `第 ${esc(properties.source_meeting_no)} 轮` : node.source_type === "meeting" ? node.label : "正式基线"}</dd></div><div><dt>关联证据</dt><dd>${esc(evidences.length)} 条</dd></div></dl>${relationList}${historyHtml}`,
    actions: `${evidences.length ? '<button type="button" class="btn primary" data-node-evidence>查看原始证据</button>' : ""}${node.node_type === "baseline" ? `<a data-nav class="btn ghost" href="/projects/${data.project.id}?tab=baseline">打开共识基线</a>` : ""}`,
    onReady: (root) => {
      const button = root.querySelector("[data-node-evidence]");
      if (button) button.onclick = () => showEvidence(evidences);
    },
  });
}

function showGraphEdgeDetails(data, edgeId) {
  const edge = (data.graph?.edges || []).find((item) => String(item.id) === String(edgeId));
  if (!edge) return;
  const chunkIds = new Set((edge.evidence_chunk_ids || []).map(String));
  const evidences = (data.semantic?.records || []).filter((chunk) => chunkIds.has(String(chunk.id))).map(evidencePayload);
  const changeEvidence = edge.properties?.change?.evidence || [];
  const allEvidence = [...evidences, ...changeEvidence].filter((item, index, items) => items.findIndex((candidate) => candidate.quote === item.quote && candidate.timestamp === item.timestamp) === index);
  DetailDrawer({
    eyebrow: "图谱关系",
    title: edge.label || memoryRelationLabels[edge.relation_type] || edge.relation_type,
    body: `<div class="graph-edge-route"><strong>${esc(edge.source_label)}</strong><span>${esc(edge.label || edge.relation_type)}</span><strong>${esc(edge.target_label)}</strong></div>${edge.properties?.explanation ? `<div class="drawer-fact-summary"><p>${esc(edge.properties.explanation)}</p></div>` : ""}<dl class="detail-grid"><div><dt>关系类型</dt><dd>${esc(edge.relation_type)}</dd></div><div><dt>生效基线</dt><dd>${esc(edge.baseline_version || "-")}</dd></div><div><dt>关系状态</dt><dd>${edge.status === "derived" ? "基线结构化推导" : esc(edge.status || "已确认")}</dd></div><div><dt>可信等级</dt><dd>${esc(edge.confidence || "-")}</dd></div><div><dt>推导依据</dt><dd>${edge.properties?.derivation === "shared_confirmed_evidence" ? "共享确认事实证据" : edge.properties?.derivation === "category_similarity" ? "同维度事实关联" : "需求维度关系模型"}</dd></div><div><dt>证据引用</dt><dd>${esc(allEvidence.length)} 条</dd></div></dl>`,
    actions: allEvidence.length ? '<button type="button" class="btn primary" data-edge-evidence>查看关系证据</button>' : "",
    onReady: (root) => {
      const button = root.querySelector("[data-edge-evidence]");
      if (button) button.onclick = () => showEvidence(allEvidence);
    },
  });
}

function showMemorySchema(type) {
  const schema = {
    facts: {
      eyebrow: "业务事实库",
      title: "核心事实数据模型",
      note: "只展示支撑需求治理的核心实体，不提供通用数据库管理能力。",
      tables: [
        ["requirement_items", "当前有效需求", "id, category, title, status, current_version, source_meeting_id"],
        ["requirement_versions", "需求历史快照", "requirement_id, baseline_version, description, status, evidence_json"],
        ["project_baselines", "人工确认基线", "project_id, version, meeting_id, snapshot_json, created_at"],
        ["open_questions", "待决策事项", "question, target_role, priority, status, evidence_json"],
        ["action_items", "推进任务", "content, owner, due_date, deliverable, status"],
      ],
    },
    evidence: {
      eyebrow: "语义证据库",
      title: "证据切片数据模型",
      note: "沟通文本按段落形成稳定切片；向量字段已预留，但当前尚未建立向量索引。",
      tables: [["semantic_evidence_chunks", "可追溯沟通证据", "chunk_key, meeting_id, paragraph_no, speaker, timestamp, content, content_hash, context_before, context_after, embedding_status"]],
    },
    graph: {
      eyebrow: "需求关系与影响图谱",
      title: "业务关系与证据血缘模型",
      note: "底层保存完整事实血缘，主视图只投影需求、规则、数据、风险和行动之间的业务关系；图谱不反向覆盖业务事实库。",
      tables: [
        ["knowledge_nodes", "稳定业务实体与版本节点", "entity_key, node_type, label, status, baseline_version, valid_from_version, source_type, source_id"],
        ["knowledge_edges", "业务语义、跨版本及证据血缘关系", "source_node_id, target_node_id, relation_type, status, baseline_version, confidence, evidence_chunk_ids_json, properties_json"],
      ],
    },
  }[type];
  if (!schema) return;
  DetailDrawer({
    eyebrow: schema.eyebrow,
    title: schema.title,
    body: `<p class="schema-note">${esc(schema.note)}</p><div class="schema-list">${schema.tables.map(([name, role, fields], index) => `<article><span>${String(index + 1).padStart(2, "0")}</span><div><strong>${esc(name)}</strong><p>${esc(role)}</p><code>${esc(fields)}</code></div></article>`).join("")}</div>`,
  });
}

function renderTasksAndQuestions(baseline) {
  const questions = baseline?.open_questions || [];
  const actions = baseline?.action_items || [];
  return `
    <div class="grid two">
      <section class="panel stack">
        <div><div class="eyebrow">需要明确责任并关闭</div><h2>待决策事项</h2></div>
        ${
          questions.length
            ? questions
                .map(
                  (q) => `<div class="change-card">
                    <div class="row between"><strong>${esc(q.question)}</strong>${tag(q.priority, { high: "高", medium: "中", low: "低" })}</div>
                    <p>${esc(q.reason || "")}</p>
                    <p class="muted">建议决策角色：${esc(q.target_role || "待补充")}</p>
                    <button class="btn ghost evidence-json">查看证据</button>
                    <script type="application/json">${jsonForScript(q.evidence || [])}</script>
                  </div>`
                )
                .join("")
            : '<div class="empty">当前共识基线中没有未关闭的待决策事项。</div>'
        }
      </section>
      <section class="panel stack">
        <div><div class="eyebrow">责任 · 时限 · 交付物</div><h2>行动闭环</h2></div>
        ${
          actions.length
            ? actions
                .map(
                  (a) => `<div class="change-card">
                    <strong>${esc(a.content)}</strong>
                    <p class="muted">负责人：${esc(a.owner || "待补充")} · 截止：${esc(a.due_date || "待补充")}</p>
                    <p>交付物：${esc(a.deliverable || "")}</p>
                  </div>`
                )
                .join("")
            : '<div class="empty">当前共识基线中没有待推进任务。</div>'
        }
      </section>
    </div>
  `;
}

async function bindVersionSelector(projectId) {
  const select = document.querySelector("#versionSelect");
  if (!select) return;
  select.onchange = async () => {
    const version = select.value;
    if (!version) return;
    const data = await api(`/api/projects/${projectId}/baseline/versions/${version}`);
    document.querySelector("#versionPreview").innerHTML = `
      <div class="panel stack" style="margin-top:12px">
        <h3>${esc(version)} 历史快照</h3>
        <p>${esc(data.snapshot?.overview?.summary || "")}</p>
        <div class="stack">
          ${(data.snapshot?.requirements || [])
            .map((r) => `<div class="coverage-item"><strong>${esc(r.title)}</strong> ${tag(r.status)}<p>${esc(r.description)}</p></div>`)
            .join("")}
        </div>
      </div>
    `;
  };
}

function bindMeetingButtons() {
  document.querySelectorAll(".meeting-action").forEach((button) => {
    button.onclick = async () => {
      const meetingId = button.dataset.id;
      const meeting = await api(`/api/meetings/${meetingId}`);
      if (meeting.latest_analysis?.status === "succeeded") {
        nav(`/meetings/${meetingId}/analysis?analysis_id=${meeting.latest_analysis.id}`);
        return;
      }
      if (["queued", "running"].includes(meeting.latest_analysis?.status)) {
        nav(`/meetings/${meetingId}/analyzing?analysis_id=${meeting.latest_analysis.id}`);
        return;
      }
      const run = await api(`/api/meetings/${meetingId}/analyze`, { method: "POST" });
      nav(`/meetings/${meetingId}/analyzing?analysis_id=${run.id}`);
    };
  });
}

async function renderMeetingNew(projectId) {
  const project = await api(`/api/projects/${projectId}`);
  shell(`
    <div class="page-head">
      <div>
        <div class="eyebrow">共识诊断输入</div>
        <h1 class="page-title">导入一轮需求沟通</h1>
        <p class="subtitle">${esc(project.name)}：导入会议、访谈或需求讨论记录，识别已确认、待决策、变更、风险与行动责任。</p>
      </div>
    </div>
    <form class="form" id="meetingForm">
      <section class="panel stack">
        <h2>1. 沟通信息</h2>
        <div class="grid two">
          <div class="field"><label>沟通主题</label><input name="title" required value="${esc(project.name)}需求沟通" /></div>
          <div class="field"><label>沟通日期</label><input name="meeting_date" type="date" /></div>
        </div>
      </section>
      <section class="panel stack">
        <div class="section-head"><div><h2>2. 导入沟通记录</h2><p class="muted">支持会议转写、访谈记录、讨论纪要或整理后的 Markdown。</p></div></div>
        ${
          health.mock_llm
            ? ""
            : '<div class="empty">当前使用真实模型。首次生成共识诊断前，建议先点击页面右上角“测试模型连接”。</div>'
        }
        <input id="fileInput" type="file" accept=".txt,.md,text/plain,text/markdown" />
        <div class="field"><textarea class="transcript-box" name="raw_text" required placeholder="[00:01:12] 业务负责人：本轮需要明确使用对象、范围边界和验收标准。"></textarea></div>
        <button class="btn ghost" type="button" id="parseSpeakers">识别参与角色</button>
      </section>
      <section class="panel stack">
        <h2>3. 角色映射与证据预览</h2>
        <div id="speakerMapping" class="empty">粘贴文字后点击“识别参与角色”。无法识别也可以继续诊断，但责任归属和证据定位能力会下降。</div>
      </section>
      <div class="row">
        <button class="btn primary" type="submit">保存并生成共识诊断</button>
        <a data-nav class="btn ghost" href="/projects/${projectId}">返回项目</a>
      </div>
    </form>
  `);
  const textarea = document.querySelector("[name=raw_text]");
  const renderSpeakers = () => {
    const speakers = parseSpeakers(textarea.value);
    const target = document.querySelector("#speakerMapping");
    if (!speakers.length) {
      target.className = "empty";
      target.innerHTML = "未识别到参与角色。可以继续诊断，但责任归属和证据定位能力会下降。";
      return;
    }
    target.className = "";
    target.innerHTML = `<table class="table"><thead><tr><th>原标签</th><th>显示名称</th><th>角色</th><th>部门/单位</th></tr></thead><tbody>
      ${speakers
        .map(
          (speaker, idx) => `<tr data-speaker="${esc(speaker)}">
            <td>${esc(speaker)}</td>
            <td><input data-map="display_name" value="${esc(speaker)}" /></td>
            <td><select data-map="role">
              ${["业务", "科技", "管理", "外部厂商", "其他"].map((role) => `<option ${idx === 0 && role === "业务" ? "selected" : ""}>${role}</option>`).join("")}
            </select></td>
            <td><input data-map="department" /></td>
          </tr>`
        )
        .join("")}
    </tbody></table>`;
  };
  document.querySelector("#parseSpeakers").onclick = renderSpeakers;
  document.querySelector("#fileInput").onchange = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    textarea.value = await file.text();
    renderSpeakers();
  };
  document.querySelector("#meetingForm").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const speakerRows = Array.from(document.querySelectorAll("#speakerMapping tr[data-speaker]"));
    const speaker_mapping = {};
    speakerRows.forEach((row) => {
      const speaker = row.dataset.speaker;
      speaker_mapping[speaker] = {};
      row.querySelectorAll("[data-map]").forEach((input) => {
        speaker_mapping[speaker][input.dataset.map] = input.value;
      });
    });
    const payload = Object.fromEntries(new FormData(form).entries());
    payload.speaker_mapping = speaker_mapping;
    const meeting = await api(`/api/projects/${projectId}/meetings`, { method: "POST", body: payload });
    const run = await api(`/api/meetings/${meeting.id}/analyze`, { method: "POST" });
    nav(`/meetings/${meeting.id}/analyzing?analysis_id=${run.id}`);
  };
}

async function renderAnalyzing(meetingId) {
  const analysisId = qs("analysis_id");
  shell(`
    <section class="panel progress">
      <div class="eyebrow">需求共识与推进诊断</div>
      <h1 class="page-title">正在识别共识、变更与推进缺口</h1>
      <p class="subtitle">系统分两阶段提炼需求事实和治理事项，并逐阶段保存。第二阶段失败时，只会重试未完成阶段。</p>
      <div class="steps">
        <div class="step" data-phase="core"><span class="dot"></span><div><strong>阶段一：需求事实、共识状态与基线变化</strong><div class="muted phase-status">等待开始</div></div></div>
        <div class="step" data-phase="governance"><span class="dot"></span><div><strong>阶段二：待决策事项、推进风险与行动责任</strong><div class="muted phase-status">等待开始</div></div></div>
      </div>
      <p id="analysisStatus" class="muted"></p>
      <button class="btn primary" type="button" id="retryAnalysis" hidden>重新诊断未完成阶段</button>
    </section>
  `);
  const phaseLabels = {
    queued: "排队中",
    running: "生成中",
    succeeded: "已完成并保存",
    failed: "失败",
  };
  document.querySelector("#retryAnalysis").onclick = async () => {
    const run = await api(`/api/meetings/${meetingId}/analyze`, { method: "POST" });
    nav(`/meetings/${meetingId}/analyzing?analysis_id=${run.id}`);
  };
  const poll = setInterval(async () => {
    const run = await api(`/api/analysis-runs/${analysisId}`);
    const phaseMap = Object.fromEntries((run.phases || []).map((phase) => [phase.phase, phase]));
    document.querySelectorAll(".step[data-phase]").forEach((step) => {
      const phase = phaseMap[step.dataset.phase];
      const status = phase?.status || "queued";
      step.classList.toggle("done", status === "succeeded");
      step.classList.toggle("active", ["queued", "running"].includes(status));
      step.classList.toggle("failed", status === "failed");
      step.querySelector(".phase-status").textContent = phaseLabels[status] || status;
    });
    document.querySelector("#analysisStatus").textContent = `当前状态：${run.status}`;
    if (run.status === "succeeded") {
      clearInterval(poll);
      nav(`/meetings/${meetingId}/analysis?analysis_id=${analysisId}`);
    }
    if (run.status === "failed") {
      clearInterval(poll);
      const coreSaved = phaseMap.core?.status === "succeeded";
      const firstErrorLine = (run.error_message || "诊断失败").split("\n")[0];
      document.querySelector("#analysisStatus").textContent = coreSaved
        ? `阶段一已保存；阶段二失败：${firstErrorLine}`
        : firstErrorLine;
      const retryButton = document.querySelector("#retryAnalysis");
      retryButton.hidden = false;
      retryButton.textContent = coreSaved ? "只重试阶段二" : "重新诊断";
    }
  }, 1000);
}

async function renderAnalysis(meetingId) {
  const analysisId = qs("analysis_id");
  const [run, meeting] = await Promise.all([api(`/api/analysis-runs/${analysisId}`), api(`/api/meetings/${meetingId}`)]);
  if (!run.result) {
    shell(`<div class="empty">共识诊断结果尚未生成。</div>`);
    return;
  }
  const result = run.result;
  const consensusCount = result.requirements.filter((item) => ["confirmed", "changed"].includes(item.status)).length;
  const allowedTabs = ["overview", "requirements", "implementation", "risks", "actions", "transcript"];
  const tabName = allowedTabs.includes(qs("tab")) ? qs("tab") : "overview";
  if (qs("risk_tab") === "questions") analysisUiState.risks.section = "questions";
  activeAnalysis = { result, analysisId, meetingId, meeting, run, tabName };
  const basePath = `/meetings/${meetingId}/analysis?analysis_id=${analysisId}`;
  const tabItems = [
    ["overview", "共识总览", ""],
    ["requirements", "需求与变更", result.requirements.length],
    ["implementation", "实现路径", result.implementation_recommendations.length],
    ["risks", "风险与阻塞", result.risks.length + result.open_questions.length],
    ["actions", "行动闭环", result.action_items.length],
    ["transcript", "证据原文", meeting.segments.length],
  ];
  shell(`
    <div class="page-head analysis-head">
      <div>
        <div class="eyebrow">需求共识与推进诊断</div>
        <h1 class="page-title">${esc(meeting.title)}：共识诊断</h1>
        <p class="subtitle">先判断需求是否清楚、共识是否达成、风险是否暴露，再决定哪些内容进入下一版基线。</p>
      </div>
      <div class="row analysis-actions">
        ${tag(run.status, { succeeded: "诊断完成", running: "诊断中", queued: "排队中", failed: "诊断失败" })}
        <a class="btn ghost" href="/api/meetings/${meetingId}/export?format=markdown">导出共识报告</a>
        <button class="btn ghost" id="saveDraft">保存评审草稿</button>
        <button class="btn primary" id="confirmBaseline" ${meeting.baseline_updated ? "disabled" : ""}>${meeting.baseline_updated ? "本轮已进入基线" : "确认并生成新基线"}</button>
      </div>
    </div>
    <div class="grid metrics decision-metrics">
      ${metric("已形成共识", consensusCount, "", `${basePath}&tab=requirements`)}
      ${metric("待决策事项", result.open_questions.length, "", `${basePath}&tab=risks&risk_tab=questions`)}
      ${metric("关键变更", result.changes.length, "", `${basePath}&tab=requirements`)}
      ${metric("推进风险", result.risks.length, "", `${basePath}&tab=risks`)}
    </div>
    <nav class="tabs analysis-tabs">
      ${tabItems
        .map(
          ([key, label, count]) =>
            `<a data-nav class="btn tab ${tabName === key ? "active" : ""}" href="${basePath}&tab=${key}">${esc(label)}${count === "" ? "" : ` <span>${count}</span>`}</a>`
        )
        .join("")}
    </nav>
    <div id="analysisContent">${analysisTabContent()}</div>
  `);
  bindAnalysisPage();
}

function analysisTabContent() {
  if (!activeAnalysis) return "";
  const { result, meeting, tabName } = activeAnalysis;
  return {
    overview: analysisOverview(result),
    requirements: analysisRequirements(result),
    implementation: analysisImplementation(result),
    risks: analysisRisks(result),
    actions: analysisActions(result),
    transcript: analysisTranscript(meeting),
  }[tabName];
}

function refreshAnalysisContent() {
  const content = document.querySelector("#analysisContent");
  if (!content || !activeAnalysis) return;
  content.innerHTML = analysisTabContent();
  bindAnalysisContent();
}

async function persistAnalysisDraft(message = "草稿已保存") {
  if (!activeAnalysis) return;
  await api(`/api/analysis-runs/${activeAnalysis.analysisId}`, {
    method: "PATCH",
    body: { result: activeAnalysis.result },
  });
  toast(message);
}

function bindAnalysisPage() {
  bindAnalysisContent();
  document.querySelector("#saveDraft").onclick = () => persistAnalysisDraft();
  document.querySelector("#confirmBaseline").onclick = async () => {
    await persistAnalysisDraft("评审草稿已保存，等待基线确认");
    if (!confirm("确认后，当前评审结果将成为新的共识基线版本；之前版本仍可追溯。")) return;
    const data = await api(`/api/analysis-runs/${activeAnalysis.analysisId}/confirm`, { method: "POST" });
    toast(`已生成 ${data.version} 共识基线`);
    nav(`/projects/${activeAnalysis.meeting.project_id}?tab=baseline`);
  };
}

function bindAnalysisContent() {
  if (!activeAnalysis) return;
  bindEvidenceTriggers(document.querySelector("#analysisContent"));
  ({
    overview: bindOverviewInteractions,
    requirements: bindRequirementInteractions,
    implementation: bindImplementationInteractions,
    risks: bindRiskInteractions,
    actions: bindActionInteractions,
    transcript: () => {},
  }[activeAnalysis.tabName] || (() => {}))();
}

function evidenceFor(source, index) {
  const { result } = activeAnalysis;
  if (source === "implementation") {
    const rec = result.implementation_recommendations[index] || {};
    const requirement = result.requirements.find(
      (item) =>
        (rec.requirement_temp_id && item.temp_id === rec.requirement_temp_id) ||
        (rec.requirement_title && item.title === rec.requirement_title)
    );
    return requirement?.evidence || [];
  }
  return result[source]?.[index]?.evidence || [];
}

function bindEvidenceTriggers(root = document) {
  root?.querySelectorAll(".evidence-trigger").forEach((button) => {
    button.onclick = (event) => {
      event.stopPropagation();
      showEvidence(evidenceFor(button.dataset.evidenceSource, Number(button.dataset.evidenceIndex)));
    };
  });
}

function selectOptions(items, selected, allLabel = "全部") {
  return `<option value="all">${esc(allLabel)}</option>${items
    .map(
      ([value, label]) =>
        `<option value="${esc(value)}" ${String(selected) === String(value) ? "selected" : ""}>${esc(label)}</option>`
    )
    .join("")}`;
}

function readEditFields(root) {
  return Object.fromEntries(
    Array.from(root.querySelectorAll("[data-edit-field]")).map((input) => [
      input.dataset.editField,
      input.type === "checkbox" ? input.checked : input.value,
    ])
  );
}

function analysisOverview(result) {
  const o = result.meeting_overview || {};
  const consensusCount = result.requirements.filter((item) => ["confirmed", "changed"].includes(item.status)).length;
  const highRiskCount = result.risks.filter((item) => item.severity === "high").length;
  const missingOwnerCount = result.action_items.filter((item) => !item.owner || item.owner === "待补充").length;
  const canReviewBaseline = result.open_questions.length === 0 && highRiskCount === 0;
  const blockers = [
    result.open_questions.length ? `${result.open_questions.length} 项待决策事项` : "",
    highRiskCount ? `${highRiskCount} 项高风险` : "",
  ].filter(Boolean);
  const progressAdvice = canReviewBaseline
    ? missingOwnerCount
      ? `本轮共识已具备基线评审条件，但仍有 ${missingOwnerCount} 项行动责任需要补充负责人。`
      : "本轮未发现高风险或待决策事项，可以进入共识基线评审。"
    : `当前仍有 ${blockers.join("、")}需要关闭，建议处理后再确认新的共识基线。`;
  return `
    <div class="grid analysis-overview">
      <section class="panel reading-panel">
        <div class="section-head">
          <div><div class="eyebrow">推进判断</div><h2>本轮共识与推进结论</h2></div>
          <button type="button" class="btn ghost compact-btn" id="editOverview">编辑结论</button>
        </div>
        <div class="progress-verdict ${canReviewBaseline ? "ready" : "attention"}">
          <div><span>当前判断</span><strong>${canReviewBaseline ? "可进入基线评审" : "需决策后推进"}</strong></div>
          <p>${esc(progressAdvice)}</p>
        </div>
        <div class="consensus-facts">
          <div><strong>${consensusCount}</strong><span>已形成共识</span></div>
          <div><strong>${result.open_questions.length}</strong><span>待决策事项</span></div>
          <div><strong>${result.changes.length}</strong><span>关键变更</span></div>
          <div><strong>${result.action_items.length}</strong><span>行动任务</span></div>
        </div>
        <div class="reading-block">
          <span class="field-label">本轮沟通目标</span>
          <p class="lead-copy">${esc(o.purpose || "尚未填写本轮沟通目标")}</p>
        </div>
        <div class="reading-block">
          <span class="field-label">共识摘要</span>
          <p>${esc(o.summary || "尚未生成共识摘要")}</p>
        </div>
        <div class="reading-block">
          <span class="field-label">关键议题</span>
          <div class="tag-row">${(o.main_topics || []).map((topic) => tag("confirmed", { confirmed: topic })).join("") || '<span class="muted">暂无关键议题</span>'}</div>
        </div>
        <div class="reading-block">
          <span class="field-label">本轮已推进</span>
          <ul class="clean-list">${(o.progress || []).map((item) => `<li>${esc(item)}</li>`).join("") || "<li>暂无进展说明</li>"}</ul>
        </div>
      </section>
      <section class="panel coverage-panel">
        <div class="section-head"><div><div class="eyebrow">清晰度诊断</div><h2>尚未说明的需求维度</h2></div><strong class="coverage-score">${coveragePercent(result.dimension_coverage)}%</strong></div>
        ${renderCoverage(result.dimension_coverage)}
      </section>
    </div>
  `;
}

function bindOverviewInteractions() {
  document.querySelector("#editOverview").onclick = () => openOverviewEditor();
}

function openOverviewEditor() {
  const overview = activeAnalysis.result.meeting_overview || {};
  DetailDrawer({
    eyebrow: "单条编辑",
    title: "编辑共识与推进结论",
    body: `<div class="drawer-form">
      ${EditableField({ label: "本轮沟通目标", name: "purpose", value: overview.purpose })}
      ${EditableField({ label: "共识摘要", name: "summary", value: overview.summary, type: "textarea", rows: 7 })}
    </div>`,
    actions: '<button type="button" class="btn ghost" id="cancelDrawerEdit">取消</button><button type="button" class="btn primary" id="saveOverview">保存</button>',
    onReady: (root) => {
      root.querySelector("#cancelDrawerEdit").onclick = closeDrawer;
      root.querySelector("#saveOverview").onclick = async () => {
        Object.assign(activeAnalysis.result.meeting_overview, readEditFields(root));
        await persistAnalysisDraft("共识结论已保存");
        closeDrawer();
        refreshAnalysisContent();
      };
    },
  });
}

const changeLabels = {
  new: "本轮新增",
  confirmed: "本轮确认",
  modified: "本轮修改",
  rejected: "本轮删除/否定",
  conflict: "存在冲突",
  resolved: "已解决",
  unchanged: "无变化",
};

function findRequirementChange(requirement, index, changes) {
  const identity = `${requirement.temp_id || ""} ${requirement.title || ""} ${requirement.description || ""}`;
  const direct = changes.find((change) => {
    if (change.baseline_requirement_id && identity.includes(String(change.baseline_requirement_id))) return true;
    const content = `${change.previous_content || ""} ${change.current_content || ""}`;
    const title = String(requirement.title || "");
    return title.length >= 4 && (content.includes(title) || content.includes(title.slice(0, 6)));
  });
  return direct || changes[index] || null;
}

function requirementEntries(result) {
  return result.requirements.map((requirement, index) => ({
    requirement,
    index,
    change: findRequirementChange(requirement, index, result.changes),
  }));
}

function filteredRequirementEntries(result) {
  const state = analysisUiState.requirements;
  const query = state.query.trim().toLowerCase();
  return requirementEntries(result).filter(({ requirement, change }) => {
    const source = requirement.is_ai_inference ? "ai" : "fact";
    const text = `${requirement.temp_id || ""} ${requirement.title || ""} ${requirement.description || ""}`.toLowerCase();
    return (
      (!query || text.includes(query)) &&
      (state.category === "all" || requirement.category === state.category) &&
      (state.status === "all" || requirement.status === state.status) &&
      (state.change === "all" || (change?.type || "unchanged") === state.change) &&
      (state.source === "all" || source === state.source)
    );
  });
}

function analysisRequirements(result) {
  const state = analysisUiState.requirements;
  const entries = filteredRequirementEntries(result);
  if (!entries.some((entry) => entry.index === state.selected)) state.selected = entries[0]?.index ?? 0;
  const selectedEntry = requirementEntries(result).find((entry) => entry.index === state.selected);
  const categories = [...new Set(result.requirements.map((item) => item.category))].map((value) => [
    value,
    dimensionLabels[value] || value,
  ]);
  const counts = {
    all: result.requirements.length,
    new: result.changes.filter((item) => item.type === "new").length,
    modified: result.changes.filter((item) => item.type === "modified").length,
    rejected: result.changes.filter((item) => item.type === "rejected").length,
    pending: result.requirements.filter((item) => item.status === "pending").length,
  };
  const statActive = (key) =>
    key === "pending"
      ? state.status === "pending"
      : state.change === key || (key === "all" && state.change === "all" && state.status === "all");
  return `
    <section class="analysis-section">
      <div class="section-head">
        <div><div class="eyebrow">共识状态 + 基线变化</div><h2>需求共识与本轮变化</h2></div>
        ${ViewModeSwitch("requirements", [["compact", "紧凑模式"], ["expanded", "展开模式"]], state.view)}
      </div>
      <div class="quick-stats">
        ${[
          ["all", "全部需求", counts.all],
          ["new", "本轮新增", counts.new],
          ["modified", "本轮修改", counts.modified],
          ["rejected", "本轮删除", counts.rejected],
          ["pending", "待决策", counts.pending],
        ]
          .map(
            ([key, label, value]) =>
              `<button type="button" class="${statActive(key) ? "active" : ""}" data-requirement-stat="${key}"><strong>${value}</strong><span>${label}</span></button>`
          )
          .join("")}
      </div>
      ${FilterBar(`
        <label class="search-field"><span>关键词</span><input id="requirementSearch" value="${esc(state.query)}" placeholder="搜索编号、标题或内容" /></label>
        <label><span>分类</span><select id="requirementCategory">${selectOptions(categories, state.category, "全部分类")}</select></label>
        <label><span>状态</span><select id="requirementStatus">${selectOptions(Object.entries(statusLabels), state.status, "全部状态")}</select></label>
        <label><span>变更</span><select id="requirementChange">${selectOptions(Object.entries(changeLabels), state.change, "全部变更")}</select></label>
        <label><span>来源</span><select id="requirementSource">${selectOptions([["fact", "沟通事实"], ["ai", "AI 建议/推断"]], state.source, "全部来源")}</select></label>
      `, `<span class="result-count">显示 ${entries.length} / ${result.requirements.length} 条</span>`)}
      <div class="master-detail">
        <div class="master-list">
          ${
            entries.length
              ? SummaryList(
                  entries
                    .map(({ requirement, index, change }) => {
                      const changeType = change?.type || "unchanged";
                      return `<article class="summary-row ${state.selected === index ? "selected" : ""} ${state.view === "expanded" ? "expanded" : ""}" data-requirement-select="${index}">
                        <div class="summary-index">${esc(requirement.temp_id || `REQ-${String(index + 1).padStart(3, "0")}`)}</div>
                        <div class="summary-main">
                          <h3>${esc(requirement.title)}</h3>
                          <div class="tag-row">
                            ${tag(requirement.category, dimensionLabels)}
                            ${StatusTag(requirement.status)}
                            ${tag(changeType, changeLabels)}
                            ${requirement.is_ai_inference ? tag("ai", { ai: "AI 建议/推断" }) : tag("fact", { fact: "沟通事实" })}
                          </div>
                          ${state.view === "expanded" ? `<p class="clamp-3">${esc(requirement.description)}</p>` : ""}
                        </div>
                        <div class="summary-actions">${EvidenceButton("requirements", index, requirement.evidence)}<span aria-hidden="true">›</span></div>
                      </article>`;
                    })
                    .join("")
                )
              : '<div class="empty">没有符合当前筛选条件的需求。</div>'
          }
        </div>
        <aside class="detail-panel" id="requirementDetail">
          ${selectedEntry ? requirementDetail(selectedEntry) : '<div class="empty">请选择一条需求查看详情。</div>'}
        </aside>
      </div>
    </section>
  `;
}

function requirementDetail({ requirement, index, change }) {
  if (analysisUiState.requirements.editing === index) {
    return `<div class="detail-head"><div><div class="eyebrow">编辑需求</div><h2>${esc(requirement.temp_id || `REQ-${index + 1}`)}</h2></div></div>
      <div class="drawer-form inline-edit-form">
        ${EditableField({ label: "标题", name: "title", value: requirement.title })}
        ${EditableField({ label: "需求内容", name: "description", value: requirement.description, type: "textarea", rows: 7 })}
        <div class="grid two">
          ${EditableField({ label: "分类", name: "category", value: requirement.category, type: "select", options: Object.entries(dimensionLabels) })}
          ${EditableField({ label: "状态", name: "status", value: requirement.status, type: "select", options: Object.entries(statusLabels) })}
        </div>
        <label class="check-field"><input type="checkbox" id="requirementInference" ${requirement.is_ai_inference ? "checked" : ""} /> 标记为 AI 建议或推断</label>
        <div class="row"><button type="button" class="btn ghost" id="cancelRequirementEdit">取消</button><button type="button" class="btn primary" id="saveRequirementEdit">保存</button></div>
      </div>`;
  }
  const changeType = change?.type || "unchanged";
  return `
    <div class="detail-head">
      <div>
        <div class="eyebrow">${esc(requirement.temp_id || `REQ-${index + 1}`)}</div>
        <h2>${esc(requirement.title)}</h2>
        <div class="tag-row">${tag(requirement.category, dimensionLabels)}${StatusTag(requirement.status)}${tag(changeType, changeLabels)}${requirement.is_ai_inference ? tag("ai", { ai: "AI 建议/推断" }) : tag("fact", { fact: "沟通事实" })}</div>
      </div>
      <button type="button" class="btn ghost compact-btn" id="editRequirement">编辑</button>
    </div>
    <div class="reading-block"><span class="field-label">需求内容</span><p>${esc(requirement.description || "暂无详细描述")}</p></div>
    ${changeDetail(change)}
    <div class="detail-footer">
      ${EvidenceButton("requirements", index, requirement.evidence)}
      <button type="button" class="text-action" id="copyRequirement">复制内容</button>
      <details class="more-menu"><summary>更多</summary><button type="button" id="deleteRequirement">删除需求</button></details>
    </div>
  `;
}

function changeDetail(change) {
  if (!change) return `<div class="reading-block"><span class="field-label">本轮变化</span><p class="muted">未识别到与该需求直接关联的变化。</p></div>`;
  return `<div class="change-detail">
    <div class="section-head compact"><span class="field-label">本轮变化</span>${tag(change.type, changeLabels)}</div>
    ${
      change.type === "new"
        ? `<div class="diff-block added"><span>新增内容</span><p>${esc(change.current_content || "")}</p></div>`
        : `<div class="diff-grid">
            <div class="diff-block before"><span>修改前</span><p>${esc(change.previous_content || "未记录原内容")}</p></div>
            <div class="diff-block after"><span>修改后</span><p>${esc(change.current_content || "未记录修改内容")}</p></div>
          </div>`
    }
    <div class="reading-block"><span class="field-label">变化原因</span><p>${esc(change.reason || "未说明")}</p></div>
    ${change.update_suggestion ? `<div class="callout"><strong>更新建议</strong><p>${esc(change.update_suggestion)}</p></div>` : ""}
    ${EvidenceButton("changes", activeAnalysis.result.changes.indexOf(change), change.evidence)}
  </div>`;
}

function bindRequirementInteractions() {
  const state = analysisUiState.requirements;
  const refreshWith = (key, value) => {
    state[key] = value;
    refreshAnalysisContent();
  };
  document.querySelector("#requirementSearch").oninput = (event) => {
    const position = event.target.selectionStart;
    state.query = event.target.value;
    refreshAnalysisContent();
    const input = document.querySelector("#requirementSearch");
    input.focus();
    input.setSelectionRange(position, position);
  };
  document.querySelector("#requirementCategory").onchange = (event) => refreshWith("category", event.target.value);
  document.querySelector("#requirementStatus").onchange = (event) => refreshWith("status", event.target.value);
  document.querySelector("#requirementChange").onchange = (event) => refreshWith("change", event.target.value);
  document.querySelector("#requirementSource").onchange = (event) => refreshWith("source", event.target.value);
  document.querySelectorAll("[data-view-switch='requirements']").forEach((button) => {
    button.onclick = () => refreshWith("view", button.dataset.value);
  });
  document.querySelectorAll("[data-requirement-stat]").forEach((button) => {
    button.onclick = () => {
      const value = button.dataset.requirementStat;
      state.change = ["new", "modified", "rejected"].includes(value) ? value : "all";
      state.status = value === "pending" ? "pending" : "all";
      refreshAnalysisContent();
    };
  });
  document.querySelectorAll("[data-requirement-select]").forEach((row) => {
    row.onclick = (event) => {
      if (event.target.closest("button, details")) return;
      state.selected = Number(row.dataset.requirementSelect);
      state.editing = null;
      refreshAnalysisContent();
    };
  });
  const selected = activeAnalysis.result.requirements[state.selected];
  if (!selected) return;
  const edit = document.querySelector("#editRequirement");
  if (edit) edit.onclick = () => {
    state.editing = state.selected;
    refreshAnalysisContent();
  };
  const cancel = document.querySelector("#cancelRequirementEdit");
  if (cancel) cancel.onclick = () => {
    state.editing = null;
    refreshAnalysisContent();
  };
  const save = document.querySelector("#saveRequirementEdit");
  if (save) save.onclick = async () => {
    const root = document.querySelector("#requirementDetail");
    Object.assign(selected, readEditFields(root), {
      is_ai_inference: root.querySelector("#requirementInference").checked,
    });
    state.editing = null;
    await persistAnalysisDraft("需求已保存");
    refreshAnalysisContent();
  };
  const copy = document.querySelector("#copyRequirement");
  if (copy) copy.onclick = async () => {
    await navigator.clipboard.writeText(`${selected.title}\n${selected.description}`);
    toast("需求内容已复制");
  };
  const remove = document.querySelector("#deleteRequirement");
  if (remove) remove.onclick = async () => {
    if (!confirm(`确认从草稿中删除“${selected.title}”吗？`)) return;
    activeAnalysis.result.requirements.splice(state.selected, 1);
    state.selected = Math.max(0, state.selected - 1);
    await persistAnalysisDraft("需求已删除");
    refreshAnalysisContent();
  };
}

function analysisImplementation(result) {
  const state = analysisUiState.implementation;
  const entries = result.implementation_recommendations.map((recommendation, index) => ({
    recommendation,
    index,
    classification: implementationClassification(recommendation),
    responsibilities: implementationResponsibilities(recommendation),
  }));
  const filtered = entries.filter((entry) => state.filter === "all" || entry.classification.key === state.filter);
  const counts = Object.fromEntries(
    ["ai", "hybrid", "non_ai", "pending"].map((key) => [
      key,
      entries.filter((entry) => entry.classification.key === key).length,
    ])
  );
  return `
    <section class="analysis-section">
      <div class="section-head">
        <div><div class="eyebrow">能力边界 + 责任分工</div><h2>实现路径建议</h2></div>
        ${ViewModeSwitch("implementation", [["matrix", "矩阵模式"], ["category", "分类模式"], ["expanded", "展开模式"]], state.view)}
      </div>
      <div class="ai-overview">
        <div class="quick-stats ai-stats">
          ${[
            ["all", "全部功能点", entries.length],
            ["ai", "适合 AI", counts.ai],
            ["hybrid", "AI 辅助", counts.hybrid],
            ["non_ai", "不建议纯 AI", counts.non_ai],
            ["pending", "待决策", counts.pending],
          ]
            .map(
              ([key, label, count]) =>
                `<button type="button" class="${state.filter === key ? "active" : ""}" data-ai-filter="${key}"><strong>${count}</strong><span>${label}</span></button>`
            )
            .join("")}
        </div>
        <p>基于当前共识，${entries.length} 个功能点已形成初步实现分工：${counts.ai} 项适合使用大模型，${counts.hybrid} 项适合混合实现，${counts.non_ai} 项更适合规则、查询、工作流或人工处理，${counts.pending} 项仍需业务决策。</p>
      </div>
      ${implementationView(filtered, state.view)}
    </section>
  `;
}

function implementationClassification(recommendation) {
  const text = `${recommendation.reason || ""} ${recommendation.not_recommended || ""}`;
  if (/待确认|未明确|无法判断/.test(text)) return { key: "pending", label: "待决策" };
  if (recommendation.recommended_type === "llm_ai") return { key: "ai", label: "适合 AI" };
  if (recommendation.recommended_type === "hybrid") return { key: "hybrid", label: "AI 辅助" };
  return { key: "non_ai", label: "不建议纯 AI" };
}

function implementationResponsibilities(recommendation) {
  const parts = String(recommendation.architecture_suggestion || "")
    .split(/\s*(?:->|→|\+|；|;)\s*/)
    .filter(Boolean);
  const ai = parts.filter((part) => /LLM|大模型|模型|自然语言|语义|生成|解释/.test(part));
  const system = parts.filter((part) => !ai.includes(part));
  const kind = implementationClassification(recommendation).key;
  return {
    ai: ai.length ? ai : kind === "non_ai" ? ["辅助理解意图或解释结果，不参与确定性执行"] : [recommendation.reason || "理解非结构化输入并生成解释"],
    system: system.length ? system : kind === "ai" ? ["权限校验、数据读取、结果留痕和人工确认"] : [recommendation.architecture_suggestion || recommendation.not_recommended || "规则、查询或人工完成确定性环节"],
  };
}

function bulletList(items) {
  return `<ul class="clean-list">${items.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`;
}

function implementationView(entries, view) {
  if (!entries.length) return '<div class="empty">没有符合当前筛选条件的功能点。</div>';
  if (view === "category") {
    return `<div class="category-groups">${["ai", "hybrid", "non_ai", "pending"]
      .map((key) => {
        const group = entries.filter((entry) => entry.classification.key === key);
        if (!group.length) return "";
        return `<section class="panel"><div class="section-head compact"><h3>${esc(group[0].classification.label)}</h3><span class="result-count">${group.length} 项</span></div>${SummaryList(
          group
            .map(
              ({ recommendation, index, classification }) =>
                `<article class="summary-row" data-recommendation-open="${index}"><div class="summary-index">${String(index + 1).padStart(2, "0")}</div><div class="summary-main"><h3>${esc(recommendation.requirement_title || recommendation.requirement_temp_id)}</h3><div class="tag-row">${tag(classification.key, { [classification.key]: classification.label })}${tag(recommendation.recommended_type, implLabels)}</div></div><div class="summary-actions"><span>查看</span><span>›</span></div></article>`
            )
            .join("")
        )}</section>`;
      })
      .join("")}</div>`;
  }
  if (view === "expanded") {
    return `<div class="expanded-records">${entries
      .map(
        ({ recommendation, index, classification, responsibilities }) => `<article class="panel expanded-record">
          <div class="section-head compact"><div><div class="eyebrow">${esc(recommendation.requirement_temp_id || `AI-${index + 1}`)}</div><h3>${esc(recommendation.requirement_title)}</h3></div>${tag(classification.key, { [classification.key]: classification.label })}</div>
          <p>${esc(recommendation.reason || "")}</p>
          <div class="responsibility-grid"><div><strong>AI 负责</strong>${bulletList(responsibilities.ai)}</div><div><strong>确定性系统负责</strong>${bulletList(responsibilities.system)}</div></div>
          <div class="row">${EvidenceButton("implementation", index, evidenceFor("implementation", index))}<button type="button" class="text-action" data-recommendation-open="${index}">查看完整建议</button></div>
        </article>`
      )
      .join("")}</div>`;
  }
  return `<div class="table-wrap"><table class="table analysis-table ai-matrix">
    <thead><tr><th>功能点</th><th>适用性结论</th><th>AI 职责</th><th>确定性系统职责</th><th>主要风险</th><th>操作</th></tr></thead>
    <tbody>${entries
      .map(
        ({ recommendation, index, classification, responsibilities }) => `<tr data-recommendation-open="${index}">
          <td><strong>${esc(recommendation.requirement_title || recommendation.requirement_temp_id)}</strong><small>${esc(recommendation.requirement_temp_id || "")}</small></td>
          <td>${tag(classification.key, { [classification.key]: classification.label })}</td>
          <td><span class="clamp-2">${esc(responsibilities.ai.join("；"))}</span></td>
          <td><span class="clamp-2">${esc(responsibilities.system.join("；"))}</span></td>
          <td><span class="clamp-2">${esc((recommendation.risks || []).join("、") || recommendation.not_recommended || "待评估")}</span></td>
          <td><button type="button" class="text-action" data-recommendation-open="${index}">查看</button></td>
        </tr>`
      )
      .join("")}</tbody>
  </table></div>`;
}

function bindImplementationInteractions() {
  const state = analysisUiState.implementation;
  document.querySelectorAll("[data-ai-filter]").forEach((button) => {
    button.onclick = () => {
      state.filter = button.dataset.aiFilter;
      refreshAnalysisContent();
    };
  });
  document.querySelectorAll("[data-view-switch='implementation']").forEach((button) => {
    button.onclick = () => {
      state.view = button.dataset.value;
      refreshAnalysisContent();
    };
  });
  document.querySelectorAll("[data-recommendation-open]").forEach((row) => {
    row.onclick = (event) => {
      event.stopPropagation();
      if (event.target.closest(".evidence-trigger")) return;
      openRecommendationDrawer(Number(row.dataset.recommendationOpen));
    };
  });
}

function openRecommendationDrawer(index, editing = false) {
  const recommendation = activeAnalysis.result.implementation_recommendations[index];
  const classification = implementationClassification(recommendation);
  const responsibilities = implementationResponsibilities(recommendation);
  const body = editing
    ? `<div class="drawer-form">
        ${EditableField({ label: "功能点", name: "requirement_title", value: recommendation.requirement_title })}
        ${EditableField({ label: "实现方式", name: "recommended_type", value: recommendation.recommended_type, type: "select", options: Object.entries(implLabels) })}
        ${EditableField({ label: "判断理由", name: "reason", value: recommendation.reason, type: "textarea", rows: 5 })}
        ${EditableField({ label: "不建议事项", name: "not_recommended", value: recommendation.not_recommended, type: "textarea", rows: 4 })}
        ${EditableField({ label: "实施建议", name: "architecture_suggestion", value: recommendation.architecture_suggestion, type: "textarea", rows: 5 })}
      </div>`
    : `<div class="tag-row">${tag(classification.key, { [classification.key]: classification.label })}${tag(recommendation.recommended_type, implLabels)}</div>
      <div class="reading-block"><span class="field-label">适用性判断与理由</span><p>${esc(recommendation.reason || "")}</p></div>
      <div class="responsibility-grid stacked"><div><strong>AI 可以负责</strong>${bulletList(responsibilities.ai)}</div><div><strong>确定性系统负责</strong>${bulletList(responsibilities.system)}</div></div>
      <div class="reading-block"><span class="field-label">不建议事项</span><p>${esc(recommendation.not_recommended || "无")}</p></div>
      <div class="reading-block"><span class="field-label">主要风险</span>${bulletList(recommendation.risks || [])}</div>
      <div class="callout"><strong>实施建议</strong><p>${esc(recommendation.architecture_suggestion || "")}</p></div>
      ${EvidenceButton("implementation", index, evidenceFor("implementation", index))}`;
  DetailDrawer({
    eyebrow: editing ? "单条编辑" : "实现路径建议",
    title: recommendation.requirement_title || recommendation.requirement_temp_id,
    body,
    actions: editing
      ? '<button type="button" class="btn ghost" id="cancelRecommendationEdit">取消</button><button type="button" class="btn primary" id="saveRecommendationEdit">保存</button>'
      : '<button type="button" class="btn ghost" id="editRecommendation">编辑</button>',
    onReady: (root) => {
      bindEvidenceTriggers(root);
      if (editing) {
        root.querySelector("#cancelRecommendationEdit").onclick = () => openRecommendationDrawer(index);
        root.querySelector("#saveRecommendationEdit").onclick = async () => {
          Object.assign(recommendation, readEditFields(root));
          await persistAnalysisDraft("实现路径建议已保存");
          closeDrawer();
          refreshAnalysisContent();
        };
      } else {
        root.querySelector("#editRecommendation").onclick = () => openRecommendationDrawer(index, true);
      }
    },
  });
}

function analysisRisks(result) {
  const state = analysisUiState.risks;
  return `
    <section class="analysis-section">
      <div class="section-head"><div><div class="eyebrow">影响判断 + 决策责任</div><h2>风险与推进阻塞</h2></div></div>
      <div class="subtabs">
        <button type="button" class="${state.section === "risks" ? "active" : ""}" data-risk-section="risks">推进风险 <span>${result.risks.length}</span></button>
        <button type="button" class="${state.section === "questions" ? "active" : ""}" data-risk-section="questions">待决策事项 <span>${result.open_questions.length}</span></button>
      </div>
      ${state.section === "risks" ? riskList(result) : questionList(result)}
    </section>
  `;
}

function riskList(result) {
  const state = analysisUiState.risks;
  const entries = result.risks
    .map((risk, index) => ({ risk, index }))
    .filter(({ risk }) => state.severity === "all" || risk.severity === state.severity);
  return `
    ${FilterBar(`
      <label><span>风险等级</span><select id="riskSeverity">${selectOptions([["high", "高风险"], ["medium", "中风险"], ["low", "低风险"]], state.severity, "全部风险")}</select></label>
    `, `<span class="result-count">显示 ${entries.length} / ${result.risks.length} 条</span>`)}
    ${entries.length ? SummaryList(entries.map(({ risk, index }) => `
      <article class="summary-row risk-row" data-risk-open="${index}">
        <div class="summary-index">${String(index + 1).padStart(2, "0")}</div>
        <div class="summary-main">
          <h3>${esc(risk.title)}</h3>
          <div class="tag-row">${tag(risk.severity, { high: "高风险", medium: "中风险", low: "低风险" })}${tag("risk-type", { "risk-type": risk.type || "实施风险" })}${tag(risk.status || "todo", { todo: "待处理", monitoring: "持续观察", resolved: "已解决" })}</div>
          <p class="clamp-2">${esc(risk.description || "")}</p>
        </div>
        <div class="summary-actions">${EvidenceButton("risks", index, risk.evidence)}<span>›</span></div>
      </article>`).join("")) : '<div class="empty">没有符合筛选条件的风险。</div>'}
  `;
}

function questionList(result) {
  const state = analysisUiState.risks;
  const roles = [...new Set(result.open_questions.map((item) => item.target_role).filter(Boolean))].map((value) => [value, value]);
  const entries = result.open_questions
    .map((question, index) => ({ question, index }))
    .filter(({ question }) => {
      const status = question.status || "open";
      return (
        (state.priority === "all" || question.priority === state.priority) &&
        (state.questionStatus === "all" || status === state.questionStatus) &&
        (state.role === "all" || question.target_role === state.role)
      );
    });
  return `
    ${FilterBar(`
      <label><span>优先级</span><select id="questionPriority">${selectOptions([["high", "高优先级"], ["medium", "中优先级"], ["low", "低优先级"]], state.priority, "全部优先级")}</select></label>
      <label><span>当前状态</span><select id="questionStatus">${selectOptions([["open", "待决策"], ["resolved", "已决策"], ["paused", "暂缓"]], state.questionStatus, "全部状态")}</select></label>
      <label><span>建议确认对象</span><select id="questionRole">${selectOptions(roles, state.role, "全部对象")}</select></label>
    `, `<div class="row"><button type="button" class="text-action" id="expandAllQuestions">全部展开</button><button type="button" class="text-action" id="collapseAllQuestions">全部收起</button></div>`)}
    <div class="question-list">
      ${entries.length ? entries.map(({ question, index }, visibleIndex) => `
        <details class="question-card" data-question-index="${index}" ${state.expanded.has(index) || (visibleIndex === 0 && !state.expanded.size) ? "open" : ""}>
          <summary>
            <span class="record-index">${String(visibleIndex + 1).padStart(2, "0")} / ${String(entries.length).padStart(2, "0")}</span>
            <span class="question-summary">
              <strong>${esc(question.question)}</strong>
              <span class="tag-row">${PriorityTag(question.priority)}${tag(question.status || "open", { open: "待决策", resolved: "已决策", paused: "暂缓" })}</span>
              <span class="target-role">建议决策角色：${esc(question.target_role || "待补充")}</span>
            </span>
            <span class="disclosure">⌄</span>
          </summary>
          <div class="question-detail">
            <div class="reading-block"><span class="field-label">为什么需要决策</span><p>${esc(question.reason || "未说明")}</p></div>
            <div class="detail-footer">${EvidenceButton("open_questions", index, question.evidence)}<button type="button" class="text-action" data-question-edit="${index}">编辑</button></div>
          </div>
        </details>`).join("") : '<div class="empty">没有符合筛选条件的待决策事项。</div>'}
    </div>
  `;
}

function bindRiskInteractions() {
  const state = analysisUiState.risks;
  document.querySelectorAll("[data-risk-section]").forEach((button) => {
    button.onclick = () => {
      state.section = button.dataset.riskSection;
      refreshAnalysisContent();
    };
  });
  if (state.section === "risks") {
    document.querySelector("#riskSeverity").onchange = (event) => {
      state.severity = event.target.value;
      refreshAnalysisContent();
    };
    document.querySelectorAll("[data-risk-open]").forEach((row) => {
      row.onclick = (event) => {
        if (event.target.closest(".evidence-trigger")) return;
        openRiskDrawer(Number(row.dataset.riskOpen));
      };
    });
    return;
  }
  document.querySelector("#questionPriority").onchange = (event) => {
    state.priority = event.target.value;
    refreshAnalysisContent();
  };
  document.querySelector("#questionStatus").onchange = (event) => {
    state.questionStatus = event.target.value;
    refreshAnalysisContent();
  };
  document.querySelector("#questionRole").onchange = (event) => {
    state.role = event.target.value;
    refreshAnalysisContent();
  };
  document.querySelector("#expandAllQuestions").onclick = () => {
    state.expanded = new Set(activeAnalysis.result.open_questions.map((_, index) => index));
    refreshAnalysisContent();
  };
  document.querySelector("#collapseAllQuestions").onclick = () => {
    state.expanded = new Set();
    refreshAnalysisContent();
  };
  document.querySelectorAll("[data-question-index]").forEach((details) => {
    details.ontoggle = () => {
      const index = Number(details.dataset.questionIndex);
      details.open ? state.expanded.add(index) : state.expanded.delete(index);
    };
  });
  document.querySelectorAll("[data-question-edit]").forEach((button) => {
    button.onclick = (event) => {
      event.preventDefault();
      openQuestionDrawer(Number(button.dataset.questionEdit));
    };
  });
}

function openRiskDrawer(index, editing = false) {
  const risk = activeAnalysis.result.risks[index];
  const body = editing
    ? `<div class="drawer-form">
        ${EditableField({ label: "风险标题", name: "title", value: risk.title })}
        ${EditableField({ label: "风险类型", name: "type", value: risk.type })}
        <div class="grid two">
          ${EditableField({ label: "风险等级", name: "severity", value: risk.severity, type: "select", options: [["high", "高"], ["medium", "中"], ["low", "低"]] })}
          ${EditableField({ label: "状态", name: "status", value: risk.status || "todo", type: "select", options: [["todo", "待处理"], ["monitoring", "持续观察"], ["resolved", "已解决"]] })}
        </div>
        ${EditableField({ label: "完整说明", name: "description", value: risk.description, type: "textarea", rows: 6 })}
        ${EditableField({ label: "应对建议", name: "suggestion", value: risk.suggestion, type: "textarea", rows: 5 })}
      </div>`
    : `<div class="tag-row">${tag(risk.severity, { high: "高风险", medium: "中风险", low: "低风险" })}${tag("risk-type", { "risk-type": risk.type || "实施风险" })}${tag(risk.status || "todo", { todo: "待处理", monitoring: "持续观察", resolved: "已解决" })}</div>
      <div class="reading-block"><span class="field-label">风险说明</span><p>${esc(risk.description || "")}</p></div>
      <div class="callout"><strong>应对建议</strong><p>${esc(risk.suggestion || "待补充")}</p></div>
      ${EvidenceButton("risks", index, risk.evidence)}`;
  DetailDrawer({
    eyebrow: editing ? "单条编辑" : "风险详情",
    title: risk.title,
    body,
    actions: editing
      ? '<button type="button" class="btn ghost" id="cancelRiskEdit">取消</button><button type="button" class="btn primary" id="saveRiskEdit">保存</button>'
      : '<button type="button" class="btn ghost" id="editRisk">编辑</button>',
    onReady: (root) => {
      bindEvidenceTriggers(root);
      if (editing) {
        root.querySelector("#cancelRiskEdit").onclick = () => openRiskDrawer(index);
        root.querySelector("#saveRiskEdit").onclick = async () => {
          Object.assign(risk, readEditFields(root));
          await persistAnalysisDraft("风险已保存");
          closeDrawer();
          refreshAnalysisContent();
        };
      } else root.querySelector("#editRisk").onclick = () => openRiskDrawer(index, true);
    },
  });
}

function openQuestionDrawer(index, editing = false) {
  const question = activeAnalysis.result.open_questions[index];
  const body = editing
    ? `<div class="drawer-form">
        ${EditableField({ label: "问题", name: "question", value: question.question, type: "textarea", rows: 5 })}
        ${EditableField({ label: "原因", name: "reason", value: question.reason, type: "textarea", rows: 5 })}
        ${EditableField({ label: "建议决策角色", name: "target_role", value: question.target_role })}
        <div class="grid two">
          ${EditableField({ label: "优先级", name: "priority", value: question.priority, type: "select", options: [["high", "高"], ["medium", "中"], ["low", "低"]] })}
          ${EditableField({ label: "状态", name: "status", value: question.status || "open", type: "select", options: [["open", "待决策"], ["resolved", "已决策"], ["paused", "暂缓"]] })}
        </div>
      </div>`
    : `<div class="tag-row">${PriorityTag(question.priority)}${tag(question.status || "open", { open: "待决策", resolved: "已决策", paused: "暂缓" })}</div>
      <div class="reading-block"><span class="field-label">决策问题</span><p>${esc(question.question)}</p></div>
      <div class="reading-block"><span class="field-label">为什么需要决策</span><p>${esc(question.reason || "")}</p></div>
      <div class="callout"><strong>建议决策角色</strong><p>${esc(question.target_role || "待补充")}</p></div>
      ${EvidenceButton("open_questions", index, question.evidence)}`;
  DetailDrawer({
    eyebrow: editing ? "单条编辑" : "待决策事项",
    title: question.question,
    body,
    actions: editing
      ? '<button type="button" class="btn ghost" id="cancelQuestionEdit">取消</button><button type="button" class="btn primary" id="saveQuestionEdit">保存</button>'
      : '<button type="button" class="btn ghost" id="editQuestion">编辑</button>',
    onReady: (root) => {
      bindEvidenceTriggers(root);
      if (editing) {
        root.querySelector("#cancelQuestionEdit").onclick = () => openQuestionDrawer(index);
        root.querySelector("#saveQuestionEdit").onclick = async () => {
          Object.assign(question, readEditFields(root));
          await persistAnalysisDraft("待决策事项已保存");
          closeDrawer();
          refreshAnalysisContent();
        };
      } else root.querySelector("#editQuestion").onclick = () => openQuestionDrawer(index, true);
    },
  });
}

function analysisActions(result) {
  const state = analysisUiState.actions;
  const owners = [...new Set(result.action_items.map((item) => item.owner || "待补充"))].map((value) => [value, value]);
  let entries = result.action_items
    .map((action, index) => ({ action, index, status: actionStatus(action) }))
    .filter(({ action, status }) => {
      const missingDue = !action.due_date || action.due_date === "待补充";
      return (
        (state.status === "all" || status === state.status) &&
        (state.owner === "all" || (action.owner || "待补充") === state.owner) &&
        (state.due === "all" || (state.due === "missing" ? missingDue : !missingDue))
      );
    });
  if (state.sort === "owner") {
    entries = entries.sort((a, b) => String(a.action.owner || "").localeCompare(String(b.action.owner || ""), "zh-CN"));
  }
  if (state.sort === "due") {
    entries = entries.sort((a, b) => String(a.action.due_date || "9999").localeCompare(String(b.action.due_date || "9999"), "zh-CN"));
  }
  return `
    <section class="analysis-section">
      <div class="section-head">
        <div><div class="eyebrow">责任 · 时限 · 交付物</div><h2>行动闭环</h2></div>
        ${ViewModeSwitch("actions", [["compact", "紧凑模式"], ["expanded", "展开模式"]], state.view)}
      </div>
      ${FilterBar(`
        <label><span>状态</span><select id="actionStatus">${selectOptions([["todo", "待处理"], ["in_progress", "进行中"], ["done", "已完成"], ["paused", "暂缓"]], state.status, "全部状态")}</select></label>
        <label><span>负责人</span><select id="actionOwner">${selectOptions(owners, state.owner, "全部负责人")}</select></label>
        <label><span>截止时间</span><select id="actionDue">${selectOptions([["defined", "已设置"], ["missing", "待补充"]], state.due, "全部截止时间")}</select></label>
        <label><span>排序</span><select id="actionSort"><option value="default" ${state.sort === "default" ? "selected" : ""}>默认顺序</option><option value="owner" ${state.sort === "owner" ? "selected" : ""}>按负责人</option><option value="due" ${state.sort === "due" ? "selected" : ""}>按截止时间</option></select></label>
      `, `<span class="result-count">显示 ${entries.length} / ${result.action_items.length} 条</span>`)}
      <div class="table-wrap">
        <table class="table analysis-table action-table">
          <thead><tr><th>序号</th><th>状态</th><th>推进事项</th><th>负责人</th><th>截止时间</th><th>交付物</th><th>证据</th><th>操作</th></tr></thead>
          <tbody>
            ${entries.length ? entries.map(({ action, index, status }, visibleIndex) => `
              <tr data-action-open="${index}">
                <td><span class="record-index">${String(visibleIndex + 1).padStart(2, "0")}</span></td>
                <td>${tag(status, { todo: "待处理", in_progress: "进行中", done: "已完成", paused: "暂缓" })}</td>
                <td><strong class="clamp-2">${esc(action.content)}</strong>${state.view === "expanded" && (action.dependencies || []).length ? `<small>依赖：${esc(action.dependencies.join("、"))}</small>` : ""}</td>
                <td>${esc(action.owner || "待补充")}</td>
                <td>${esc(action.due_date || "待补充")}</td>
                <td><span class="clamp-2">${esc(action.deliverable || "待补充")}</span></td>
                <td>${EvidenceButton("action_items", index, action.evidence)}</td>
                <td><button type="button" class="text-action" data-action-open="${index}">查看</button></td>
              </tr>`).join("") : '<tr><td colspan="8"><div class="empty">没有符合筛选条件的推进任务。</div></td></tr>'}
          </tbody>
        </table>
      </div>
    </section>
  `;
}

function actionStatus(action) {
  const value = action.status || "todo";
  return { open: "todo", pending: "todo", doing: "in_progress", completed: "done" }[value] || value;
}

function bindActionInteractions() {
  const state = analysisUiState.actions;
  const bind = (selector, key) => {
    document.querySelector(selector).onchange = (event) => {
      state[key] = event.target.value;
      refreshAnalysisContent();
    };
  };
  bind("#actionStatus", "status");
  bind("#actionOwner", "owner");
  bind("#actionDue", "due");
  bind("#actionSort", "sort");
  document.querySelectorAll("[data-view-switch='actions']").forEach((button) => {
    button.onclick = () => {
      state.view = button.dataset.value;
      refreshAnalysisContent();
    };
  });
  document.querySelectorAll("[data-action-open]").forEach((row) => {
    row.onclick = (event) => {
      event.stopPropagation();
      if (event.target.closest(".evidence-trigger")) return;
      openActionDrawer(Number(row.dataset.actionOpen));
    };
  });
}

function openActionDrawer(index, editing = false) {
  const action = activeAnalysis.result.action_items[index];
  const status = actionStatus(action);
  const body = editing
    ? `<div class="drawer-form">
        ${EditableField({ label: "事项", name: "content", value: action.content, type: "textarea", rows: 6 })}
        <div class="grid two">
          ${EditableField({ label: "负责人", name: "owner", value: action.owner || "待补充" })}
          ${EditableField({ label: "状态", name: "status", value: status, type: "select", options: [["todo", "待处理"], ["in_progress", "进行中"], ["done", "已完成"], ["paused", "暂缓"]] })}
        </div>
        ${EditableField({ label: "截止时间", name: "due_date", value: action.due_date || "待补充" })}
        ${EditableField({ label: "交付物", name: "deliverable", value: action.deliverable || "" })}
      </div>`
    : `<div class="tag-row">${tag(status, { todo: "待处理", in_progress: "进行中", done: "已完成", paused: "暂缓" })}</div>
      <div class="reading-block"><span class="field-label">完整事项</span><p>${esc(action.content)}</p></div>
      <dl class="detail-grid">
        <div><dt>负责人</dt><dd>${esc(action.owner || "待补充")}</dd></div>
        <div><dt>截止时间</dt><dd>${esc(action.due_date || "待补充")}</dd></div>
        <div class="wide"><dt>交付物</dt><dd>${esc(action.deliverable || "待补充")}</dd></div>
      </dl>
      ${(action.dependencies || []).length ? `<div class="reading-block"><span class="field-label">前置依赖</span>${bulletList(action.dependencies)}</div>` : ""}
      ${EvidenceButton("action_items", index, action.evidence)}`;
  DetailDrawer({
    eyebrow: editing ? "单条编辑" : `行动任务 ${String(index + 1).padStart(2, "0")}`,
    title: action.content,
    body,
    actions: editing
      ? '<button type="button" class="btn ghost" id="cancelActionEdit">取消</button><button type="button" class="btn primary" id="saveActionEdit">保存</button>'
      : '<button type="button" class="btn ghost" id="editAction">编辑</button>',
    onReady: (root) => {
      bindEvidenceTriggers(root);
      if (editing) {
        root.querySelector("#cancelActionEdit").onclick = () => openActionDrawer(index);
        root.querySelector("#saveActionEdit").onclick = async () => {
          Object.assign(action, readEditFields(root));
          await persistAnalysisDraft("行动任务已保存");
          closeDrawer();
          refreshAnalysisContent();
        };
      } else root.querySelector("#editAction").onclick = () => openActionDrawer(index, true);
    },
  });
}

function analysisTranscript(meeting) {
  return `
    <section class="analysis-section">
      <div class="section-head"><div><div class="eyebrow">结论可追溯</div><h2>沟通原文与证据</h2></div><span class="result-count">${meeting.segments.length} 个段落</span></div>
      <div class="transcript-list">
        ${meeting.segments
          .map(
            (segment, index) => `<article class="transcript-item">
              <div class="summary-index">${String(index + 1).padStart(2, "0")}</div>
              <div><div class="evidence-meta"><strong>${esc(segment.speaker || "未知说话人")}</strong><span>${esc(segment.timestamp || `段落 ${segment.paragraph_no}`)}</span></div><p>${esc(segment.text)}</p></div>
            </article>`
          )
          .join("")}
      </div>
    </section>
  `;
}

async function render() {
  try {
    const path = location.pathname;
    if (!health.ok) health = await api("/api/health");
    if (path === "/" || path === "/projects") return renderProjects();
    if (path === "/projects/new") return renderProjectNew();
    let match = path.match(/^\/projects\/(\d+)$/);
    if (match) return renderProjectDetail(Number(match[1]));
    match = path.match(/^\/projects\/(\d+)\/meetings\/new$/);
    if (match) return renderMeetingNew(Number(match[1]));
    match = path.match(/^\/meetings\/(\d+)\/analyzing$/);
    if (match) return renderAnalyzing(Number(match[1]));
    match = path.match(/^\/meetings\/(\d+)\/analysis$/);
    if (match) return renderAnalysis(Number(match[1]));
    return renderProjects();
  } catch (error) {
    shell(`<div class="empty"><strong>页面加载失败</strong><p>${esc(error.message)}</p><button class="btn primary" onclick="location.reload()">重新加载</button></div>`);
  }
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-nav]");
  if (!link) return;
  event.preventDefault();
  nav(link.getAttribute("href"));
});

window.addEventListener("popstate", render);
render();
