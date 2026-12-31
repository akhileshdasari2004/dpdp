// Engine comparison and the quality gate on synthetic data. Every figure comes from a report the gateway stored
// or from the report recorded in the repository; the two are labelled and never mixed.
import { useState } from "react";
import { api, apiText } from "../../lib/api";
import { downloadText } from "../../lib/download";
import { fmtTime, short } from "../../lib/format";
import { memory } from "../../lib/memory";
import { GateResult } from "./Gate";
import { Empty, ErrorNotice, KvList, Table } from "./ui";

const pct = (v) => (typeof v === "number" ? (v * 100).toFixed(1) + "%" : "n/a");
const BREAKDOWNS = [
  ["any_leakage", "Leakage, whole plus partial (lower is better)"],
  ["recall", "Recall, overlap match"],
  ["precision", "Precision, overlap match"],
  ["f1", "F1, exact match"],
];
function sliceValue(slice, metric) {
  if (!slice) return undefined;
  if (metric === "any_leakage") return slice.leakage ? slice.leakage.any_leakage : slice.any_leakage;
  return (metric === "f1" ? slice.exact : slice.relaxed)[metric];
}

function Report({ report }) {
  const [view, setView] = useState("all");
  const [metric, setMetric] = useState("any_leakage");
  const ran = report.engines.filter((e) => e.status === "ok");
  const skipped = report.engines.filter((e) => e.status !== "ok");
  const shared = view === "shared";
  const overall = ran.map((e) => (shared ? e.metrics.shared_types : e.metrics));
  const engineColumns = [{ label: "" }, ...ran.map((e) => ({ label: e.label, num: true }))];
  const breakdown = (key, names) => names.map((name) => [
    key === "per_entity" ? <code key="n">{name}</code> : name,
    ...ran.map((e) => pct(sliceValue(e.metrics[key][name], metric))),
  ]);
  const languages = Array.from(new Set(ran.flatMap((e) => Object.keys(e.metrics.per_language)))).sort();
  // Types an engine reported that the dataset never labels have nothing to measure, so they are left out.
  const entities = Array.from(new Set(ran.flatMap((e) => Object.keys(e.metrics.per_entity)))).sort()
    .filter((name) => ran.some((e) => e.metrics.per_entity[name] && e.metrics.per_entity[name].relaxed.gold > 0))
    .filter((name) => !shared || report.shared_types.includes(name));
  const data = report.dataset;

  return (
    <div className="stack">
      <KvList pairs={[
        ["Dataset", data.name + " (synthetic), " + data.documents + " documents, " + data.gold_spans + " labelled values"],
        ["Dataset SHA-256", <code key="h">{data.sha256}</code>],
        ["Generated (UTC)", fmtTime(report.generated_utc)],
        ["Measured with", "Python " + report.environment.python + ", " + report.environment.platform],
      ]} />
      <p className="help">These figures describe this synthetic set only. They are not a measure of accuracy on other text and not a statement about legal compliance.</p>
      {ran.length ? (
        <>
          <div className="section-head">
            <h3>Summary</h3>
            <div className="segmented" role="group" aria-label="Entity types counted">
              <button type="button" aria-pressed={!shared} onClick={() => setView("all")}>All types</button>
              <button type="button" aria-pressed={shared} onClick={() => setView("shared")}>Shared types only</button>
            </div>
          </div>
          {shared ? <p className="help">{"Every engine is scored on these types only: " + report.shared_types.join(", ") + ". Presidio's default registry detects cards in English only."}</p> : null}
          <Table tight
            columns={[{ label: "Engine" }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true },
              { label: "Recall, overlap", num: true }, { label: "Whole leak", num: true }, { label: "Partial leak", num: true },
              { label: "Over-redaction", num: true }, { label: "False redactions", num: true }]}
            rows={ran.map((e, i) => {
              const m = overall[i];
              return [e.label, pct(m.exact.precision), pct(m.exact.recall), pct(m.exact.f1), pct(m.relaxed.recall),
                pct(m.leakage.whole_value_leakage), pct(m.leakage.partial_leakage), pct(m.over_redaction.over_redaction), m.over_redaction.false_redactions];
            })} />
          <div className="section-head">
            <h3>Breakdown</h3>
            <select className="fit" aria-label="Breakdown metric" value={metric} onChange={(e) => setMetric(e.target.value)}>
              {BREAKDOWNS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </div>
          <Table tight caption={"By language, all labelled types"} columns={engineColumns} rows={breakdown("per_language", languages)} />
          <Table tight caption="By entity type" columns={engineColumns} rows={breakdown("per_entity", entities)} />
          <h3>Latency and restoration</h3>
          <Table tight
            columns={[{ label: "Engine" }, { label: "p50 ms", num: true }, { label: "p95 ms", num: true }, { label: "Samples", num: true }, { label: "Exact restorations", num: true }]}
            rows={ran.map((e) => [e.label, e.metrics.latency_ms.p50, e.metrics.latency_ms.p95, e.metrics.latency_ms.samples,
              e.metrics.restoration ? e.metrics.restoration.exact + " of " + e.metrics.restoration.documents : "Not supported"])} />
          <p className="help">Latency covers detection only, one document at a time, in process.</p>
          <details>
            <summary>Definitions and what each engine removes</summary>
            <KvList pairs={[...ran.map((e) => [e.label, "Removes " + (e.config && e.config.removes ? e.config.removes : "not stated")]),
              ...Object.entries(report.definitions)]} />
          </details>
        </>
      ) : <Empty title="No engine ran in this report." />}
      {skipped.length ? (
        <div className="stack-tight gap-s">
          <h3>Unavailable</h3>
          <ul className="plain">{skipped.map((e) => <li key={e.id}>{e.label + ": " + e.reason + "."}</li>)}</ul>
        </div>
      ) : null}
    </div>
  );
}

