import { useRef, useState } from "react";
import { api } from "../../lib/api";
import { fmt, fmtInt, fmtTime } from "../../lib/format";
import { memory } from "../../lib/memory";
import { Empty, ErrorNotice, KvList, Notice, Table } from "./ui";

function isoDay(offsetDays) {
  return new Date(Date.now() + offsetDays * 86400000).toISOString().slice(0, 10);
}

function downloadText(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Export({ data }) {
  const ev = data.evidence;
  const activity = ev.control_activity;
  const controls = (ev.control_mapping && ev.control_mapping.controls) || [];
  const statusRows = Object.entries(activity.status_counts || {});
  const errorRows = Object.entries(activity.error_code_counts || {});
  const entityRows = Object.entries(activity.entity_counts || {});
  // save_evidence returns a mapping of file kind to path; accept a list too.
  const fileValue = data.files || {};
  const files = Array.isArray(fileValue) ? fileValue.map((f) => String(f)) : Object.entries(fileValue).map(([kind, path]) => kind + ": " + path);

  return (
    <div className="stack">
      <Notice kind="warn" title="What this export is" body={ev.report.statement} />
      <section className="panel">
        <h2>Period and scope</h2>
        <KvList pairs={[
          ["Period", fmtTime(ev.report.period_start_utc) + " to " + fmtTime(ev.report.period_end_utc) + " (end not included)"],
          ["Generated (UTC)", fmtTime(ev.report.generated_utc)],
          ["Software version", ev.report.software_version],
          ["Audit content", ev.scope_and_configuration.audit_content],
          ["Authentication", ev.scope_and_configuration.authentication],
          ["Policy versions in period", (ev.scope_and_configuration.policy_versions_in_period || []).join(", ") || "None recorded"],
        ]} />
      </section>
      <section className="panel stack-tight">
        <h2>Control activity</h2>
        <KvList pairs={[
          ["Requests recorded", fmtInt(activity.requests_recorded)],
          ["Blocked by policy", fmtInt(activity.blocked_by_policy)],
          ["Refused for authentication", fmtInt(activity.auth_failures)],
          ["Streaming refusals", fmtInt(activity.streaming_refusals)],
          ["Placeholders restored", fmtInt(activity.placeholders_restored)],
          ["Placeholders not resolved", fmtInt(activity.placeholders_unrestored)],
          ["Latency p50 / p95, ms", fmt(activity.latency_ms_p50_success, 1) + " / " + fmt(activity.latency_ms_p95_success, 1)],
        ]} />
        {statusRows.length ? <Table tight caption="Responses by status" columns={[{ label: "Status" }, { label: "Count", num: true }]} rows={statusRows} /> : null}
        {errorRows.length ? <Table tight caption="Error codes" columns={[{ label: "Code" }, { label: "Count", num: true }]} rows={errorRows} /> : null}
        {entityRows.length ? <Table tight caption="Detections by type" columns={[{ label: "Type" }, { label: "Count", num: true }]} rows={entityRows} /> : null}
      </section>
      <section className="panel">
        <h2>Engineering controls and related GDPR provisions</h2>
        <p className="help">{ev.control_mapping.wording}</p>
        {controls.length
          ? <Table tight columns={[{ label: "ID" }, { label: "Control" }, { label: "Relevant provisions" }]} rows={controls.map((c) => [c.id, c.title, (c.gdpr_refs || []).join("; ")])} />
          : <Empty title="No controls listed." />}
      </section>
      <section className="panel">
        <h2>Export</h2>
        <p className="help">Markdown is shown below. Files were written to the server's export folder.</p>
        {files.length ? <ul className="plain">{files.map((f) => <li key={f}><code>{f}</code></li>)}</ul> : <p className="muted">No files were written.</p>}
        <div className="actions">
          <button type="button" onClick={() => downloadText("gds-evidence-" + memory.evidence.start + "-to-" + memory.evidence.end + ".md", data.markdown)}>Download Markdown</button>
        </div>
        <p className="out-label">Markdown preview</p>
        <pre className="out">{data.markdown}</pre>
      </section>
    </div>
  );
}

export function Evidence() {
  const start = useRef(null);
  const end = useRef(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null); // { data } or { error }

  async function generate() {
    setError("");
    const from = start.current.value;
    const to = end.current.value;
    memory.evidence.start = from;
    memory.evidence.end = to;
    if (!from || !to) { setError("Enter both dates."); return; }
    if (to < from) { setError("The end date is before the start date."); return; }
    setBusy(true);
    setResult(null);
    try {
      setResult({ data: await api("POST", "/admin/evidence/export", { start: from, end: to }) });
    } catch (caught) {
      setResult({ error: caught });
    } finally {
      setBusy(false);
    }
  }
  const preset = (days) => () => { start.current.value = isoDay(days); end.current.value = isoDay(1); };

  return (
    <div className="evidence-grid">
      <section className="panel stack-tight" aria-labelledby="ev-period-h">
        <h2 id="ev-period-h">Period</h2>
        <div className="segmented" role="group" aria-label="Period presets">
          {[["Today", 0], ["7 days", -6], ["30 days", -29]].map(([label, days]) => <button key={label} type="button" onClick={preset(days)}>{label}</button>)}
        </div>
        <div className="field">
          <label htmlFor="ev-start">Start date (UTC)</label>
          <input id="ev-start" type="date" ref={start} defaultValue={memory.evidence.start || isoDay(-6)} required />
        </div>
        <div className="field">
          <label htmlFor="ev-end">End date (UTC, exclusive)</label>
          <input id="ev-end" type="date" ref={end} defaultValue={memory.evidence.end || isoDay(1)} required aria-describedby="ev-end-help" />
          <p id="ev-end-help" className="help">Rows before 00:00 UTC on this date.</p>
        </div>
        <button type="button" className="primary" disabled={busy} onClick={generate}>Generate export</button>
        <p className="error-text" role="alert">{error}</p>
      </section>
      <div className="stack" aria-live="polite">
        {busy ? <p className="loading" role="status">Building the export from the audit rows…</p>
          : !result ? <Empty title="No export generated yet." body="Choose a period and generate an export. It is built from metadata-only audit rows." />
            : result.error ? <ErrorNotice error={result.error} title="Export not created" />
              : <Export data={result.data} />}
      </div>
    </div>
  );
}
