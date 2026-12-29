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
      h("p", { text: lead }));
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
    evaluation: { title: "Evaluation Lab", build: buildEvaluation },
    evidence: { title: "Privacy Evidence", build: buildEvidence },
    api: { title: "Developer API", build: buildApiDocs },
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
    document.title = view.title + " · GDPR Shield console";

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

    const children = [pageHead(view.title, LEADS[key] || "", view.actions ? view.actions() : null)];
    if (flash) {
      children.push(notice(flash.kind, flash.title, flash.body));
      flash = null;
    }
    children.push(content);
    shell.replaceChildren(...children);
    main.replaceChildren(shell);
    if (moveFocus) {
      // After a navigation, move focus to the page heading so keyboard and screen reader users land on the new page.
      const heading = main.querySelector("h1");
      if (heading) heading.focus({ preventScroll: true });
    }
  }

  // Overview -----------------------------------------------------------------------------
  async function buildOverview() {
    if (!adminKey()) throw new KeyMissing("Enter the admin key in the sidebar to load this page.");
    const [audit, policy, runs] = await Promise.all([
      api("GET", "/admin/audit?limit=200"),
      api("GET", "/admin/policy"),
      api("GET", "/admin/evaluation/runs"),
    ]);
    const rows = audit.rows || [];
    const latestRun = (runs.runs || [])[0];

    const statusOk = rows.filter((r) => r.status === 200).length;
    const blocked = rows.filter((r) => r.error_code === "blocked_by_policy").length;
    const refused = rows.filter((r) => r.error_code === "unauthorised" || r.error_code === "forbidden").length;
    const restored = sumBy(rows, (r) => r.restored_count);
    const unresolved = sumBy(rows, (r) => r.unrestored_count);

    const actionTotals = {};
    for (const row of rows) {
      for (const [action, count] of Object.entries(row.action_counts || {})) {
        actionTotals[action] = (actionTotals[action] || 0) + count;
      }
    }

    const summary = h("section", { class: "panel" },
      h("h2", { text: "Summary of recent rows" }),
      rows.length === 0
        ? empty("No requests recorded yet.", "Requests sent through the Privacy Playground or the /v1 API appear here as metadata rows.")
        : h("div", null,
          h("table", { class: "facts" },
            h("tbody", null,
              h("tr", null, h("th", { scope: "row", text: "Rows in this window" }), h("td", { text: rows.length + " (most recent 200)" })),
              h("tr", null, h("th", { scope: "row", text: "Answered (status 200)" }), h("td", { text: statusOk })),
              h("tr", null, h("th", { scope: "row", text: "Blocked by policy" }), h("td", { text: blocked })),
              h("tr", null, h("th", { scope: "row", text: "Refused for authentication" }), h("td", { text: refused })),
              h("tr", null, h("th", { scope: "row", text: "Placeholders restored" }), h("td", { text: restored })),
              h("tr", null, h("th", { scope: "row", text: "Placeholders not resolved" }), h("td", { text: unresolved })))),
          h("p", { class: "help", text: "Counts cover only the rows loaded here. Use Privacy Evidence for a date range." })));

    const policyPanel = h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h2", { text: "Current policy" }),
        h("a", { href: "#/policy", text: "Open Policy Studio" })),
      kvList([
        ["Version", policy.version],
        ["Mode", policy.policy.mode],
        ["Default action", policy.policy.default_action],
        ["Minimum score", fmt(policy.policy.min_score, 2)],
        ["SHA-256", h("code", { text: short(policy.sha256) })],
        ["Saved (UTC)", fmtTime(policy.created_utc)],
      ]));

    const evalPanel = h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h2", { text: "Latest evaluation" }),
        h("a", { href: "#/evaluation", text: "Open Evaluation Lab" })),
      latestRun
        ? kvList([
          ["Recorded (UTC)", fmtTime(latestRun.ts_utc)],
          ["Dataset", latestRun.dataset_name + " (synthetic)"],
          ["Policy version", latestRun.policy_version],
          ["Exact F1 (micro)", fmt(latestRun.metrics.exact.micro.f1)],
        ])
        : empty("No evaluation run yet.", runs.dataset_available === false
          ? "No run is recorded in this instance. The development dataset is withheld from this release."
          : "Run the Evaluation Lab to record one. Results are stored with the dataset hash and policy version."));

    const recent = rows.slice(0, 8);
    const recentPanel = h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h2", { text: "Recent requests" }),
        h("a", { href: "#/requests", text: "Open Request Inspector" })),
      recent.length
        ? table(null,
          [{ label: "Time" }, { label: "Route" }, { label: "Status", num: true }, { label: "Provider" }, { label: "Error code" }],
          recent.map((r) => [fmtTime(r.ts_utc), r.route, fmtInt(r.status), r.provider || "-", r.error_code || "-"]),
          { tight: true })
        : empty("No requests recorded yet.", "Send a request from the Privacy Playground to see a row here."));

    const actionPanel = Object.keys(actionTotals).length
      ? h("section", { class: "panel" },
        h("h2", { text: "Actions applied in this window" }),
        table(null,
          [{ label: "Action" }, { label: "Detections", num: true }],
          Object.entries(actionTotals).map(([action, count]) => [badge(action), count]),
          { tight: true }))
      : null;

    return h("div", { class: "stack" }, summary, policyPanel, evalPanel, recentPanel, actionPanel);
  }

  // Privacy Playground ---------------------------------------------------------------------
  async function buildPlayground() {
    const textInput = h("textarea", { id: "pg-text", rows: "8", maxlength: "20000", "aria-describedby": "pg-count" });
    const langSelect = h("select", { id: "pg-lang" },
      h("option", { value: "", text: "Detect automatically" }),
      h("option", { value: "en", text: "English" }),
      h("option", { value: "de", text: "German" }),
      h("option", { value: "fr", text: "French" }));
    const modelSelect = h("select", { id: "pg-model" },
      h("option", { value: "gds-mock", text: "Mock (offline)" }),
      h("option", { value: "gds-ollama", text: "Ollama (local)" }));
    const count = h("p", { id: "pg-count", class: "help", text: "0 of 20,000 characters" });
    textInput.addEventListener("input", () => {
      count.textContent = textInput.value.length.toLocaleString("en-GB") + " of 20,000 characters";
    });
    const status = h("p", { class: "status-line", role: "status", "aria-live": "polite" });
    const analyseButton = h("button", { type: "button", text: "Analyse only" });
    const runButton = h("button", { type: "button", class: "primary", text: "Analyse, mask and send" });

    const resultArea = h("div", { class: "stack-tight", "aria-live": "polite" },
      empty("Nothing analysed yet.", "Results appear here: what was detected, what the policy does, and what a provider would receive."));

    function payload() {
      const body = { text: textInput.value };
      if (langSelect.value) body.language = langSelect.value;
      return body;
    }

    function showError(error) {
      status.textContent = error.message || "The request failed.";
      status.classList.remove("ok");
    }

    function renderEntities(entities) {
      if (!entities.length) {
        return empty("No personal data detected above the policy threshold.", "The text would be forwarded unchanged under the current policy.");
      }
      return table("Detected values", [
        { label: "Type", nowrap: true }, { label: "Value" }, { label: "Score", num: true }, { label: "Action" },
      ], entities.map((e) => [h("code", { text: e.type }), e.value, fmt(e.score, 2), badge(e.action)]));
    }

    analyseButton.addEventListener("click", async () => {
      analyseButton.disabled = true;
      status.textContent = "Analysing…";
      try {
        const data = await api("POST", "/admin/playground/analyze", payload());
        const decisionKind = data.blocked ? "error" : "ok";
        // A blocked request is never forwarded, so no masked text is shown for it.
        const forwarded = data.blocked
          ? h("p", { class: "notice warn", text: "Nothing would be forwarded. The gateway refuses this request and returns an error with a request ID." })
          : h("div", null, h("p", { class: "out-label", text: "Provider would receive (masked)" }),
            h("pre", { class: "out", text: data.masked_text }));
        resultArea.replaceChildren(
          notice(decisionKind, data.blocked ? "Would be blocked by policy" : "Not blocked by policy",
            "Language " + data.language + ". Policy version " + data.policy_version + ", mode " + data.mode + ". Nothing was sent to a provider."),
          renderEntities(data.entities),
          forwarded);
        status.textContent = "Done. Nothing was sent to a provider.";
      } catch (error) {
        resultArea.replaceChildren(errorNode(error, "Analysis not completed"));
        showError(error);
      } finally {
        analyseButton.disabled = false;
      }
    });

    runButton.addEventListener("click", async () => {
      runButton.disabled = true;
      analyseButton.disabled = true;
      status.textContent = "Sending through the gateway…";
      try {
        const body = payload();
        body.model = modelSelect.value;
        const data = await api("POST", "/admin/playground/run", body);
        resultArea.replaceChildren(
          notice("ok", "Sent through the gateway", "Request ID " + data.request_id + ". The audit row holds metadata only."),
          h("div", null, h("p", { class: "out-label", text: "Provider received (masked)" }),
            h("pre", { class: "out", text: data.provider_input })),
          h("div", null, h("p", { class: "out-label", text: "Provider reply, with placeholders as returned" }),
            h("pre", { class: "out", text: data.provider_reply_with_placeholders })),
          h("div", null, h("p", { class: "out-label", text: "Restored for the caller" }),
            h("pre", { class: "out", text: data.restored_reply })));
        status.textContent = "Done.";
      } catch (error) {
        resultArea.replaceChildren(errorNode(error, "Request not completed"));
        showError(error);
      } finally {
        runButton.disabled = false;
        analyseButton.disabled = false;
      }
    });

    return h("div", { class: "split" },
      h("section", { class: "panel stack-tight", "aria-labelledby": "pg-input-h" },
        h("h2", { id: "pg-input-h", text: "Input" }),
        h("div", { class: "form-row" },
          h("div", { class: "field" }, h("label", { for: "pg-lang", text: "Language" }), langSelect),
          h("div", { class: "field" }, h("label", { for: "pg-model", text: "Provider" }), modelSelect)),
        h("div", { class: "field" }, h("label", { for: "pg-text", text: "Text" }), textInput, count),
        h("p", { class: "help", text: "Use synthetic text only. Values are shown to you here and never written to audit rows or logs." }),
        h("div", { class: "actions" }, analyseButton, runButton),
        status),
      h("section", { class: "panel stack-tight", "aria-labelledby": "pg-result-h" },
        h("h2", { id: "pg-result-h", text: "Result" }),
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
        h("h2", { text: "Request metadata" }),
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

  // Developer API (public documentation, no key needed) --------------------------------------------
  async function buildApiDocs() {
    const endpoint = (method, path, auth, purpose) => [h("code", { text: method }), h("code", { text: path }), auth, purpose];
    const errors = [
      ["400", "invalid_request", "The body failed validation. The response lists field paths only, never values."],
      ["400", "streaming_not_supported", "stream set to true. Streaming is not supported in this version."],
      ["401", "unauthorised", "No key, or a key that is not accepted."],
      ["403", "forbidden", "A valid key for the other role was used."],
      ["404", "unsupported_route", "The path is not part of this API. Nothing is forwarded."],
      ["413", "request_too_large", "The body is above the configured size limit."],
      ["422", "blocked_by_policy", "The text contains a type the policy blocks. Nothing is forwarded. The response includes error.request_id and the X-GDS-Request-Id header."],
      ["502", "provider_error", "The provider returned an error. The text is not retried."],
      ["502", "provider_reply_blocked", "The provider reply contained a type the policy blocks. The reply is withheld."],
      ["503", "detection_unavailable", "Detection is unavailable. Nothing is forwarded."],
      ["503", "audit_unavailable", "The audit row could not be written, so the request is refused."],
      ["504", "provider_timeout", "The provider did not answer within the configured timeout."],
    ];
    const example = [
      "curl -sS http://127.0.0.1:8080/v1/chat/completions \\",
      "  -H \"Authorization: Bearer $GDS_CLIENT_API_KEY\" \\",
      "  -H \"Content-Type: application/json\" \\",
      "  -d '{\"model\":\"gds-mock\",\"messages\":[{\"role\":\"user\",\"content\":\"Hallo, ich bin Anna Schmidt. IBAN DE89 3704 0044 0532 0130 00.\"}]}'",
    ].join("\n");

    return h("div", { class: "stack" },
      h("section", { class: "panel" },
        h("h2", { text: "Authentication" }),
        h("p", { text: "Send the key as Authorization: Bearer <key> or as X-API-Key. Client keys work on /v1 routes. Admin keys work on /admin routes. Keys come from environment variables and never belong in a URL." })),
      h("section", { class: "panel" },
        h("h2", { text: "Endpoints" }),
        table(null, [{ label: "Method" }, { label: "Path" }, { label: "Key" }, { label: "Purpose" }], [
          endpoint("GET", "/health", "None", "Liveness check."),
          endpoint("GET", "/v1/models", "Client", "Lists the configured model names."),
          endpoint("POST", "/v1/chat/completions", "Client", "Chat request. Masks before forwarding, restores allowed placeholders in the reply. Non-streaming."),
          endpoint("GET, PUT", "/admin/policy", "Admin", "Read the current policy, or save a new version."),
          endpoint("GET", "/admin/policy/versions", "Admin", "List saved policy versions."),
          endpoint("POST", "/admin/playground/analyze", "Admin", "Detect and decide for a text. No provider call."),
          endpoint("POST", "/admin/playground/run", "Admin", "Analyse, mask, call the chosen provider and restore."),
          endpoint("POST", "/admin/evaluation/run", "Admin", "Run the synthetic evaluation and store the result."),
          endpoint("GET", "/admin/evaluation/runs", "Admin", "List stored evaluation runs."),
          endpoint("POST", "/admin/evidence/export", "Admin", "Build a control-evidence export for a date range."),
          endpoint("GET", "/admin/audit", "Admin", "Read recent metadata rows. Accepts limit up to 500."),
        ], { tight: true })),
      h("section", { class: "panel stack-tight" },
        h("h2", { text: "Example" }),
        h("p", { class: "help", text: "Synthetic input. The mock provider replies offline. Set GDS_CLIENT_API_KEY in your shell first." }),
        h("pre", { class: "code", text: example })),
      h("section", { class: "panel" },
        h("h2", { text: "Request body" }),
        table(null, [{ label: "Field" }, { label: "Type" }, { label: "Notes" }], [
          [h("code", { text: "model" }), "string", "gds-mock or gds-ollama. Other names are refused."],
          [h("code", { text: "messages" }), "array", "One to 100 items. role is system, user or assistant. content is text up to 100,000 characters."],
          [h("code", { text: "language" }), "en, de, fr (optional)", "A hint. Without it the language is detected."],
          [h("code", { text: "stream" }), "false", "Must be false or omitted."],
          [h("code", { text: "temperature, max_tokens, top_p" }), "numbers (optional)", "Accepted and validated, not forwarded to the provider."],
        ], { tight: true }),
        h("p", { class: "help", text: "Any other field is rejected, so text cannot hide in an unchecked field." })),
      h("section", { class: "panel" },
        h("h2", { text: "Errors" }),
        table(null, [{ label: "HTTP", nowrap: true }, { label: "Code" }, { label: "Meaning" }], errors.map((e) => [e[0], h("code", { text: e[1] }), e[2]]), { tight: true }),
        h("p", { class: "help", text: "Error bodies have the form {\"error\": {\"code\": \"...\"}}. They never repeat input text." })));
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
    selectedRequestId = null;
    render(true);
  });
  render(false);
})();
