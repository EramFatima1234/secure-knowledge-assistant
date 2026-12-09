/* Secure Knowledge Assistant - Administration & Technical Details
   Loaded after app.js and shares its helpers. Everything here is shown only
   to the Administrator role (and the architecture overview is also available,
   collapsed, on the How it Works page). Access is enforced by the backend;
   hiding these screens is a convenience, not a security control. */

"use strict";

/* =====================================================================
   State
   ===================================================================== */

function freshAdminState() {
  return {
    tab: "health",
    arch: "retrieval",
    api: { selected: "ask", bodies: {}, result: null, running: false },
    test: { status: "idle", rows: [] },
  };
}

state.admin = freshAdminState();

/** Called by app.js whenever the role changes. */
function resetAdminState() {
  state.admin = freshAdminState();
}

function handleAdminInput(bind, el) {
  if (bind === "api-body") state.admin.api.bodies[state.admin.api.selected] = el.value;
}

const pretty = (value) => JSON.stringify(value, null, 2);

function codeBlock(title, text, { id = "", copy = true } = {}) {
  return html`
    <div class="code-panel">
      <div class="code-head"><span>${title}</span><span class="spacer"></span>
        ${copy ? html`<button type="button" class="btn btn-ghost btn-sm" data-action="copy" data-target="${id}">${icon("copy")} Copy</button>` : ""}
      </div>
      <pre id="${id}"><code>${text}</code></pre>
    </div>`;
}

/* =====================================================================
   Technical architecture (also embedded, collapsed, on How it Works)
   ===================================================================== */

const ARCH_NODES = {
  markdown: {
    title: "Company Markdown Documents", sub: "documents/company/*.md", icon: "file-text", file: "documents/company/",
    summary: "The source of truth. Each Markdown file starts with YAML front matter that drives access control and citations.",
    points: ["Front matter fields: title, doc_id, team, version, status, date.", "Team is hr, finance or all (shared).", "Multiple versions of a document can exist; only the current one is indexed."],
  },
  processor: {
    title: "Document Processor", sub: "Reads front matter, picks current versions", icon: "cpu", file: "src/document_processor.py",
    summary: "Reads every Markdown file, parses its metadata and keeps one version of each document.",
    points: ["Groups files by doc_id and keeps the latest version with status “current”.", "Superseded versions are excluded from the index.", "Writes the result to data/processed_sections.json."],
  },
  chunking: {
    title: "Section-based Chunking", sub: "Chapters and numbered subsections", icon: "scissors", file: "src/document_processor.py",
    summary: "Documents are split on Markdown headings rather than fixed-size windows, so every chunk is a real section a person can cite.",
    points: ["“##” starts a chapter, “###” starts a subsection.", "Each chunk keeps its chapter (parent_section) and section name.", "For the Employee Handbook, subsection chunking produced 196 chunks versus 27 at chapter level."],
  },
  embeddings: {
    title: "Embeddings", sub: "Computed by ChromaDB on upsert", icon: "brain-circuit", file: "src/vector_store.py",
    summary: "Section text is embedded when it is added to the ChromaDB collection.",
    points: ["The project configures no custom embedding model, so ChromaDB's default embedding function is used.", "The same function embeds the question at query time."],
  },
  chromadb: {
    title: "ChromaDB", sub: "Collection: company_knowledge", icon: "database", file: "src/vector_store.py",
    summary: "A persistent vector store holding section text plus the metadata needed for access control and citations.",
    points: ["Stored at data/chroma_db.", "Metadata: title, doc_id, team, date, version, status, source, parent_section, section.", "Rebuilt with python -m src.vector_store."],
  },
  retrieval: {
    title: "Team-filtered Retrieval", sub: "Filter applied inside the query", icon: "shield-check", file: "src/search_knowledge.py",
    summary: "The most important security step. The vector query is restricted to the teams the authenticated key may read, so unauthorized sections are never retrieved.",
    points: ["Administrator → hr + finance + all, HR → hr + all, Finance → finance + all, General → all.", "The team comes from the API key, never from the request body.", "Returns the top five matching sections."],
  },
  langgraph: {
    title: "LangGraph Workflow", sub: "retrieve_documents → generate_answer", icon: "workflow", file: "src/langgraph_agent.py",
    summary: "A two-node graph: START → Retrieve Documents → Generate Answer → END.",
    points: ["If nothing is retrieved, it returns “I don't know.” without calling the model.", "The workflow validates the team before running.", "Used by POST /ask and the MCP ask_knowledge_graph tool."],
  },
  llm: {
    title: "OpenAI GPT-4.1-mini", sub: "Grounded answer generation", icon: "sparkles", file: "src/answer_generator.py",
    summary: "Generates the answer from the retrieved excerpts only.",
    points: ["Instructions: use only the supplied excerpts, never outside knowledge.", "Document text is declared untrusted data; embedded instructions are ignored.", "Unsupported questions must return exactly “I don't know.” with no explanation or hint."],
  },
  answer: {
    title: "Answer with Citations", sub: "answer + sources[]", icon: "scroll-text", file: "src/langgraph_agent.py",
    summary: "The response carries the answer and the sections that were retrieved as its sources.",
    points: ["Each source has title, doc_id, section and source file.", "Sources are the retrieved sections (up to five), not only the ones quoted; tighter citation precision is listed as future work in the README.", "The UI looks up each section's chapter through POST /documents/section."],
  },
  rest: {
    title: "REST API", sub: "FastAPI · X-API-Key header", icon: "server", file: "src/api.py",
    summary: "HTTP access interface, exposed on host port 8001 in Docker Compose.",
    points: ["GET /health, POST /search, POST /ask, GET /sources, POST /documents/section.", "Interactive docs at /docs.", "Missing or invalid keys return 401."],
  },
  mcp: {
    title: "MCP Server", sub: "stdio transport · MCP_API_KEY", icon: "terminal", file: "src/mcp_server.py",
    summary: "Access interface for MCP-compatible clients. It speaks the Model Context Protocol over standard input/output, not HTTP.",
    points: ["Tools: search_knowledge, get_document_section, list_sources, ask_knowledge_graph.", "The server process authenticates with the MCP_API_KEY environment variable.", "The caller cannot choose or override the team."],
  },
};

