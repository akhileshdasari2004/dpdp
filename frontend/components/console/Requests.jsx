import { useEffect, useRef, useState } from "react";
import { api } from "../../lib/api";
import { OUTCOMES, detectionCount, isAnalysis, outcomeOf } from "../../lib/audit";
import { fmt, fmtInt, fmtTime, listText } from "../../lib/format";
import { memory } from "../../lib/memory";
import { Empty, KvList, OutcomeBadge, Table } from "./ui";

const PAGE_SIZE = 25;

export async function loadRequests() {
  const audit = await api("GET", "/admin/audit?limit=" + memory.requests.limit);
  return { rows: audit.rows || [] };
}

function matches(filters, row) {
  if (filters.outcome !== "all" && outcomeOf(row) !== filters.outcome) return false;
  if (filters.route !== "all" && row.route !== filters.route) return false;
  const needle = filters.search.trim().toLowerCase();
  return !needle || (String(row.request_id) + " " + (row.error_code || "")).toLowerCase().includes(needle);
}

function initialState(rows) {
  const saved = memory.requests;
  const selected = saved.keepSelection ? saved.selected : null;
  const filters = { outcome: saved.outcome, route: saved.route, search: saved.search };
  const at = rows.filter((r) => matches(filters, r)).findIndex((r) => r.request_id === selected);
  return { ...filters, selected, page: at >= 0 ? Math.floor(at / PAGE_SIZE) : saved.page };
}

function Tallies({ counts }) {
  const entries = Object.entries(counts || {}).filter(([, v]) => v);
  return entries.length ? <KvList pairs={entries.map(([key, v]) => [key, fmtInt(v)])} /> : <p className="help">None</p>;
}

function Detail({ row }) {
  if (!row) {
    return (
      <>
        <h2>Request metadata</h2>
        <p className="muted">Select a row to see its metadata. Use the up and down arrow keys to move between rows.</p>
      </>
    );
  }
  return (
    <>
      <div className="section-head"><h2>Request metadata</h2><OutcomeBadge row={row} /></div>
      {isAnalysis(row.route) ? <p className="help">A privacy API request. The text was analysed here and nothing was forwarded to a provider.</p> : null}
      <KvList pairs={[
        ["Request ID", <code key="r">{row.request_id}</code>],
        ["Time (UTC)", fmtTime(row.ts_utc)],
        ["Route", <code key="p">{row.route}</code>],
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
      ]} />
      <h3>Detections by type</h3>
      <Tallies counts={row.entity_counts} />
      <h3>Actions applied</h3>
      <Tallies counts={row.action_counts} />
      <p className="help">This row holds counts, codes, versions and timings. It cannot hold request text, detected values or provider replies.</p>
    </>
  );
}

