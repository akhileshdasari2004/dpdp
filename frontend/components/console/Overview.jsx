import { api, requireKey } from "../../lib/api";
import { OUTCOMES, detectionCount, outcomeOf } from "../../lib/audit";
import { clock, fmt, fmtTime, percentOf, sumBy } from "../../lib/format";
import { Empty, KvList, OutcomeBadge, Table } from "./ui";

// Every figure below is computed from the audit rows, policy and evaluation endpoints that already exist.
// The chart buckets the loaded rows by their recorded time. Nothing is extrapolated or filled in.
export async function loadOverview() {
  requireKey();
  const [audit, policy, runs] = await Promise.all([
    api("GET", "/admin/audit?limit=200"),
    api("GET", "/admin/policy"),
    api("GET", "/admin/evaluation/runs"),
  ]);
  return { audit, policy, runs };
}

function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      <span className="stat-note">{note}</span>
    </div>
  );
}

function Meters({ entries }) {
  const max = Math.max(1, ...entries.map((e) => e[1]));
  return (
    <ul className="meters">
      {entries.map(([name, value]) => (
        <li key={name}>
          <code className="name" title={name}>{name}</code>
          <progress className="m" max={max} value={value} aria-hidden="true" />
          <span className="val">{value}</span>
        </li>
      ))}
    </ul>
  );
}

function RequestChart({ rows }) {
  const timed = rows.map((r) => ({ t: Date.parse(r.ts_utc), o: outcomeOf(r) })).filter((r) => Number.isFinite(r.t));
  if (!timed.length) return <Empty title="No requests recorded yet." body="Send a request from the Privacy Playground and it appears here." />;
  const first = Math.min(...timed.map((r) => r.t));
  const last = Math.max(...timed.map((r) => r.t));
  const COUNT = 32;
  const width = Math.max(60000, last - first + 1) / COUNT;
  const buckets = Array.from({ length: COUNT }, () => ({ answered: 0, blocked: 0, refused: 0, other: 0 }));
  timed.forEach((r) => { buckets[Math.min(COUNT - 1, Math.floor((r.t - first) / width))][r.o] += 1; });
  const peak = Math.max(1, ...buckets.map((b) => b.answered + b.blocked + b.refused + b.other));
  return (
    <div className="stack-tight gap-s">
      <svg className="chart" viewBox="0 0 320 100" preserveAspectRatio="none" role="img"
        aria-label={timed.length + " requests between " + clock(first) + " and " + clock(last) + ", at most " + peak + " in one interval."}>
        {[0.5, 25, 50, 75, 99.5].map((y) => <line key={y} className="grid" x1="0" x2="320" y1={y} y2={y} vectorEffect="non-scaling-stroke" />)}
        {buckets.map((b, i) => {
          const shown = OUTCOMES.filter((o) => b[o.key]);
          if (!shown.length) return null;
          let y = 100;
          return (
            <g key={i}>
              <title>{clock(first + i * width) + ": " + shown.map((o) => b[o.key] + " " + o.label.toLowerCase()).join(", ")}</title>
              {shown.map((o) => {
                const height = (b[o.key] / peak) * 96;
                y -= height;
                return <rect key={o.key} className={"c-" + o.key} x={i * 10 + 1.5} y={y} width="7" height={height} />;
              })}
            </g>
          );
        })}
      </svg>
      <div className="section-head metric-note">
        <span>{clock(first)}</span>
        <span className="peak">{"Bar height: 0 to " + peak + (peak === 1 ? " request" : " requests")}</span>
        <span>{clock(last)}</span>
      </div>
    </div>
  );
}

export function Overview({ data, health }) {
  const { audit, policy, runs } = data;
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

  return (
    <div className="stack">
      <div className="strip">
        <Stat label="Requests loaded" value={String(total)} note="Latest 200 audit rows at most" />
        <Stat label="Blocked by policy" value={String(counts.blocked)} note={total ? percentOf(counts.blocked, total) + " of loaded rows" : "No rows yet"} />
        <Stat label="Placeholders restored" value={String(restored)} note={unresolved ? unresolved + " not resolved" : "None left unresolved"} />
        <Stat label="Median latency" value={medianLatency === null ? "-" : fmt(medianLatency, 1) + " ms"} note="Answered requests only" />
      </div>
      <div className="cols-2 level">
        <section className="panel stack-tight" aria-labelledby="ov-chart-h">
          <div className="section-head">
            <h2 id="ov-chart-h">Requests over time</h2>
            <ul className="legend">
              {OUTCOMES.map((o) => (
                <li key={o.key}><span className={"sw " + o.key} aria-hidden="true" />{o.label + " "}<strong>{counts[o.key]}</strong></li>
              ))}
            </ul>
          </div>
          <RequestChart rows={rows} />
        </section>
        <section className="panel stack-tight" aria-labelledby="ov-sys-h">
          <h2 id="ov-sys-h">Runtime</h2>
          <KvList pairs={[
            ["Gateway", <span key="g" className="status-pill"><span className="dot ok" aria-hidden="true" /><span id="ov-health">{health ? health.label + " (from /health)" : "Checking /health…"}</span></span>],
            ["Active policy", "Version " + policy.version + ", " + policy.policy.mode + " mode, default " + policy.policy.default_action],
            ["Routes", "gds-mock (no model), gds-ollama (local)"],
            ["Provider probes", "Not run. Availability shows when a request is made."],
            ["Evaluation", latestRun ? "Run " + latestRun.id + " recorded" : (runs.dataset_available === false ? "No run. Development dataset withheld." : "No run recorded yet.")],
          ]} />
          <div className="actions">
            <a className="button primary" href="#/playground">Open Playground</a>
            <a className="button" href="#/policy">View policy</a>
          </div>
        </section>
      </div>
      <div className="cols-2">
        <section className="panel stack-tight" aria-labelledby="ov-recent-h">
          <div className="section-head"><h2 id="ov-recent-h">Recent requests</h2><a href="#/requests">Open Request Inspector</a></div>
          {recent.length ? (
            <Table tight
              columns={[{ label: "Time (UTC)", nowrap: true }, { label: "Route" }, { label: "Outcome" }, { label: "Detections", num: true }, { label: "Latency ms", num: true }]}
              rows={recent.map((r) => [fmtTime(r.ts_utc).replace(" UTC", ""), <code key="c">{r.route}</code>, <OutcomeBadge key="o" row={r} />, String(detectionCount(r)), fmt(r.latency_ms, 1)])} />
          ) : <Empty title="No requests recorded yet." body="Send a request from the Privacy Playground to see a row here." />}
        </section>
        <section className="panel stack-tight" aria-labelledby="ov-detect-h">
          <div className="section-head">
            <h2 id="ov-detect-h">Detections by type</h2>
            <span className="metric-note">{actionTotals.mask + " masked, " + actionTotals.block + " blocked, " + actionTotals.allow + " allowed"}</span>
          </div>
          {entityRows.length ? <Meters entries={entityRows} /> : <Empty title="No detections in the loaded rows." body="Counts appear after a request that contains personal data." />}
        </section>
      </div>
    </div>
  );
}