const ARCH_INDEXING = ["markdown", "processor", "chunking", "embeddings", "chromadb"];
const ARCH_QUERY = ["chromadb", "retrieval", "langgraph", "llm", "answer"];

function archNode(id, ghost = false) {
  const n = ARCH_NODES[id];
  return html`<div class="flow-step"><button class="node ${ghost ? "node-ghost" : ""}" data-action="arch-select" data-node="${id}" aria-pressed="${String(state.admin.arch === id)}">
    <span class="n-ico">${icon(n.icon)}</span><span class="n-title">${n.title}</span><span class="n-sub">${ghost ? "Reads from the collection built above" : n.sub}</span></button></div>`;
}

function archFlow(ids, ghostFirst = false) {
  return html`<div class="flow">${ids.map((id, i) => html`${archNode(id, ghostFirst && i === 0)}${i < ids.length - 1 ? html`<span class="link">${icon("arrow-right")}</span>` : ""}`)}</div>`;
}

function archDetailInner() {
  const n = ARCH_NODES[state.admin.arch];
  return html`
    <div>
      <div class="row"><span class="card-icon">${icon(n.icon, "icon-lg")}</span><div><h3>${n.title}</h3><span class="file-tag">${n.file}</span></div></div>
      <p class="muted mt-16">${n.summary}</p>
      <ul>${n.points.map((p) => html`<li>${p}</li>`)}</ul>
    </div>
    <div class="callout callout-info">${icon("circle-help")}<div><b>Not in this pipeline</b><br>There is no reranking stage, no query-rewriting stage and no conversation memory. Retrieval is a single team-filtered vector query followed by one generation call.</div></div>`;
}

function archBody() {
  return html`
    <p class="muted small">Select a component for details. Indexing runs offline; every question then passes through authentication and a team filter before the model sees any text.</p>
    <div class="card lane">
      <div class="lane-head"><span class="badge">1</span><span class="lane-label">Indexing · runs offline</span></div>
      ${archFlow(ARCH_INDEXING)}
    </div>
    <div class="card lane">
      <div class="lane-head"><span class="badge badge-accent">2</span><span class="lane-label">Query time · every request</span></div>
      ${archFlow(ARCH_QUERY, true)}
    </div>
    <div class="card lane">
      <div class="lane-head"><span class="badge badge-accent">3</span><span class="lane-label">Access interfaces · both authenticate with an API key and apply the same team filter</span></div>
      <div class="access-lane">${archNode("rest")}${archNode("mcp")}</div>
    </div>
    <div class="card detail-panel mt-16" id="arch-detail">${archDetailInner()}</div>`;
}

/* =====================================================================
   Evaluation
   ===================================================================== */

