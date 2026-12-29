// GDPR Shield operator console. Plain JavaScript, no dependencies, no external resources.
// Rules: server text is inserted with textContent (never innerHTML); the admin key lives in sessionStorage only;
// nothing typed in the playground is written anywhere except the operator's own screen.
(function () {
  "use strict";

  // ---------------------------------------------------------------- helpers
  const main = document.getElementById("main");
  const keyInput = document.getElementById("admin-key");
  const themeInput = document.getElementById("theme");
  const KEY_STORE = "gds-admin-key";
  const THEME_STORE = "gds-theme";

  function h(tag, props, ...children) {
    const node = document.createElement(tag);
    if (props) {
      for (const [name, value] of Object.entries(props)) {
        if (value === undefined || value === null || value === false) continue;
        if (name === "class") node.className = value;
        else if (name === "text") node.textContent = String(value);
        else if (name.startsWith("on") && typeof value === "function") node.addEventListener(name.slice(2), value);
        else node.setAttribute(name, value === true ? "" : String(value));
      }
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function pageHead(title, lead, actions) {
    return h("header", { class: "page-head" },
      h("div", { class: "panel-head" },
        h("h1", { text: title, tabindex: "-1" }),
        actions ? h("div", { class: "actions" }, actions) : null),
      h("p", { class: "lead", text: lead }));
  }

  function notice(kind, title, body) {
    return h("div", { class: "notice " + (kind || ""), role: kind === "error" ? "alert" : "status" },
      title ? h("strong", { text: title }) : null,
      body ? h("span", { text: body }) : null);
  }

  function empty(title, body) {
    return h("div", { class: "empty" },
      h("strong", { text: title }),
      body ? h("span", { text: body }) : null);
  }

  function badge(action) {
    const label = action || "-";
    return h("span", { class: "badge " + (["allow", "mask", "block"].includes(action) ? action : "") , text: label });
  }

  function table(caption, columns, rows, options) {
    const opts = options || {};
    const head = h("thead", null, h("tr", null, columns.map((col) =>
      h("th", { scope: "col", class: col.num ? "num" : null, text: col.label }))));
    const body = h("tbody", null, rows.map((cells, index) => h("tr", opts.rowProps ? opts.rowProps(cells, index) : null,
      cells.map((cell, index) => h("td", { class: [columns[index].num ? "num" : null, columns[index].nowrap ? "nowrap" : null].filter(Boolean).join(" ") || null },
        cell)))));
    return h("div", { class: "table-wrap" },
      h("table", { class: opts.tight ? "table-tight" : null },
        caption ? h("caption", { text: caption }) : null, head, body));
  }

  function kvList(pairs) {
    const list = h("dl", { class: "kv" });
    for (const [label, value] of pairs) {
      list.append(h("dt", { text: label }), h("dd", null, value === undefined || value === null || value === "" ? "-" : value));
    }
    return list;
  }

  function fmtTime(ts) {
    if (!ts) return "-";
    return String(ts).replace("T", " ").replace(/\+00:00$/, "").slice(0, 19) + " UTC";
  }
  function fmt(value, digits) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "-";
    return Number(value).toFixed(digits === undefined ? 3 : digits);
  }
  function fmtInt(value) {
    return value === null || value === undefined ? "-" : String(value);
  }
  // Audit fields arrive as lists in most rows but may be a single string; accept both.
  function listText(value) {
    if (Array.isArray(value)) return value.length ? value.join(", ") : "-";
    return value === null || value === undefined || value === "" ? "-" : String(value);
  }
  function sumBy(items, fn) {
    return items.reduce((total, item) => total + (Number(fn(item)) || 0), 0);
  }
  function short(hash) {
    return hash ? String(hash).slice(0, 12) : "-";
  }

  // ---------------------------------------------------------------- API client
  const MESSAGES = {
    unauthorised: "The admin key was not accepted. Check the key in the sidebar.",
    evaluation_dataset_withheld: "The development evaluation dataset is withheld from this release, so no new run can be recorded in this instance. The Run button is disabled. See docs/benchmark-summary.md for what is withheld and why.",
    forbidden: "That key is for the client API, not the admin console. Use the admin key.",
    invalid_request: "The request was rejected because one or more fields are not valid.",
    invalid_range: "The end date is before the start date.",
    policy_invalid: "The policy was not saved because it could not be read or does not match the policy schema.",
    request_too_large: "The request is larger than the gateway accepts.",
    blocked_by_policy: "The text contains a type the policy blocks. Nothing was forwarded to a provider.",
    detection_unavailable: "Detection is unavailable, so nothing was analysed or forwarded.",
    masking_failed: "Masking failed, so nothing was forwarded to a provider.",
    provider_timeout: "The provider did not answer in time.",
    provider_error: "The provider returned an error.",
    provider_unavailable: "The provider could not be reached. The request was not completed and no reply was returned.",
    model_not_found: "The provider does not have the requested model. Check the model name in the configuration.",
    reply_scan_unavailable: "The provider reply could not be checked, so it was withheld.",
    streaming_not_supported: "Streaming is not supported. Send stream set to false.",
    provider_reply_blocked: "The provider reply contained a blocked type and was withheld.",
    audit_unavailable: "The audit log could not be written, so the request was refused.",
    policy_missing: "No policy is stored. The gateway refuses requests until one is saved.",
    policy_invalid_stored: "The stored policy cannot be read. The gateway refuses requests until it is fixed.",
  };

  class ApiError extends Error {
    constructor(code, message, requestId) {
      super(message);
      this.code = code;
      this.requestId = requestId || null;
    }
  }
  class KeyMissing extends Error {}

  function adminKey() {
    return keyInput.value.trim();
  }

  async function api(method, path, body) {
    const key = adminKey();
    if (!key) throw new KeyMissing("Enter the admin key in the sidebar to load this page.");
    const headers = { Authorization: "Bearer " + key };
    const init = { method: method, headers: headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (networkError) {
      throw new ApiError("network", "Could not reach the gateway. Check that it is running.");
    }
    let data = null;
    try {
      data = await response.json();
    } catch (parseError) {
      data = null;
    }
    if (!response.ok) {
      const code = data && data.error && data.error.code ? data.error.code : "http_" + response.status;
      let message = MESSAGES[code] || "The request failed (" + code + ").";
      if (code === "policy_invalid" && data.error.reason) {
        message += " Reason: " + data.error.reason + ".";
      }
      const requestId = data && data.error && data.error.request_id ? data.error.request_id : null;
      throw new ApiError(code, message, requestId);
    }
    return data;
  }

  // Titles name the action that failed; the default is for page loads.
  function errorNode(error, title) {
    if (error instanceof KeyMissing) {
      return notice("warn", "Admin key needed", error.message);
    }
    if (error.code === "unauthorised" || error.code === "forbidden") {
      return notice("warn", "Admin key not accepted", error.message || "The admin key was not accepted.");
    }
    const body = (error.message || "Unknown error.") +
      (error.requestId ? " Request ID " + error.requestId + " is on the audit row." : "");
    return notice("error", title || "Could not load this page", body);
  }

  // ---------------------------------------------------------------- state shared between renders
  let flash = null;             // { kind, title, body } shown once after a re-render
  const requestFilters = { limit: 200, status: "all", route: "all" };
  let selectedRequestId = null;
  const evidenceForm = { start: "", end: "" };

  // ---------------------------------------------------------------- views
  const VIEWS = {
    overview: { title: "Overview", build: buildOverview },
    playground: { title: "Privacy Playground", build: buildPlayground },
    requests: { title: "Request Inspector", build: buildRequests },
    policy: { title: "Policy Studio", build: buildPolicy },
    evaluation: { title: "Evaluation Lab", build: buildEvaluationView },
    evidence: { title: "Privacy Evidence", build: buildEvidence },
    api: { title: "API reference", build: buildApiDocs },
  };

  const LEADS = {
    overview: "Counts from the most recent audit rows, the current policy and the latest evaluation run. Metadata only.",
    playground: "Paste synthetic text to see what is detected and what a provider would receive. Analyse only sends nothing to a provider.",
    requests: "Metadata for recent requests: route, status, provider, counts and timings. The gateway stores no request text, detected values or provider replies.",
    policy: "The YAML policy decides what happens to each detected type. Saving creates a new version. Later requests use it, and earlier versions stay listed.",
    evaluation: "Runs the synthetic development dataset (withheld from this public release) through the current detector and policy. The dataset was used for tuning, so these figures describe development behaviour only.",
    evidence: "Control-evidence export for a date range, built from metadata-only audit rows. Files are written on the server. This is not a certification or a finding of compliance.",
    api: "The gateway accepts OpenAI-style chat requests on one route. Only the routes listed here exist. Any other path returns 404 and is never forwarded.",
  };

  let renderToken = 0;
  let authFailed = false;       // the last page load failed on the admin key; a key change may fix it

  async function render(moveFocus) {
    const token = ++renderToken;
    const route = (location.hash.replace(/^#\/?/, "").split("?")[0]) || "overview";
    const view = VIEWS[route] || VIEWS.overview;
    const key = route in VIEWS ? route : "overview";

    for (const link of document.querySelectorAll("#nav a")) {
      if (link.dataset.route === key) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    document.title = "GDPR Shield console: " + view.title;
    const group = GROUPS[key];
    crumbs.replaceChildren(document.createTextNode((group || "Console") + " / "), h("strong", { text: view.title }));

    const shell = h("div", { class: "page" }, pageHead(view.title, LEADS[key] || ""));
    const loading = h("p", { class: "loading", role: "status", text: "Loading…" });
    shell.append(loading);
    main.replaceChildren(shell);

    let content;
    authFailed = false;
    try {
      content = await view.build();
    } catch (error) {
      authFailed = error instanceof KeyMissing || error.code === "unauthorised" || error.code === "forbidden";
      content = errorNode(error);
    }
    if (token !== renderToken) return;
    if (authFailed && app.classList.contains("collapsed")) setCollapsed(false);

    const children = [pageHead(view.title, LEADS[key] || "", view.actions ? view.actions() : null)];
    if (flash) {
      children.push(notice(flash.kind, flash.title, flash.body));
      flash = null;
    }
    children.push(content);
    shell.replaceChildren(...children);
    main.replaceChildren(shell);
    refreshHealth();
    if (moveFocus) {
      // After a navigation, move focus to the page heading so keyboard and screen reader users land on the new page.
      const heading = main.querySelector("h1");
      if (heading) heading.focus({ preventScroll: true });
    }
  }

  // Overview -----------------------------------------------------------------------------
  // Every figure below is computed from the audit rows, policy and evaluation endpoints that already exist.
  // Nothing is extrapolated, and no time series is drawn because the API does not provide one.
  function outcomeOf(row) {
    if (row.error_code === "blocked_by_policy") return "blocked";
    if (row.status === 200) return "answered";
    if (row.error_code === "unauthorised" || row.error_code === "forbidden" || row.status === 401 || row.status === 403) return "refused";
    return "other";
  }
  const OUTCOMES = [
    { key: "answered", label: "Answered (200)", seg: "seg-ok" },
    { key: "blocked", label: "Blocked by policy (422)", seg: "seg-warn" },
    { key: "refused", label: "Refused for authentication", seg: "seg-muted" },
    { key: "other", label: "Other errors", seg: "seg-danger" },
  ];
  function percentOf(part, total) {
    return total ? (Math.round((part / total) * 1000) / 10).toFixed(1) + "%" : "-";
  }
  function kpi(label, value, note, small) {
    return h("div", { class: "kpi" },
      h("span", { class: "kpi-label", text: label }),
      h("span", { class: small ? "kpi-value small-value" : "kpi-value", text: value }),
      note ? h("span", { class: "kpi-note", text: note }) : null);
  }

  async function buildOverview() {
    if (!adminKey()) throw new KeyMissing("Enter the admin key in the sidebar to load this page.");
    const [audit, policy, runs] = await Promise.all([
      api("GET", "/admin/audit?limit=200"),
      api("GET", "/admin/policy"),
      api("GET", "/admin/evaluation/runs"),
    ]);
    const rows = audit.rows || [];
    const total = rows.length;
    const latestRun = (runs.runs || [])[0];
    const counts = { answered: 0, blocked: 0, refused: 0, other: 0 };
    rows.forEach((r) => { counts[outcomeOf(r)] += 1; });
    const restored = sumBy(rows, (r) => r.restored_count);
    const unresolved = sumBy(rows, (r) => r.unrestored_count);
    const latencies = rows.filter((r) => r.status === 200 && typeof r.latency_ms === "number")
      .map((r) => r.latency_ms).sort((a, b) => a - b);
    const medianLatency = latencies.length ? latencies[Math.floor((latencies.length - 1) / 2)] : null;

    const kpis = h("div", { class: "kpis" },
      kpi("Requests loaded", total ? String(total) : "0", total ? "Most recent 200 audit rows at most" : "No rows yet"),
      kpi("Answered", String(counts.answered), total ? percentOf(counts.answered, total) + " of loaded rows" : "-"),
      kpi("Blocked by policy", String(counts.blocked), total ? percentOf(counts.blocked, total) + " of loaded rows" : "-"),
      kpi("Placeholders restored", String(restored), unresolved ? unresolved + " not resolved" : "None left unresolved"),
      kpi("Median latency (answered)", medianLatency === null ? "-" : fmt(medianLatency, 1) + " ms", "From the loaded audit rows", false),
      kpi("Active policy", "v" + policy.version, policy.policy.mode + " mode, default " + policy.policy.default_action, true));

    let outcomePanel;
    if (!total) {
      outcomePanel = empty("No requests recorded yet.", "Requests sent through the Privacy Playground or the /v1 API appear here as metadata rows.");
    } else {
      const bar = h("div", { class: "bar", role: "img", "aria-label": "Outcome shares of the loaded rows: " + OUTCOMES.map((o) => o.label + " " + counts[o.key]).join(", ") + "." });
      OUTCOMES.forEach((o) => {
        if (counts[o.key]) bar.append(h("span", { class: o.seg, style: "width:" + ((counts[o.key] / total) * 100).toFixed(2) + "%" }));
      });
      outcomePanel = h("div", { class: "stack-tight" },
        bar,
        h("ul", { class: "legend" }, OUTCOMES.map((o) => h("li", null,
          h("span", { class: "sw " + o.seg, "aria-hidden": "true" }),
          h("span", { text: o.label }),
          h("span", { class: "count", text: counts[o.key] + " (" + percentOf(counts[o.key], total) + ")" })))),
        h("p", { class: "table-note", text: "Counts cover the " + total + " most recent loaded rows. This is a snapshot of recorded outcomes, not a time series." }));
    }

    const actionTotals = { allow: 0, mask: 0, block: 0 };
    const entityTotals = {};
    rows.forEach((row) => {
      Object.entries(row.action_counts || {}).forEach(([action, n]) => { actionTotals[action] = (actionTotals[action] || 0) + n; });
      Object.entries(row.entity_counts || {}).forEach(([type, n]) => { entityTotals[type] = (entityTotals[type] || 0) + n; });
    });
    const entityRows = Object.entries(entityTotals).sort((a, b) => b[1] - a[1]);
    const detectionPanel = h("section", { class: "panel", "aria-labelledby": "ov-detect-h" },
      h("div", { class: "panel-head" }, h("h2", { id: "ov-detect-h", text: "Detection activity" }),
        h("div", { class: "actions" }, badge("allow"), h("span", { class: "help num", text: actionTotals.allow + " allow" }),
          badge("mask"), h("span", { class: "help num", text: actionTotals.mask + " mask" }),
          badge("block"), h("span", { class: "help num", text: actionTotals.block + " block" }))),
      entityRows.length
        ? table(null, [{ label: "Entity type" }, { label: "Detections", num: true }], entityRows.slice(0, 12).map(([t, n]) => [h("code", { text: t }), n]), { tight: true })
        : empty("No detections in the loaded rows.", "Detection counts appear here after requests that contain personal data are analysed."));

    const systemPanel = h("section", { class: "panel", "aria-labelledby": "ov-sys-h" },
      h("h2", { id: "ov-sys-h", text: "Gateway and providers" }),
      kvList([
        ["Gateway", h("span", { class: "status-pill" }, h("span", { class: "dot ok", "aria-hidden": "true" }), h("span", { id: "ov-health", text: "Checking /health…" }))],
        ["Routes", "gds-mock (offline mock, no model), gds-ollama (local Ollama)"],
        ["Provider probes", "Not run by this console. Availability is shown only when a request is made."],
        ["Latest evaluation", latestRun ? "Run " + latestRun.id + " recorded" : (runs.dataset_available === false ? "None recorded. The development dataset is withheld from this release." : "None recorded yet.")],
      ]),
      h("div", { class: "actions", style: "margin-top:12px" },
        h("a", { class: "button", href: "#/policy", text: "Policy Studio" }),
        h("a", { class: "button", href: "#/evaluation", text: "Evaluation Lab" })));

    const recent = rows.slice(0, 8);
    const recentPanel = h("section", { class: "panel", "aria-labelledby": "ov-recent-h" },
      h("div", { class: "panel-head" }, h("h2", { id: "ov-recent-h", text: "Recent requests" }),
        h("a", { href: "#/requests", text: "Open Request Inspector" })),
      recent.length
        ? table(null,
          [{ label: "Time (UTC)", nowrap: true }, { label: "Route" }, { label: "Status", num: true }, { label: "Outcome" }, { label: "Latency ms", num: true }],
          recent.map((r) => [fmtTime(r.ts_utc), h("code", { text: r.route }), fmtInt(r.status), h("span", { class: "badge " + (outcomeOf(r) === "answered" ? "allow" : outcomeOf(r) === "blocked" ? "block" : ""), text: outcomeOf(r) }), fmt(r.latency_ms, 1)]),
          { tight: true })
        : empty("No requests recorded yet.", "Send a request from the Privacy Playground to see a row here."));

    return h("div", { class: "stack" },
      kpis,
      h("div", { class: "split ov-split" },
        h("section", { class: "panel", "aria-labelledby": "ov-outcome-h" },
          h("h2", { id: "ov-outcome-h", text: "Outcomes of recent requests" }),
          h("div", { style: "margin-top:12px" }, outcomePanel)),
        systemPanel),
      detectionPanel,
      recentPanel);
  }

  // Privacy Playground (flagship) ---------------------------------------------------------------
  // The workflow is shown in order: detect, decide, mask, send, restore, audit. Highlights are drawn from the
  // start and end offsets the analysis returns, using textContent only.
  const PROVIDER_LABEL = { "gds-mock": "Mock provider (offline, no model)", "gds-ollama": "Ollama (local model)" };

  function annotate(text, entities) {
    const out = h("div", { class: "annotated" });
    const spans = (entities || [])
      .filter((e) => Number.isInteger(e.start) && Number.isInteger(e.end) && e.start >= 0 && e.end > e.start && e.end <= text.length && text.slice(e.start, e.end) === e.value)
      .sort((a, b) => a.start - b.start);
    let cursor = 0;
    for (const e of spans) {
      if (e.start < cursor) continue; // an overlapping span is shown once, by the first span
      if (e.start > cursor) out.append(text.slice(cursor, e.start));
      out.append(h("span", {
        class: "ent " + (e.action || ""),
        title: e.type + ", " + (e.action || "-") + ", score " + fmt(e.score, 2),
        text: text.slice(e.start, e.end),
      }));
      cursor = e.end;
    }
    if (cursor < text.length) out.append(text.slice(cursor));
    if (!text.length) out.append(h("span", { class: "muted", text: "No text." }));
    return out;
  }

  function annotationLegend() {
    return h("div", { class: "annotated-legend" },
      h("span", { class: "chip" }, h("i", { style: "background: var(--mark-mask)" }), "Masked"),
      h("span", { class: "chip" }, h("i", { style: "background: var(--mark-block)" }), "Blocked by policy"),
      h("span", { class: "chip" }, h("i", { style: "background: var(--mark-allow)" }), "Allowed"),
      h("span", { text: "Hover a highlight for its type and score." }));
  }

  // The masked text carries one placeholder per masked span, in text order. Pair them only when the counts agree.
  function placeholdersFor(maskedText, entities) {
    const tokens = (maskedText || "").match(/<[A-Z_]+_\d+_[0-9a-f]+>/g) || [];
    const masked = (entities || []).filter((e) => e.action === "mask").sort((a, b) => a.start - b.start);
    return tokens.length === masked.length ? masked.map((e, i) => tokens[i]) : null;
  }

  function step(number, title, aside, ...body) {
    return h("div", { class: "step" },
      h("div", { class: "step-title" }, h("span", { class: "n", text: number }), h("span", { text: title }),
        aside ? h("span", { class: "aside", text: aside }) : null),
      body);
  }

  function entityTable(entities, maskedText) {
    if (!entities.length) {
      return empty("No personal data detected above the policy threshold.",
        "The text would be forwarded unchanged under the current policy. This does not guarantee that the text contains no personal data; the detectors cover the types listed in the policy.");
    }
    const placeholders = placeholdersFor(maskedText, entities);
    let index = 0;
    return table(null, [
      { label: "Type", nowrap: true }, { label: "Value" }, { label: "Score", num: true }, { label: "Action" }, { label: "Placeholder" },
    ], entities.map((e) => {
      // Only a masked value has a placeholder. A blocked request forwards nothing; an allowed value is left as it is.
      const cell = e.action === "mask"
        ? h("code", { text: placeholders ? placeholders[index++] : "-" })
        : h("span", { class: "muted", text: e.action === "block" ? "not forwarded" : "unchanged" });
      return [h("code", { text: e.type }), e.value, fmt(e.score, 2), badge(e.action), cell];
    }), { tight: true });
  }

  function decisionBox(kind, title, body) {
    return h("div", { class: "decision " + kind, role: kind === "block" ? "alert" : "status" },
      h("strong", { text: title }), h("span", { text: body }));
  }

  async function auditRowFor(requestId) {
    if (!requestId) return null;
    try {
      const audit = await api("GET", "/admin/audit?limit=20");
      return (audit.rows || []).find((r) => r.request_id === requestId) || null;
    } catch (error) {
      return null;
    }
  }

  async function buildPlayground() {
    const textInput = h("textarea", { id: "pg-text", rows: "7", maxlength: "20000", "aria-describedby": "pg-count", placeholder: "Paste synthetic text. Example: a support ticket with a name, an e-mail address and an IBAN." });
    const langSelect = h("select", { id: "pg-lang" },
      h("option", { value: "", text: "Detect automatically" }),
      h("option", { value: "en", text: "English" }),
      h("option", { value: "de", text: "German" }),
      h("option", { value: "fr", text: "French" }));
    const modelSelect = h("select", { id: "pg-model" },
      h("option", { value: "gds-mock", text: "Mock provider (offline)" }),
      h("option", { value: "gds-ollama", text: "Ollama (local model)" }));
    const count = h("span", { id: "pg-count", class: "help char-count", text: "0 of 20,000 characters" });
    textInput.addEventListener("input", () => {
      count.textContent = textInput.value.length.toLocaleString("en-GB") + " of 20,000 characters";
    });
    const status = h("p", { class: "status-line", role: "status", "aria-live": "polite" });
    const analyseButton = h("button", { type: "button", text: "Analyse only" });
    const runButton = h("button", { type: "button", class: "primary", text: "Analyse, mask and send" });
    const resultArea = h("div", { class: "results", "aria-live": "polite" },
      h("div", { class: "lineage", "aria-label": "Workflow" },
        h("span", { text: "Input" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Detection" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Policy" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Masking" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Provider" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Restore" }), h("span", { class: "arrow", text: "→" }),
        h("span", { text: "Audit (metadata)" })),
      h("div", { style: "margin-top:12px" }, empty("Nothing analysed yet.", "Each step appears here in order: what was detected, what the policy decided, what a provider would receive, and what the caller gets back.")));

    function payload() {
      const body = { text: textInput.value };
      if (langSelect.value) body.language = langSelect.value;
      return body;
    }
    function setBusy(busy) {
      analyseButton.disabled = busy;
      runButton.disabled = busy;
    }

    function renderAnalysis(text, data) {
      const entities = data.entities || [];
      const hasMask = entities.some((e) => e.action === "mask");
      const kind = data.blocked ? "block" : (hasMask ? "mask" : "allow");
      const headline = data.blocked ? "Blocked by policy" : (hasMask ? "Masked before forwarding" : "Forwarded unchanged under this policy");
      const detail = data.blocked
        ? "A block rule matched. Nothing would be forwarded, and the gateway returns an error with a request ID."
        : "Policy version " + data.policy_version + ", " + data.mode + " mode. " + entities.length + " detected value(s) above the threshold. Nothing was sent to a provider.";
      return [
        step("01", "Detected in your text", "Language " + data.language, annotate(text, entities), annotationLegend()),
        step("02", "Policy decisions", null, decisionBox(kind, headline, detail), entityTable(entities, data.masked_text)),
        step("03", "Upstream payload", data.blocked ? "Not produced" : "Masked",
          data.blocked
            ? h("p", { class: "help", text: "Nothing forwarded. A blocked request never produces a masked payload." })
            : h("pre", { class: "out", text: data.masked_text })),
      ];
    }

    analyseButton.addEventListener("click", async () => {
      const text = textInput.value;
      setBusy(true);
      status.textContent = "Analysing…";
      try {
        const data = await api("POST", "/admin/playground/analyze", payload());
        resultArea.replaceChildren(...renderAnalysis(text, data));
        status.textContent = "Analysis complete. Nothing was sent to a provider.";
      } catch (error) {
        resultArea.replaceChildren(errorNode(error, "Analysis not completed"));
        status.textContent = error.message || "The analysis failed.";
      } finally {
        setBusy(false);
      }
    });

    runButton.addEventListener("click", async () => {
      const text = textInput.value;
      setBusy(true);
      status.textContent = "Analysing, then sending through the gateway…";
      let analysis = null;
      try {
        analysis = await api("POST", "/admin/playground/analyze", payload());
        const body = payload();
        body.model = modelSelect.value;
        const data = await api("POST", "/admin/playground/run", body);
        const audit = await auditRowFor(data.request_id);
        const timing = audit
          ? h("div", { class: "timing" },
            h("span", null, "Latency ", h("strong", { text: fmt(audit.latency_ms, 1) + " ms" })),
            h("span", null, "Status ", h("strong", { text: fmtInt(audit.status) })),
            h("span", null, "Placeholders restored ", h("strong", { text: fmtInt(audit.restored_count) })),
            h("span", null, "Policy version ", h("strong", { text: fmtInt(audit.policy_version) })))
          : h("p", { class: "help", text: "The audit row is not loaded yet. Open the Request Inspector to see it." });
        resultArea.replaceChildren(
          ...renderAnalysis(text, analysis),
          step("04", "Sent to the provider (masked)", "Gateway to " + (PROVIDER_LABEL[modelSelect.value] || modelSelect.value),
            h("pre", { class: "out", text: data.provider_input })),
          step("05", "Model response, with placeholders", "Status: answered", h("pre", { class: "out", text: data.provider_reply_with_placeholders })),
          step("06", "Restored for the caller", "Only this request's placeholders", h("pre", { class: "out", text: data.restored_reply })),
          step("07", "Audit record", "Metadata only", h("p", { class: "help", text: "Request ID " + data.request_id + ". The row holds counts, codes, versions and timings. It never holds the text." }), timing));
        status.textContent = "Done. The reply was restored for the caller.";
      } catch (error) {
        const audit = await auditRowFor(error.requestId);
        const blocked = error.code === "blocked_by_policy";
        const parts = [errorNode(error, blocked ? "Blocked by policy" : "Request not completed")];
        if (blocked && analysis) parts.push(...renderAnalysis(text, analysis));
        parts.push(h("p", { class: "help", text: "Nothing reached a model in this path. The audit row for this request (if written) is metadata only." }));
        if (audit) {
          parts.push(h("div", { class: "timing" },
            h("span", null, "Status ", h("strong", { text: fmtInt(audit.status) })),
            h("span", null, "Error code ", h("strong", { text: audit.error_code || "-" })),
            h("span", null, "Latency ", h("strong", { text: fmt(audit.latency_ms, 1) + " ms" }))));
        }
        resultArea.replaceChildren(...parts);
        status.textContent = error.message || "The request failed.";
      } finally {
        setBusy(false);
      }
    });

    return h("div", { class: "pg" },
      h("section", { class: "editor", "aria-labelledby": "pg-input-h" },
        h("div", { class: "editor-head" },
          h("h2", { id: "pg-input-h", text: "Synthetic input" }),
          h("div", { class: "field", style: "flex: 0 0 170px" }, h("label", { for: "pg-lang", text: "Language" }), langSelect),
          h("div", { class: "field", style: "flex: 0 0 200px" }, h("label", { for: "pg-model", text: "Provider" }), modelSelect)),
        h("div", null, h("label", { for: "pg-text", class: "visually-hidden", text: "Text to analyse" }), textInput),
        h("div", { class: "editor-foot" },
          h("div", { class: "stack-tight", style: "gap:2px" }, count,
            h("span", { class: "help", text: "Use synthetic text only. Results are shown on this screen; they are not written to audit rows or logs." })),
          h("div", { class: "actions" }, analyseButton, runButton)),
        h("div", { style: "padding: 0 14px 12px; background: var(--surface-sunken)" }, status)),
      h("section", { class: "panel", "aria-labelledby": "pg-result-h", style: "min-width: 0" },
        h("div", { class: "panel-head" }, h("h2", { id: "pg-result-h", text: "Result" }),
          h("span", { class: "help", text: "Each step is a real API response." })),
        resultArea));
  }

  // Request Inspector -----------------------------------------------------------------------
  async function buildRequests() {
    const audit = await api("GET", "/admin/audit?limit=" + requestFilters.limit);
    const rows = audit.rows || [];
    const routes = Array.from(new Set(rows.map((r) => r.route).filter(Boolean))).sort();

    const statusSelect = h("select", { id: "rq-status" },
      h("option", { value: "all", text: "All statuses" }),
      h("option", { value: "200", text: "200 answered" }),
      h("option", { value: "4xx", text: "4xx refused by the gateway" }),
      h("option", { value: "5xx", text: "5xx server or provider error" }),
      h("option", { value: "pending", text: "Pending (no final status)" }));
    statusSelect.value = requestFilters.status;
    const routeSelect = h("select", { id: "rq-route" },
      h("option", { value: "all", text: "All routes" }),
      routes.map((route) => h("option", { value: route, text: route })));
    routeSelect.value = requestFilters.route;
    const limitSelect = h("select", { id: "rq-limit" },
      [50, 100, 200, 500].map((n) => h("option", { value: String(n), text: "Latest " + n })));
    limitSelect.value = String(requestFilters.limit);

    const countLine = h("p", { class: "table-note", role: "status" });
    const tableHolder = h("div");
    const detailHolder = h("div");

    function matches(row) {
      if (requestFilters.status !== "all") {
        if (requestFilters.status === "pending") { if (row.status !== null && row.status !== undefined) return false; }
        else if (requestFilters.status === "4xx") { if (!(row.status >= 400 && row.status < 500)) return false; }
        else if (requestFilters.status === "5xx") { if (!(row.status >= 500)) return false; }
        else if (String(row.status) !== requestFilters.status) return false;
      }
      if (requestFilters.route !== "all" && row.route !== requestFilters.route) return false;
      return true;
    }

    function renderDetail(row) {
      if (!row) {
        detailHolder.replaceChildren(empty("No request selected.", "Choose Inspect on a row to see its metadata here."));
        return;
      }
      const counts = (obj) => {
        const entries = Object.entries(obj || {});
        return entries.length
          ? table(null, [{ label: "Name" }, { label: "Count", num: true }], entries.map(([k, v]) => [k, v]), { tight: true })
          : h("p", { class: "muted", text: "None recorded." });
      };
      detailHolder.replaceChildren(
        h("h2", { text: "Request metadata", tabindex: "-1" }),
        kvList([
          ["Request ID", h("code", { text: row.request_id })],
          ["Time (UTC)", fmtTime(row.ts_utc)],
          ["Route", row.route],
          ["Status", fmtInt(row.status)],
          ["Error code", row.error_code || "-"],
          ["Provider", row.provider || "-"],
          ["Model", row.model || "-"],
          ["Policy version", fmtInt(row.policy_version)],
          ["Mode", row.mode || "-"],
          ["Languages", listText(row.languages)],
          ["Latency (ms)", fmt(row.latency_ms, 1)],
          ["Placeholders restored", fmtInt(row.restored_count)],
          ["Placeholders not resolved", fmtInt(row.unrestored_count)],
          ["Replies redacted", fmtInt(row.reply_redacted_count)],
        ]),
        h("h3", { text: "Detections by type" }), counts(row.entity_counts),
        h("h3", { text: "Actions applied" }), counts(row.action_counts),
        h("p", { class: "help", text: "This row holds counts, codes, versions and timings. It cannot hold request text, detected values or provider replies." }));
    }

    function renderTable() {
      const visible = rows.filter(matches);
      countLine.textContent = "Showing " + visible.length + " of " + rows.length + " loaded rows.";
      if (!rows.length) {
        tableHolder.replaceChildren(empty("No requests recorded yet.", "Send a request from the Privacy Playground or the /v1 API. Each one adds a metadata row here."));
        renderDetail(null);
        return;
      }
      if (!visible.length) {
        tableHolder.replaceChildren(empty("No requests match these filters.", "Change the status or route filter to see other rows."));
        renderDetail(null);
        return;
      }
      if (!visible.some((r) => r.request_id === selectedRequestId)) selectedRequestId = null;
      const rowNodes = visible.map((row) => {
        const selected = row.request_id === selectedRequestId;
        const inspect = h("button", {
          type: "button", class: "quiet", "aria-pressed": String(selected),
          "aria-label": "Inspect request " + row.request_id.slice(0, 8),
          text: selected ? "Selected" : "Inspect",
          onclick: () => {
            selectedRequestId = row.request_id;
            renderTable();
            const heading = detailHolder.querySelector("h2");
            if (heading) heading.focus();
          },
        });
        return [fmtTime(row.ts_utc), h("code", { text: row.route }), fmtInt(row.status), row.provider || "-", row.error_code || "-", fmt(row.latency_ms, 1), inspect];
      });
      const tbl = table(null,
        [{ label: "Time (UTC)", nowrap: true }, { label: "Route" }, { label: "Status", num: true }, { label: "Provider" },
          { label: "Error code" }, { label: "Latency ms", num: true }, { label: "Detail" }],
        rowNodes, {
          rowProps: (cells, index) => ({ "data-selected": String(visible[index].request_id === selectedRequestId) }),
        });
      tableHolder.replaceChildren(tbl);
      renderDetail(visible.find((r) => r.request_id === selectedRequestId) || null);
    }

    function onFilter() {
      requestFilters.status = statusSelect.value;
      requestFilters.route = routeSelect.value;
      renderTable();
    }
    statusSelect.addEventListener("change", onFilter);
    routeSelect.addEventListener("change", onFilter);
    limitSelect.addEventListener("change", () => {
      requestFilters.limit = Number(limitSelect.value);
      render();
    });

    renderTable();
    return h("div", { class: "stack" },
      h("section", { class: "panel" },
        h("div", { class: "form-row" },
          h("div", { class: "field" }, h("label", { for: "rq-status", text: "Status" }), statusSelect),
          h("div", { class: "field" }, h("label", { for: "rq-route", text: "Route" }), routeSelect),
          h("div", { class: "field" }, h("label", { for: "rq-limit", text: "Rows loaded" }), limitSelect)),
        countLine),
      h("section", { class: "panel", "aria-label": "Requests" }, tableHolder),
      h("section", { class: "panel", "aria-label": "Selected request" }, detailHolder));
  }

  // Policy Studio ------------------------------------------------------------------------------
  async function buildPolicy() {
    const [current, versions] = await Promise.all([
      api("GET", "/admin/policy"),
      api("GET", "/admin/policy/versions"),
    ]);
    const policy = current.policy;
    const original = current.yaml;

    const editor = h("textarea", { id: "pol-yaml", class: "mono-input", rows: "18", spellcheck: "false", "aria-describedby": "pol-dirty" });
    editor.value = original;
    const dirty = h("p", { id: "pol-dirty", class: "help", role: "status" });
    const saveMessage = h("div", { role: "status" });
    const saveButton = h("button", { type: "button", class: "primary", text: "Save as new version" });
    const resetButton = h("button", { type: "button", text: "Discard changes" });

    function refreshDirty() {
      const changed = editor.value !== original;
      dirty.textContent = changed ? "Unsaved changes. The gateway still uses the saved version." : "No unsaved changes.";
      resetButton.disabled = !changed;
    }
    editor.addEventListener("input", refreshDirty);
    resetButton.addEventListener("click", () => {
      editor.value = original;
      saveMessage.replaceChildren();
      refreshDirty();
    });
    saveButton.addEventListener("click", async () => {
      saveButton.disabled = true;
      resetButton.disabled = true;
      saveMessage.replaceChildren(h("p", { class: "loading", text: "Saving…" }));
      try {
        const saved = await api("PUT", "/admin/policy", { yaml: editor.value });
        flash = { kind: "ok", title: "Saved as version " + saved.version, body: "Requests from now on use this policy. Hash " + short(saved.sha256) + "." };
        render();
      } catch (error) {
        saveMessage.replaceChildren(errorNode(error, "Policy not saved"));
        saveButton.disabled = false;
        refreshDirty();
      }
    });
    refreshDirty();

    // Effective threshold: the type's own minimum score if set, otherwise the policy-wide minimum.
    const entityRows = Object.entries(policy.entities || {}).map(([type, action]) => {
      const own = (policy.entity_min_scores || {})[type];
      return [h("code", { text: type }), badge(action), fmt(own !== undefined ? own : policy.min_score, 2) + (own === undefined ? " (default)" : "")];
    });

    const versionRows = (versions.versions || []).slice().reverse().map((v, index) => [
      fmtInt(v.version), fmtTime(v.created_utc), h("code", { text: short(v.sha256) }),
      index === 0 ? badge("current") : "",
    ]);

    return h("div", { class: "stack" },
      h("section", { class: "panel" },
        h("h2", { text: "Current version" }),
        kvList([
          ["Version", current.version],
          ["Saved (UTC)", fmtTime(current.created_utc)],
          ["SHA-256", h("code", { class: "mono", text: current.sha256 })],
          ["Mode", policy.mode],
          ["Default action", policy.default_action],
          ["Minimum score", fmt(policy.min_score, 2)],
        ])),
      h("section", { class: "panel" },
        h("h2", { text: "Actions by type" }),
        entityRows.length
          ? table(null, [{ label: "Type" }, { label: "Action" }, { label: "Minimum score", num: true }], entityRows, { tight: true })
          : empty("No entity actions defined.", "Add entries under entities in the YAML below.")),
      h("section", { class: "panel stack-tight", "aria-labelledby": "pol-edit-h" },
        h("h2", { id: "pol-edit-h", text: "Edit YAML" }),
        h("div", { class: "field" }, h("label", { for: "pol-yaml", text: "Policy YAML" }), editor, dirty),
        h("p", { class: "help", text: "Mode enforce masks or blocks detected types. Mode monitor only records what would happen. Use Discard changes to return to the saved text." }),
        h("div", { class: "actions" }, saveButton, resetButton),
        saveMessage),
      h("section", { class: "panel" },
        h("h2", { text: "Versions" }),
        versionRows.length
          ? table(null, [{ label: "Version", num: true }, { label: "Saved (UTC)" }, { label: "SHA-256" }, { label: "" }], versionRows, { tight: true })
          : empty("No versions saved.", "A version is created when a policy is saved.")));
  }

  // Evaluation Lab -----------------------------------------------------------------------------
  async function buildEvaluation() {
    const runs = await api("GET", "/admin/evaluation/runs");
    const list = runs.runs || [];
    const runButton = h("button", { type: "button", class: "primary", text: "Run evaluation" });
    const runStatus = h("p", { class: "status-line", role: "status" });
    const resultHolder = h("div", { class: "stack" });
    const withheld = runs.dataset_available === false;
    if (withheld) {
      runButton.disabled = true;
      runButton.setAttribute("aria-describedby", "eval-unavailable");
      runStatus.id = "eval-unavailable";
      runStatus.textContent = "Run unavailable in this release: the dataset is withheld.";
      resultHolder.append(notice("warn", "Evaluation dataset withheld", MESSAGES.evaluation_dataset_withheld));
    }

    runButton.addEventListener("click", async () => {
      runButton.disabled = true;
      runStatus.textContent = "Running on the synthetic development dataset. This can take several seconds.";
      try {
        const run = await api("POST", "/admin/evaluation/run");
        flash = { kind: "ok", title: "Evaluation recorded as run " + run.run_id, body: "Dataset " + run.dataset_name + ", " + run.metrics.documents + " documents." };
        render();
      } catch (error) {
        runStatus.textContent = "";
        resultHolder.prepend(errorNode(error, "Evaluation not run"));
        runButton.disabled = false;
      }
    });

    if (!list.length) {
      resultHolder.append(empty("No evaluation run yet.", withheld
        ? "No run is recorded in this instance, and none can be recorded while the dataset is withheld."
        : "Run the evaluation to record the first result. It takes a few seconds on the synthetic dataset."));
      return h("div", { class: "stack" },
        h("section", { class: "panel" }, h("div", { class: "actions" }, runButton), runStatus), resultHolder);
    }

    const latest = list[0];
    const m = latest.metrics;
    const exact = m.exact.micro;
    const lenient = m.lenient_iou_0_5.micro;
    const typeRows = Object.entries(m.per_type || {})
      .filter(([, v]) => v.exact && v.exact.gold > 0)
      .map(([type, v]) => [type, v.exact.gold, v.exact.predicted, fmt(v.exact.precision, 3), fmt(v.exact.recall, 3), fmt(v.exact.f1, 3)]);
    const langRows = Object.entries(m.per_language || {}).map(([lang, v]) => [
      lang, v.exact ? v.exact.gold : "-", v.exact ? fmt(v.exact.precision, 3) : "-", v.exact ? fmt(v.exact.recall, 3) : "-", v.exact ? fmt(v.exact.f1, 3) : "-",
    ]);
    const historyRows = list.map((r) => [
      fmtTime(r.ts_utc), r.dataset_name, fmtInt(r.policy_version), fmt(r.metrics.exact.micro.f1, 3),
    ]);

    resultHolder.append(
      h("section", { class: "panel" },
        h("div", { class: "panel-head" }, h("h2", { text: "Latest run" }), h("div", { class: "actions" }, runButton)),
        runStatus,
        kvList([
          ["Run ID", fmtInt(latest.id)],
          ["Recorded (UTC)", fmtTime(latest.ts_utc)],
          ["Dataset", latest.dataset_name + " (synthetic, development)"],
          ["Dataset SHA-256", h("code", { text: latest.dataset_sha256 })],
          ["Policy version", fmtInt(latest.policy_version)],
          ["Seed", fmtInt(latest.seed)],
          ["Documents and gold spans", m.documents + " documents, " + m.gold_spans + " gold spans"],
        ])),
      h("section", { class: "panel" },
        h("h2", { text: "Accuracy and latency" }),
        h("table", { class: "facts" }, h("tbody", null,
          h("tr", null, h("th", { scope: "row", text: "Exact precision / recall / F1" }), h("td", { text: fmt(exact.precision) + " / " + fmt(exact.recall) + " / " + fmt(exact.f1) })),
          h("tr", null, h("th", { scope: "row", text: "Lenient F1 (overlap at least 0.5)" }), h("td", { text: fmt(lenient.f1) })),
          h("tr", null, h("th", { scope: "row", text: "Detection latency p50 / p95 (ms)" }), h("td", { text: fmt(m.latency_ms.p50, 1) + " / " + fmt(m.latency_ms.p95, 1) })))),
        h("p", { class: "help", text: "Latency covers detection only, excluding HTTP and provider time. The machine and conditions are in the stored environment record." })),
      h("section", { class: "panel" },
        h("h2", { text: "By entity type (exact match)" }),
        typeRows.length
          ? table(null, [{ label: "Type" }, { label: "Gold", num: true }, { label: "Predicted", num: true }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true }], typeRows, { tight: true })
          : empty("No entity types in this run.", "The dataset contained no gold spans for any type.")),
      h("section", { class: "panel" },
        h("h2", { text: "By language (exact match)" }),
        langRows.length
          ? table(null, [{ label: "Language" }, { label: "Gold", num: true }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true }], langRows, { tight: true })
          : empty("No per-language results.", "")),
      h("section", { class: "panel" },
        h("h2", { text: "Run history" }),
        table(null, [{ label: "Recorded (UTC)" }, { label: "Dataset" }, { label: "Policy", num: true }, { label: "Exact F1", num: true }], historyRows, { tight: true })));

    return h("div", { class: "stack" }, resultHolder);
  }

  // Privacy Evidence ---------------------------------------------------------------------------
  async function buildEvidence() {
    const startInput = h("input", { id: "ev-start", type: "date", value: evidenceForm.start, required: true });
    const endInput = h("input", { id: "ev-end", type: "date", value: evidenceForm.end, required: true, "aria-describedby": "ev-end-help" });
    const error = h("p", { class: "error-text", role: "alert" });
    const button = h("button", { type: "button", class: "primary", text: "Generate export" });
    const resultHolder = h("div", { class: "stack", "aria-live": "polite" });

    button.addEventListener("click", async () => {
      error.textContent = "";
      evidenceForm.start = startInput.value;
      evidenceForm.end = endInput.value;
      if (!startInput.value || !endInput.value) { error.textContent = "Enter both dates."; return; }
      if (endInput.value < startInput.value) { error.textContent = "The end date is before the start date."; return; }
      button.disabled = true;
      resultHolder.replaceChildren(h("p", { class: "loading", role: "status", text: "Building the export from the audit rows…" }));
      try {
        const data = await api("POST", "/admin/evidence/export", { start: startInput.value, end: endInput.value });
        resultHolder.replaceChildren(renderEvidence(data));
      } catch (err) {
        resultHolder.replaceChildren(errorNode(err, "Export not created"));
      } finally {
        button.disabled = false;
      }
    });

    return h("div", { class: "stack" },
      h("section", { class: "panel" },
        h("div", { class: "form-row" },
          h("div", { class: "field" }, h("label", { for: "ev-start", text: "Start date (UTC)" }), startInput),
          h("div", { class: "field" },
            h("label", { for: "ev-end", text: "End date (UTC, exclusive)" }), endInput,
            h("p", { id: "ev-end-help", class: "help", text: "Rows before this date at 00:00 UTC. The end date itself is not included." })),
          h("div", { class: "field field-fit" }, button)),
        error),
      resultHolder);
  }

  function renderEvidence(data) {
    const ev = data.evidence;
    const activity = ev.control_activity;
    const controls = (ev.control_mapping && ev.control_mapping.controls) || [];
    const statusRows = Object.entries(activity.status_counts || {}).map(([k, v]) => [k, v]);
    const errorRows = Object.entries(activity.error_code_counts || {}).map(([k, v]) => [k, v]);
    const entityRows = Object.entries(activity.entity_counts || {}).map(([k, v]) => [k, v]);
    // save_evidence returns a mapping of file kind to path; accept a list too.
    const fileValue = data.files || {};
    const fileItems = Array.isArray(fileValue)
      ? fileValue.map((f) => String(f))
      : Object.entries(fileValue).map(([kind, path]) => kind + ": " + path);
    const files = fileItems.map((f) => h("li", null, h("code", { text: f })));

    return h("div", { class: "stack" },
      notice("warn", "What this export is", ev.report.statement),
      h("section", { class: "panel" },
        h("h2", { text: "Period and scope" }),
        kvList([
          ["Period (UTC)", ev.report.period_start_utc + " to " + ev.report.period_end_utc],
          ["Generated (UTC)", fmtTime(ev.report.generated_utc)],
          ["Software version", ev.report.software_version],
          ["Audit content", ev.scope_and_configuration.audit_content],
          ["Authentication", ev.scope_and_configuration.authentication],
          ["Policy versions in period", (ev.scope_and_configuration.policy_versions_in_period || []).join(", ") || "None recorded"],
        ])),
      h("section", { class: "panel" },
        h("h2", { text: "Control activity" }),
        h("table", { class: "facts" }, h("tbody", null,
          h("tr", null, h("th", { scope: "row", text: "Requests recorded" }), h("td", { text: activity.requests_recorded })),
          h("tr", null, h("th", { scope: "row", text: "Blocked by policy" }), h("td", { text: activity.blocked_by_policy })),
          h("tr", null, h("th", { scope: "row", text: "Refused for authentication" }), h("td", { text: activity.auth_failures })),
          h("tr", null, h("th", { scope: "row", text: "Streaming refusals" }), h("td", { text: activity.streaming_refusals })),
          h("tr", null, h("th", { scope: "row", text: "Placeholders restored" }), h("td", { text: activity.placeholders_restored })),
          h("tr", null, h("th", { scope: "row", text: "Placeholders not resolved" }), h("td", { text: activity.placeholders_unrestored })),
          h("tr", null, h("th", { scope: "row", text: "Latency p50 / p95, successful requests (ms)" }), h("td", { text: fmt(activity.latency_ms_p50_success, 1) + " / " + fmt(activity.latency_ms_p95_success, 1) })))),
        statusRows.length ? table("Responses by status", [{ label: "Status" }, { label: "Count", num: true }], statusRows, { tight: true }) : null,
        errorRows.length ? table("Error codes", [{ label: "Code" }, { label: "Count", num: true }], errorRows, { tight: true }) : null,
        entityRows.length ? table("Detections by type", [{ label: "Type" }, { label: "Count", num: true }], entityRows, { tight: true }) : null),
      h("section", { class: "panel" },
        h("h2", { text: "Engineering controls and related GDPR provisions" }),
        h("p", { class: "help", text: ev.control_mapping.wording }),
        controls.length
          ? table(null, [{ label: "ID" }, { label: "Control" }, { label: "Relevant provisions" }],
            controls.map((c) => [c.id, c.title, (c.gdpr_refs || []).join("; ")]), { tight: true })
          : empty("No controls listed.", "")),
      h("section", { class: "panel" },
        h("h2", { text: "Export" }),
        h("p", { class: "help", text: "Markdown is shown below. Files were written to the server's export folder." }),
        files.length ? h("ul", { class: "plain" }, files) : h("p", { class: "muted", text: "No files were written." }),
        h("p", { class: "out-label", text: "Markdown preview" }),
        h("pre", { class: "out", text: data.markdown })));
  }

  // Copy controls ---------------------------------------------------------------------------
  // Copies with the Clipboard API when the page is in a secure context. If that is refused, the text is selected
  // so the operator can copy it by hand.
  function codeBlock(label, code) {
    const pre = h("pre", { text: code });
    const button = h("button", { type: "button", class: "copy-btn", text: "Copy" });
    button.addEventListener("click", async () => {
      let copied = false;
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(code);
          copied = true;
        }
      } catch (error) {
        copied = false;
      }
      if (!copied) {
        const range = document.createRange();
        range.selectNodeContents(pre);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
      }
      button.textContent = copied ? "Copied" : "Selected: copy by hand";
      setTimeout(() => { button.textContent = "Copy"; }, 1800);
    });
    return h("div", { class: "code-block" },
      h("div", { class: "code-head" }, h("span", { text: label }), button),
      pre);
  }

  // Developer API ---------------------------------------------------------------------------
  // Only contracts that the code implements appear here. Each error code was checked against gds/app.py,
  // gds/gateway.py and gds/config.py. The examples were run against the local gateway before they were added.
  const PY_EXAMPLE = [
    "import json",
    "import os",
    "import urllib.request",
    "",
    "BASE_URL = \"http://127.0.0.1:8080\"",
    "key = os.environ[\"GDS_CLIENT_API_KEY\"]",
    "",
    "body = {",
    "    \"model\": \"gds-mock\",",
    "    \"messages\": [{\"role\": \"user\", \"content\": \"Hallo, ich bin Anna Schmidt. IBAN DE89 3704 0044 0532 0130 00.\"}],",
    "}",
    "request = urllib.request.Request(",
    "    BASE_URL + \"/v1/chat/completions\",",
    "    data=json.dumps(body).encode(\"utf-8\"),",
    "    headers={\"Authorization\": \"Bearer \" + key, \"Content-Type\": \"application/json\"},",
    "    method=\"POST\",",
    ")",
    "with urllib.request.urlopen(request, timeout=30) as response:",
    "    data = json.load(response)",
    "print(data[\"choices\"][0][\"message\"][\"content\"])",
  ].join("\n");
  const CURL_EXAMPLE = [
    "curl -sS http://127.0.0.1:8080/v1/chat/completions \\",
    "  -H \"Authorization: Bearer $GDS_CLIENT_API_KEY\" \\",
    "  -H \"Content-Type: application/json\" \\",
    "  -d '{\"model\":\"gds-mock\",\"messages\":[{\"role\":\"user\",\"content\":\"Hallo, ich bin Anna Schmidt. IBAN DE89 3704 0044 0532 0130 00.\"}]}'",
  ].join("\n");
  const RESPONSE_EXAMPLE = [
    "{",
    "  \"id\": \"chatcmpl-...\",",
    "  \"object\": \"chat.completion\",",
    "  \"model\": \"gds-mock\",",
    "  \"choices\": [{",
    "    \"index\": 0,",
    "    \"message\": {\"role\": \"assistant\", \"content\": \"[MOCK PROVIDER, no model used] You wrote: Hallo, ich bin Anna Schmidt. IBAN DE89 3704 0044 0532 0130 00.\"},",
    "    \"finish_reason\": \"stop\"",
    "  }]",
    "}",
  ].join("\n");

  async function buildApiDocs() {
    const endpoint = (method, path, auth, purpose) => [h("span", { class: "endpoint-method", text: method }), h("code", { text: path }), auth, purpose];
    const errors = [
      ["400", "invalid_request", "A field failed validation. The response names the fields, not their values."],
      ["400", "streaming_not_supported", "stream is true. Streaming is not supported in this version."],
      ["400", "model_not_found", "The model name is not configured."],
      ["401", "unauthorised", "No key, or a key that is not accepted."],
      ["403", "forbidden", "A valid key for the other role was used."],
      ["404", "unsupported_route", "The path is not part of this API. Nothing is forwarded."],
      ["409", "evaluation_dataset_withheld", "Admin only. An evaluation run is refused while the development dataset is withheld."],
      ["413", "request_too_large", "The body is larger than 256,000 bytes."],
      ["422", "blocked_by_policy", "The text contains a type the policy blocks. Nothing is forwarded. The request is recorded in the audit log with this code."],
      ["429", "rate_limited", "More than 120 requests a minute from one client key. The response includes retry_after_s."],
      ["502", "provider_reply_blocked", "The provider reply contained a type the policy blocks. The reply is withheld."],
      ["502", "provider_error", "The provider returned an error or could not be reached."],
      ["503", "detection_unavailable", "Detection is unavailable. Nothing is forwarded."],
      ["503", "audit_unavailable", "The audit row could not be written, so the request is refused."],
      ["504", "provider_timeout", "The provider did not answer within the configured timeout."],
    ];

    return h("div", { class: "doc-grid" },
      h("section", { class: "panel doc-section", "aria-labelledby": "api-start-h" },
        h("h2", { id: "api-start-h", text: "Quick start" }),
        h("ol", { class: "plain" },
          h("li", null, "Set GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY, each at least 32 characters, then run ", h("code", { text: "python -m gds" }), "."),
          h("li", null, "Send a chat request to ", h("code", { text: "POST /v1/chat/completions" }), " with the client key. The gateway masks the request before any provider sees it."),
          h("li", null, "Open the Request Inspector. The audit row holds the request ID, status and counts only.")),
        table(null, [{ label: "Item" }, { label: "Value" }], [
          ["Base URL (local default)", h("code", { text: "http://127.0.0.1:8080" })],
          ["Listens on", h("span", null, h("code", { text: "127.0.0.1" }), " unless the operator sets GDS_BIND on purpose")],
          ["Format", "OpenAI-style chat completions, non-streaming"],
          ["Models", h("span", null, h("code", { text: "gds-mock" }), " (offline mock) and ", h("code", { text: "gds-ollama" }), " (local Ollama)")],
        ], { tight: true })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-auth-h" },
        h("h2", { id: "api-auth-h", text: "Authentication" }),
        h("p", { class: "muted", text: "Send the key as Authorization: Bearer <key> or as the X-API-Key header. Client keys are for /v1 routes; admin keys are for /admin routes. Keys are read from environment variables when the gateway starts." }),
        h("p", { class: "help", text: "This page never shows a key. Use your own key in your shell or your application." })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-ex-h" },
        h("h2", { id: "api-ex-h", text: "Request examples" }),
        h("p", { class: "help", text: "Synthetic input. The mock provider replies offline and shows where the masked text went." }),
        codeBlock("cURL", CURL_EXAMPLE),
        codeBlock("Python, standard library only", PY_EXAMPLE),
        h("h3", { text: "Response example (run against the local gateway)" }),
        codeBlock("200 OK, application/json", RESPONSE_EXAMPLE),
        h("p", { class: "help", text: "The reply is restored for the caller. Only placeholders created by this request are restored. The provider only ever received the masked text." })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-ep-h" },
        h("h2", { id: "api-ep-h", text: "Endpoints" }),
        table(null, [{ label: "Method" }, { label: "Path" }, { label: "Key" }, { label: "Purpose" }], [
          endpoint("GET", "/health", "None", "Liveness check."),
          endpoint("GET", "/v1/models", "Client", "Lists the configured model names."),
          endpoint("POST", "/v1/chat/completions", "Client", "Chat request. Masks before forwarding and restores allowed placeholders in the reply. Non-streaming."),
          endpoint("GET, PUT", "/admin/policy", "Admin", "Read the current policy, or save a new version."),
          endpoint("GET", "/admin/policy/versions", "Admin", "List saved policy versions."),
          endpoint("POST", "/admin/playground/analyze", "Admin", "Detect and decide for a text. No provider call."),
          endpoint("POST", "/admin/playground/run", "Admin", "Analyse, mask, call the chosen provider and restore."),
          endpoint("POST", "/admin/evaluation/run", "Admin", "Run the synthetic evaluation and store the result. Refused while the dataset is withheld."),
          endpoint("GET", "/admin/evaluation/runs", "Admin", "List stored evaluation runs."),
          endpoint("POST", "/admin/evidence/export", "Admin", "Build a control-evidence export for a date range."),
          endpoint("GET", "/admin/audit", "Admin", "Read recent metadata rows. limit is capped at 500."),
        ], { tight: true })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-body-h" },
        h("h2", { id: "api-body-h", text: "Chat request body" }),
        table(null, [{ label: "Field" }, { label: "Type" }, { label: "Notes" }], [
          [h("code", { text: "model" }), "string, up to 100 characters", "gds-mock or gds-ollama. Other names return model_not_found."],
          [h("code", { text: "messages" }), "array, 1 to 100 items", "Each item has role (system, user or assistant) and content of up to 100,000 characters."],
          [h("code", { text: "language" }), "en, de or fr (optional)", "A hint. Without it the language is detected."],
          [h("code", { text: "stream" }), "false (optional)", "true returns streaming_not_supported."],
          [h("code", { text: "temperature, max_tokens" }), "optional, range checked", "Validated but not forwarded to the provider."],
        ], { tight: true }),
        h("p", { class: "help", text: "Unknown fields are rejected, so text cannot hide in a field the gateway does not check." })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-err-h" },
        h("h2", { id: "api-err-h", text: "Error codes" }),
        table(null, [{ label: "HTTP", nowrap: true }, { label: "Code" }, { label: "Meaning" }], errors.map((e) => [e[0], h("code", { text: e[1] }), e[2]]), { tight: true }),
        h("p", { class: "help", text: "Error bodies have the form {\"error\": {\"code\": \"...\"}}. They never repeat input text." })),
      h("section", { class: "panel doc-section", "aria-labelledby": "api-limits-h" },
        h("h2", { id: "api-limits-h", text: "Limits and failure behaviour" }),
        h("ul", { class: "plain" },
          h("li", null, "Client requests are limited to 120 per minute per client key. The limiter is held in memory by one gateway process."),
          h("li", null, "Requests larger than 256,000 bytes are refused with 413."),
          h("li", null, "Streaming is refused. Unknown paths return 404 and are never forwarded."),
          h("li", null, "The gateway fails closed. An unknown policy, a detector error or a failed audit write leads to a refusal, never to a forward of the raw text."))));
  }

  // Evaluation: documented results -----------------------------------------------------------
  // These figures are copied from docs/holdout-v6-results.md, the stored record in this repository. They are shown
  // as documented results, not as runs of this console. Profiles that this release does not offer are labelled.
  function documentedResults() {
    const rows = [
      ["Standard (compatibility)", "0.533", "0.557", "0.545", "32.26%", "572 of 1,773", "11 of 120", "0 of 120", h("span", { class: "tag held", text: "Offered" })],
      ["Strict, default", "0.473", "0.557", "0.512", "23.24%", "412 of 1,773", "16 of 120", "0 of 120", h("span", { class: "tag held", text: "Offered (default)" })],
      ["ML, standard policy", "0.526", "0.644", "0.579", "22.67%", "402 of 1,773", "11 of 120", "0 of 120", h("span", { class: "tag off", text: "Not offered here" })],
      ["ML, strict policy (enhanced)", "0.475", "0.644", "0.547", "13.65%", "242 of 1,773", "16 of 120", "0 of 120", h("span", { class: "tag off", text: "Not offered here" })],
    ];
    return h("section", { class: "panel", "aria-labelledby": "doc-results-h" },
      h("div", { class: "section-head" },
        h("h2", { id: "doc-results-h", text: "Documented results: holdout v6" }),
        h("span", { class: "tag held", text: "Held out, synthetic" })),
      h("p", { class: "help", style: "margin: 6px 0 12px", text: "Whole-value leakage is the share of supported gold spans that the configuration does not cover. Denominator: 1,773 supported spans in 600 synthetic documents (200 each in German, English and French). Source: docs/holdout-v6-results.md." }),
      h("div", { class: "table-wrap" }, table(null, [
        { label: "Configuration" }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true },
        { label: "Whole-value leakage", num: true }, { label: "Missed spans", num: true }, { label: "Clean texts flagged", num: true },
        { label: "Clean texts blocked", num: true }, { label: "Availability" },
      ], rows, { tight: true })),
      h("ul", { class: "plain", style: "margin-top: 12px; font-size: 13px; color: var(--text-muted)" },
        h("li", null, "Development results on the synthetic_v1 set were used for tuning and are not independent. That dataset is withheld from this release."),
        h("li", null, "Holdout v6 is a diagnostic sample. It does not guarantee results on other text."),
        h("li", null, "The ML rows need the optional model and packages, which this release does not install. They are shown for the record only.")));
  }

  async function buildEvaluationView() {
    const live = await buildEvaluation();
    return h("div", { class: "stack" }, documentedResults(), live);
  }

  // ---------------------------------------------------------------- shell: navigation, drawer, status
  const GROUPS = {
    overview: "Workspace", playground: "Workspace", requests: "Workspace",
    policy: "Governance", evidence: "Governance", evaluation: "Governance",
    api: "Developers",
  };
  const app = document.getElementById("app");
  const sidebar = document.getElementById("sidebar");
  const scrim = document.getElementById("scrim");
  const drawerToggle = document.getElementById("drawer-toggle");
  const sidebarToggle = document.getElementById("sidebar-toggle");
  const crumbs = document.getElementById("crumbs");
  const NAV_STORE = "gds-nav-collapsed";

  function setCollapsed(collapsed) {
    app.classList.toggle("collapsed", collapsed);
    sidebarToggle.setAttribute("aria-expanded", String(!collapsed));
    sidebarToggle.setAttribute("aria-label", collapsed ? "Expand navigation" : "Collapse navigation");
    sidebarToggle.title = collapsed ? "Expand navigation" : "Collapse navigation";
    localStorage.setItem(NAV_STORE, collapsed ? "1" : "0");
  }
  function setDrawer(open) {
    sidebar.classList.toggle("open", open);
    scrim.classList.toggle("open", open);
    drawerToggle.setAttribute("aria-expanded", String(open));
    if (open) {
      const first = sidebar.querySelector("a");
      if (first) first.focus();
    }
  }
  setCollapsed(localStorage.getItem(NAV_STORE) === "1");
  sidebarToggle.addEventListener("click", () => setCollapsed(!app.classList.contains("collapsed")));
  drawerToggle.addEventListener("click", () => setDrawer(!sidebar.classList.contains("open")));
  scrim.addEventListener("click", () => { setDrawer(false); drawerToggle.focus(); });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && sidebar.classList.contains("open")) {
      setDrawer(false);
      drawerToggle.focus();
    }
  });

  // Gateway reachability comes from the public /health route. It says whether the gateway answers, nothing more.
  async function refreshHealth() {
    const sysDot = document.querySelector("#sys-health .dot");
    const sysText = document.getElementById("sys-health-text");
    const topDot = document.querySelector("#top-health .dot");
    const topText = document.querySelector("#top-health span:last-child");
    let state = "danger";
    let label = "Gateway not responding";
    try {
      const response = await fetch("/health", { cache: "no-store" });
      if (response.ok) { state = "ok"; label = "Gateway running"; }
    } catch (error) {
      state = "danger";
    }
    [sysDot, topDot].forEach((dot) => { if (dot) dot.className = "dot " + state; });
    if (sysText) sysText.textContent = label;
    if (topText) topText.textContent = label;
    const overviewHealth = document.getElementById("ov-health");
    if (overviewHealth) overviewHealth.textContent = label + " (from /health)";
  }

  // ---------------------------------------------------------------- theme and key
  function applyTheme(choice) {
    if (choice === "light" || choice === "dark") document.documentElement.setAttribute("data-theme", choice);
    else document.documentElement.removeAttribute("data-theme");
  }
  const storedTheme = localStorage.getItem(THEME_STORE) || "system";
  themeInput.value = storedTheme;
  applyTheme(storedTheme);
  themeInput.addEventListener("change", () => {
    localStorage.setItem(THEME_STORE, themeInput.value);
    applyTheme(themeInput.value);
  });

  keyInput.value = sessionStorage.getItem(KEY_STORE) || "";
  keyInput.addEventListener("input", () => sessionStorage.setItem(KEY_STORE, keyInput.value));
  // Re-render only when the page is showing an authentication failure. A full re-render on every key
  // change would clear text the operator has typed into the playground or the policy editor.
  keyInput.addEventListener("change", () => { if (authFailed) render(); });

  window.addEventListener("hashchange", () => {
    setDrawer(false);
    selectedRequestId = null;
    render(true);
  });
  render(false);
  setInterval(refreshHealth, 30000);
})();
