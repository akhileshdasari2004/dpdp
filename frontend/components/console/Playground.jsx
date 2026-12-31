// What you send sits beside what the provider receives. Highlights are drawn from the start and end offsets
// the analysis returns, rendered as React text only.
import { useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";
import { fmt, fmtInt, fmtTime } from "../../lib/format";
import { memory } from "../../lib/memory";
import { PrivacyApi } from "./PrivacyApi";
import { Badge, CopyButton, Empty, ErrorNotice, KvList, Notice, Out, Table } from "./ui";

const PROVIDER_LABEL = { "gds-mock": "Mock provider (no model)", "gds-ollama": "Ollama (local model)" };
const SAMPLES = [
  { label: "Support ticket", text: "Ticket 48213. Requester: Oliver Thornbury, contact oliver.thornbury@example.org, phone +44 20 7946 0958. Refund to IBAN GB82 WEST 1234 5698 7654 32, please confirm." },
  { label: "German enquiry", text: "Kundin Katharina Weber, Musterstraße 12, 10115 Berlin, bittet um Rückruf unter +49 (0)30 1234 5678. IBAN DE89 37 04 00 44 05 32 01 30 00." },
  { label: "French file", text: "Dossier : Hélène Vautrin, joignable au +33 6 00 00 12 34, né le 14 mars 1985, 8 rue de la Paix, 75002 Paris. Virement vers FR76 3000 6000 0112 3456 7890 189." },
  { label: "Blocked card", text: "Please charge card 4111 1111 1111 1111 for the renewal." },
];
const HINT = "Hover or focus a marked value or a placeholder to see how they are linked.";
const TOKEN = /<([A-Z_]+_\d+)(_[0-9a-f]+)>/g;
const linked = (active, index) => (active !== null && String(index) === active ? " linked" : "");

function Annotated({ text, entities, active }) {
  const spans = entities
    .filter((e) => Number.isInteger(e.start) && Number.isInteger(e.end) && e.start >= 0 && e.end > e.start && e.end <= text.length && text.slice(e.start, e.end) === e.value)
    .sort((a, b) => a.start - b.start);
  const out = [];
  let cursor = 0;
  for (const e of spans) {
    if (e.start < cursor) continue; // an overlapping span is shown once, by the first span
    if (e.start > cursor) out.push(text.slice(cursor, e.start));
    const index = entities.indexOf(e);
    out.push(
      <span key={index} className={"ent " + (e.action || "") + linked(active, index)} tabIndex={0} data-e={index}
        title={e.type + ", " + (e.action || "-") + ", score " + fmt(e.score, 2)}>{text.slice(e.start, e.end)}</span>,
    );
    cursor = e.end;
  }
  if (cursor < text.length) out.push(text.slice(cursor));
  return <div className="doc">{out}</div>;
}

// Placeholders are shown as chips. The full token stays in the text; only its random suffix is dimmed.
function Tokenised({ text, links, active, holder }) {
  const out = [];
  let cursor = 0;
  [...(text || "").matchAll(TOKEN)].forEach((match, i) => {
    out.push(text.slice(cursor, match.index));
    const index = links && links[i] !== undefined ? links[i] : undefined;
    out.push(
      <span key={i} className={"token" + (index !== undefined ? linked(active, index) : "")}
        data-e={index} tabIndex={index !== undefined ? 0 : undefined}>
        {"<" + match[1]}<span className="suffix">{match[2]}</span>{">"}
      </span>,
    );
    cursor = match.index + match[0].length;
  });
  out.push((text || "").slice(cursor));
  return <div className="doc mono-doc" ref={holder}>{out}</div>;
}

const placeholdersIn = (text) => (text || "").match(TOKEN) || [];

// Which entity each placeholder stands for, in text order. No links unless the counts agree.
function linksFor(text, entities) {
  const masked = entities.map((e, i) => [e, i]).filter(([e]) => e.action === "mask").sort((a, b) => a[0].start - b[0].start);
  return placeholdersIn(text).length === masked.length ? masked.map(([, i]) => i) : null;
}

function EntityTable({ entities, maskedText, active }) {
  if (!entities.length) {
    return <Empty title="No personal data detected above the policy threshold."
      body="The text would be forwarded unchanged under the current policy. This does not mean it contains no personal data; the detectors cover only the types listed in the policy." />;
  }
  // The masked text carries one placeholder per masked span, in text order. Pair them only when the counts agree.
  const tokens = placeholdersIn(maskedText);
  const placeholders = tokens.length === entities.filter((e) => e.action === "mask").length ? tokens : null;
  let index = 0;
  return (
    <Table tight
      columns={[{ label: "Type", nowrap: true }, { label: "Value" }, { label: "Score", num: true }, { label: "Action" }, { label: "Placeholder" }]}
      rowProps={(i) => ({ "data-e": i, className: linked(active, i).trim() || undefined })}
      rows={entities.map((e) => {
        // Only a masked value has a placeholder. A blocked request forwards nothing; an allowed value is left as it is.
        const cell = e.action === "mask"
          ? <code key="p">{placeholders ? placeholders[index++] : "-"}</code>
          : <span key="p" className="muted">{e.action === "block" ? "Not forwarded" : "Unchanged"}</span>;
        return [<code key="t">{e.type}</code>, e.value, fmt(e.score, 2), <Badge key="a" action={e.action} />, cell];
      })} />
  );
}

function ResultTabs({ items, initial }) {
  const [selected, setSelected] = useState(initial);
  const buttons = useRef([]);
  const current = Math.min(selected, items.length - 1);
  function move(event, i) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = (i + step + items.length) % items.length;
    setSelected(next);
    buttons.current[next].focus();
  }
  return (
    <section className="panel">
      <div className="tabs" role="tablist" aria-label="Result detail">
        {items.map((item, i) => (
          <button key={item.label} type="button" role="tab" id={"pg-tab-" + i} aria-controls="pg-tabpanel" aria-selected={i === current}
            tabIndex={i === current ? 0 : -1} ref={(node) => { buttons.current[i] = node; }}
            onClick={() => setSelected(i)} onKeyDown={(event) => move(event, i)}>{item.label}</button>
        ))}
      </div>
      <div className="tabpanel" role="tabpanel" tabIndex={0} id="pg-tabpanel" aria-labelledby={"pg-tab-" + current}>{items[current].body}</div>
    </section>
  );
}