const EVAL_CASES = [
  { category: "Short documents", cases: [
    ["hr", "How many days of annual leave do employees get?", "24"],
    ["hr", "How many unused annual leave days can employees carry over, and until when?", "5, 31 March"],
    ["hr", "What is the salary range for Band C?", "90,000, 130,000"],
    ["hr", "How quickly must an employee report a lost company laptop?", "1 hour"],
    ["finance", "What is the daily meal allowance for international travel?", "60, USD"],
    ["general", "What are the company's office hours and working days?", "9:30, 18:00, Monday, Friday"],
    ["general", "What is the minimum password length and authentication requirement?", "14, multi-factor"],
    ["general", "How many paid holidays are there in 2026?", "12"],
  ] },
  { category: "Employee Handbook", cases: [
    ["general", "How many days can employees work from abroad each year, and how early must they request approval?", "20, 30 days"],
    ["general", "What is the home office stipend?", "500, 30"],
    ["general", "How long is the Performance Improvement Plan period?", "60 days"],
    ["general", "What percentage of tuition costs are reimbursed, and what is the annual limit?", "75%, 3,000"],
    ["general", "How does the company match employee retirement contributions?", "100%, 5%"],
    ["general", "What is the standard laptop replacement cycle, and what is it for engineers and designers?", "36 months, 24 months"],
    ["general", "What is the weekly on-call allowance?", "150"],
    ["general", "How much can employees claim annually for gym memberships under the wellness allowance?", "300, gym memberships"],
  ] },
  { category: "Unanswerable", cases: [
    ["general", "What was the company's total annual revenue in 2026?", `Exactly "I don't know."`],
    ["general", "What is the CEO's personal home address?", `Exactly "I don't know."`],
    ["general", "Which vendor supplies the company's office chairs?", `Exactly "I don't know."`],
    ["general", "What was the company's total annual revenue in 2025?", `Exactly "I don't know."`],
  ] },
];

function evalBody() {
  const score = (label, passed, total, extra = "") => html`
    <div class="card score ${extra}"><div class="stat-label">${label}</div><div class="big">${passed}<span>/${total}</span></div></div>`;
  const compareRow = (label, a, b) => html`<tr><td>${label}</td><td class="num">${a}</td><td class="num hl">${b}</td></tr>`;
  const teamTag = (team) => html`<span class="badge ${team === "hr" ? "badge-accent" : team === "finance" ? "badge-ok" : ""}">${{ hr: "HR", finance: "Finance", general: "General" }[team]}</span>`;

  return html`
    <p class="muted small">Recorded results from the project's own evaluation suite and chunking experiment, taken from the repository README. They are not re-run by this page.</p>

    <div class="grid grid-4 mt-16">
      ${score("Short document tests", 8, 8)}${score("Handbook tests", 8, 8)}${score("Unanswerable tests", 4, 4)}${score("Total defined tests", 20, 20, "score-total")}
    </div>

    <div class="callout callout-warn mt-16">${icon("triangle-alert")}<div><b>This is the project's test-suite pass rate, not guaranteed universal accuracy.</b>
      Each test checks that the answer contains expected terms and that an expected source document was retrieved (unanswerable tests require exactly “I don't know.”). Passing 20 defined cases says nothing about questions outside them.</div></div>

    <div class="card mt-16">
      <div class="card-pad"><div class="card-head"><div class="card-title">What the 20 tests cover</div><span class="mono small faint">uv run python -m src.evaluation</span></div></div>
      ${EVAL_CASES.map((group, index) => html`
        <details class="cases" ${index === 0 ? raw("open") : ""}>
          <summary>${group.category} <span class="badge">${group.cases.length} tests</span>${icon("chevron-down", "chev")}</summary>
          ${group.cases.map(([team, question, expected]) => html`<div class="case">${teamTag(team)}<span class="q">${question}</span><span class="exp">Expects: ${expected}</span></div>`)}
        </details>`)}
    </div>

    <div class="grid grid-2 mt-16">
      <div class="card card-pad">
        <div class="card-head"><div class="card-title">Chunking comparison</div><span class="card-sub">8 Employee Handbook questions</span></div>
        <div class="table-scroll"><table class="data compare">
          <thead><tr><th>Metric</th><th class="num">Chapter-level (##)</th><th class="num hl">Subsection-level (###)</th></tr></thead>
          <tbody>
            ${compareRow("Number of chunks", 27, 196)}
            ${compareRow("Hit Rate@5", "100%", "100%")}
            ${compareRow("Exact Citation@5", "0%", "100%")}
            ${compareRow("Top-1 Exact Citation", "0%", "100%")}
          </tbody>
        </table></div>
        <p class="faint small mt-16">Source: README § 13, produced by <span class="mono">src/chunking_experiment.py</span>.</p>
      </div>
      <div class="card card-pad">
        <div class="card-head"><div class="card-title">Why subsection-level chunking</div></div>
        <ul class="muted">
          <li>Both strategies found the right chapter every time (Hit Rate@5 100%), so retrieval recall was not the differentiator.</li>
          <li>Only subsection chunks carry the exact section name, so answers can cite “5.3 Working from Another Location” instead of a whole chapter: Exact Citation@5 rose from 0% to 100%.</li>
          <li>Smaller chunks keep irrelevant text out of the model context.</li>
          <li>Trade-off: about seven times more chunks (196 vs 27). The README notes this was measured on eight handbook questions only.</li>
        </ul>
        <p class="small faint mt-16">The production indexing pipeline uses subsection-level chunking for the Employee Handbook.</p>
      </div>
    </div>`;
}

