// GDPR Shield operator console. Plain JavaScript, no dependencies, no external resources.
// Rules: server text is inserted with textContent (never innerHTML); the admin key lives in sessionStorage only;
// nothing typed in the playground is written anywhere except the operator's own screen.
(function () {
  "use strict";

  // ---------------------------------------------------------------- helpers
  const main = document.getElementById("main");
  const keyInput = document.getElementById("admin-key");
  const KEY_STORE = "gds-admin-key";
  const THEME_STORE = "gds-theme-v2";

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
      h("div", { class: "titles" },
        h("h1", { text: title, tabindex: "-1" }),
        h("p", { class: "lead", text: lead })),
      actions ? h("div", { class: "actions" }, actions) : null);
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
  const requestFilters = { limit: 200, outcome: "all", route: "all", search: "", page: 0 };
  const PAGE_SIZE = 25;
  let selectedRequestId = null;
  let keepSelection = false;    // set when another screen links to one request
  const evidenceForm = { start: "", end: "" };

  // ---------------------------------------------------------------- views
  const VIEWS = {
    overview: { title: "Overview", build: buildOverview },
    playground: { title: "Privacy Playground", build: buildPlayground },
    requests: { title: "Request Inspector", build: buildRequests },
    policy: { title: "Policy Studio", build: buildPolicy },
    evaluation: { title: "Evaluation Lab", build: buildEvaluationView },
    evidence: { title: "Privacy Evidence", build: buildEvidence },
    integrate: { title: "Integration Guide", build: buildIntegration },
    api: { title: "API Reference", build: buildApiDocs },
  };

  const LEADS = {
    overview: "What the gateway has recorded recently. Metadata only.",
    playground: "See exactly what leaves your application. Use synthetic text; analysing sends nothing to a provider.",
    requests: "Metadata for recent requests: route, status, provider, counts and timings. The gateway stores no request text, detected values or provider replies.",
    policy: "The YAML policy decides what happens to each detected type. Saving creates a new version. Later requests use it, and earlier versions stay listed.",
    evaluation: "Runs the synthetic development dataset (withheld from this public release) through the current detector and policy. The dataset was used for tuning, so these figures describe development behaviour only.",
    evidence: "Control-evidence export for a date range, built from metadata-only audit rows. Files are written on the server. This is not a certification or a finding of compliance.",
    integrate: "Point an application at the gateway. Personal data is masked before a provider sees it.",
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
    crumbs.replaceChildren(h("span", { class: "group", text: (group || "Console") + " / " }), h("strong", { text: view.title }));

    const shell = h("div", { class: "page" }, pageHead(view.title, LEADS[key] || ""));
    const loading = h("p", { class: "loading", role: "status", text: "Loading…" });
    shell.append(loading);
    main.replaceChildren(shell);

    let body;
    authFailed = false;
    try {
      body = await view.build();
    } catch (error) {
      authFailed = error instanceof KeyMissing || error.code === "unauthorised" || error.code === "forbidden";
      body = errorNode(error);
    }
    if (token !== renderToken) return;
    if (authFailed && app.classList.contains("collapsed")) setCollapsed(false);

    const children = [pageHead(view.title, LEADS[key] || "", view.actions ? view.actions() : null)];
    if (flash) {
      children.push(notice(flash.kind, flash.title, flash.body));
      flash = null;
    }
    children.push(body);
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
  // The chart buckets the loaded rows by their recorded time. Nothing is extrapolated or filled in.
  function outcomeOf(row) {
    if (row.error_code === "blocked_by_policy") return "blocked";
    if (row.status === 200) return "answered";
    if (row.error_code === "unauthorised" || row.error_code === "forbidden" || row.status === 401 || row.status === 403) return "refused";
    return "other";
  }
  const OUTCOMES = [
    { key: "answered", label: "Answered", badge: "allow" },
    { key: "blocked", label: "Blocked by policy", badge: "mask" },
    { key: "refused", label: "Refused key", badge: "" },
    { key: "other", label: "Other errors", badge: "block" },
  ];
  function outcomeBadge(row) {
    const outcome = OUTCOMES.find((o) => o.key === outcomeOf(row));
    return h("span", { class: "badge " + outcome.badge, text: outcome.label });
  }
  function percentOf(part, total) {
    return total ? (Math.round((part / total) * 1000) / 10).toFixed(1) + "%" : "-";
  }
  function stat(label, value, note) {
    return h("div", { class: "stat" },
      h("span", { class: "stat-label", text: label }),
      h("span", { class: "stat-value", text: value }),
      h("span", { class: "stat-note", text: note }));
  }
  function detectionCount(row) {
    return sumBy(Object.values(row.entity_counts || {}), (n) => n);
  }
  function meters(entries, quiet) {
    const max = Math.max(1, ...entries.map((e) => e[1]));
    return h("ul", { class: "meters" }, entries.map(([name, value, shown]) => h("li", null,
      h("code", { class: "name", title: name, text: name }),
      h("progress", { class: "m" + (quiet ? " quietbar" : ""), max: String(max), value: String(value), "aria-hidden": "true" }),
      h("span", { class: "val", text: shown === undefined ? String(value) : shown }))));
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [name, value] of Object.entries(attrs || {})) node.setAttribute(name, String(value));
    for (const child of children) if (child !== null && child !== undefined) node.append(child);
    return node;
  }
  function clock(ms) {
    return new Date(ms).toISOString().slice(0, 16).replace("T", " ") + " UTC";
  }
  function requestChart(rows) {
    const timed = rows.map((r) => ({ t: Date.parse(r.ts_utc), o: outcomeOf(r) })).filter((r) => Number.isFinite(r.t));
    if (!timed.length) return empty("No requests recorded yet.", "Send a request from the Privacy Playground and it appears here.");
    const first = Math.min(...timed.map((r) => r.t));
    const last = Math.max(...timed.map((r) => r.t));
    const COUNT = 32;
    const width = Math.max(60000, last - first + 1) / COUNT;
    const buckets = Array.from({ length: COUNT }, () => ({ answered: 0, blocked: 0, refused: 0, other: 0 }));
    timed.forEach((r) => { buckets[Math.min(COUNT - 1, Math.floor((r.t - first) / width))][r.o] += 1; });
    const peak = Math.max(1, ...buckets.map((b) => b.answered + b.blocked + b.refused + b.other));
    const chart = svg("svg", { class: "chart", viewBox: "0 0 320 100", preserveAspectRatio: "none", role: "img",
      "aria-label": timed.length + " requests between " + clock(first) + " and " + clock(last) + ", at most " + peak + " in one interval." });
    [0.5, 25, 50, 75, 99.5].forEach((y) => chart.append(svg("line", { class: "grid", x1: 0, x2: 320, y1: y, y2: y, "vector-effect": "non-scaling-stroke" })));
    buckets.forEach((b, i) => {
      const total = b.answered + b.blocked + b.refused + b.other;
      if (!total) return;
      const group = svg("g", null, svg("title", null, clock(first + i * width) + ": " + OUTCOMES.filter((o) => b[o.key]).map((o) => b[o.key] + " " + o.label.toLowerCase()).join(", ")));
      let y = 100;
      OUTCOMES.forEach((o) => {
        if (!b[o.key]) return;
        const height = (b[o.key] / peak) * 96;
        y -= height;
        group.append(svg("rect", { class: "c-" + o.key, x: i * 10 + 1.5, y: y, width: 7, height: height }));
      });
      chart.append(group);
    });
    return h("div", { class: "stack-tight gap-s" },
      chart,
      h("div", { class: "section-head metric-note" },
        h("span", { text: clock(first) }),
        h("span", { class: "peak", text: "Bar height: 0 to " + peak + (peak === 1 ? " request" : " requests") }),
        h("span", { text: clock(last) })));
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

    const actionTotals = { allow: 0, mask: 0, block: 0 };
    const entityTotals = {};
    rows.forEach((row) => {
      Object.entries(row.action_counts || {}).forEach(([action, n]) => { actionTotals[action] = (actionTotals[action] || 0) + n; });
      Object.entries(row.entity_counts || {}).forEach(([type, n]) => { entityTotals[type] = (entityTotals[type] || 0) + n; });
    });
    const entityRows = Object.entries(entityTotals).sort((a, b) => b[1] - a[1]).slice(0, 8);
    const recent = rows.slice(0, 8);

    return h("div", { class: "stack" },
      h("div", { class: "strip" },
        stat("Requests loaded", String(total), "Latest 200 audit rows at most"),
        stat("Blocked by policy", String(counts.blocked), total ? percentOf(counts.blocked, total) + " of loaded rows" : "No rows yet"),
        stat("Placeholders restored", String(restored), unresolved ? unresolved + " not resolved" : "None left unresolved"),
        stat("Median latency", medianLatency === null ? "-" : fmt(medianLatency, 1) + " ms", "Answered requests only")),
      h("div", { class: "cols-2 level" },
        h("section", { class: "panel stack-tight", "aria-labelledby": "ov-chart-h" },
          h("div", { class: "section-head" }, h("h2", { id: "ov-chart-h", text: "Requests over time" }),
            h("ul", { class: "legend" }, OUTCOMES.map((o) => h("li", null,
              h("span", { class: "sw " + o.key, "aria-hidden": "true" }), o.label + " ", h("strong", { text: String(counts[o.key]) }))))),
          requestChart(rows)),
        h("section", { class: "panel stack-tight", "aria-labelledby": "ov-sys-h" },
          h("h2", { id: "ov-sys-h", text: "Runtime" }),
          kvList([
            ["Gateway", h("span", { class: "status-pill" }, h("span", { class: "dot ok", "aria-hidden": "true" }), h("span", { id: "ov-health", text: "Checking /health…" }))],
            ["Active policy", "Version " + policy.version + ", " + policy.policy.mode + " mode, default " + policy.policy.default_action],
            ["Routes", "gds-mock (no model), gds-ollama (local)"],
            ["Provider probes", "Not run. Availability shows when a request is made."],
            ["Evaluation", latestRun ? "Run " + latestRun.id + " recorded" : (runs.dataset_available === false ? "No run. Development dataset withheld." : "No run recorded yet.")],
          ]),
          h("div", { class: "actions" },
            h("a", { class: "button primary", href: "#/playground", text: "Open Playground" }),
            h("a", { class: "button", href: "#/policy", text: "View policy" })))),
      h("div", { class: "cols-2" },
        h("section", { class: "panel stack-tight", "aria-labelledby": "ov-recent-h" },
          h("div", { class: "section-head" }, h("h2", { id: "ov-recent-h", text: "Recent requests" }),
            h("a", { href: "#/requests", text: "Open Request Inspector" })),
          recent.length
            ? table(null,
              [{ label: "Time (UTC)", nowrap: true }, { label: "Route" }, { label: "Outcome" }, { label: "Detections", num: true }, { label: "Latency ms", num: true }],
              recent.map((r) => [fmtTime(r.ts_utc).replace(" UTC", ""), h("code", { text: r.route }), outcomeBadge(r), String(detectionCount(r)), fmt(r.latency_ms, 1)]),
              { tight: true })
            : empty("No requests recorded yet.", "Send a request from the Privacy Playground to see a row here.")),
        h("section", { class: "panel stack-tight", "aria-labelledby": "ov-detect-h" },
          h("div", { class: "section-head" }, h("h2", { id: "ov-detect-h", text: "Detections by type" }),
            h("span", { class: "metric-note", text: actionTotals.mask + " masked, " + actionTotals.block + " blocked, " + actionTotals.allow + " allowed" })),
          entityRows.length ? meters(entityRows) : empty("No detections in the loaded rows.", "Counts appear after a request that contains personal data."))));
  }

  // Privacy Playground (flagship) ---------------------------------------------------------------
  // What you send sits beside what the provider receives. Highlights are drawn from the start and end offsets
  // the analysis returns, using textContent only.
  const PROVIDER_LABEL = { "gds-mock": "Mock provider (no model)", "gds-ollama": "Ollama (local model)" };
  const SAMPLES = [
    { label: "Support ticket", text: "Ticket 48213. Requester: Oliver Thornbury, contact oliver.thornbury@example.org, phone +44 20 7946 0958. Refund to IBAN GB82 WEST 1234 5698 7654 32, please confirm." },
    { label: "German enquiry", text: "Kundin Katharina Weber, Musterstraße 12, 10115 Berlin, bittet um Rückruf unter +49 (0)30 1234 5678. IBAN DE89 37 04 00 44 05 32 01 30 00." },
    { label: "French file", text: "Dossier : Hélène Vautrin, joignable au +33 6 00 00 12 34, né le 14 mars 1985, 8 rue de la Paix, 75002 Paris. Virement vers FR76 3000 6000 0112 3456 7890 189." },
    { label: "Blocked card", text: "Please charge card 4111 1111 1111 1111 for the renewal." },
  ];
  const playgroundDraft = { text: "", language: "", model: "gds-mock" };

  function annotate(text, entities) {
    const out = h("div", { class: "doc" });
    const spans = (entities || [])
      .filter((e) => Number.isInteger(e.start) && Number.isInteger(e.end) && e.start >= 0 && e.end > e.start && e.end <= text.length && text.slice(e.start, e.end) === e.value)
      .sort((a, b) => a.start - b.start);
    let cursor = 0;
    for (const e of spans) {
      if (e.start < cursor) continue; // an overlapping span is shown once, by the first span
      if (e.start > cursor) out.append(text.slice(cursor, e.start));
      out.append(h("span", {
        class: "ent " + (e.action || ""),
        tabindex: "0",
        "data-e": String((entities || []).indexOf(e)),
        title: e.type + ", " + (e.action || "-") + ", score " + fmt(e.score, 2),
        text: text.slice(e.start, e.end),
      }));
      cursor = e.end;
    }
    if (cursor < text.length) out.append(text.slice(cursor));
    return out;
  }

  // Placeholders are shown as chips. The full token stays in the text; only its random suffix is dimmed.
  function tokenised(text, links) {
    const out = h("div", { class: "doc mono-doc" });
    const pattern = /<([A-Z_]+_\d+)(_[0-9a-f]+)>/g;
    let cursor = 0;
    let index = 0;
    let match;
    while ((match = pattern.exec(text || "")) !== null) {
      out.append((text || "").slice(cursor, match.index));
      const chip = h("span", { class: "token" }, "<" + match[1], h("span", { class: "suffix", text: match[2] }), ">");
      if (links && links[index] !== undefined) {
        chip.setAttribute("data-e", String(links[index]));
        chip.tabIndex = 0;
      }
      index += 1;
      out.append(chip);
      cursor = match.index + match[0].length;
    }
    out.append((text || "").slice(cursor));
    return out;
  }

  // Which entity each placeholder stands for, in text order. No links unless the counts agree.
  function linksFor(text, entities) {
    const masked = entities.map((e, i) => [e, i]).filter(([e]) => e.action === "mask").sort((a, b) => a[0].start - b[0].start);
    const found = (text || "").match(/<[A-Z_]+_\d+_[0-9a-f]+>/g) || [];
    return found.length === masked.length ? masked.map(([, i]) => i) : null;
  }

  function copyButton(label, text, node) {
    const button = h("button", { type: "button", class: "ghost copy-btn", text: "Copy", "aria-label": "Copy " + label });
    button.addEventListener("click", async () => {
      let copied = false;
      try {
        if (navigator.clipboard && window.isSecureContext) {
          await navigator.clipboard.writeText(text);
          copied = true;
        }
      } catch (error) {
        copied = false;
      }
      if (!copied && node) {
        const range = document.createRange();
        range.selectNodeContents(node);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
      }
      button.textContent = copied ? "Copied" : "Selected: copy by hand";
      setTimeout(() => { button.textContent = "Copy"; }, 1800);
    });
    return button;
  }

  function annotationLegend() {
    return h("div", { class: "key-legend" },
      h("span", null, h("i", { class: "sw-mask" }), "Masked"),
      h("span", null, h("i", { class: "sw-block" }), "Blocked by policy"),
      h("span", null, h("i", { class: "sw-allow" }), "Allowed"));
  }

  // The masked text carries one placeholder per masked span, in text order. Pair them only when the counts agree.
  function placeholdersFor(maskedText, entities) {
    const tokens = (maskedText || "").match(/<[A-Z_]+_\d+_[0-9a-f]+>/g) || [];
    const masked = (entities || []).filter((e) => e.action === "mask").sort((a, b) => a.start - b.start);
    return tokens.length === masked.length ? masked.map((e, i) => tokens[i]) : null;
  }

  function entityTable(entities, maskedText) {
    if (!entities.length) {
      return empty("No personal data detected above the policy threshold.",
        "The text would be forwarded unchanged under the current policy. This does not mean it contains no personal data; the detectors cover only the types listed in the policy.");
    }
    const placeholders = placeholdersFor(maskedText, entities);
    let index = 0;
    return table(null, [
      { label: "Type", nowrap: true }, { label: "Value" }, { label: "Score", num: true }, { label: "Action" }, { label: "Placeholder" },
    ], entities.map((e) => {
      // Only a masked value has a placeholder. A blocked request forwards nothing; an allowed value is left as it is.
      const cell = e.action === "mask"
        ? h("code", { text: placeholders ? placeholders[index++] : "-" })
        : h("span", { class: "muted", text: e.action === "block" ? "Not forwarded" : "Unchanged" });
      return [h("code", { text: e.type }), e.value, fmt(e.score, 2), badge(e.action), cell];
    }), { tight: true });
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

  function tabs(label, items, selected) {
    const panel = h("div", { class: "tabpanel", role: "tabpanel", tabindex: "0", id: "pg-tabpanel" });
    const buttons = items.map((item, i) => h("button", { type: "button", role: "tab", id: "pg-tab-" + i, "aria-controls": "pg-tabpanel", text: item.label }));
    function select(i, focus) {
      buttons.forEach((b, j) => { b.setAttribute("aria-selected", String(i === j)); b.tabIndex = i === j ? 0 : -1; });
      panel.setAttribute("aria-labelledby", "pg-tab-" + i);
      panel.replaceChildren(items[i].build());
      if (focus) buttons[i].focus();
    }
    buttons.forEach((b, i) => {
      b.addEventListener("click", () => select(i));
      b.addEventListener("keydown", (event) => {
        const move = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
        if (move) { event.preventDefault(); select((i + move + buttons.length) % buttons.length, true); }
      });
    });
    select(selected || 0);
    return h("section", { class: "panel" }, h("div", { class: "tabs", role: "tablist", "aria-label": label }, buttons), panel);
  }

  const GATE_ICON = () => svg("svg", { viewBox: "0 0 16 16", "aria-hidden": "true", fill: "none", stroke: "currentColor", "stroke-width": "1.5", "stroke-linecap": "round", "stroke-linejoin": "round" },
    svg("path", { d: "M3 2.5v11M13 2.5v11M5.5 8h5M8.5 6l2 2-2 2" }));

  async function buildPlayground() {
    const textInput = h("textarea", { id: "pg-text", maxlength: "20000", spellcheck: "false", "aria-describedby": "pg-count",
      placeholder: "Type or paste synthetic text, or load a sample above…" });
    textInput.value = playgroundDraft.text;
    const langSelect = h("select", { id: "pg-lang", "aria-label": "Language" },
      h("option", { value: "", text: "Detect language" }),
      h("option", { value: "en", text: "English" }),
      h("option", { value: "de", text: "German" }),
      h("option", { value: "fr", text: "French" }));
    langSelect.value = playgroundDraft.language;
    const modelSelect = h("select", { id: "pg-model", "aria-label": "Provider" },
      h("option", { value: "gds-mock", text: "Mock provider (no model)" }),
      h("option", { value: "gds-ollama", text: "Ollama (local model)" }));
    modelSelect.value = playgroundDraft.model;
    const count = h("span", { id: "pg-count", class: "num" });
    const status = h("span", { class: "status-line", role: "status", "aria-live": "polite" });
    const analyseButton = h("button", { type: "button", text: "Analyse only" });
    const runButton = h("button", { type: "button", class: "primary" }, "Send through gateway ", h("kbd", { text: navigator.platform.startsWith("Mac") ? "⌘↵" : "Ctrl ↵" }));

    const receivedHead = h("span", { class: "badge", text: "Not analysed" });
    const copyHolder = h("span", { class: "head-tools" });
    const marked = h("div", { class: "marked", hidden: true });
    const HINT = "Hover or focus a marked value or a placeholder to see how they are linked.";
    const insight = h("p", { class: "insight", "aria-live": "polite" }, "Analyse or send to see each value, its decision and its placeholder.");
    const viewButtons = ["Edit", "Marked"].map((name) => h("button", { type: "button", "aria-pressed": "false", text: name }));
    let linkedEntities = [];
    let linkedTokens = [];
    function setView(name) {
      const showMarked = name === "Marked";
      marked.hidden = !showMarked;
      textInput.hidden = showMarked;
      viewButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.textContent === name)));
    }
    viewButtons[0].addEventListener("click", () => { setView("Edit"); textInput.focus(); });
    viewButtons[1].addEventListener("click", () => setView("Marked"));
    const receivedBody = h("div", { class: "side-body" });
    const pipeline = h("ol", { class: "pipeline", "aria-label": "Request stages" });
    const below = h("div", { class: "stack" });
    let hasResult = false;

    function stages(values) {
      const names = ["Detected", "Policy", "Provider", "Restored", "Audit"];
      pipeline.replaceChildren(...names.map((name, i) => {
        const value = values && values[i];
        return h("li", { "data-state": value ? value[1] || "done" : "idle" },
          h("span", { class: "stage", text: name }),
          h("span", { class: "result", title: value ? value[0] : "Waiting", text: value ? value[0] : "Waiting" }));
      }));
    }
    function idle() {
      hasResult = false;
      setView("Edit");
      viewButtons[1].disabled = true;
      copyHolder.replaceChildren();
      marked.replaceChildren();
      linkedEntities = [];
      insight.textContent = "Analyse or send to see each value, its decision and its placeholder.";
      receivedHead.className = "badge";
      receivedHead.textContent = "Not analysed";
      receivedBody.className = "";
      receivedBody.replaceChildren(h("div", { class: "doc-empty" },
        h("strong", { text: "Nothing has been sent." }),
        h("span", { text: "The masked text appears here, exactly as a provider would get it." })));
      stages(null);
      below.replaceChildren();
    }
    function updateCount() {
      count.textContent = textInput.value.length.toLocaleString("en-GB") + " of 20,000 characters. Synthetic data only.";
      analyseButton.disabled = runButton.disabled = !textInput.value.trim();
    }
    function edited() {
      playgroundDraft.text = textInput.value;
      updateCount();
      if (hasResult) {
        receivedBody.className = "stale";
        status.textContent = "Text changed since this result.";
      }
    }
    textInput.addEventListener("input", edited);
    langSelect.addEventListener("change", () => { playgroundDraft.language = langSelect.value; });
    modelSelect.addEventListener("change", () => { playgroundDraft.model = modelSelect.value; });

    function payload() {
      const body = { text: textInput.value };
      if (langSelect.value) body.language = langSelect.value;
      return body;
    }
    function setBusy(busy) {
      analyseButton.disabled = runButton.disabled = busy || !textInput.value.trim();
      receivedBody.setAttribute("aria-busy", String(busy));
    }

    // run is null for an analysis only, or { data, audit } after the provider answered.
    function show(text, analysis, run, failure) {
      const entities = analysis.entities || [];
      const masked = entities.filter((e) => e.action === "mask").length;
      const blockedCount = entities.filter((e) => e.action === "block").length;
      const blocked = Boolean(analysis.blocked);
      hasResult = true;
      receivedBody.className = "side-body arrive";
      linkedEntities = entities;
      linkedTokens = [];
      marked.replaceChildren(annotate(text, entities));
      viewButtons[1].disabled = false;
      setView("Marked");
      insight.textContent = entities.length ? HINT : "Nothing was detected above the policy threshold. That does not mean the text holds no personal data.";
      copyHolder.replaceChildren();
      if (blocked) {
        receivedHead.className = "badge block";
        receivedHead.textContent = "Blocked";
        receivedBody.replaceChildren(h("div", { class: "doc-empty", role: "alert" },
          h("strong", { text: "Blocked by policy. Nothing was forwarded." }),
          h("span", { text: blockedCount + " detected value(s) match a block rule. No masked payload is produced, and the gateway answers with an error and a request ID." })));
      } else {
        receivedHead.className = "badge " + (masked ? "mask" : "allow");
        receivedHead.textContent = run ? "Sent" : "Preview, not sent";
        const outgoing = run ? run.data.provider_input : analysis.masked_text;
        const links = linksFor(outgoing, entities);
        if (links) (outgoing.match(/<[A-Z_]+_\d+_[0-9a-f]+>/g) || []).forEach((t, i) => { linkedTokens[links[i]] = t; });
        const sent = tokenised(outgoing, links);
        receivedBody.replaceChildren(sent);
        copyHolder.replaceChildren(copyButton("the masked text", outgoing, sent));
      }
      const audit = run ? run.audit : (failure ? failure.audit : null);
      stages([
        [entities.length + (entities.length === 1 ? " value" : " values") + ", " + analysis.language.toUpperCase()],
        [blocked ? "Blocked" : masked ? masked + " masked" : "Unchanged", blocked ? "block" : "done"],
        blocked ? ["Not called", "block"] : run ? [PROVIDER_LABEL[run.model]] : failure ? ["Failed", "block"] : null,
        run ? [fmtInt(run.audit ? run.audit.restored_count : null) + (run.audit && run.audit.restored_count === 1 ? " placeholder" : " placeholders")] : blocked ? ["Nothing to restore"] : null,
        audit ? ["Status " + audit.status + ", " + fmt(audit.latency_ms, 1) + " ms"] : null,
      ]);

      const requestId = run ? run.data.request_id : (failure ? failure.requestId : null);
      const items = [{
        label: "Detections (" + entities.length + ")",
        build: () => {
          const listing = entityTable(entities, analysis.masked_text);
          listing.querySelectorAll("tbody tr").forEach((tr, i) => tr.setAttribute("data-e", String(i)));
          return h("div", { class: "stack-tight" },
            listing,
            h("div", { class: "section-head" },
              h("p", { class: "help", text: "Policy version " + analysis.policy_version + ", " + analysis.mode + " mode. Scores come from the detector." }),
              annotationLegend()));
        },
      }];
      if (run) {
        items.push({
          label: "Reply and restore",
          build: () => {
            const raw = h("pre", { class: "out", tabindex: "0", text: run.data.provider_reply_with_placeholders });
            const restored = h("pre", { class: "out", tabindex: "0", text: run.data.restored_reply });
            return h("div", { class: "cols-even" },
              h("div", null, h("div", { class: "out-head" }, h("p", { class: "out-label", text: "Provider reply, with placeholders" }), copyButton("the provider reply", run.data.provider_reply_with_placeholders, raw)), raw),
              h("div", null, h("div", { class: "out-head" }, h("p", { class: "out-label", text: "Restored for the caller" }), copyButton("the restored reply", run.data.restored_reply, restored)), restored));
          },
        });
      }
      if (requestId) {
        items.push({
          label: "Audit record",
          build: () => h("div", { class: "stack-tight" },
            kvList([
              ["Request ID", h("code", { text: requestId })],
              ["Time (UTC)", audit ? fmtTime(audit.ts_utc) : "-"],
              ["Status", audit ? fmtInt(audit.status) : "-"],
              ["Error code", audit ? audit.error_code || "-" : "-"],
              ["Provider", audit ? audit.provider || "-" : "-"],
              ["Policy version", audit ? fmtInt(audit.policy_version) : "-"],
              ["Latency (ms)", audit ? fmt(audit.latency_ms, 1) : "-"],
              ["Placeholders restored", audit ? fmtInt(audit.restored_count) : "-"],
            ]),
            h("p", { class: "help", text: "The row holds counts, codes, versions and timings. It never holds the text or the detected values." }),
            h("div", { class: "actions" }, h("a", { class: "button", href: "#/requests", text: "Open in Request Inspector", onclick: () => { selectedRequestId = requestId; keepSelection = true; } }))),
        });
      }
      below.replaceChildren(tabs("Result detail", items, run ? 1 : 0));
      if (failure) below.prepend(failure.node);
    }

    async function analyse() {
      if (analyseButton.disabled) return;
      const text = textInput.value;
      setBusy(true);
      status.textContent = "Analysing…";
      try {
        const data = await api("POST", "/admin/playground/analyze", payload());
        show(text, data, null, null);
        status.textContent = "Analysis complete. Nothing was sent to a provider.";
      } catch (error) {
        idle();
        below.replaceChildren(errorNode(error, "Analysis not completed"));
        status.textContent = "Analysis failed.";
      } finally {
        setBusy(false);
      }
    }

    async function send() {
      if (runButton.disabled) return;
      const text = textInput.value;
      const model = modelSelect.value;
      setBusy(true);
      status.textContent = model === "gds-ollama" ? "Sending to the local model. This can take several seconds…" : "Sending through the gateway…";
      let analysis = null;
      try {
        analysis = await api("POST", "/admin/playground/analyze", payload());
        const body = payload();
        body.model = model;
        const data = await api("POST", "/admin/playground/run", body);
        const audit = await auditRowFor(data.request_id);
        show(text, analysis, { data: data, audit: audit, model: model }, null);
        status.textContent = "Done. The reply was restored for the caller.";
      } catch (error) {
        const audit = await auditRowFor(error.requestId);
        const blocked = error.code === "blocked_by_policy";
        if (analysis) {
          show(text, analysis, null, { audit: audit, requestId: error.requestId, node: blocked
            ? notice("error", "Request blocked by policy", "Nothing reached a provider. Request ID " + (error.requestId || "not issued") + " is recorded as metadata.")
            : errorNode(error, "Request not completed") });
        } else {
          idle();
          below.replaceChildren(errorNode(error, "Request not completed"));
        }
        status.textContent = blocked ? "Blocked. Nothing was forwarded." : "The request failed.";
      } finally {
        setBusy(false);
      }
    }

    analyseButton.addEventListener("click", analyse);
    runButton.addEventListener("click", send);
    textInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) { event.preventDefault(); send(); }
    });

    function load(sample) {
      textInput.value = sample.text;
      idle();
      edited();
      status.textContent = "Sample loaded: " + sample.label + ".";
      textInput.focus();
    }

    idle();
    updateCount();
    const root = h("div", { class: "stack workbench" },
      h("div", { class: "bench" },
        h("div", { class: "bench-bar" },
          h("div", { class: "samples", role: "group", "aria-label": "Load a synthetic sample" },
            h("span", { class: "help", text: "Samples" }),
            SAMPLES.map((sample) => h("button", { type: "button", class: "ghost", text: sample.label, onclick: () => load(sample) }))),
          h("span", { class: "spacer" }),
          langSelect, modelSelect),
        h("div", { class: "crossing" },
          h("div", { class: "side" },
            h("div", { class: "side-head" }, h("h2", null, h("label", { for: "pg-text", class: "bare-label", text: "Your application sends" })),
              h("div", { class: "segmented view-toggle", role: "group", "aria-label": "View of your text" }, viewButtons)),
            textInput,
            marked,
            h("div", { class: "composer-foot" }, count, h("div", { class: "run-actions" }, analyseButton, runButton))),
          h("div", { class: "boundary", "aria-hidden": "true" }, h("span", { class: "gate" }, GATE_ICON())),
          h("div", { class: "side received" },
            h("div", { class: "side-head" }, h("h2", { text: "The provider receives" }), h("div", { class: "head-tools" }, copyHolder, receivedHead)),
            receivedBody)),
        insight,
        pipeline),
      status,
      below);

    // Linked states: one entity, shown in the marked text, the placeholder and the table row.
    let active = null;
    function link(index) {
      if (index === active) return;
      active = index;
      root.querySelectorAll("[data-e].linked").forEach((n) => n.classList.remove("linked"));
      if (index === null) { if (linkedEntities.length) insight.textContent = HINT; return; }
      root.querySelectorAll('[data-e="' + index + '"]').forEach((n) => n.classList.add("linked"));
      const e = linkedEntities[Number(index)];
      if (!e) return;
      const outcome = e.action === "mask" ? (linkedTokens[Number(index)] ? "The provider receives " + linkedTokens[Number(index)] + " in its place." : "It is replaced by a placeholder.")
        : e.action === "block" ? "It blocks the request, so nothing is forwarded." : "The policy allows it, so it is forwarded as written.";
      insight.replaceChildren(h("code", { text: e.type }), " ", badge(e.action), " score " + fmt(e.score, 2) + ". " + outcome);
    }
    const from = (event) => { const n = event.target.closest("[data-e]"); return n ? n.getAttribute("data-e") : null; };
    root.addEventListener("mouseover", (event) => link(from(event)));
    root.addEventListener("focusin", (event) => link(from(event)));
    root.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey) && event.target !== textInput) { event.preventDefault(); send(); }
    });
    return root;
  }

  // Request Inspector -----------------------------------------------------------------------
  async function buildRequests() {
    const audit = await api("GET", "/admin/audit?limit=" + requestFilters.limit);
    const rows = audit.rows || [];
    const routes = Array.from(new Set(rows.map((r) => r.route).filter(Boolean))).sort();
    if (!keepSelection) selectedRequestId = null;
    keepSelection = false;

    const outcomes = [{ key: "all", label: "All" }].concat(OUTCOMES);
    const segmented = h("div", { class: "segmented", role: "group", "aria-label": "Outcome" }, outcomes.map((o) => {
      const n = o.key === "all" ? rows.length : rows.filter((r) => outcomeOf(r) === o.key).length;
      return h("button", { type: "button", "data-key": o.key, "aria-pressed": String(requestFilters.outcome === o.key),
        onclick: () => { requestFilters.outcome = o.key; renderTable(); } }, o.label + " ", h("span", { class: "count", text: String(n) }));
    }));
    const search = h("input", { type: "search", id: "rq-search", "aria-label": "Search by request ID or error code", placeholder: "Search ID or error code…", autocomplete: "off", spellcheck: "false" });
    search.value = requestFilters.search;
    const routeSelect = h("select", { id: "rq-route", "aria-label": "Route" },
      h("option", { value: "all", text: "All routes" }),
      routes.map((route) => h("option", { value: route, text: route })));
    routeSelect.value = routes.includes(requestFilters.route) ? requestFilters.route : "all";
    const limitSelect = h("select", { id: "rq-limit", "aria-label": "Rows loaded" },
      [50, 100, 200, 500].map((n) => h("option", { value: String(n), text: "Latest " + n })));
    limitSelect.value = String(requestFilters.limit);

    const countLine = h("p", { class: "table-note", role: "status" });
    const tableHolder = h("div", { class: "stack-tight" });
    const pager = h("div", { class: "pager", hidden: true });
    const detailHolder = h("aside", { class: "panel detail", "aria-label": "Selected request" });

    function matches(row) {
      if (requestFilters.outcome !== "all" && outcomeOf(row) !== requestFilters.outcome) return false;
      if (requestFilters.route !== "all" && row.route !== requestFilters.route) return false;
      const needle = requestFilters.search.trim().toLowerCase();
      return !needle || (String(row.request_id) + " " + (row.error_code || "")).toLowerCase().includes(needle);
    }

    function renderDetail(row) {
      if (!row) {
        detailHolder.replaceChildren(h("h2", { text: "Request metadata" }),
          h("p", { class: "muted", text: "Select a row to see its metadata. Use the up and down arrow keys to move between rows." }));
        return;
      }
      const tallies = (obj) => {
        const entries = Object.entries(obj || {}).filter(([, v]) => v);
        return entries.length
          ? kvList(entries.map(([key, v]) => [key, fmtInt(v)]))
          : h("p", { class: "help", text: "None" });
      };
      detailHolder.replaceChildren(
        h("div", { class: "section-head" }, h("h2", { text: "Request metadata" }), outcomeBadge(row)),
        kvList([
          ["Request ID", h("code", { text: row.request_id })],
          ["Time (UTC)", fmtTime(row.ts_utc)],
          ["Route", h("code", { text: row.route })],
          ["Status", fmtInt(row.status)],
          ["Error code", row.error_code || "-"],
          ["Provider", row.provider || "-"],
          ["Model", row.model || "-"],
          ["Policy version", fmtInt(row.policy_version)],
          ["Mode", row.mode || "-"],
          ["Languages", listText(row.languages)],
          ["Latency (ms)", fmt(row.latency_ms, 1)],
          ["Placeholders restored", fmtInt(row.restored_count)],
          ["Not resolved", fmtInt(row.unrestored_count)],
          ["Replies redacted", fmtInt(row.reply_redacted_count)],
        ]),
        h("h3", { text: "Detections by type" }), tallies(row.entity_counts),
        h("h3", { text: "Actions applied" }), tallies(row.action_counts),
        h("p", { class: "help", text: "This row holds counts, codes, versions and timings. It cannot hold request text, detected values or provider replies." }));
    }

    function select(id, focus) {
      selectedRequestId = id;
      renderTable();
      if (focus) {
        const row = tableHolder.querySelector('tr[data-selected="true"]');
        if (row) row.focus();
      }
    }

    function renderTable() {
      const visible = rows.filter(matches);
      for (const button of segmented.children) button.setAttribute("aria-pressed", String(button.dataset.key === requestFilters.outcome));
      const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
      const at = visible.findIndex((r) => r.request_id === selectedRequestId);
      if (at >= 0 && requestFilters.follow) requestFilters.page = Math.floor(at / PAGE_SIZE);
      requestFilters.follow = false;
      requestFilters.page = Math.min(Math.max(0, requestFilters.page), pages - 1);
      const first = requestFilters.page * PAGE_SIZE;
      const shown = visible.slice(first, first + PAGE_SIZE);
      countLine.textContent = (shown.length ? "Rows " + (first + 1) + " to " + (first + shown.length) + " of " + visible.length : "No rows") +
        (visible.length === rows.length ? " loaded" : " matching, from " + rows.length + " loaded") + ". The gateway returns the newest " + requestFilters.limit + " at most.";
      const step = (by) => () => { requestFilters.page += by; selectedRequestId = null; renderTable(); };
      pager.hidden = pages < 2;
      pager.replaceChildren(
        h("button", { type: "button", text: "Newer", disabled: requestFilters.page === 0, onclick: step(-1) }),
        h("span", { class: "help", text: "Page " + (requestFilters.page + 1) + " of " + pages }),
        h("button", { type: "button", text: "Older", disabled: requestFilters.page >= pages - 1, onclick: step(1) }));
      if (!rows.length || !visible.length) {
        tableHolder.replaceChildren(rows.length
          ? empty("No requests match these filters.", "Clear the search or choose another outcome.")
          : empty("No requests recorded yet.", "Send a request from the Privacy Playground or the /v1 API. Each one adds a metadata row here."));
        renderDetail(null);
        return;
      }
      if (!shown.some((r) => r.request_id === selectedRequestId)) selectedRequestId = null;
      const active = selectedRequestId || shown[0].request_id;
      tableHolder.replaceChildren(table(null,
        [{ label: "Time (UTC)", nowrap: true }, { label: "Request ID" }, { label: "Outcome" }, { label: "Route" }, { label: "Provider" },
          { label: "Detections", num: true }, { label: "Latency ms", num: true }],
        shown.map((row) => [h("span", null, h("span", { class: "date", text: fmtTime(row.ts_utc).slice(0, 11) }), fmtTime(row.ts_utc).slice(11, 19)), h("code", { text: String(row.request_id).slice(0, 8) }), outcomeBadge(row),
          h("code", { text: row.route }), row.provider || "-", String(detectionCount(row)), fmt(row.latency_ms, 1)]),
        { tight: true, rowProps: (cells, index) => {
          const id = shown[index].request_id;
          return {
            "data-row": "true", "data-selected": String(id === selectedRequestId), tabindex: id === active ? "0" : "-1",
            "aria-label": "Request " + String(id).slice(0, 8),
            onclick: () => {
              select(id, true);
              // Below the two-column layout the detail sits under the list, so bring it into view.
              if (window.matchMedia("(max-width: 1279px)").matches) detailHolder.scrollIntoView({ block: "nearest" });
            },
            onkeydown: (event) => {
              const move = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
              if (move && shown[index + move]) { event.preventDefault(); select(shown[index + move].request_id, true); }
              else if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(id, true); }
            },
          };
        } }));
      renderDetail(visible.find((r) => r.request_id === selectedRequestId) || null);
    }

    requestFilters.follow = true;
    search.addEventListener("input", () => { requestFilters.search = search.value; requestFilters.page = 0; renderTable(); });
    routeSelect.addEventListener("change", () => { requestFilters.route = routeSelect.value; requestFilters.page = 0; renderTable(); });
    limitSelect.addEventListener("change", () => { requestFilters.limit = Number(limitSelect.value); render(); });

    renderTable();
    return h("div", { class: "stack" },
      h("div", { class: "toolbar" }, segmented, h("span", { class: "spacer" }), search, routeSelect, limitSelect),
      h("div", { class: "inspector" },
        h("div", { class: "stack-tight" }, tableHolder, pager, countLine),
        detailHolder));
  }

  // Policy Studio ------------------------------------------------------------------------------
  let policyDraft = null;       // unsaved YAML, kept in memory while the tab is open
  window.addEventListener("beforeunload", (event) => { if (policyDraft) event.preventDefault(); });

  const ACTION_RANK = { allow: 0, mask: 1, block: 2 };

  // Reads only simple block-style YAML. Returns null for anything it cannot edit without guessing.
  function readPolicyText(text) {
    const lines = text.split("\n");
    const model = { lines: lines, entities: {}, scores: {}, entityLine: {}, scoreLine: {}, scoreHeader: -1, scoreIndent: "  ", defaultAction: null, defaultLine: -1, minScore: null };
    let block = null;
    const seen = {};
    for (let i = 0; i < lines.length; i += 1) {
      const line = lines[i];
      if (/^\s*(#.*)?$/.test(line)) continue;
      if (!/^\s/.test(line)) {
        const key = line.split(":")[0];
        if (seen[key]) return null;
        seen[key] = true;
        block = null;
        if (/^entities:\s*(#.*)?$/.test(line)) block = "entities";
        else if (/^entity_min_scores:\s*(#.*)?$/.test(line)) { block = "scores"; model.scoreHeader = i; }
        else if (key === "entities" || key === "entity_min_scores" || /[&*{<]/.test(line.split("#")[0])) return null;
        const action = line.match(/^default_action:\s*(allow|mask|block)\s*(#.*)?$/);
        if (action) { model.defaultAction = action[1]; model.defaultLine = i; }
        const min = line.match(/^min_score:\s*([0-9.]+)\s*(#.*)?$/);
        if (min) model.minScore = Number(min[1]);
        continue;
      }
      if (!block) continue;
      const item = block === "entities"
        ? line.match(/^(\s+)([A-Z0-9_]+):\s*(allow|mask|block)\s*(#.*)?$/)
        : line.match(/^(\s+)([A-Z0-9_]+):\s*([0-9]*\.?[0-9]+)\s*(#.*)?$/);
      if (!item) return null;
      if (block === "entities") {
        if (item[2] in model.entities) return null;
        model.entities[item[2]] = item[3];
        model.entityLine[item[2]] = i;
      } else {
        if (item[2] in model.scores) return null;
        model.scores[item[2]] = Number(item[3]);
        model.scoreLine[item[2]] = i;
        model.scoreIndent = item[1];
      }
    }
    return model;
  }

  function sameMap(a, b) {
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length && keys.every((k) => a[k] === b[k]);
  }

  function writeAction(model, type, action) {
    const lines = model.lines.slice();
    const i = model.entityLine[type];
    lines[i] = lines[i].replace(/(:\s*)(allow|mask|block)/, "$1" + action);
    return lines.join("\n");
  }

  function writeScore(model, type, value) {
    const lines = model.lines.slice();
    const i = model.scoreLine[type];
    if (i !== undefined) {
      if (value === null) {
        lines.splice(i, 1);
        if (Object.keys(model.scores).length === 1) lines.splice(model.scoreHeader, 1);
      } else {
        lines[i] = lines[i].replace(/(:\s*)[0-9]*\.?[0-9]+/, "$1" + value);
      }
    } else if (value !== null) {
      if (model.scoreHeader >= 0) lines.splice(model.scoreHeader + 1, 0, model.scoreIndent + type + ": " + value);
      else lines.push("entity_min_scores:", "  " + type + ": " + value);
    }
    return lines.join("\n");
  }

  async function buildPolicy() {
    const [current, versions] = await Promise.all([
      api("GET", "/admin/policy"),
      api("GET", "/admin/policy/versions"),
    ]);
    const policy = current.policy;
    const original = current.yaml;

    const editor = h("textarea", { id: "pol-yaml", class: "mono-input", rows: "31", spellcheck: "false", autocomplete: "off", "aria-describedby": "pol-dirty" });
    editor.value = policyDraft && policyDraft.base === original ? policyDraft.text : original;
    const dirty = h("p", { id: "pol-dirty", class: "help", role: "status" });
    const saveMessage = h("div", { role: "status" });
    const saveButton = h("button", { type: "button", class: "primary", text: "Save as new version" });
    const resetButton = h("button", { type: "button", text: "Discard changes" });

    // The form is offered only if this reading of the saved YAML matches the gateway's own parse of it.
    const saved = readPolicyText(original);
    const trusted = Boolean(saved) && sameMap(saved.entities, policy.entities || {}) && sameMap(saved.scores, policy.entity_min_scores || {})
      && (saved.defaultAction === null || saved.defaultAction === policy.default_action) && (saved.minScore === null || saved.minScore === policy.min_score);
    const rules = h("div", { class: "rules" });
    const summary = h("p", { class: "change-summary", role: "status" });

    function apply(next, focusKey) {
      editor.value = next;
      refreshDirty();
      const target = focusKey && rules.querySelector('[data-focus="' + focusKey + '"]');
      if (target) target.focus();
    }

    function renderRules() {
      const model = trusted ? readPolicyText(editor.value) : null;
      if (!model) {
        summary.textContent = "";
        rules.replaceChildren(notice("warn", "The form is not available for this YAML",
          "Its structure is one the form cannot edit without guessing. Use the YAML tab; the gateway still validates every save."));
        return;
      }
      let changes = 0;
      let weaker = 0;
      const effective = (m, type) => (m.scores[type] !== undefined ? m.scores[type] : policy.min_score);
      const rows = Object.keys(model.entities).sort((a, b) => (ACTION_RANK[saved.entities[b]] || 0) - (ACTION_RANK[saved.entities[a]] || 0) || a.localeCompare(b)).map((type) => {
        const action = model.entities[type];
        const before = saved.entities[type];
        const actionChanged = before !== undefined && before !== action;
        const scoreChanged = effective(model, type) !== effective(saved, type);
        const isWeaker = (actionChanged && ACTION_RANK[action] < ACTION_RANK[before]) || effective(model, type) > effective(saved, type);
        if (actionChanged || scoreChanged) changes += 1;
        if (isWeaker) weaker += 1;
        const group = h("div", { class: "segmented action-set", role: "group", "aria-label": "Action for " + type }, ["allow", "mask", "block"].map((option) =>
          h("button", { type: "button", "data-action": option, "data-focus": type + "-" + option, "aria-pressed": String(option === action), text: option,
            onclick: () => apply(writeAction(model, type, option), type + "-" + option) })));
        const score = h("input", { type: "number", min: "0", max: "1", step: "0.05", class: "score", "data-focus": type + "-score",
          "aria-label": "Minimum score for " + type, placeholder: fmt(policy.min_score, 2) });
        if (model.scores[type] !== undefined) score.value = String(model.scores[type]);
        score.addEventListener("change", () => {
          const n = score.value.trim() === "" ? null : Math.min(1, Math.max(0, Number(score.value)));
          apply(writeScore(model, type, n), type + "-score");
        });
        const note = actionChanged ? "was " + before : scoreChanged ? "threshold was " + fmt(effective(saved, type), 2) : "";
        return h("div", { class: "rule" + (actionChanged || scoreChanged ? " changed" : "") },
          h("code", { text: type }),
          h("span", { class: "rule-note" + (isWeaker ? " weaker" : ""), text: note ? note + (isWeaker ? ", weaker" : "") : "" }),
          group, score);
      });
      summary.className = "change-summary" + (weaker ? " weaker" : "");
      summary.textContent = changes ? changes + (changes === 1 ? " rule changed" : " rules changed") + (weaker ? ", " + weaker + " weakens protection" : "") : editor.value !== original ? "YAML text changed. No rule in this table differs." : "";
      rules.replaceChildren(h("div", { class: "rule rule-head", "aria-hidden": "true" }, h("span", { text: "Entity type" }), h("span"), h("span", { text: "Action" }), h("span", { text: "Minimum score" })), ...rows);
    }

    function refreshDirty() {
      const changed = editor.value !== original;
      policyDraft = changed ? { base: original, text: editor.value } : null;
      dirty.textContent = changed ? "Unsaved changes. The gateway still uses version " + current.version + "." : "No unsaved changes.";
      resetButton.disabled = saveButton.disabled = !changed;
      renderRules();
    }
    editor.addEventListener("input", refreshDirty);
    resetButton.addEventListener("click", () => {
      const discarded = editor.value;
      editor.value = original;
      refreshDirty();
      saveMessage.replaceChildren(h("div", { class: "actions" }, h("span", { class: "help", text: "Changes discarded." }),
        h("button", { type: "button", text: "Undo", onclick: () => { editor.value = discarded; saveMessage.replaceChildren(); refreshDirty(); editor.focus(); } })));
    });
    saveButton.addEventListener("click", async () => {
      saveButton.disabled = true;
      resetButton.disabled = true;
      saveMessage.replaceChildren(h("p", { class: "loading", text: "Saving…" }));
      try {
        const saved = await api("PUT", "/admin/policy", { yaml: editor.value });
        policyDraft = null;
        flash = { kind: "ok", title: "Saved as version " + saved.version, body: "Requests from now on use this policy. Hash " + short(saved.sha256) + "." };
        render();
      } catch (error) {
        saveMessage.replaceChildren(errorNode(error, "Policy not saved"));
        refreshDirty();
      }
    });
    refreshDirty();

    const versionRows = (versions.versions || []).slice().reverse().map((v, index) => [
      fmtInt(v.version), fmtTime(v.created_utc), h("code", { text: short(v.sha256) }),
      index === 0 ? badge("current") : "",
    ]);

    const panes = {
      Rules: h("div", { id: "pol-pane-rules" }, rules,
        h("p", { class: "help", text: "An empty score uses the policy default of " + fmt(policy.min_score, 2) + ". Changing a control edits that value in the YAML and leaves the rest of the file as written." })),
      YAML: h("div", { id: "pol-pane-yaml", hidden: true }, h("label", { for: "pol-yaml", class: "visually-hidden", text: "Policy YAML" }), editor),
    };
    const paneButtons = Object.keys(panes).map((name) => h("button", { type: "button", "aria-pressed": String(name === "Rules"), text: name, onclick: () => {
      Object.entries(panes).forEach(([key, node]) => { node.hidden = key !== name; });
      paneButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.textContent === name)));
    } }));

    return h("div", { class: "policy-grid" },
      h("section", { class: "panel stack-tight", "aria-labelledby": "pol-edit-h" },
        h("div", { class: "section-head" }, h("h2", { id: "pol-edit-h", text: "Rules in version " + current.version }),
          h("div", { class: "segmented", role: "group", "aria-label": "Editor" }, paneButtons)),
        panes.Rules, panes.YAML,
        h("div", { class: "save-bar" }, h("div", null, dirty, summary), h("div", { class: "actions" }, resetButton, saveButton)),
        saveMessage),
      h("div", { class: "stack" },
        h("section", { class: "panel stack-tight" },
          h("h2", { text: "This version" }),
          kvList([
            ["Mode", policy.mode],
            ["Default action", policy.default_action],
            ["Default minimum score", fmt(policy.min_score, 2)],
            ["Saved (UTC)", fmtTime(current.created_utc)],
            ["SHA-256", h("code", { title: current.sha256, text: short(current.sha256) })],
          ]),
          h("p", { class: "help", text: "Enforce mode masks or blocks detected types. Monitor mode only records what would happen. Each save is validated by the gateway and creates a new version." })),
        h("section", { class: "panel stack-tight" },
          h("h2", { text: "Version history" }),
          versionRows.length
            ? table(null, [{ label: "Version", num: true }, { label: "Saved (UTC)" }, { label: "SHA-256" }, { label: "" }], versionRows, { tight: true })
            : empty("No versions saved.", "A version is created when a policy is saved."))));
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

    if (!list.length && withheld) {
      return h("section", { class: "panel stack-tight", "aria-label": "Runs in this instance" },
        h("h2", { text: "Runs in this instance" }),
        notice("warn", "No run is recorded, and none can be recorded here", MESSAGES.evaluation_dataset_withheld),
        h("div", { class: "actions" }, runButton), runStatus, resultHolder);
    }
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
  function isoDay(offsetDays) {
    return new Date(Date.now() + offsetDays * 86400000).toISOString().slice(0, 10);
  }
  async function buildEvidence() {
    const startInput = h("input", { id: "ev-start", type: "date", value: evidenceForm.start || isoDay(-6), required: true });
    const endInput = h("input", { id: "ev-end", type: "date", value: evidenceForm.end || isoDay(1), required: true, "aria-describedby": "ev-end-help" });
    const error = h("p", { class: "error-text", role: "alert" });
    const button = h("button", { type: "button", class: "primary", text: "Generate export" });
    const resultHolder = h("div", { class: "stack", "aria-live": "polite" },
      empty("No export generated yet.", "Choose a period and generate an export. It is built from metadata-only audit rows."));
    const presets = h("div", { class: "segmented", role: "group", "aria-label": "Period presets" },
      [["Today", 0], ["7 days", -6], ["30 days", -29]].map(([label, from]) => h("button", { type: "button", text: label,
        onclick: () => { startInput.value = isoDay(from); endInput.value = isoDay(1); } })));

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

    return h("div", { class: "evidence-grid" },
      h("section", { class: "panel stack-tight", "aria-labelledby": "ev-period-h" },
        h("h2", { id: "ev-period-h", text: "Period" }),
        presets,
        h("div", { class: "field" }, h("label", { for: "ev-start", text: "Start date (UTC)" }), startInput),
        h("div", { class: "field" },
          h("label", { for: "ev-end", text: "End date (UTC, exclusive)" }), endInput,
          h("p", { id: "ev-end-help", class: "help", text: "Rows before 00:00 UTC on this date." })),
        button,
        error),
      resultHolder);
  }

  function downloadText(name, text) {
    const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
    const link = h("a", { href: url, download: name });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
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
          ["Period", fmtTime(ev.report.period_start_utc) + " to " + fmtTime(ev.report.period_end_utc) + " (end not included)"],
          ["Generated (UTC)", fmtTime(ev.report.generated_utc)],
          ["Software version", ev.report.software_version],
          ["Audit content", ev.scope_and_configuration.audit_content],
          ["Authentication", ev.scope_and_configuration.authentication],
          ["Policy versions in period", (ev.scope_and_configuration.policy_versions_in_period || []).join(", ") || "None recorded"],
        ])),
      h("section", { class: "panel stack-tight" },
        h("h2", { text: "Control activity" }),
        kvList([
          ["Requests recorded", fmtInt(activity.requests_recorded)],
          ["Blocked by policy", fmtInt(activity.blocked_by_policy)],
          ["Refused for authentication", fmtInt(activity.auth_failures)],
          ["Streaming refusals", fmtInt(activity.streaming_refusals)],
          ["Placeholders restored", fmtInt(activity.placeholders_restored)],
          ["Placeholders not resolved", fmtInt(activity.placeholders_unrestored)],
          ["Latency p50 / p95, ms", fmt(activity.latency_ms_p50_success, 1) + " / " + fmt(activity.latency_ms_p95_success, 1)],
        ]),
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
        h("div", { class: "actions" }, h("button", { type: "button", text: "Download Markdown",
          onclick: () => downloadText("gds-evidence-" + evidenceForm.start + "-to-" + evidenceForm.end + ".md", data.markdown) })),
        h("p", { class: "out-label", text: "Markdown preview" }),
        h("pre", { class: "out", text: data.markdown })));
  }

  // Copy controls ---------------------------------------------------------------------------
  // Highlighting wraps strings, comments and a few words in spans built with textContent.
  function highlighted(code) {
    const pre = h("pre", { tabindex: "0" });
    const pattern = /("(?:[^"\\\n]|\\.)*")|('(?:[^'\n])*')|(#[^\n]*)|\b(import|with|as|curl|export|python)\b/g;
    let cursor = 0;
    let match;
    while ((match = pattern.exec(code)) !== null) {
      pre.append(code.slice(cursor, match.index));
      pre.append(h("span", { class: match[3] ? "tk-c" : match[4] ? "tk-k" : "tk-s", text: match[0] }));
      cursor = match.index + match[0].length;
    }
    pre.append(code.slice(cursor));
    return pre;
  }
  // Copies with the Clipboard API when the page is in a secure context. If that is refused, the text is selected
  // so the operator can copy it by hand.
  function codeBlock(label, code) {
    const pre = highlighted(code);
    const button = h("button", { type: "button", class: "ghost copy-btn", text: "Copy", "aria-label": "Copy " + label });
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

  function docPage(sections) {
    const nodes = sections.map((s) => h("section", { class: "doc-section", id: s.id, "aria-labelledby": s.id + "-h" },
      h("h2", { id: s.id + "-h", tabindex: "-1", text: s.title }), s.body));
    return h("div", { class: "doc-layout" },
      h("nav", { class: "toc", "aria-label": "On this page" }, sections.map((s, i) => h("button", { type: "button", class: "ghost", text: s.title,
        onclick: () => {
          nodes[i].scrollIntoView({ behavior: "smooth", block: "start" });
          nodes[i].querySelector("h2").focus({ preventScroll: true });
        } }))),
      h("div", { class: "doc-body" }, nodes));
  }

  // Developer pages -------------------------------------------------------------------------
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

  async function buildIntegration() {
    return docPage([
      { id: "start", title: "Quick start", body: [
        h("ol", { class: "plain" },
          h("li", null, "Set GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY, each at least 32 characters and different, then run ", h("code", { text: "python -m gds" }), "."),
          h("li", null, "Send chat requests to ", h("code", { text: "POST /v1/chat/completions" }), " with the client key. The gateway masks the request before any provider sees it."),
          h("li", null, "Open the Request Inspector. The audit row holds the request ID, status and counts only.")),
        table(null, [{ label: "Item" }, { label: "Value" }], [
          ["Base URL (local default)", h("code", { text: "http://127.0.0.1:8080" })],
          ["Listens on", h("span", null, h("code", { text: "127.0.0.1" }), " unless the operator sets GDS_BIND on purpose")],
          ["Format", "OpenAI-style chat completions, non-streaming"],
          ["Providers", h("span", null, h("code", { text: "gds-mock" }), " (offline, no model) and ", h("code", { text: "gds-ollama" }), " (local Ollama)")],
        ], { tight: true })] },
      { id: "architecture", title: "Request path and trust boundaries", body: [
        h("p", { text: "The provider receives masked text only. The audit store receives metadata only. The placeholder map lives in memory for one request." }),
        h("a", { class: "diagram", "aria-label": "Open the architecture diagram", href: "architecture.svg", target: "_blank", rel: "noopener" },
          h("img", { src: "architecture.svg", width: "1200", height: "560", alt: "Application to gateway to provider. The gateway authenticates and normalises, detects locally, applies the versioned policy, replaces values with placeholders, then scans and restores the reply. A blocked request returns an error and nothing is forwarded. The audit store receives metadata only." }))] },
      { id: "auth", title: "Authentication", body: [
        h("p", { class: "muted", text: "Send the key as Authorization: Bearer <key> or as the X-API-Key header. Client keys are for /v1 routes; admin keys are for /admin routes. Keys are read from environment variables when the gateway starts." }),
        h("p", { class: "help", text: "This page never shows a key. Use your own key in your shell or your application." })] },
      { id: "examples", title: "Request examples", body: [
        h("p", { class: "help", text: "Synthetic input. The mock provider replies offline and shows where the masked text went." }),
        codeBlock("cURL", CURL_EXAMPLE),
        codeBlock("Python, standard library only", PY_EXAMPLE)] },
      { id: "response", title: "Response", body: [
        codeBlock("200 OK, application/json", RESPONSE_EXAMPLE),
        h("p", { class: "help", text: "The reply is restored for the caller. Only placeholders created by this request are restored. The provider only ever received the masked text." })] },
    ]);
  }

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
    return docPage([
      { id: "endpoints", title: "Endpoints", body: table(null, [{ label: "Method" }, { label: "Path" }, { label: "Key" }, { label: "Purpose" }], [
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
      ], { tight: true }) },
      { id: "body", title: "Chat request body", body: [
        table(null, [{ label: "Field" }, { label: "Type" }, { label: "Notes" }], [
          [h("code", { text: "model" }), "string, up to 100 characters", "gds-mock or gds-ollama. Other names return model_not_found."],
          [h("code", { text: "messages" }), "array, 1 to 100 items", "Each item has role (system, user or assistant) and content of up to 100,000 characters."],
          [h("code", { text: "language" }), "en, de or fr (optional)", "A hint. Without it the language is detected."],
          [h("code", { text: "stream" }), "false (optional)", "true returns streaming_not_supported."],
          [h("code", { text: "temperature, max_tokens" }), "optional, range checked", "Validated but not forwarded to the provider."],
        ], { tight: true }),
        h("p", { class: "help", text: "Unknown fields are rejected, so text cannot hide in a field the gateway does not check." })] },
      { id: "errors", title: "Error codes", body: [
        table(null, [{ label: "HTTP", nowrap: true }, { label: "Code" }, { label: "Meaning" }], errors.map((e) => [e[0], h("code", { text: e[1] }), e[2]]), { tight: true }),
        h("p", { class: "help", text: "Error bodies have the form {\"error\": {\"code\": \"...\"}}. They never repeat input text." })] },
      { id: "limits", title: "Limits and failures", body: h("ul", { class: "plain" },
        h("li", null, "Client requests are limited to 120 per minute per client key. The limiter is held in memory by one gateway process."),
        h("li", null, "Requests larger than 256,000 bytes are refused with 413."),
        h("li", null, "Streaming is refused. Unknown paths return 404 and are never forwarded."),
        h("li", null, "The gateway fails closed. An unknown policy, a detector error or a failed audit write leads to a refusal, never to a forward of the raw text.")) },
    ]);
  }

  // Evaluation: documented results -----------------------------------------------------------
  // These figures are copied from docs/holdout-v6-results.md, the stored record in this repository. They are shown
  // as documented results, not as runs of this console. Profiles that this release does not offer are labelled.
  function leakageBars(entries) {
    return h("figure", { class: "rank" },
      h("ul", null, entries.map(([name, shown, missed, offered]) => h("li", { class: offered ? "" : "off" },
        h("span", { class: "name" }, name, h("small", { text: offered ? "" : "Not offered in this release" })),
        h("progress", { class: "bar", max: "100", value: String(parseFloat(shown)), "aria-hidden": "true" }),
        h("span", { class: "val" }, h("strong", { text: shown }), h("small", { text: missed + " missed" }))))),
      h("div", { class: "axis", "aria-hidden": "true" }, h("span"), h("span", { class: "ticks" }, ["0%", "25%", "50%", "75%", "100%"].map((t) => h("i", { text: t }))), h("span")),
      h("figcaption", { class: "help", text: "Lower is better. One synthetic held-out sample; not an accuracy claim about other text." }));
  }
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
      h("p", { class: "help spaced", text: "Whole-value leakage is the share of supported gold spans that the configuration does not cover. Denominator: 1,773 supported spans in 600 synthetic documents (200 each in German, English and French). Source: docs/holdout-v6-results.md." }),
      h("h3", { text: "Whole-value leakage on a 0 to 100% scale, lower is better" }),
      h("div", { class: "bars-block" }, leakageBars(rows.map((r) => [r[0], r[4], r[5], !String(r[0]).startsWith("ML")]))),
      h("div", null, table(null, [
        { label: "Configuration" }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true },
        { label: "Whole-value leakage", num: true }, { label: "Missed spans", num: true }, { label: "Clean texts flagged", num: true },
        { label: "Clean texts blocked", num: true }, { label: "Availability" },
      ], rows, { tight: true })),
      h("ul", { class: "plain footnotes" },
        h("li", null, "Development results on the synthetic_v1 set were used for tuning and are not independent. That dataset is withheld from this release."),
        h("li", null, "Holdout v6 is a diagnostic sample. It does not guarantee results on other text."),
        h("li", null, "The ML rows need the optional model and packages, which this release does not install. They are shown for the record only.")));
  }

  async function buildEvaluationView() {
    const live = await buildEvaluation();
    return h("div", { class: "stack" }, documentedResults(), live);
  }

  // ---------------------------------------------------------------- shell: navigation, drawer, palette, status
  const GROUPS = {
    overview: "Workspace", playground: "Workspace", requests: "Workspace",
    policy: "Governance", evidence: "Governance", evaluation: "Governance",
    integrate: "Developers", api: "Developers",
  };
  const app = document.getElementById("app");
  const content = document.querySelector(".content");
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
    content.inert = open; // keep Tab inside the open drawer
    drawerToggle.setAttribute("aria-expanded", String(open));
    if (open) {
      const first = sidebar.querySelector("a[aria-current], a");
      if (first) setTimeout(() => first.focus(), 30);
    }
  }
  function closeDrawer() {
    if (!sidebar.classList.contains("open")) return;
    setDrawer(false);
    drawerToggle.focus();
  }
  setCollapsed(localStorage.getItem(NAV_STORE) === "1");
  sidebarToggle.addEventListener("click", () => setCollapsed(!app.classList.contains("collapsed")));
  drawerToggle.addEventListener("click", () => setDrawer(true));
  scrim.addEventListener("click", closeDrawer);
  window.matchMedia("(min-width: 1024px)").addEventListener("change", (event) => { if (event.matches) setDrawer(false); });

  // Command palette: jump to a screen or change the theme. A native dialog keeps focus inside it.
  const palette = document.getElementById("palette");
  const paletteInput = document.getElementById("palette-input");
  const paletteList = document.getElementById("palette-list");
  let paletteItems = [];
  let paletteIndex = 0;
  const COMMANDS = Object.keys(GROUPS).map((route) => ({ label: null, route: route, hint: GROUPS[route] }))
    .concat(["system", "light", "dark"].map((theme) => ({ label: "Use " + theme + " theme", theme: theme, hint: "Theme" })))
    .concat([{ label: "Open product page", href: "landing.html", hint: "Page" }]);

  function runCommand(command) {
    palette.close();
    if (command.route) location.hash = "#/" + command.route;
    else if (command.theme) setTheme(command.theme);
    else location.href = command.href;
  }
  function renderPalette() {
    const needle = paletteInput.value.trim().toLowerCase();
    paletteItems = COMMANDS.filter((c) => ((c.label || VIEWS[c.route].title) + " " + c.hint).toLowerCase().includes(needle));
    paletteIndex = Math.max(0, Math.min(paletteIndex, paletteItems.length - 1));
    paletteList.replaceChildren(...(paletteItems.length ? paletteItems.map((command, i) => h("li", { role: "presentation" },
      h("button", { type: "button", role: "option", id: "cmd-" + i, tabindex: "-1", "aria-selected": String(i === paletteIndex), "data-active": String(i === paletteIndex),
        onclick: () => runCommand(command) },
        h("span", { text: command.label || VIEWS[command.route].title }), h("span", { text: command.hint })))) : [h("li", { class: "none", text: "No matching screen or command." })]));
    paletteInput.setAttribute("aria-activedescendant", paletteItems.length ? "cmd-" + paletteIndex : "");
    const active = paletteList.querySelector('[data-active="true"]');
    if (active) active.scrollIntoView({ block: "nearest" });
  }
  function openPalette() {
    closeDrawer();
    paletteInput.value = "";
    paletteIndex = 0;
    renderPalette();
    palette.showModal();
  }
  document.getElementById("open-palette").addEventListener("click", openPalette);
  if (!navigator.platform.startsWith("Mac")) document.querySelector("#open-palette kbd").textContent = "Ctrl K";
  paletteInput.addEventListener("input", () => { paletteIndex = 0; renderPalette(); });
  paletteInput.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      paletteIndex = (paletteIndex + (event.key === "ArrowDown" ? 1 : -1) + paletteItems.length) % (paletteItems.length || 1);
      renderPalette();
    } else if (event.key === "Enter" && paletteItems[paletteIndex]) {
      event.preventDefault();
      runCommand(paletteItems[paletteIndex]);
    }
  });
  palette.addEventListener("click", (event) => { if (event.target === palette) palette.close(); });
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (palette.open) palette.close(); else openPalette();
    } else if (event.key === "Escape") closeDrawer();
  });

  // Gateway reachability comes from the public /health route. It says whether the gateway answers, nothing more.
  async function refreshHealth() {
    const sysDot = document.querySelector("#top-health .dot");
    const sysText = document.querySelector("#top-health span:last-child");
    let state = "danger";
    let label = "Gateway not responding";
    try {
      const response = await fetch("/health", { cache: "no-store" });
      if (response.ok) { state = "ok"; label = "Gateway running"; }
    } catch (error) {
      state = "danger";
    }
    if (sysDot) sysDot.className = "dot " + state;
    if (sysText) sysText.textContent = label;
    const overviewHealth = document.getElementById("ov-health");
    if (overviewHealth) overviewHealth.textContent = label + " (from /health)";
  }

  // ---------------------------------------------------------------- theme and key
  function setTheme(choice) {
    const theme = choice === "light" || choice === "system" ? choice : "dark";
    if (theme === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_STORE, theme);
    for (const button of document.querySelectorAll("#theme button")) button.setAttribute("aria-pressed", String(button.dataset.theme === theme));
  }
  for (const button of document.querySelectorAll("#theme button")) button.addEventListener("click", () => setTheme(button.dataset.theme));
  setTheme(localStorage.getItem(THEME_STORE));

  keyInput.value = sessionStorage.getItem(KEY_STORE) || "";
  keyInput.addEventListener("input", () => sessionStorage.setItem(KEY_STORE, keyInput.value));
  // Re-render only when the page is showing an authentication failure. A full re-render on every key
  // change would clear text the operator has typed into the playground or the policy editor.
  keyInput.addEventListener("change", () => { if (authFailed) render(); });

  window.addEventListener("hashchange", () => {
    setDrawer(false);
    render(true);
  });
  render(false);
  setInterval(refreshHealth, 30000);
})();
