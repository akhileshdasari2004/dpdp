// The restricted demonstration. The only input is a scenario ID from the predefined list; no free text is sent.
// Server text is rendered as React text. This page must not import from components/console: the demo server
// serves only the files this page loads, and console code must not be among them.
import { useEffect, useRef, useState } from "react";
import Head from "next/head";
import { Mark } from "../components/Mark";

const MESSAGES = {
  rate_limited: "Too many runs in a minute. Wait a moment and try again.",
  unknown_scenario: "That scenario is not available.",
  audit_unavailable: "The audit record could not be written, so the request was refused. Nothing was returned.",
  network_error: "The demonstration server did not respond. Check that it is running.",
};
const LANGUAGES = { EN: "English", DE: "German", FR: "French" };
const TOKEN = /<([A-Z_]+_\d+)(_[0-9a-f]+)>/g;

// Highlights come from the start and end offsets in the response. Overlapping spans are shown once.
function annotated(text, entities) {
  const out = [];
  let cursor = 0;
  [...entities].sort((a, b) => a.start - b.start).forEach((e) => {
    if (e.start < cursor || text.slice(e.start, e.end) !== e.value) return;
    out.push(text.slice(cursor, e.start));
    out.push(<span key={e.start} className={"ent " + e.action} title={e.type + ", " + e.action}>{e.value}</span>);
    cursor = e.end;
  });
  out.push(text.slice(cursor));
  return out;
}

// Placeholders are shown as chips; the full token stays in the text, with its random suffix dimmed.
function tokenised(text) {
  const out = [];
  let cursor = 0;
  for (const match of text.matchAll(TOKEN)) {
    out.push(text.slice(cursor, match.index));
    out.push(<span key={match.index} className="token">{"<" + match[1]}<span className="suffix">{match[2]}</span>{">"}</span>);
    cursor = match.index + match[0].length;
  }
  out.push(text.slice(cursor));
  return out;
}