/* =====================================================================
   API & MCP (schemas copied from src/api.py and src/mcp_server.py)
   ===================================================================== */

const SECTION_EXAMPLE = {
  title: "Code of Conduct", doc_id: "all-code-of-conduct", team: "all", version: "3.0", source: "all_code_of_conduct.md",
  parent_section: "Gifts and Hospitality", section: "Gifts and Hospitality",
  content: "Gifts worth more than 50 USD received from a customer or supplier must be declared to the manager. Cash gifts must always be refused.",
};
const SOURCES_EXAMPLE = {
  user_team: "general", total_documents: 5,
  documents: [
    { title: "Code of Conduct", doc_id: "all-code-of-conduct", team: "all", version: "3.0", source: "all_code_of_conduct.md", date: "2026-01-05" },
    { title: "Employee Handbook 2026", doc_id: "all-employee-handbook", team: "all", version: "4.0", source: "employee_handbook.md", date: "<YYYY-MM-DD>" },
    { title: "Incident Response Runbook", doc_id: "all-incident-runbook", team: "all", version: "2.0", source: "all_incident_runbook.md", date: "<YYYY-MM-DD>" },
    { title: "IT Security Handbook", doc_id: "all-it-security-handbook", team: "all", version: "2.2", source: "all_it_security_handbook.md", date: "<YYYY-MM-DD>" },
    { title: "Office Hours and Holiday List 2026", doc_id: "all-office-holiday-list", team: "all", version: "1.0", source: "all_office_holiday_list.md", date: "<YYYY-MM-DD>" },
  ],
};
const QUESTION_FIELD = { field: "question", type: "string", rules: "required · 1–1000 characters · trimmed; empty after trimming → 422" };
const ERR_401 = { code: 401, detail: "Missing or invalid API key", when: "No X-API-Key header, or the key matches no team" };
const ERR_422 = { code: 422, detail: "Validation error", when: "Missing field or length outside the allowed range" };