export function Requests({ data, reload }) {
  const { rows } = data;
  const [state, setState] = useState(() => initialState(rows));
  const holder = useRef(null);
  const detail = useRef(null);
  const focusRow = useRef(false);
  const routes = Array.from(new Set(rows.map((r) => r.route).filter(Boolean))).sort();
  const route = routes.includes(state.route) ? state.route : "all";

  const visible = rows.filter((r) => matches(state, r));
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const page = Math.min(Math.max(0, state.page), pages - 1);
  const first = page * PAGE_SIZE;
  const shown = visible.slice(first, first + PAGE_SIZE);
  const selected = shown.some((r) => r.request_id === state.selected) ? state.selected : null;
  const tabStop = selected || (shown[0] && shown[0].request_id);

  useEffect(() => {
    Object.assign(memory.requests, { outcome: state.outcome, route: state.route, search: state.search, page, selected, keepSelection: false });
    if (focusRow.current) {
      focusRow.current = false;
      const row = holder.current && holder.current.querySelector('tr[data-selected="true"]');
      if (row) row.focus();
    }
  });

  const filter = (change) => setState((s) => ({ ...s, ...change, page: 0 }));
  const select = (id) => { focusRow.current = true; setState((s) => ({ ...s, page, selected: id })); };
  const step = (by) => () => setState((s) => ({ ...s, page: page + by, selected: null }));
  const outcomes = [{ key: "all", label: "All" }].concat(OUTCOMES);

  function rowProps(index) {
    const id = shown[index].request_id;
    return {
      "data-row": "true", "data-selected": String(id === selected), tabIndex: id === tabStop ? 0 : -1,
      "aria-label": "Request " + String(id).slice(0, 8),
      onClick: () => {
        select(id);
        // Below the two-column layout the detail sits under the list, so bring it into view.
        if (window.matchMedia("(max-width: 1279px)").matches) detail.current.scrollIntoView({ block: "nearest" });
      },
      onKeyDown: (event) => {
        const move = event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
        if (move && shown[index + move]) { event.preventDefault(); select(shown[index + move].request_id); }
        else if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(id); }
      },
    };
  }

  return (
    <div className="stack">
      <div className="toolbar">
        <div className="segmented" role="group" aria-label="Outcome">
          {outcomes.map((o) => (
            <button key={o.key} type="button" aria-pressed={state.outcome === o.key} onClick={() => filter({ outcome: o.key })}>
              {o.label + " "}<span className="count">{o.key === "all" ? rows.length : rows.filter((r) => outcomeOf(r) === o.key).length}</span>
            </button>
          ))}
        </div>
        <span className="spacer" />
        <input type="search" id="rq-search" aria-label="Search by request ID or error code" placeholder="Search ID or error code…" autoComplete="off" spellCheck={false}
          value={state.search} onInput={(e) => filter({ search: e.target.value })} />
        <select id="rq-route" aria-label="Route" value={route} onChange={(e) => filter({ route: e.target.value })}>
          <option value="all">All routes</option>
          {routes.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <select id="rq-limit" aria-label="Rows loaded" value={memory.requests.limit} onChange={(e) => { memory.requests.limit = Number(e.target.value); reload(); }}>
          {[50, 100, 200, 500].map((n) => <option key={n} value={n}>{"Latest " + n}</option>)}
        </select>
      </div>
      <div className="inspector">
        <div className="stack-tight">
          <div className="stack-tight" ref={holder}>
            {!rows.length ? <Empty title="No requests recorded yet." body="Send a request from the Privacy Playground or the /v1 API. Each one adds a metadata row here." />
              : !visible.length ? <Empty title="No requests match these filters." body="Clear the search or choose another outcome." />
                : <Table tight rowProps={rowProps}
                  columns={[{ label: "Time (UTC)", nowrap: true }, { label: "Request ID" }, { label: "Outcome" }, { label: "Route" }, { label: "Provider" },
                    { label: "Detections", num: true }, { label: "Latency ms", num: true }]}
                  rows={shown.map((row) => [
                    <span key="t"><span className="date">{fmtTime(row.ts_utc).slice(0, 11)}</span>{fmtTime(row.ts_utc).slice(11, 19)}</span>,
                    <code key="i">{String(row.request_id).slice(0, 8)}</code>, <OutcomeBadge key="o" row={row} />,
                    <code key="r">{row.route}</code>, row.provider || "-", String(detectionCount(row)), fmt(row.latency_ms, 1)])} />}
          </div>
          <div className="pager" hidden={pages < 2}>
            <button type="button" disabled={page === 0} onClick={step(-1)}>Newer</button>
            <span className="help">{"Page " + (page + 1) + " of " + pages}</span>
            <button type="button" disabled={page >= pages - 1} onClick={step(1)}>Older</button>
          </div>
          <p className="table-note" role="status">
            {(shown.length ? "Rows " + (first + 1) + " to " + (first + shown.length) + " of " + visible.length : "No rows") +
              (visible.length === rows.length ? " loaded" : " matching, from " + rows.length + " loaded") + ". The gateway returns the newest " + memory.requests.limit + " at most."}
          </p>
        </div>
        <aside className="panel detail" aria-label="Selected request" ref={detail}>
          <Detail row={visible.find((r) => r.request_id === selected) || null} />
        </aside>
      </div>
    </div>
  );
}