// Only these codes are raised before anything leaves for the provider. For any other failure it may have.
const BEFORE_SEND = ["blocked_by_policy", "model_not_found", "detection_unavailable", "masking_failed", "policy_missing",
  "policy_invalid_stored", "unauthorised", "forbidden", "invalid_request", "rate_limited", "request_too_large"];
function sendState({ run, failure }) {
  if (run) return "Sent";
  if (!failure) return "Preview, not sent";
  return BEFORE_SEND.includes(failure.error.code) ? "Send failed" : "May have been sent";
}

function stageValues(result) {
  if (!result) return null;
  const { analysis, run, failure } = result;
  const entities = analysis.entities || [];
  const masked = entities.filter((e) => e.action === "mask").length;
  const blocked = Boolean(analysis.blocked);
  const audit = run ? run.audit : (failure ? failure.audit : null);
  return [
    [entities.length + (entities.length === 1 ? " value" : " values") + ", " + analysis.language.toUpperCase()],
    [blocked ? "Blocked" : masked ? masked + " masked" : "Unchanged", blocked ? "block" : "done"],
    blocked ? ["Not called", "block"] : run ? [PROVIDER_LABEL[run.model]] : failure ? ["Failed", "block"] : null,
    run ? [fmtInt(run.audit ? run.audit.restored_count : null) + (run.audit && run.audit.restored_count === 1 ? " placeholder" : " placeholders")] : blocked ? ["Nothing to restore"] : null,
    audit ? ["Status " + audit.status + ", " + fmt(audit.latency_ms, 1) + " ms"] : null,
  ];
}