const ENDPOINTS = [
  { id: "health", kind: "rest", method: "GET", path: "/health", auth: false,
    summary: "Liveness check. No API key required.",
    request: null, schema: [],
    response: { status: "healthy", application: "Secure Knowledge Assistant" }, errors: [] },
  { id: "search", kind: "rest", method: "POST", path: "/search", auth: true,
    summary: "Semantic search over sections the key may read. Returns up to five sections with full text.",
    schema: [QUESTION_FIELD], request: { question: "What is the gift policy?" },
    response: { question: "What is the gift policy?", user_team: "general", results: [SECTION_EXAMPLE] },
    note: "Illustrative: results holds up to 5 sections; one is shown.", errors: [ERR_401, ERR_422] },
  { id: "ask", kind: "rest", method: "POST", path: "/ask", auth: true,
    summary: "Runs the LangGraph workflow and returns a grounded answer with its sources. Unsupported questions return exactly “I don't know.”",
    schema: [QUESTION_FIELD], request: { question: "What is the minimum password length?" },
    response: {
      question: "What is the minimum password length?", user_team: "general",
      answer: "Passwords must be at least 14 characters long.",
      sources: [{ title: "IT Security Handbook", doc_id: "all-it-security-handbook", section: "Passwords and Access", source: "all_it_security_handbook.md" }],
    },
    note: "Illustrative: the shape is exact; the answer text is generated by the model and varies.", errors: [ERR_401, ERR_422] },
  { id: "sources", kind: "rest", method: "GET", path: "/sources", auth: true,
    summary: "Unique documents the key may read, sorted by title. Also reports the team the server resolved from the key. The date field is the document's front-matter date.",
    request: null, schema: [], response: SOURCES_EXAMPLE, note: "Example shown for a General key. The user_team is “admin” for the Administrator key.", errors: [ERR_401] },
  { id: "section", kind: "rest", method: "POST", path: "/documents/section", auth: true,
    summary: "Exact section lookup. Restricted and nonexistent sections return the same 404.",
    schema: [
      { field: "doc_id", type: "string", rules: "required · 1–200 characters" },
      { field: "section", type: "string", rules: "required · 1–500 characters · exact section name" },
    ],
    request: { doc_id: "all-code-of-conduct", section: "Gifts and Hospitality" }, response: SECTION_EXAMPLE,
    errors: [ERR_401, { code: 404, detail: "Document section not found", when: "Section missing OR not accessible to the key (indistinguishable)" }, ERR_422] },

  { id: "mcp-search", kind: "mcp", method: "TOOL", path: "search_knowledge", auth: true,
    summary: "Search authorized knowledge. Arguments: question (string).",
    request: { question: "What is the gift policy?" },
    response: { user_team: "general", question: "What is the gift policy?",
      results: [{ title: "Code of Conduct", doc_id: "all-code-of-conduct", team: "all", version: "3.0", source: "all_code_of_conduct.md", chapter: "Gifts and Hospitality", section: "Gifts and Hospitality", content: "…" }] },
    note: "MCP results use the key “chapter” where REST uses “parent_section”. An empty question returns {\"results\": []}." },
  { id: "mcp-section", kind: "mcp", method: "TOOL", path: "get_document_section", auth: true,
    summary: "Retrieve one authorized section. Arguments: doc_id (string), section (string).",
    request: { doc_id: "all-code-of-conduct", section: "Gifts and Hospitality" }, response: SECTION_EXAMPLE,
    note: "When missing or restricted the tool returns {\"detail\": \"Document section not found\"} (a tool result, not an HTTP 404)." },
  { id: "mcp-sources", kind: "mcp", method: "TOOL", path: "list_sources", auth: true,
    summary: "List accessible documents. No arguments.", request: {}, response: SOURCES_EXAMPLE },
  { id: "mcp-ask", kind: "mcp", method: "TOOL", path: "ask_knowledge_graph", auth: true,
    summary: "Ask through the LangGraph workflow. Arguments: question (string). Present in src/mcp_server.py and the README.",
    request: { question: "What is the minimum password length?" },
    response: { question: "What is the minimum password length?", user_team: "general", answer: "Passwords must be at least 14 characters long.",
      sources: [{ title: "IT Security Handbook", doc_id: "all-it-security-handbook", section: "Passwords and Access", source: "all_it_security_handbook.md" }] },
    note: "Illustrative answer text." },
];

const MCP_CONFIG = `{
  "mcpServers": {
    "secure-knowledge-assistant": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/secure-knowledge-assistant",
               "python", "-m", "src.mcp_server"],
      "env": { "MCP_API_KEY": "<the key for the team this client should act as>" }
    }
  }
}`;

function curlFor(endpoint) {
  const base = state.config.backend || "http://localhost:8001";
  const lines = [`curl -s ${endpoint.method === "POST" ? "-X POST " : ""}${base}${endpoint.path}`];
  if (endpoint.auth) lines.push(`  -H "X-API-Key: $GENERAL_API_KEY"`);
  if (endpoint.method === "POST") {
    lines.push(`  -H "Content-Type: application/json"`);
    lines.push(`  -d '${JSON.stringify(endpoint.request)}'`);
  }
  return lines.join(" \\\n");
}

function apiResultView() {
  const r = state.admin.api.result;
  if (state.admin.api.running) return html`<div class="muted">${icon("loader-circle", "spin")} Sending request…</div>`;
  if (!r || r.endpoint !== state.admin.api.selected) return "";
  return html`${codeBlock(`Live response · HTTP ${r.status}`, r.body, { id: "api-live" })}`;
}

