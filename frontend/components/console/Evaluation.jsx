import { useState } from "react";
import { api, MESSAGES } from "../../lib/api";
import { fmt, fmtInt, fmtTime } from "../../lib/format";
import { memory } from "../../lib/memory";
import { Comparison, QualityGate } from "./Comparison";
import { Empty, ErrorNotice, KvList, Notice, Table } from "./ui";

export async function loadEvaluation() {
  const [runs, options, reports] = await Promise.all([
    api("GET", "/admin/evaluation/runs"),
    api("GET", "/admin/evaluation/engines"),
    api("GET", "/admin/evaluation/reports"),
  ]);
  const comparisons = reports.reports.filter((r) => r.kind === "comparison");
  // The newest comparison measured here is shown first; the recorded one stands in until there is one.
  const initial = comparisons.length ? await api("GET", "/admin/evaluation/reports/" + comparisons[0].id)
    : reports.recorded ? { id: null, report: reports.recorded } : null;
  return { runs, options, comparisons, gates: reports.reports.filter((r) => r.kind === "gate"), recorded: reports.recorded, initial };
}

// These figures are copied from docs/holdout-v6-results.md, the stored record in this repository. They are shown
// as documented results, not as runs of this console. Profiles that this release does not offer are labelled.
const DOCUMENTED = [
  ["Standard (compatibility)", "0.533", "0.557", "0.545", "32.26%", "572 of 1,773", "11 of 120", "0 of 120", "held", "Offered"],
  ["Strict, default", "0.473", "0.557", "0.512", "23.24%", "412 of 1,773", "16 of 120", "0 of 120", "held", "Offered (default)"],
  ["ML, standard policy", "0.526", "0.644", "0.579", "22.67%", "402 of 1,773", "11 of 120", "0 of 120", "off", "Not offered here"],
  ["ML, strict policy (enhanced)", "0.475", "0.644", "0.547", "13.65%", "242 of 1,773", "16 of 120", "0 of 120", "off", "Not offered here"],
];

function DocumentedResults() {
  return (
    <section className="panel" aria-labelledby="doc-results-h">
      <div className="section-head">
        <h2 id="doc-results-h">Documented results: holdout v6</h2>
        <span className="tag held">Held out, synthetic</span>
      </div>
      <p className="help spaced">Whole-value leakage is the share of supported gold spans that the configuration does not cover. Denominator: 1,773 supported spans in 600 synthetic documents (200 each in German, English and French). Source: docs/holdout-v6-results.md.</p>
      <h3>Whole-value leakage on a 0 to 100% scale, lower is better</h3>
      <div className="bars-block">
        <figure className="rank">
          <ul>
            {DOCUMENTED.map((r) => {
              const offered = !r[0].startsWith("ML");
              return (
                <li key={r[0]} className={offered ? "" : "off"}>
                  <span className="name">{r[0]}<small>{offered ? "" : "Not offered in this release"}</small></span>
                  <progress className="bar" max="100" value={parseFloat(r[4])} aria-hidden="true" />
                  <span className="val"><strong>{r[4]}</strong><small>{r[5] + " missed"}</small></span>
                </li>
              );
            })}
          </ul>
          <div className="axis" aria-hidden="true">
            <span />
            <span className="ticks">{["0%", "25%", "50%", "75%", "100%"].map((t) => <i key={t}>{t}</i>)}</span>
            <span />
          </div>
          <figcaption className="help">Lower is better. One synthetic held-out sample, measured on the v4.0.0-rc.2 release candidate and not re-run since detection code changed; not an accuracy claim about other text.</figcaption>
        </figure>
      </div>
      <div>
        <Table tight
          columns={[{ label: "Configuration" }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true },
            { label: "Whole-value leakage", num: true }, { label: "Missed spans", num: true }, { label: "Clean texts flagged", num: true },
            { label: "Clean texts blocked", num: true }, { label: "Availability" }]}
          rows={DOCUMENTED.map((r) => [...r.slice(0, 8), <span key="a" className={"tag " + r[8]}>{r[9]}</span>])} />
      </div>
      <ul className="plain footnotes">
        <li>Development results on the synthetic_v1 set were used for tuning and are not independent. That dataset is withheld from this release.</li>
        <li>Holdout v6 is a diagnostic sample. It does not guarantee results on other text.</li>
        <li>The ML rows need the optional model and packages, which this release does not install. They are shown for the record only.</li>
      </ul>
    </section>
  );
}

const exactCells = (v) => [v.exact ? v.exact.gold : "-", v.exact ? fmt(v.exact.precision, 3) : "-", v.exact ? fmt(v.exact.recall, 3) : "-", v.exact ? fmt(v.exact.f1, 3) : "-"];

