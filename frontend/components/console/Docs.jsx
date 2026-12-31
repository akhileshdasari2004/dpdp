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

const PRIVACY_REDACT_REQUEST = [
  "POST /v1/privacy/redact",
  "Authorization: Bearer $GDS_CLIENT_API_KEY",
  "Content-Type: application/json",
  "",
  "{\"text\": \"Write to anna.schmidt@example.org or call +44 20 7946 0958.\", \"language\": \"en\"}",
].join("\n");
const PRIVACY_REDACT_RESPONSE = [
  "{",
  "  \"request_id\": \"...\",",
  "  \"policy\": {\"name\": \"active\", \"version\": 1, \"sha256\": \"...\", \"mode\": \"enforce\"},",
  "  \"processing_ms\": 5.105,",
  "  \"language\": \"en\",",
  "  \"language_source\": \"request\",",
  "  \"decision\": \"mask\",",
  "  \"entity_counts\": {\"EMAIL_ADDRESS\": 1, \"PHONE_NUMBER\": 1},",
  "  \"action_counts\": {\"allow\": 0, \"mask\": 2, \"block\": 0},",
  "  \"entities\": [",
  "    {\"type\": \"EMAIL_ADDRESS\", \"start\": 9, \"end\": 33, \"score\": 1.0, \"source\": \"pattern\", \"action\": \"mask\"},",
  "    {\"type\": \"PHONE_NUMBER\", \"start\": 42, \"end\": 58, \"score\": 0.45, \"source\": \"pattern\", \"action\": \"mask\"}",
  "  ],",
  "  \"redacted_text\": \"Write to [EMAIL_ADDRESS_1] or call [PHONE_NUMBER_1].\"",
  "}",
].join("\n");
const PRIVACY_CHECK_RESPONSE = [
  "// POST /v1/privacy/check  {\"text\": \"My card is 4111 1111 1111 1111.\", \"language\": \"en\"}",
  "{",
  "  \"request_id\": \"...\",",
  "  \"policy\": {\"name\": \"active\", \"version\": 1, \"sha256\": \"...\", \"mode\": \"enforce\"},",
  "  \"processing_ms\": 11.419,",
  "  \"language\": \"en\",",
  "  \"language_source\": \"request\",",
  "  \"decision\": \"block\",",
  "  \"entity_counts\": {\"CREDIT_CARD\": 1},",
  "  \"action_counts\": {\"allow\": 0, \"mask\": 0, \"block\": 1},",
  "  \"blocking_types\": [\"CREDIT_CARD\"],",
  "  \"masking_types\": []",
  "}",
].join("\n");
const PRIVACY_BATCH_REQUEST = [
  "// POST /v1/privacy/batch",
  "{\"operation\": \"redact\",",
  " \"items\": [{\"id\": \"t1\", \"text\": \"Mail jan@example.org\"},",
  "           {\"id\": \"t2\", \"text\": \"The office opens at nine.\"}]}",
  "",
  "// 200: request_id, policy, processing_ms, operation, decision (the strictest item)",
  "// and results, one per item with its id, decision, entities and redacted_text.",
].join("\n");
const PRIVACY_CURL = [
  "curl -sS http://127.0.0.1:8080/v1/privacy/check \\",
  "  -H \"Authorization: Bearer $GDS_CLIENT_API_KEY\" \\",
  "  -H \"Content-Type: application/json\" \\",
  "  -d '{\"text\":\"My card is 4111 1111 1111 1111.\",\"language\":\"en\"}'",
].join("\n");
const SDK_PY = [
  "# pip install -e sdk/python   (from the repository root; not on a package registry)",
  "from gdpr_shield import GDPRShield, GDPRShieldError",
  "",
  "with GDPRShield() as shield:  # GDS_CLIENT_API_KEY, http://127.0.0.1:8080",
  "    try:",
  "        shield.check(\"Write to anna.schmidt@example.org.\").raise_if_blocked()",
  "        result = shield.redact(\"Write to anna.schmidt@example.org.\", language=\"en\")",
  "    except GDPRShieldError as error:",
  "        raise SystemExit(f\"not cleared: {error}\")",
  "    print(result.decision, result.redacted_text)",
].join("\n");
const SDK_TS = [
  "// Node 24 runs this without a build step. Server-side use only.",
  "import { GdprShield, raiseIfBlocked, sliceByCodePoints } from \"./sdk/typescript/client.ts\";",
  "",
  "const shield = new GdprShield();  // GDS_CLIENT_API_KEY, http://127.0.0.1:8080",
  "const text = \"Write to anna.schmidt@example.org.\";",
  "raiseIfBlocked(await shield.check(text));",
  "const result = await shield.redact(text, { language: \"en\" });",
  "console.log(result.decision, result.redacted_text);",
  "const spans = result.entities.map((e) => sliceByCodePoints(text, e.start, e.end));",
].join("\n");
const OPENAI_EXAMPLE = [
  "# pip install openai   (not a GDPR Shield dependency)",
  "import os",
  "from openai import OpenAI",
  "",
  "client = OpenAI(base_url=\"http://127.0.0.1:8080/v1\", api_key=os.environ[\"GDS_CLIENT_API_KEY\"], max_retries=0)",
  "client.chat.completions.create(model=\"gds-mock\", messages=[{\"role\": \"user\", \"content\": \"Hello\"}])",
].join("\n");
const CLI_EXAMPLE = [
  "# pip install --no-deps -e .   (after the locked requirements and models)",
  "gdpr-shield detect --text \"Write to anna.schmidt@example.org.\"",
  "gdpr-shield redact --file notes.txt --policy strict --fail-on block",
  "gdpr-shield policy validate policy/policy.yaml policy/policy-strict.yaml",
  "gdpr-shield evaluate --policy strict --out reports/evaluation.json",
  "gdpr-shield compare --engine gds-strict --engine presidio-configured",
  "gdpr-shield check --criteria eval/gates/regression.yaml --policy strict --report reports/gate.json",
  "gdpr-shield openapi --out openapi.json",
].join("\n");
const CI_EXAMPLE = [
  "# Steps from .github/workflows/privacy-gate.yml",
  "- run: |",
  "    python -m pip install -r requirements.lock.txt",
  "    python -m pip install -r requirements-models.lock.txt",
  "    python -m pip install --no-deps -e .",
  "- run: gdpr-shield policy validate policy/policy.yaml policy/policy-strict.yaml",
  "- run: gdpr-shield check --criteria eval/gates/regression.yaml --policy policy/policy-strict.yaml --report reports/gate.json",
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
  ["502", "provider_unavailable", "The provider could not be reached, or answered with an error status."],
  ["502", "provider_bad_reply", "The provider answered with something that is not a chat reply."],
  ["502", "provider_reply_too_large", "The provider reply was larger than the gateway accepts."],
  ["502", "provider_error", "Any other provider adapter failure."],
  ["400", "bad_framing", "The request body framing headers are not valid."],
  ["503", "masking_failed", "Masking failed. Nothing is forwarded."],
  ["503", "reply_scan_unavailable", "The provider reply could not be checked, so it is withheld."],
  ["503", "policy_missing", "No policy is stored, so requests are refused."],
  ["422", "invalid_range", "Admin only. The evidence end date is before the start date."],
  ["500", "export_write_failed", "Admin only. The evidence files could not be written."],
  ["503", "detection_unavailable", "Detection is unavailable. Nothing is forwarded."],
  ["503", "audit_unavailable", "The audit row could not be written, so no result is returned. On a chat request the masked text may already have reached the provider."],
  ["504", "provider_timeout", "The provider did not answer within the configured timeout."],
  ["403", "policy_not_allowed", "Privacy API. The server does not offer the requested policy choice."],
  ["411", "length_required", "A chunked body was sent. Send Content-Length."],
  ["413", "batch_too_large", "Privacy API. The batch holds more than 100,000 characters."],
  ["415", "unsupported_media_type", "The body is not application/json."],
  ["503", "policy_invalid_stored", "The stored policy cannot be read, so requests are refused."],
  ["404", "report_not_found", "Admin only. No stored report has that number."],
  ["409", "evaluation_busy", "Admin only. Another evaluation is running."],
  ["409", "criteria_missing", "Admin only. No criteria were sent and no default file exists."],
  ["422", "policy_invalid", "Admin only. The policy YAML does not parse, repeats a key, or has an unknown entity type, action or setting."],
  ["422", "criteria_invalid", "Admin only. The gate criteria cannot be used. The response gives a reason."],
  ["500", "evaluation_failed", "Admin only. The evaluation did not complete and nothing was recorded."],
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

export function CodeBlock({ label, code }) {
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
          <li>To check text yourself, call the privacy API with the client key: <code>POST /v1/privacy/detect</code>, <code>redact</code>, <code>check</code> or <code>batch</code>. No model is called.</li>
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
    { id: "privacy", title: "Privacy API, no model call", body: (
      <>
        <p>Call these before you store, log or send text yourself. No provider is called and the response holds no placeholder map. There is no restore route: a redaction cannot be reversed.</p>
        <CodeBlock label="Request" code={PRIVACY_REDACT_REQUEST} />
        <CodeBlock label="200 OK" code={PRIVACY_REDACT_RESPONSE} />
        <CodeBlock label="Decision only" code={PRIVACY_CHECK_RESPONSE} />
        <CodeBlock label="Batch" code={PRIVACY_BATCH_REQUEST} />
        <p className="help">A block decision is a 200 response, so your code must act on it. If a call fails, treat the text as not cleared and do not fall back to the original. Offsets are Unicode code points, not UTF-16 units.</p>
        <CodeBlock label="cURL" code={PRIVACY_CURL} />
      </>
    ) },
    { id: "sdk-python", title: "Python SDK", body: (
      <>
        <CodeBlock label="Python 3.12 with httpx" code={SDK_PY} />
        <p className="help">Methods: detect, redact, check, batch, capabilities, health, ready and chat. The client is synchronous and does not retry unless max_retries is set.</p>
      </>
    ) },
    { id: "sdk-ts", title: "TypeScript client", body: (
      <>
        <CodeBlock label="sdk/typescript/client.ts, no dependencies" code={SDK_TS} />
        <p className="help">The same methods as the Python client. Import the file by path or copy it into your project.</p>
      </>
    ) },
    { id: "openai", title: "OpenAI-compatible client", body: (
      <>
        <CodeBlock label="openai package pointed at the gateway" code={OPENAI_EXAMPLE} />
        <p className="help">A subset of the chat API: string content only, no streaming, no tool calls. The openai package retries by default, which sends the text again.</p>
      </>
    ) },
    { id: "cli", title: "Command line", body: (
      <>
        <CodeBlock label="gdpr-shield runs locally, with no server" code={CLI_EXAMPLE} />
        <p className="help">Exit codes: 0 success or gate passed, 1 gate failed or --fail-on matched, 2 wrong usage or invalid input, 3 not evaluated.</p>
      </>
    ) },
    { id: "ci", title: "Quality gate in CI", body: (
      <>
        <CodeBlock label="GitHub Actions" code={CI_EXAMPLE} />
        <p className="help">The limits in eval/gates/regression.yaml are a regression floor on synthetic data. Passing means the policy did no worse than those limits. Set your own from your risk assessment.</p>
      </>
    ) },
    { id: "examples", title: "Gateway request examples", body: (
      <>
        <p className="help">Synthetic input. The mock provider replies offline and shows where the masked text went.</p>
        <CodeBlock label="cURL" code={CURL_EXAMPLE} />
        <CodeBlock label="Python, standard library only" code={PY_EXAMPLE} />
      </>
    ) },
    { id: "response", title: "Gateway response", body: (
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
      endpoint("GET", "/ready", "None", "Readiness: the stored policy parses and the audit store answers. 503 if not."),
      endpoint("POST", "/v1/privacy/detect", "Client", "Entity types, offsets, scores and the policy action for each."),
      endpoint("POST", "/v1/privacy/redact", "Client", "The same, plus redacted_text. Not reversible."),
      endpoint("POST", "/v1/privacy/check", "Client", "The decision, with blocking and masking types."),
      endpoint("POST", "/v1/privacy/batch", "Client", "Detect, redact or check up to 50 texts. All or nothing."),
      endpoint("GET", "/v1/privacy/capabilities", "Client", "Languages, entity types, selectable policies and limits."),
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
      endpoint("POST", "/admin/playground/privacy/{operation}", "Admin", "The privacy API from the console: detect, redact, check or batch."),
      endpoint("POST", "/admin/policy/validate", "Admin", "Validate a policy without saving it."),
      endpoint("GET, POST", "/admin/policy/gate", "Admin", "Read the default criteria, or run the gate on the stored or a draft policy."),
      endpoint("GET", "/admin/evaluation/engines", "Admin", "Engines and datasets that can be compared."),
      endpoint("POST", "/admin/evaluation/compare", "Admin", "Compare engines on a synthetic dataset and store the report."),
      endpoint("GET", "/admin/evaluation/reports", "Admin", "List stored reports, plus the recorded comparison."),
      endpoint("GET", "/admin/evaluation/reports/{id}", "Admin", "One stored report. Add /markdown for a comparison as Markdown."),
      endpoint("GET", "/admin/metrics", "Admin", "Prometheus text metrics from audit metadata."),
      endpoint("GET", "/admin/metrics/summary", "Admin", "The same totals as JSON."),
    ]} /> },
    { id: "auth", title: "Authentication", body: (
      <p>{"Send Authorization: Bearer <key> or X-API-Key: <key>. Client keys are for /v1 routes and admin keys for /admin routes; each is refused on the other. /health and /ready need no key."}</p>
    ) },
    { id: "privacy-body", title: "Privacy request body", body: (
      <>
        <Table tight columns={[{ label: "Field" }, { label: "Type" }, { label: "Notes" }]} rows={[
          [field("text"), "string, 1 to 20,000 characters", "detect, redact and check."],
          [field("language"), "auto (default), en, de or fr", "auto picks from stop words. The response says which was used."],
          [field("policy"), "active (default), standard or strict", "active is the stored policy. The operator can restrict the choice with GDS_API_POLICIES. It changes only this answer."],
          [field("style"), "numbered (default) or label", "redact and batch: [EMAIL_ADDRESS_1] or [EMAIL_ADDRESS]."],
          [field("operation"), "detect, redact or check", "batch only."],
          [field("items"), "array, 1 to 50 items", "batch only. Each has id (letters, digits and . _ : -), text and optionally language."],
        ]} />
        <p className="help">Unknown fields are rejected. start and end are Unicode code point offsets. There is no restore route.</p>
      </>
    ) },
    { id: "privacy-responses", title: "Privacy responses", body: (
      <>
        <CodeBlock label="redact (detect is the same without redacted_text)" code={PRIVACY_REDACT_RESPONSE} />
        <CodeBlock label="check" code={PRIVACY_CHECK_RESPONSE} />
        <CodeBlock label="batch" code={PRIVACY_BATCH_REQUEST} />
        <p className="help">decision is block if any block rule matched, otherwise mask, otherwise allow. policy.version is null for the standard and strict profiles. Responses carry X-GDS-Request-Id and Cache-Control: no-store.</p>
      </>
    ) },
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
        <li>Privacy API: 20,000 characters per text, and 50 items and 100,000 characters per batch. GET /v1/privacy/capabilities returns the limits in force.</li>
        <li>Streaming is refused. Unknown paths return 404 and are never forwarded.</li>
        <li>The gateway fails closed. An unknown policy, a detector error or a failed audit write leads to a refusal, never to a forward of the raw text.</li>
      </ul>
    ) },
  ]} />;
}