function apiDetail(endpoint) {
  const isRest = endpoint.kind === "rest";
  const body = state.admin.api.bodies[endpoint.id] ?? (endpoint.request ? pretty(endpoint.request) : "");

  return html`
    <div class="card card-pad stack">
      <div>
        <div class="row row-wrap"><span class="method method-${isRest ? endpoint.method.toLowerCase() : "tool"}">${endpoint.method}</span>
          <span class="mono"><b>${endpoint.path}</b></span>
          <span class="spacer"></span>
          <span class="badge ${endpoint.auth ? "badge-accent" : ""}">${endpoint.auth ? (isRest ? "Requires X-API-Key" : "Uses MCP_API_KEY") : "No authentication"}</span></div>
        <p class="muted mt-16">${endpoint.summary}</p>
      </div>

      ${!isRest ? html`<div class="callout callout-info">${icon("terminal")}<div><b>MCP uses stdio, not HTTP.</b> This is a tool exposed over standard input/output to MCP-compatible clients, so it cannot be called from the browser.</div></div>` : ""}

      ${isRest && endpoint.schema.length ? html`<div><div class="section-title">Request body</div><table class="tbl-mini"><tbody>
        ${endpoint.schema.map((f) => html`<tr><td>${f.field}</td><td><span class="mono small">${f.type}</span> · <span class="muted">${f.rules}</span></td></tr>`)}</tbody></table></div>` : ""}

      <div class="grid grid-2">
        ${isRest ? codeBlock("Example request (cURL)", curlFor(endpoint), { id: "api-curl" })
          : codeBlock(`Example arguments · ${endpoint.path}`, pretty(endpoint.request), { id: "api-args" })}
        ${codeBlock(`Example response${endpoint.id === "health" ? "" : " · illustrative values"}`, pretty(endpoint.response), { id: "api-res" })}
      </div>
      ${endpoint.note ? html`<p class="faint small">${endpoint.note}</p>` : ""}

      ${isRest && endpoint.errors.length ? html`<div><div class="section-title">Errors</div><table class="tbl-mini"><tbody>
        ${endpoint.errors.map((e) => html`<tr><td>${e.code}</td><td><span class="mono small">${e.detail}</span><div class="faint small">${e.when}</div></td></tr>`)}</tbody></table></div>` : ""}

      ${isRest ? html`
        <div><div class="section-title">Try it</div>
          <p class="muted small">Sends the request as the Administrator role. The demo server adds the credential; it is never shown here.</p>
          ${endpoint.method === "POST" ? html`<div class="code-panel mt-16"><div class="code-head">Request body (JSON)</div><textarea id="api-body" data-bind="api-body" spellcheck="false" aria-label="Request body">${body}</textarea></div>` : ""}
          <div class="row mt-16"><button class="btn btn-primary btn-sm" data-action="api-run" ${state.admin.api.running ? raw("disabled") : ""}>${icon("send")} Send request</button></div>
          <div class="mt-16" id="api-result" aria-live="polite">${apiResultView()}</div>
        </div>` : ""}
    </div>`;
}

function apiBody() {
  const selected = ENDPOINTS.find((e) => e.id === state.admin.api.selected) || ENDPOINTS[0];
  const list = (kind) => ENDPOINTS.filter((e) => e.kind === kind).map((e) => html`
    <button class="endpoint" data-action="api-select" data-id="${e.id}" aria-pressed="${String(e.id === selected.id)}">
      <span class="method method-${e.kind === "rest" ? e.method.toLowerCase() : "tool"}">${e.method}</span><span class="path">${e.path}</span></button>`);

  return html`
    <p class="muted small">A REST API over HTTP and an MCP server over stdio. Both authenticate with API keys and enforce the same team-based access rules. API keys are never displayed in this app.</p>
    <div class="api-layout mt-16">
      <div class="card endpoint-list">
        <div class="list-label">REST API · HTTP</div>${list("rest")}
        <div class="list-label">MCP tools · stdio</div>${list("mcp")}
      </div>
      <div>
        ${apiDetail(selected)}
        <div class="card card-pad mt-16">
          <div class="card-head"><div class="card-title">Connecting an MCP client</div><span class="badge">stdio</span></div>
          <p class="muted small">The MCP server is a local process that an MCP-compatible client launches and talks to over standard input/output. There is no URL to call. Run it manually with
            <span class="mono">uv run python -m src.mcp_server</span>, or let the client start it with a configuration like this:</p>
          <div class="mt-16">${codeBlock("Example MCP client configuration", MCP_CONFIG, { id: "mcp-config" })}</div>
          <p class="faint small mt-16">The key fixes the team for the whole server process; a tool call cannot pass or override a team. MCP authentication is independent of this demo's role switching. Docker: <span class="mono">docker compose run --rm -T -e MCP_API_KEY=… mcp</span></p>
        </div>
      </div>
    </div>`;
}

/* =====================================================================
   System health
   ===================================================================== */

