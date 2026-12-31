// The standalone privacy API from the console: the request that was sent, the response that came back and the
// matching calls for the public /v1/privacy routes. No provider is called. The admin key never appears in a snippet.
import { useState } from "react";
import { api } from "../../lib/api";
import { fmt } from "../../lib/format";
import { memory } from "../../lib/memory";
import { CodeBlock } from "./Docs";
import { Badge, Empty, ErrorNotice, KvList, Out, Table } from "./ui";

const OPERATIONS = [["detect", "Detect"], ["redact", "Redact"], ["check", "Check"]];
const DEFAULT_URL = "http://127.0.0.1:8080";
const SAMPLES = [
  { label: "Email and phone", text: "Write to anna.schmidt@example.org or call +44 20 7946 0958." },
  { label: "IBAN", text: "Refund to IBAN DE89 3704 0044 0532 0130 00 please." },
  { label: "Test card", text: "My card is 4111 1111 1111 1111." },
];

// Offsets from the API count Unicode code points, so the text is sliced as an array of code points.
const slicer = (text) => {
  const points = Array.from(text);
  return (start, end) => points.slice(start, end).join("");
};

function Marked({ text, entities }) {
  const slice = slicer(text);
  const out = [];
  let cursor = 0;
  [...entities].sort((a, b) => a.start - b.start).forEach((e, i) => {
    if (e.start < cursor) return; // an overlapping span is shown once, by the first span
    out.push(slice(cursor, e.start));
    out.push(<span key={i} className={"ent " + e.action} title={e.type + ", " + e.action + ", score " + fmt(e.score, 2)}>{slice(e.start, e.end)}</span>);
    cursor = e.end;
  });
  out.push(slice(cursor));
  return <div className="doc">{out}</div>;
}