function Result({ data, blocked }) {
  const entities = data.entities || [];
  const masked = entities.filter((e) => e.action === "mask").length;
  const count = entities.length + (entities.length === 1 ? " value" : " values");
  const tone = blocked ? "block" : masked ? "mask" : "allow";
  const stages = [
    ["Detected", count],
    ["Policy", blocked ? "Blocked" : masked ? masked + " masked" : "Unchanged", blocked ? "block" : "done"],
    ["Provider", blocked ? "Not called" : "Mock, no model", blocked ? "block" : "done"],
    ["Restored", blocked ? "Nothing to restore" : masked ? "For the caller" : "Not needed"],
    ["Audit", "Metadata only"],
  ];
  const noReply = "No reply: the request was blocked.";
  return (
    <div id="result">
      <p id="outcome" className={"notice " + (blocked ? "error" : masked ? "warn" : "ok")} role="status">
        <strong>{blocked ? "Blocked by policy" : masked ? "Masked before forwarding" : "Forwarded unchanged"}</strong>
        <span>{blocked ? "Nothing was forwarded to the provider."
          : masked ? "The simulated provider received placeholders in place of the detected values."
            : "No personal data was detected, so the text was forwarded as written."}</span>
      </p>
      <div className="crossing">
        <div className="side">
          <div className="side-head"><h3>Original text (synthetic)</h3><span id="detected-badge" className="badge">{count + " detected"}</span></div>
          <div id="original" className="doc">{annotated(data.original_text || "", entities)}</div>
        </div>
        <div className="boundary" aria-hidden="true">
          <span className="gate">
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M3 2.5v11M13 2.5v11M5.5 8h5M8.5 6l2 2-2 2" /></svg>
          </span>
        </div>
        <div className="side received">
          <div className="side-head">
            <h3>The provider receives</h3>
            <span id="sent-badge" className={"badge " + tone}>{blocked ? "Blocked" : masked ? masked + " masked" : "Unchanged"}</span>
          </div>
          <div id="provider-input" className="doc mono-doc">
            {blocked ? <strong>Nothing. The request stopped at the gateway.</strong> : tokenised(data.provider_input || "")}
          </div>
        </div>
      </div>
      <ol className="pipeline" id="pipeline" aria-label="Request stages">
        {stages.map(([name, value, state]) => (
          <li key={name} data-state={state || "done"}><span className="stage">{name}</span><span className="result">{value}</span></li>
        ))}
      </ol>
      <div className="table-wrap">
        <table className="table-tight">
          <thead><tr><th scope="col">Type</th><th scope="col">Value</th><th scope="col">Action</th><th scope="col" className="num">Score</th></tr></thead>
          <tbody id="entities">
            {entities.length ? entities.map((e, i) => (
              <tr key={i}>
                <td><code>{e.type}</code></td>
                <td>{e.value}</td>
                <td><span className={"badge " + e.action}>{e.action}</span></td>
                <td className="num">{Number(e.score).toFixed(2)}</td>
              </tr>
            )) : <tr><td colSpan={4}>No personal data detected.</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="cols-even">
        <div><p className="out-label">Simulated provider reply (mock, no model)</p><pre id="provider-reply" className="out" tabIndex={0}>{blocked ? noReply : data.provider_reply_with_placeholders}</pre></div>
        <div><p className="out-label">Restored for the caller</p><pre id="restored" className="out" tabIndex={0}>{blocked ? noReply : data.restored_reply}</pre></div>
      </div>
      <p className="help">Audit record <span id="request-id" className="mono">{data.request_id || ""}</span> holds counts, status and policy version. It holds no text. Detection can miss values and can mask ordinary words.</p>
    </div>
  );
}

function Summary({ summary }) {
  const tallies = [["Runs", summary.requests], ["Forwarded, masked or unchanged", summary.forwarded_masked_or_unchanged],
    ["Blocked by policy", summary.blocked_by_policy], ["Other", summary.other]];
  return (
    <>
      <span className="tallies">
        {tallies.map(([label, value]) => (
          <span key={label} className="tally"><span className="stat-label">{label}</span><span className="stat-value">{String(value)}</span></span>
        ))}
      </span>
      <span className="help">{summary.note}</span>
    </>
  );
}

export default function Demo() {
  const [status, setStatus] = useState("Loading scenarios…");
  const [scenarios, setScenarios] = useState([]);
  const [elsewhere, setElsewhere] = useState(false); // served by a gateway that is not in demonstration mode
  const [pressed, setPressed] = useState(null);
  const [busy, setBusy] = useState(null);
  const [outcome, setOutcome] = useState(null); // { run, data, blocked } or { run, error }
  const [summary, setSummary] = useState({ text: "Loading…" });
  const resultSection = useRef(null);
  const runs = useRef(0);

  function loadSummary() {
    fetch("/demo/summary")
      .then((r) => (r.status === 404 ? null : r.json()))
      .then((data) => { if (data !== null) setSummary({ data }); })
      .catch(() => setSummary({ text: "Activity could not be loaded." }));
  }

  useEffect(() => {
    fetch("/demo/scenarios")
      .then((r) => (r.status === 404 ? null : r.json()))
      .then((data) => {
        // The full gateway serves this page but not the /demo routes. Say so and point to the console instead.
        if (data === null) {
          setElsewhere(true);
          setSummary({ text: "No demonstration activity on this server." });
          return;
        }
        const note = String(data.provider).replace(/^mock:\s*/, "");
        setStatus(note.charAt(0).toUpperCase() + note.slice(1) + ".");
        setScenarios(data.scenarios);
      })
      .catch(() => setStatus("Scenarios could not be loaded."));
    loadSummary();
  }, []);

  useEffect(() => {
    if (outcome && window.innerWidth < 1024) resultSection.current.scrollIntoView({ block: "start" });
  }, [outcome]);

  function run(id) {
    setBusy(id);
    setPressed(id);
    const finish = (next) => {
      runs.current += 1;
      setOutcome({ run: runs.current, ...next });
    };
    fetch("/demo/scenarios/" + encodeURIComponent(id) + "/run", { method: "POST" })
      .then((response) => response.json().then((body) => ({ ok: response.ok, body })))
      .then(({ ok, body }) => {
        const error = body && body.error;
        if (ok) finish({ data: body, blocked: false });
        else if (error && error.code === "blocked_by_policy") {
          finish({ data: { original_text: error.original_text, entities: error.entities, request_id: error.request_id }, blocked: true });
        } else finish({ error: (error && error.code) || "request_failed" });
        loadSummary();
      })
      .catch(() => finish({ error: "network_error" }))
      .finally(() => setBusy(null));
  }

  return (
    <>
      <Head>
        <meta httpEquiv="Content-Security-Policy" content="default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; connect-src 'self'" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="color-scheme" content="light dark" />
        <title>GDPR Shield: privacy demonstration</title>
        <link rel="icon" href="data:," />
        <link rel="stylesheet" href="style.css" />
      </Head>
      <a className="skip-link" href="#content">Skip to content</a>
      <div className="site">
        <header className="site-top">
          <div className="site-top-inner">
            <a className="site-brand" href="landing.html">
              <Mark />
              <span>GDPR Shield</span><span className="brand-sub">Privacy demonstration</span>
            </a>
            <nav className="site-nav" aria-label="Site">
              <ul>
                <li><a href="landing.html">About this build</a></li>
              </ul>
            </nav>
          </div>
        </header>

        <main id="content" className="site-main" tabIndex={-1}>
          <div className="demo-hero">
            <h1>Watch personal data stop at the gateway</h1>
            <p className="lede">Pick a synthetic scenario. The real detection and policy code runs on it, and you see what a model would receive.</p>
            <p className="hero-note" id="mode-note">The provider is a <strong>simulated mock</strong> and no model is used. The text is fixed: you cannot type your own. Admin, policy and evaluation functions are not available here.</p>
          </div>

          <div className="demo-workspace">
            <section aria-labelledby="scenarios-title">
              <h2 id="scenarios-title" className="visually-hidden">Scenarios</h2>
              <p id="scenarios-status" className="muted" role="status">
                {elsewhere ? (
                  <>This server is not running the restricted demonstration, so there are no scenarios here. Start the gateway with GDS_DEMO_MODE=1, or <a href="index.html#/playground">use the Privacy Playground</a>.</>
                ) : status}
              </p>
              <ul id="scenario-list">
                {scenarios.map((s) => {
                  const kind = s.expected === "blocked" ? "block" : s.expected === "masked" ? "mask" : "allow";
                  return (
                    <li key={s.id}>
                      <button type="button" aria-pressed={pressed === s.id} disabled={busy === s.id} title={s.summary} onClick={() => run(s.id)}>
                        <span className="title">{s.title}</span>
                        <span className="meta">
                          <span className={"badge " + kind}>{s.expected === "unchanged" ? "allowed" : s.expected}</span>
                          {(LANGUAGES[s.id.slice(0, 2)] || "") + " " + s.id}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>

            <section className="demo-result" aria-labelledby="result-title" aria-live="polite" ref={resultSection}>
              <h2 id="result-title" className="visually-hidden">Result</h2>
              {outcome && outcome.data ? <Result data={outcome.data} blocked={outcome.blocked} /> : (
                <div id="result-empty" className="empty demo-empty">
                  {outcome ? MESSAGES[outcome.error] || "Request refused (" + outcome.error + ")." : (
                    <><strong>Choose a scenario to run it.</strong><span>You will see the text that was sent, what the model would receive, the policy decision and the restored reply.</span></>
                  )}
                </div>
              )}
            </section>
          </div>

          <section className="panel demo-activity" aria-labelledby="summary-title">
            <div className="panel-head"><h2 id="summary-title">Demonstration activity</h2></div>
            <p id="summary" className="muted" role="status">{summary.data ? <Summary summary={summary.data} /> : summary.text}</p>
          </section>
        </main>

        <footer className="site-foot">
          <div className="site-foot-inner">
            <p>Synthetic data only. The simulated provider never calls a model. Nothing on this page is legal advice.</p>
          </div>
        </footer>
      </div>
    </>
  );
}