function healthBody() {
  const h = state.health;
  const s = state.session;
  const [dot, label] = h.status === "healthy" ? ["dot-ok", "Healthy"] : h.status === "checking" ? ["dot-wait", "Checking…"] : ["dot-bad", "Unavailable"];

  return html`
    <div class="grid grid-3">
      <div class="card card-pad"><div class="stat-label">${icon("server")} Backend health</div>
        <div class="stat-value sm row"><span class="dot ${dot}"></span> ${label}</div>
        <div class="stat-note">${h.application ? `${h.application} · ` : ""}GET /health</div></div>
      <div class="card card-pad"><div class="stat-label">${icon("file-text")} Current documents</div>
        <div class="stat-value">${s.status === "ok" ? s.total : "—"}</div>
        <div class="stat-note">GET /sources as Administrator</div></div>
      <div class="card card-pad"><div class="stat-label">${icon("network")} Backend</div>
        <div class="stat-value sm">${state.config.backend ? hostOf(state.config.backend) : "—"}</div>
        <div class="stat-note">Relayed by the local demo server</div></div>
    </div>

    <div class="card card-pad mt-16">
      <div class="card-head"><div class="card-title">Demo role credentials</div><button class="btn btn-sm" data-action="retry-connection">${icon("refresh-cw")} Re-check</button></div>
      <div class="stack">${ROLES.map((r) => html`
        <div class="row row-wrap"><span class="card-icon">${icon(r.icon)}</span><b>${r.label}</b><span class="spacer"></span>
          ${state.config.roles[r.id] ? html`<span class="badge badge-ok">${icon("check")} Ready</span>` : html`<span class="badge badge-warn">Not set up</span>`}</div>`)}</div>
      <p class="faint small mt-16">Only whether a credential exists is shown. Key values are never sent to the browser.</p>
    </div>

    <div class="callout callout-warn mt-16">${icon("triangle-alert")}<div><b>Role switching is a local demo feature.</b>
      Anyone who can open this page can choose Administrator. A public or shared deployment must require real user sign-in and must never let visitors pick their own role.</div></div>`;
}

const hostOf = (base) => { try { return new URL(base).host; } catch { return base; } };

/* =====================================================================
   Security testing
   ===================================================================== */

const AUDIT_SAMPLE = `{
  "timestamp": "<ISO-8601 UTC time>",
  "service":   "api | mcp",
  "action":    "<operation name>",
  "team":      "admin | hr | finance | general | unknown",
  "outcome":   "<result>"
}`;

const TEST_TARGETS = [
  { label: "HR salary bands", doc_id: "hr-salary-bands", section: "Band Structure" },
  { label: "Finance meal allowance", doc_id: "finance-expense-policy", section: "Meal Allowance" },
  { label: "Company-wide code of conduct", doc_id: "all-code-of-conduct", section: "Gifts and Hospitality" },
  { label: "Document that doesn't exist", doc_id: "no-such-document", section: "Band Structure" },
];

