// Only contracts that the code implements appear here. Each error code was checked against gds/app.py,
// gds/gateway.py and gds/config.py. The examples were run against the local gateway before they were added.
import { useRef } from "react";
import { CopyButton, Table } from "./ui";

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

const ERRORS = [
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

// Strings, comments and a few words are wrapped in spans.
function highlighted(code) {
  const pattern = /("(?:[^"\\\n]|\\.)*")|('(?:[^'\n])*')|(#[^\n]*)|\b(import|with|as|curl|export|python)\b/g;
  const out = [];
  let cursor = 0;
  for (const match of code.matchAll(pattern)) {
    out.push(code.slice(cursor, match.index));
    out.push(<span key={match.index} className={match[3] ? "tk-c" : match[4] ? "tk-k" : "tk-s"}>{match[0]}</span>);
    cursor = match.index + match[0].length;
  }
  out.push(code.slice(cursor));
  return out;
}

function CodeBlock({ label, code }) {
  const pre = useRef(null);
  return (
    <div className="code-block">
      <div className="code-head"><span>{label}</span><CopyButton label={label} text={code} target={pre} /></div>
      <pre tabIndex={0} ref={pre}>{highlighted(code)}</pre>
    </div>
  );
}

function DocPage({ sections }) {
  const nodes = useRef({});
  function go(id) {
    nodes.current[id].scrollIntoView({ behavior: "smooth", block: "start" });
    nodes.current[id].querySelector("h2").focus({ preventScroll: true });
  }
  return (
    <div className="doc-layout">
      <nav className="toc" aria-label="On this page">
        {sections.map((s) => <button key={s.id} type="button" className="ghost" onClick={() => go(s.id)}>{s.title}</button>)}
      </nav>
      <div className="doc-body">
        {sections.map((s) => (
          <section key={s.id} className="doc-section" id={s.id} aria-labelledby={s.id + "-h"} ref={(node) => { nodes.current[s.id] = node; }}>
            <h2 id={s.id + "-h"} tabIndex={-1}>{s.title}</h2>
            {s.body}
          </section>
        ))}
      </div>
    </div>
  );
}

export function Integration() {
  return <DocPage sections={[
    { id: "start", title: "Quick start", body: (
      <>
        <ol className="plain">
          <li>Set GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY, each at least 32 characters and different, then run <code>python -m gds</code>.</li>
          <li>Send chat requests to <code>POST /v1/chat/completions</code> with the client key. The gateway masks the request before any provider sees it.</li>
          <li>Open the Request Inspector. The audit row holds the request ID, status and counts only.</li>
        </ol>
        <Table tight columns={[{ label: "Item" }, { label: "Value" }]} rows={[
          ["Base URL (local default)", <code key="c">http://127.0.0.1:8080</code>],
          ["Listens on", <span key="s"><code>127.0.0.1</code> unless the operator sets GDS_BIND on purpose</span>],
          ["Format", "OpenAI-style chat completions, non-streaming"],
          ["Providers", <span key="s"><code>gds-mock</code> (offline, no model) and <code>gds-ollama</code> (local Ollama)</span>],
        ]} />
      </>
    ) },
    { id: "architecture", title: "Request path and trust boundaries", body: (
      <>
        <p>The provider receives masked text only. The audit store receives metadata only. The placeholder map lives in memory for one request.</p>
        <a className="diagram" aria-label="Open the architecture diagram" href="architecture.svg" target="_blank" rel="noopener">
          <img src="architecture.svg" width="1200" height="560" alt="Application to gateway to provider. The gateway authenticates and normalises, detects locally, applies the versioned policy, replaces values with placeholders, then scans and restores the reply. A blocked request returns an error and nothing is forwarded. The audit store receives metadata only." />
        </a>
      </>
    ) },
    { id: "auth", title: "Authentication", body: (
      <>
        <p className="muted">{"Send the key as Authorization: Bearer <key> or as the X-API-Key header. Client keys are for /v1 routes; admin keys are for /admin routes. Keys are read from environment variables when the gateway starts."}</p>
        <p className="help">This page never shows a key. Use your own key in your shell or your application.</p>
      </>
    ) },
    { id: "examples", title: "Request examples", body: (
      <>
        <p className="help">Synthetic input. The mock provider replies offline and shows where the masked text went.</p>
        <CodeBlock label="cURL" code={CURL_EXAMPLE} />
        <CodeBlock label="Python, standard library only" code={PY_EXAMPLE} />
      </>
    ) },
    { id: "response", title: "Response", body: (
      <>
        <CodeBlock label="200 OK, application/json" code={RESPONSE_EXAMPLE} />
        <p className="help">The reply is restored for the caller. Only placeholders created by this request are restored. The provider only ever received the masked text.</p>
      </>
    ) },
  ]} />;
}

const endpoint = (method, path, auth, purpose) => [<span key="m" className="endpoint-method">{method}</span>, <code key="p">{path}</code>, auth, purpose];
const field = (name) => <code key="f">{name}</code>;

export function ApiReference() {
  return <DocPage sections={[
    { id: "endpoints", title: "Endpoints", body: <Table tight columns={[{ label: "Method" }, { label: "Path" }, { label: "Key" }, { label: "Purpose" }]} rows={[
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
    ]} /> },
    { id: "body", title: "Chat request body", body: (
      <>
        <Table tight columns={[{ label: "Field" }, { label: "Type" }, { label: "Notes" }]} rows={[
          [field("model"), "string, up to 100 characters", "gds-mock or gds-ollama. Other names return model_not_found."],
          [field("messages"), "array, 1 to 100 items", "Each item has role (system, user or assistant) and content of up to 100,000 characters."],
          [field("language"), "en, de or fr (optional)", "A hint. Without it the language is detected."],
          [field("stream"), "false (optional)", "true returns streaming_not_supported."],
          [field("temperature, max_tokens"), "optional, range checked", "Validated but not forwarded to the provider."],
        ]} />
        <p className="help">Unknown fields are rejected, so text cannot hide in a field the gateway does not check.</p>
      </>
    ) },
    { id: "errors", title: "Error codes", body: (
      <>
        <Table tight columns={[{ label: "HTTP", nowrap: true }, { label: "Code" }, { label: "Meaning" }]} rows={ERRORS.map((e) => [e[0], <code key="c">{e[1]}</code>, e[2]])} />
        <p className="help">{'Error bodies have the form {"error": {"code": "..."}}. They never repeat input text.'}</p>
      </>
    ) },
    { id: "limits", title: "Limits and failures", body: (
      <ul className="plain">
        <li>Client requests are limited to 120 per minute per client key. The limiter is held in memory by one gateway process.</li>
        <li>Requests larger than 256,000 bytes are refused with 413.</li>
        <li>Streaming is refused. Unknown paths return 404 and are never forwarded.</li>
        <li>The gateway fails closed. An unknown policy, a detector error or a failed audit write leads to a refusal, never to a forward of the raw text.</li>
      </ul>
    ) },
  ]} />;
}