function detailTabs(result, active) {
  const { analysis, run, failure } = result;
  const entities = analysis.entities || [];
  const audit = run ? run.audit : (failure ? failure.audit : null);
  const requestId = run ? run.data.request_id : (failure ? failure.requestId : null);
  const items = [{
    label: "Detections (" + entities.length + ")",
    body: (
      <div className="stack-tight">
        <EntityTable entities={entities} maskedText={analysis.masked_text} active={active} />
        <div className="section-head">
          <p className="help">{"Policy version " + analysis.policy_version + ", " + analysis.mode + " mode. Scores come from the detector."}</p>
          <div className="key-legend">
            <span><i className="sw-mask" />Masked</span>
            <span><i className="sw-block" />Blocked by policy</span>
            <span><i className="sw-allow" />Allowed</span>
          </div>
        </div>
      </div>
    ),
  }];
  if (run) {
    items.push({
      label: "Reply and restore",
      body: (
        <div className="cols-even">
          <Out label="Provider reply, with placeholders" what="the provider reply" text={run.data.provider_reply_with_placeholders} />
          <Out label="Restored for the caller" what="the restored reply" text={run.data.restored_reply} />
        </div>
      ),
    });
  }
  if (requestId) {
    items.push({
      label: "Audit record",
      body: (
        <div className="stack-tight">
          <KvList pairs={[
            ["Request ID", <code key="r">{requestId}</code>],
            ["Time (UTC)", audit ? fmtTime(audit.ts_utc) : "-"],
            ["Status", audit ? fmtInt(audit.status) : "-"],
            ["Error code", audit ? audit.error_code || "-" : "-"],
            ["Provider", audit ? audit.provider || "-" : "-"],
            ["Policy version", audit ? fmtInt(audit.policy_version) : "-"],
            ["Latency (ms)", audit ? fmt(audit.latency_ms, 1) : "-"],
            ["Placeholders restored", audit ? fmtInt(audit.restored_count) : "-"],
          ]} />
          <p className="help">The row holds counts, codes, versions and timings. It never holds the text or the detected values.</p>
          <div className="actions">
            <a className="button" href="#/requests" onClick={() => { memory.requests.selected = requestId; memory.requests.keepSelection = true; }}>Open in Request Inspector</a>
          </div>
        </div>
      ),
    });
  }
  return items;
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

function Gateway() {
  const [text, setText] = useState(memory.playground.text);
  const [language, setLanguage] = useState(memory.playground.language);
  const [model, setModel] = useState(memory.playground.model);
  const [result, setResult] = useState(null); // { seq, text, analysis, run, failure }
  const [error, setError] = useState(null); // { error, title } when there is no analysis to show
  const [view, setView] = useState("Edit");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [active, setActive] = useState(null);
  const input = useRef(null);
  const sent = useRef(null);
  const seq = useRef(0);
  const focusInput = useRef(false);
  const mac = navigator.platform.startsWith("Mac");

  useEffect(() => {
    if (focusInput.current && view === "Edit") { focusInput.current = false; input.current.focus(); }
  });

  function reset() {
    setResult(null);
    setError(null);
    setStale(false);
    setActive(null);
    setView("Edit");
  }
  function edit(value) {
    memory.playground.text = value;
    setText(value);
    if (result) { setStale(true); setStatus("Text changed since this result."); }
  }
  function load(sample) {
    reset();
    memory.playground.text = sample.text;
    setText(sample.text);
    setStatus("Sample loaded: " + sample.label + ".");
    focusInput.current = true;
  }
  function show(sentText, analysis, run, failure) {
    seq.current += 1;
    setResult({ seq: seq.current, text: sentText, analysis, run, failure });
    setError(null);
    setStale(false);
    setActive(null);
    setView("Marked");
  }

  const payload = () => (language ? { text, language } : { text });
  const disabled = busy || !text.trim();

  async function analyse() {
    if (disabled) return;
    setBusy(true);
    setStatus("Analysing…");
    try {
      const data = await api("POST", "/admin/playground/analyze", payload());
      show(text, data, null, null);
      setStatus("Analysis complete. Nothing was sent to a provider.");
    } catch (caught) {
      reset();
      setError({ error: caught, title: "Analysis not completed" });
      setStatus("Analysis failed.");
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    if (disabled) return;
    setBusy(true);
    setStatus(model === "gds-ollama" ? "Sending to the local model. This can take several seconds…" : "Sending through the gateway…");
    let analysis = null;
    try {
      analysis = await api("POST", "/admin/playground/analyze", payload());
      const data = await api("POST", "/admin/playground/run", { ...payload(), model });
      const audit = await auditRowFor(data.request_id);
      show(text, analysis, { data, audit, model }, null);
      setStatus("Done. The reply was restored for the caller.");
    } catch (caught) {
      const audit = await auditRowFor(caught.requestId);
      const blocked = caught.code === "blocked_by_policy";
      if (analysis) {
        show(text, analysis, null, { audit, requestId: caught.requestId, blocked, error: caught });
      } else {
        reset();
        setError({ error: caught, title: "Request not completed" });
      }
      setStatus(blocked ? "Blocked. Nothing was forwarded." : "The request failed.");
    } finally {
      setBusy(false);
    }
  }

  // Linked states: one entity, shown in the marked text, the placeholder and the table row.
  function link(event) {
    const node = event.target.closest("[data-e]");
    setActive(node ? node.getAttribute("data-e") : null);
  }
  function keys(event) {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) { event.preventDefault(); send(); }
  }

  const analysis = result ? result.analysis : null;
  const entities = analysis ? analysis.entities || [] : [];
  const blocked = Boolean(analysis && analysis.blocked);
  const masked = entities.filter((e) => e.action === "mask").length;
  const outgoing = analysis && !blocked ? (result.run ? result.run.data.provider_input : analysis.masked_text) : null;
  const links = outgoing === null ? null : linksFor(outgoing, entities);
  const stages = stageValues(result);

  let badge = <span className="badge">Not analysed</span>;
  if (analysis) {
    badge = blocked
      ? <span className="badge block">Blocked</span>
      : <span className={"badge " + (result.failure ? "block" : masked ? "mask" : "allow")}>{sendState(result)}</span>;
  }

  let insight = "Analyse or send to see each value, its decision and its placeholder.";
  if (analysis) {
    insight = entities.length ? HINT : "Nothing was detected above the policy threshold. That does not mean the text holds no personal data.";
    const e = active === null ? null : entities[Number(active)];
    if (e) {
      const token = links ? placeholdersIn(outgoing)[links.indexOf(Number(active))] : null;
      const outcome = e.action === "mask" ? (token ? "The provider receives " + token + " in its place." : "It is replaced by a placeholder.")
        : e.action === "block" ? "It blocks the request, so nothing is forwarded." : "The policy allows it, so it is forwarded as written.";
      insight = <><code>{e.type}</code>{" "}<Badge action={e.action} />{" score " + fmt(e.score, 2) + ". " + outcome}</>;
    }
  }

  return (
    <div className="stack workbench" onMouseOver={link} onFocus={link} onKeyDown={keys}>
      <div className="bench">
        <div className="bench-bar">
          <div className="samples" role="group" aria-label="Load a synthetic sample">
            <span className="help">Samples</span>
            {SAMPLES.map((sample) => <button key={sample.label} type="button" className="ghost" onClick={() => load(sample)}>{sample.label}</button>)}
          </div>
          <span className="spacer" />
          <select id="pg-lang" aria-label="Language" value={language} onChange={(e) => { memory.playground.language = e.target.value; setLanguage(e.target.value); }}>
            <option value="">Detect language</option>
            <option value="en">English</option>
            <option value="de">German</option>
            <option value="fr">French</option>
          </select>
          <select id="pg-model" aria-label="Provider" value={model} onChange={(e) => { memory.playground.model = e.target.value; setModel(e.target.value); }}>
            <option value="gds-mock">Mock provider (no model)</option>
            <option value="gds-ollama">Ollama (local model)</option>
          </select>
        </div>
        <div className="crossing">
          <div className="side">
            <div className="side-head">
              <h2><label htmlFor="pg-text" className="bare-label">Your application sends</label></h2>
              <div className="segmented view-toggle" role="group" aria-label="View of your text">
                <button type="button" aria-pressed={view === "Edit"} onClick={() => { focusInput.current = true; setView("Edit"); }}>Edit</button>
                <button type="button" aria-pressed={view === "Marked"} disabled={!result} onClick={() => setView("Marked")}>Marked</button>
              </div>
            </div>
            <textarea id="pg-text" ref={input} maxLength={20000} spellCheck={false} aria-describedby="pg-count" hidden={view === "Marked"}
              placeholder="Type or paste synthetic text, or load a sample above…" value={text} onInput={(e) => edit(e.target.value)} />
            <div className="marked" hidden={view !== "Marked"}>{result ? <Annotated text={result.text} entities={entities} active={active} /> : null}</div>
            <div className="composer-foot">
              <span id="pg-count" className="num">{text.length.toLocaleString("en-GB") + " of 20,000 characters. Synthetic data only."}</span>
              <div className="run-actions">
                <button type="button" disabled={disabled} onClick={analyse}>Analyse only</button>
                <button type="button" className="primary" disabled={disabled} onClick={send}>Send through gateway <kbd>{mac ? "⌘↵" : "Ctrl ↵"}</kbd></button>
              </div>
            </div>
          </div>
          <div className="boundary" aria-hidden="true">
            <span className="gate">
              <svg viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 2.5v11M13 2.5v11M5.5 8h5M8.5 6l2 2-2 2" />
              </svg>
            </span>
          </div>
          <div className="side received">
            <div className="side-head">
              <h2>The provider receives</h2>
              <div className="head-tools">
                <span className="head-tools">{outgoing === null ? null : <CopyButton key={result.seq} label="the masked text" text={outgoing} target={sent} />}</span>
                {badge}
              </div>
            </div>
            <div className={!result ? undefined : stale ? "stale" : "side-body arrive"} aria-busy={busy} key={result ? result.seq : 0}>
              {!result ? (
                <div className="doc-empty"><strong>Nothing has been sent.</strong><span>The masked text appears here, exactly as a provider would get it.</span></div>
              ) : blocked ? (
                <div className="doc-empty" role="alert">
                  <strong>Blocked by policy. Nothing was forwarded.</strong>
                  <span>{entities.filter((e) => e.action === "block").length + " detected value(s) match a block rule. No masked payload is produced, and the gateway answers with an error and a request ID."}</span>
                </div>
              ) : <Tokenised text={outgoing} links={links} active={active} holder={sent} />}
            </div>
          </div>
        </div>
        <p className="insight" aria-live="polite">{insight}</p>
        <ol className="pipeline" aria-label="Request stages">
          {["Detected", "Policy", "Provider", "Restored", "Audit"].map((name, i) => {
            const value = stages && stages[i];
            return (
              <li key={name} data-state={value ? value[1] || "done" : "idle"}>
                <span className="stage">{name}</span>
                <span className="result" title={value ? value[0] : "Waiting"}>{value ? value[0] : "Waiting"}</span>
              </li>
            );
          })}
        </ol>
      </div>
      <span className="status-line" role="status" aria-live="polite">{status}</span>
      <div className="stack">
        {error ? <ErrorNotice error={error.error} title={error.title} /> : null}
        {result && result.failure ? (
          result.failure.blocked
            ? <Notice kind="error" title="Request blocked by policy" body={"Nothing reached a provider. Request ID " + (result.failure.requestId || "not issued") + " is recorded as metadata."} />
            : <ErrorNotice error={result.failure.error} title="Request not completed" />
        ) : null}
        {result ? <ResultTabs key={result.seq} items={detailTabs(result, active)} initial={result.run ? 1 : 0} /> : null}
      </div>
    </div>
  );
}

const MODES = [["gateway", "Gateway"], ["api", "Privacy API (no model call)"]];

// Both modes stay mounted, so switching keeps what each one shows.
export function Playground() {
  const [mode, setMode] = useState(memory.playground.mode);
  return (
    <div className="stack">
      <div>
        <div className="segmented" role="group" aria-label="Playground mode">
          {MODES.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={mode === key} onClick={() => { memory.playground.mode = key; setMode(key); }}>{label}</button>
          ))}
        </div>
      </div>
      <div hidden={mode !== "gateway"}><Gateway /></div>
      <div hidden={mode !== "api"}><PrivacyApi /></div>
    </div>
  );
}