export function Comparison({ options, stored, recorded, initial }) {
  const usable = options.engines.filter((e) => e.available).map((e) => e.id);
  const [engines, setEngines] = useState(() => (memory.comparison.engines || ["gds-active", "presidio-configured"]).filter((id) => usable.includes(id)));
  const [dataset, setDataset] = useState(memory.comparison.dataset);
  const [list, setList] = useState(stored);
  const [shown, setShown] = useState(initial); // { id, report }; id is null for the recorded report
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);

  function toggle(id) {
    const next = engines.includes(id) ? engines.filter((x) => x !== id) : [...engines, id];
    memory.comparison.engines = next;
    setEngines(next);
  }
  async function attempt(label, work) {
    setBusy(label);
    setError(null);
    try {
      await work();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy("");
    }
  }
  const run = () => attempt("Running the comparison. This can take a while, longer on first use.", async () => {
    const result = await api("POST", "/admin/evaluation/compare", { engines, dataset });
    const data = result.report.dataset;
    setList((old) => [{ id: result.id, ts_utc: result.report.generated_utc, kind: "comparison", dataset_name: data.name }, ...old]);
    setShown({ id: result.id, report: result.report });
  });
  const pick = (value) => attempt("Loading the report…", async () => {
    if (value === "recorded") setShown({ id: null, report: recorded });
    else setShown(await api("GET", "/admin/evaluation/reports/" + value));
  });
  const markdown = () => attempt("Preparing Markdown…", async () => {
    downloadText("gds-comparison-" + shown.id + ".md", await apiText("/admin/evaluation/reports/" + shown.id + "/markdown"));
  });
  const json = () => downloadText("gds-comparison-" + (shown.id === null ? "recorded" : shown.id) + ".json", JSON.stringify(shown.report, null, 2), "application/json");

  return (
    <>
      <section className="panel stack-tight" aria-labelledby="cmp-run-h">
        <h2 id="cmp-run-h">Compare detection engines</h2>
        <p className="help">Each engine reads the same synthetic documents on this machine. No provider is called.</p>
        <fieldset className="checks">
          <legend>Engines</legend>
          {options.engines.map((e) => (
            <label key={e.id}>
              <input type="checkbox" disabled={!e.available} checked={engines.includes(e.id)} onChange={() => toggle(e.id)} />
              <span>{e.label}{e.available ? null : <small>{"Unavailable: " + e.reason + "."}</small>}</span>
            </label>
          ))}
        </fieldset>
        <div className="form-row">
          <div className="field">
            <label htmlFor="cmp-dataset">Dataset (synthetic)</label>
            <select id="cmp-dataset" value={dataset} onChange={(e) => { memory.comparison.dataset = e.target.value; setDataset(e.target.value); }}>
              {options.datasets.map((d) => <option key={d.id} value={d.id} disabled={!d.available}>{d.id + (d.available ? "" : " (unavailable)")}</option>)}
            </select>
          </div>
          <div className="field-fit">
            <button type="button" className="primary" disabled={Boolean(busy) || !engines.length} onClick={run}>Run comparison</button>
          </div>
        </div>
        <ul className="plain footnotes">
          {options.datasets.map((d) => <li key={d.id}><code>{d.id}</code>{": " + d.note + (d.available ? "" : " Unavailable on this instance.")}</li>)}
        </ul>
        <p className="status-line" role="status">{busy}</p>
      </section>
      {error ? <ErrorNotice error={error} title="Comparison action failed" /> : null}
      <section className="panel stack-tight" aria-labelledby="cmp-report-h">
        <div className="section-head">
          <h2 id="cmp-report-h">Comparison report</h2>
          {shown ? <span className="tag held">{shown.id === null ? "Recorded in the repository" : "Measured on this instance"}</span> : null}
        </div>
        {shown ? (
          <>
            <div className="form-row">
              <div className="field">
                <label htmlFor="cmp-report">Report shown</label>
                <select id="cmp-report" value={shown.id === null ? "recorded" : String(shown.id)} onChange={(e) => pick(e.target.value)}>
                  {list.length ? (
                    <optgroup label="Measured on this instance">
                      {list.map((r) => <option key={r.id} value={String(r.id)}>{"Report " + r.id + ", " + fmtTime(r.ts_utc) + ", " + r.dataset_name}</option>)}
                    </optgroup>
                  ) : null}
                  {recorded ? <optgroup label="Recorded in the repository"><option value="recorded">{"docs/results, " + fmtTime(recorded.generated_utc)}</option></optgroup> : null}
                </select>
              </div>
              <div className="field-fit actions">
                <button type="button" onClick={json}>Download JSON</button>
                <button type="button" disabled={shown.id === null || Boolean(busy)} onClick={markdown}>Download Markdown</button>
              </div>
            </div>
            {shown.id === null ? <p className="help">Measured when the file was committed, not on this instance. Its Markdown version is in docs/results.</p> : null}
            <Report key={shown.id === null ? "recorded" : shown.id} report={shown.report} />
          </>
        ) : <Empty title="No comparison report yet." body="Choose engines and run a comparison." />}
      </section>
    </>
  );
}