function Runs({ data, reload }) {
  const list = data.runs || [];
  const withheld = data.dataset_available === false;
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      const result = await api("POST", "/admin/evaluation/run");
      memory.flash = { kind: "ok", title: "Evaluation recorded as run " + result.run_id, body: "Dataset " + result.dataset_name + ", " + result.metrics.documents + " documents." };
      reload();
    } catch (caught) {
      setError(caught);
      setRunning(false);
    }
  }

  const button = (
    <button type="button" className="primary" disabled={withheld || running} aria-describedby={withheld ? "eval-unavailable" : undefined} onClick={run}>Run evaluation</button>
  );
  const runStatus = (
    <p className="status-line" role="status" id={withheld ? "eval-unavailable" : undefined}>
      {withheld ? "Run unavailable in this release: the dataset is withheld." : running ? "Running on the synthetic development dataset. This can take several seconds." : ""}
    </p>
  );
  const failure = error ? <ErrorNotice error={error} title="Evaluation not run" /> : null;

  if (!list.length && withheld) {
    return (
      <section className="panel stack-tight" aria-label="Runs in this instance">
        <h2>Runs in this instance</h2>
        <Notice kind="warn" title="No run is recorded, and none can be recorded here" body={MESSAGES.evaluation_dataset_withheld} />
        <div className="actions">{button}</div>
        {runStatus}
      </section>
    );
  }
  if (!list.length) {
    return (
      <div className="stack">
        <section className="panel"><div className="actions">{button}</div>{runStatus}</section>
        <div className="stack">
          {failure}
          <Empty title="No evaluation run yet." body="Run the evaluation to record the first result. It takes a few seconds on the synthetic dataset." />
        </div>
      </div>
    );
  }

  const latest = list[0];
  const m = latest.metrics;
  const exact = m.exact.micro;
  const lenient = m.lenient_iou_0_5.micro;
  const typeRows = Object.entries(m.per_type || {})
    .filter(([, v]) => v.exact && v.exact.gold > 0)
    .map(([type, v]) => [type, v.exact.gold, v.exact.predicted, fmt(v.exact.precision, 3), fmt(v.exact.recall, 3), fmt(v.exact.f1, 3)]);
  const langRows = Object.entries(m.per_language || {}).map(([lang, v]) => [lang, ...exactCells(v)]);
  const historyRows = list.map((r) => [fmtTime(r.ts_utc), r.dataset_name, fmtInt(r.policy_version), fmt(r.metrics.exact.micro.f1, 3)]);

  return (
    <div className="stack">
      {failure}
      <section className="panel">
        <div className="panel-head"><h2>Latest run</h2><div className="actions">{button}</div></div>
        {runStatus}
        <KvList pairs={[
          ["Run ID", fmtInt(latest.id)],
          ["Recorded (UTC)", fmtTime(latest.ts_utc)],
          ["Dataset", latest.dataset_name + " (synthetic, development)"],
          ["Dataset SHA-256", <code key="h">{latest.dataset_sha256}</code>],
          ["Policy version", fmtInt(latest.policy_version)],
          ["Seed", fmtInt(latest.seed)],
          ["Documents and gold spans", m.documents + " documents, " + m.gold_spans + " gold spans"],
        ]} />
      </section>
      <section className="panel">
        <h2>Accuracy and latency</h2>
        <table className="facts">
          <tbody>
            <tr><th scope="row">Exact precision / recall / F1</th><td>{fmt(exact.precision) + " / " + fmt(exact.recall) + " / " + fmt(exact.f1)}</td></tr>
            <tr><th scope="row">Lenient F1 (overlap at least 0.5)</th><td>{fmt(lenient.f1)}</td></tr>
            <tr><th scope="row">Detection latency p50 / p95 (ms)</th><td>{fmt(m.latency_ms.p50, 1) + " / " + fmt(m.latency_ms.p95, 1)}</td></tr>
          </tbody>
        </table>
        <p className="help">Latency covers detection only, excluding HTTP and provider time. The machine and conditions are in the stored environment record.</p>
      </section>
      <section className="panel">
        <h2>By entity type (exact match)</h2>
        {typeRows.length
          ? <Table tight columns={[{ label: "Type" }, { label: "Gold", num: true }, { label: "Predicted", num: true }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true }]} rows={typeRows} />
          : <Empty title="No entity types in this run." body="The dataset contained no gold spans for any type." />}
      </section>
      <section className="panel">
        <h2>By language (exact match)</h2>
        {langRows.length
          ? <Table tight columns={[{ label: "Language" }, { label: "Gold", num: true }, { label: "Precision", num: true }, { label: "Recall", num: true }, { label: "F1", num: true }]} rows={langRows} />
          : <Empty title="No per-language results." />}
      </section>
      <section className="panel">
        <h2>Run history</h2>
        <Table tight columns={[{ label: "Recorded (UTC)" }, { label: "Dataset" }, { label: "Policy", num: true }, { label: "Exact F1", num: true }]} rows={historyRows} />
      </section>
    </div>
  );
}

export function Evaluation({ data, reload }) {
  return (
    <div className="stack">
      <Comparison options={data.options} stored={data.comparisons} recorded={data.recorded} initial={data.initial} />
      <QualityGate stored={data.gates} />
      <DocumentedResults />
      <h2 className="group-head">Development set runs (synthetic_v1)</h2>
      <Runs data={data.runs} reload={reload} />
    </div>
  );
}