function snippets(operation, body) {
  const origin = location.origin;
  const own = origin !== DEFAULT_URL;
  const literal = JSON.stringify(body.text);
  const printed = { detect: "result.entities", redact: "result.redacted_text", check: "result.blocking_types" }[operation];
  return {
    cURL: [
      "curl -sS " + origin + "/v1/privacy/" + operation + " \\",
      "  -H \"Authorization: Bearer $GDS_CLIENT_API_KEY\" \\",
      "  -H \"Content-Type: application/json\" \\",
      "  -d '" + JSON.stringify(body).replace(/'/g, "'\\''") + "'",
    ].join("\n"),
    "Python SDK": [
      "from gdpr_shield import GDPRShield",
      "",
      "# The client key is read from GDS_CLIENT_API_KEY.",
      "with GDPRShield(" + (own ? "base_url=" + JSON.stringify(origin) : "") + ") as shield:",
      "    result = shield." + operation + "(",
      "        " + literal + ",",
      "        language=\"" + body.language + "\",",
      "        policy=\"" + body.policy + "\",",
      "    )",
      "    print(result.decision, " + printed + ")",
    ].join("\n"),
    TypeScript: [
      "import { GdprShield } from \"./sdk/typescript/client.ts\";",
      "",
      "// The client key is read from GDS_CLIENT_API_KEY. Server-side use only.",
      "const shield = new GdprShield(" + (own ? "{ baseUrl: " + JSON.stringify(origin) + " }" : "") + ");",
      "const result = await shield." + operation + "(" + literal + ", { language: \"" + body.language + "\", policy: \"" + body.policy + "\" });",
      "console.log(result.decision, " + printed + ");",
    ].join("\n"),
  };
}

function Result({ result, stale }) {
  const { operation, sent, data } = result;
  const entities = data.entities || [];
  const slice = slicer(sent.text);
  return (
    <div className={"stack" + (stale ? " stale" : "")}>
      <section className="panel stack-tight" aria-labelledby="pa-result-h">
        <div className="section-head">
          <h2 id="pa-result-h">Result</h2>
          <span className="actions"><span className="help">Decision</span><Badge action={data.decision} /></span>
        </div>
        {data.decision === "block" ? <p className="help">A block decision is still a 200 response. The calling application must act on it.</p> : null}
        {operation === "check" ? (
          <KvList pairs={[
            ["Blocking types", data.blocking_types.join(", ") || "None"],
            ["Masking types", data.masking_types.join(", ") || "None"],
          ]} />
        ) : entities.length ? (
          <>
            <div className="framed"><Marked text={sent.text} entities={entities} /></div>
            <Table tight
              columns={[{ label: "Type", nowrap: true }, { label: "Text at these offsets" }, { label: "Start", num: true }, { label: "End", num: true },
                { label: "Score", num: true }, { label: "Source" }, { label: "Action" }]}
              rows={entities.map((e) => [<code key="t">{e.type}</code>, slice(e.start, e.end), e.start, e.end, fmt(e.score, 2), e.source, <Badge key="a" action={e.action} />])} />
          </>
        ) : <Empty title="Nothing was detected above the policy threshold." body="That does not mean the text holds no personal data." />}
        {operation === "redact" ? <Out label="Redacted text. This cannot be reversed." what="the redacted text" text={data.redacted_text} /> : null}
        <p className="help">{"Language " + data.language + " (" + data.language_source + "), policy " + data.policy.name +
          (data.policy.version ? " version " + data.policy.version : "") + ", " + data.policy.mode + " mode. Offsets are Unicode code points."}</p>
      </section>
      <section className="panel cols-even">
        <Out label={"Request sent to /admin/playground/privacy/" + operation} what="the request JSON" text={JSON.stringify(sent, null, 2)} />
        <Out label="Response received" what="the response JSON" text={JSON.stringify(data, null, 2)} />
      </section>
    </div>
  );
}

export function PrivacyApi() {
  const [form, setForm] = useState(memory.privacy);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("cURL");
  const update = (change) => {
    memory.privacy = { ...memory.privacy, ...change };
    setForm(memory.privacy);
  };
  const { operation, language, policy, text } = form;
  const body = { text, language, policy };
  const stale = Boolean(result) && (result.operation !== operation || JSON.stringify(result.sent) !== JSON.stringify(body));
  const code = snippets(operation, body.text ? body : { ...body, text: SAMPLES[0].text });

  async function run() {
    if (busy || !text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const data = await api("POST", "/admin/playground/privacy/" + operation, body);
      setResult({ operation, sent: body, data });
    } catch (caught) {
      setResult(null);
      setError(caught);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="bench">
        <div className="bench-bar">
          <div className="segmented" role="group" aria-label="Operation">
            {OPERATIONS.map(([key, label]) => <button key={key} type="button" aria-pressed={operation === key} onClick={() => update({ operation: key })}>{label}</button>)}
          </div>
          <div className="samples" role="group" aria-label="Load a synthetic sample">
            <span className="help">Samples</span>
            {SAMPLES.map((s) => <button key={s.label} type="button" className="ghost" onClick={() => update({ text: s.text })}>{s.label}</button>)}
          </div>
          <span className="spacer" />
          <select aria-label="Language for the privacy API" value={language} onChange={(e) => update({ language: e.target.value })}>
            <option value="auto">Detect language</option>
            <option value="en">English</option>
            <option value="de">German</option>
            <option value="fr">French</option>
          </select>
          <select aria-label="Policy" value={policy} onChange={(e) => update({ policy: e.target.value })}>
            <option value="active">Active (stored) policy</option>
            <option value="standard">Standard profile</option>
            <option value="strict">Strict profile</option>
          </select>
        </div>
        <div className="side">
          <label htmlFor="pa-text" className="visually-hidden">Text to analyse</label>
          <textarea id="pa-text" maxLength={20000} spellCheck={false} placeholder="Type or paste synthetic text, or load a sample above…"
            value={text} onInput={(e) => update({ text: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); run(); } }} />
          <div className="composer-foot">
            <span>The console sends this through the admin route, which returns the same response shape as /v1/privacy.</span>
            <button type="button" className="primary" disabled={busy || !text.trim()} onClick={run}>{"Run " + operation}</button>
          </div>
        </div>
      </div>
      <span className="status-line" role="status">{busy ? "Analysing…" : stale ? "The form changed since this result." : result ? "Done. No model was called." : ""}</span>
      {error ? <ErrorNotice error={error} title="Request not completed" /> : null}
      {result ? <Result result={result} stale={stale} /> : null}
      <section className="panel stack-tight" aria-labelledby="pa-code-h">
        <div className="section-head">
          <h2 id="pa-code-h">{"Call POST /v1/privacy/" + operation + " from your application"}</h2>
          <div className="segmented" role="group" aria-label="Snippet language">
            {Object.keys(code).map((name) => <button key={name} type="button" aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</button>)}
          </div>
        </div>
        <CodeBlock label={tab} code={code[tab]} />
        <p className="help">These use the client key, read from your environment as GDS_CLIENT_API_KEY. The admin key is refused on /v1 routes.</p>
      </section>
    </div>
  );
}