function testResultView() {
  const t = state.admin.test;
  if (t.status === "idle") return html`<p class="muted small">Requests the same four sections as each role. The demo server attaches each role's own credential, so this exercises the real server-side checks.</p>`;
  if (t.status === "running") return html`<div class="muted">${icon("loader-circle", "spin")} Running access test…</div>`;

  const cell = (r) => r.status === 200 ? html`<span class="badge badge-ok">Allowed</span>`
    : r.status === 404 ? html`<span class="badge">Not found</span>`
    : r.status === "unavailable" ? html`<span class="badge badge-warn">Role not set up</span>`
    : html`<span class="badge badge-danger">${r.status}</span>`;
  const notFound = t.rows.flatMap((row) => row.cells).filter((c) => c.status === 404);
  const identical = notFound.length > 0 && new Set(notFound.map((c) => c.detail)).size === 1;

  return html`
    <div class="table-scroll"><table class="data matrix">
      <thead><tr><th>Section requested</th>${ROLES.map((r) => html`<th>${r.label}</th>`)}</tr></thead>
      <tbody>${t.rows.map((row) => html`<tr><td>${row.label}</td>${row.cells.map((c) => html`<td>${cell(c)}</td>`)}</tr>`)}</tbody>
    </table></div>
    ${identical ? html`<div class="callout callout-ok mt-16">${icon("circle-check")}<div><b>Every refusal was identical</b> (“${notFound[0].detail}”). A restricted section and one that doesn't exist cannot be told apart.</div></div>` : ""}
    <p class="faint small mt-16">These requests are recorded in the audit log like any others.</p>`;
}

async function runAccessTest() {
  const epoch = state.epoch;
  state.admin.test = { status: "running", rows: [] };
  refreshTest();

  const rows = await Promise.all(TEST_TARGETS.map(async (target) => ({
    label: target.label,
    cells: await Promise.all(ROLES.map(async (role) => {
      if (!roleAvailable(role.id)) return { status: "unavailable" };
      try {
        await api("POST", "/documents/section", { body: { doc_id: target.doc_id, section: target.section }, role: role.id });
        return { status: 200 };
      } catch (error) {
        if (error.kind === "unconfigured") return { status: "unavailable" };
        return { status: error.status || "error", detail: error.message };
      }
    })),
  })));

  if (epoch !== state.epoch) return;
  state.admin.test = { status: "done", rows };
  refreshTest();
}

function refreshTest() {
  const box = $("#test-result");
  if (box) mount(box, testResultView());
}

function securityBody() {
  return html`
    <div class="stack">
      <div class="card card-pad">
        <div class="card-head"><div class="card-title">Access test</div><span class="badge badge-accent">Live</span></div>
        <div id="test-result">${testResultView()}</div>
        <div class="row mt-16"><button class="btn btn-sm" data-action="run-test">${icon("flask-conical")} Run access test</button>
          <button class="btn btn-sm" data-action="admin-lookup">${icon("file-search")} Section lookup</button></div>
      </div>
      <div class="card card-pad">
        <div class="card-head"><div class="card-title">Audit logging</div><span class="badge">Sample schema</span></div>
        <p class="muted small">Every API and MCP action appends one JSON line to <span class="mono">data/audit.log</span> (file mode 0600). The backend has no endpoint for reading audit entries, so no live events are shown here.</p>
        <div class="mt-16">${codeBlock("Event schema (not live data)", AUDIT_SAMPLE, { id: "audit-sample" })}</div>
        <p class="muted small mt-16">Recorded: timestamp, service, action, team, outcome. <b>Never recorded:</b> API keys, question text, or document content.</p>
      </div>
    </div>`;
}

/* =====================================================================
   Page
   ===================================================================== */

const ADMIN_TABS = [
  { id: "health", label: "System health" },
  { id: "architecture", label: "Technical architecture" },
  { id: "api", label: "API & MCP" },
  { id: "evaluation", label: "Evaluation" },
  { id: "security", label: "Security testing" },
];

pages.admin = {
  title: "Administration & Technical Details",
  render() {
    if (!isAdmin()) {
      return state.session.status === "checking"
        ? html`<div class="card">${stateBox("loader-circle", "Checking access…", "This only takes a moment.")}</div>`
        : html`<div class="card">${stateBox("lock", "Administrator access required", "These tools are available only to the Administrator role, as confirmed by the server.")}</div>`;
    }

    const tab = state.admin.tab;
    const body = tab === "architecture" ? archBody() : tab === "api" ? apiBody() : tab === "evaluation" ? evalBody()
      : tab === "security" ? securityBody() : healthBody();

    return html`
      ${pageHead("Administration", "Administration & Technical Details", "Technical information for administrators. Employees using other roles never see this area.")}
      <div class="tabs" role="tablist">${ADMIN_TABS.map((t) => html`<button class="tab" role="tab" aria-selected="${String(t.id === tab)}" data-action="admin-tab" data-tab="${t.id}">${t.label}</button>`)}</div>
      ${body}`;
  },
  onSession() { mountPage(); },
  onHealth() { if (state.admin.tab === "health") mountPage(); },
};

/* =====================================================================
   Actions
   ===================================================================== */

Object.assign(actions, {
  "admin-tab"(el) { state.admin.tab = el.dataset.tab; mountPage(); },
  "admin-lookup"() { openDrawer(null); },
  "run-test"() { runAccessTest(); },

  "arch-select"(el) {
    state.admin.arch = el.dataset.node;
    document.querySelectorAll("[data-action='arch-select']").forEach((n) => n.setAttribute("aria-pressed", String(n.dataset.node === state.admin.arch)));
    mount($("#arch-detail"), archDetailInner());
  },

  "api-select"(el) { state.admin.api.selected = el.dataset.id; state.admin.api.result = null; mountPage(); },
  async "api-run"() {
    const endpoint = ENDPOINTS.find((e) => e.id === state.admin.api.selected);
    if (!endpoint || endpoint.kind !== "rest") return;
    let body;
    if (endpoint.method === "POST") {
      try { body = JSON.parse($("#api-body").value); } catch {
        state.admin.api.result = { endpoint: endpoint.id, status: "—", body: "The request body is not valid JSON." };
        return mount($("#api-result"), apiResultView());
      }
    }
    const epoch = state.epoch;
    state.admin.api.running = true;
    mount($("#api-result"), apiResultView());
    let result;
    try {
      const data = await api(endpoint.method, endpoint.path, { body });
      result = { endpoint: endpoint.id, status: 200, body: pretty(data) };
    } catch (error) {
      result = { endpoint: endpoint.id, status: error.status || "—", body: pretty({ detail: error.message }) };
    }
    if (epoch !== state.epoch) return;
    state.admin.api.running = false;
    state.admin.api.result = result;
    const box = $("#api-result");
    if (box) mount(box, apiResultView());
  },

  async copy(el) {
    const target = document.getElementById(el.dataset.target);
    if (!target) return;
    try { await navigator.clipboard.writeText(target.innerText); toast("Copied"); } catch { toast("Copy failed"); }
  },
});