export function QualityGate({ stored }) {
  const [list, setList] = useState(stored);
  const [shown, setShown] = useState(null); // { id, result }
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);

  async function attempt(label, work) {
    setBusy(label);
    setError(null);
    try {
      await work();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy("");
    }
  }
  const run = () => attempt("Measuring the stored policy. This can take a while.", async () => {
    const result = await api("POST", "/admin/policy/gate", {});
    setShown({ id: result.id, result });
    const reports = await api("GET", "/admin/evaluation/reports");
    setList(reports.reports.filter((r) => r.kind === "gate"));
  });
  const show = (id) => attempt("Loading the report…", async () => {
    const row = await api("GET", "/admin/evaluation/reports/" + id);
    setShown({ id, result: row.report });
  });

  return (
    <section className="panel stack-tight" aria-labelledby="gate-h">
      <div className="section-head">
        <h2 id="gate-h">Quality gate on the stored policy</h2>
        <button type="button" className="primary" disabled={Boolean(busy)} onClick={run}>Run gate</button>
      </div>
      <p className="help">Measures the stored policy on synthetic data against eval/gates/regression.yaml. Passing means the limits in that file were met, nothing more. To test a draft or other limits, use Policy Studio.</p>
      <p className="status-line" role="status">{busy}</p>
      {error ? <ErrorNotice error={error} title="Gate not run" /> : null}
      {shown ? <><h3>{"Gate report " + shown.id + ", measured on this instance"}</h3><GateResult result={shown.result} /></> : null}
      <h3>Gate reports on this instance</h3>
      {list.length ? (
        <Table tight
          columns={[{ label: "Report", num: true }, { label: "Recorded (UTC)" }, { label: "Status" }, { label: "Dataset" }, { label: "" }]}
          rows={list.map((r) => [r.id, fmtTime(r.ts_utc),
            <span key="s" className={"badge " + (r.status === "pass" ? "allow" : r.status === "fail" ? "block" : "mask")}>{r.status}</span>,
            r.dataset_name + " (" + short(r.dataset_sha256) + ")",
            <button key="b" type="button" className="quiet" aria-label={"Show gate report " + r.id} onClick={() => show(r.id)}>Show</button>])} />
      ) : <Empty title="No gate has run on this instance." />}
    </section>
  );
}
