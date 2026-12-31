// Shared pieces. All server text is rendered as React text, which is escaped.
import { Fragment, useRef, useState } from "react";
import { KeyMissing } from "../../lib/api";
import { OUTCOMES, decisionOf, outcomeOf } from "../../lib/audit";

export function Notice({ kind, title, body }) {
  return (
    <div className={"notice " + (kind || "")} role={kind === "error" ? "alert" : "status"}>
      {title ? <strong>{title}</strong> : null}
      {body ? <span>{body}</span> : null}
    </div>
  );
}

// Titles name the action that failed; the default is for page loads.
export function ErrorNotice({ error, title }) {
  if (error instanceof KeyMissing) return <Notice kind="warn" title="Admin key needed" body={error.message} />;
  if (error.code === "unauthorised" || error.code === "forbidden") {
    return <Notice kind="warn" title="Admin key not accepted" body={error.message || "The admin key was not accepted."} />;
  }
  const body = (error.message || "Unknown error.") + (error.requestId ? " Request ID " + error.requestId + " is on the audit row." : "");
  return <Notice kind="error" title={title || "Could not load this page"} body={body} />;
}

export function Empty({ title, body }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {body ? <span>{body}</span> : null}
    </div>
  );
}

export function Badge({ action }) {
  const tone = ["allow", "mask", "block"].includes(action) ? action : "";
  return <span className={"badge " + tone}>{action || "-"}</span>;
}

// An analysed row shows the decision the policy reached. Its colour follows that decision.
export function OutcomeBadge({ row }) {
  const outcome = OUTCOMES.find((o) => o.key === outcomeOf(row));
  if (outcome.key === "analysed") {
    const decision = decisionOf(row);
    return <span className={"badge " + decision}>{outcome.label + ": " + decision}</span>;
  }
  return <span className={"badge " + outcome.badge}>{outcome.label}</span>;
}

const classes = (...names) => names.filter(Boolean).join(" ") || undefined;

export function Table({ caption, columns, rows, tight, rowProps }) {
  return (
    <div className="table-wrap">
      <table className={tight ? "table-tight" : undefined}>
        {caption ? <caption>{caption}</caption> : null}
        <thead>
          <tr>{columns.map((col, i) => <th key={i} scope="col" className={col.num ? "num" : undefined}>{col.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((cells, r) => (
            <tr key={r} {...(rowProps ? rowProps(r) : {})}>
              {cells.map((cell, i) => (
                <td key={i} className={classes(columns[i].num && "num", columns[i].nowrap && "nowrap")}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function KvList({ pairs }) {
  return (
    <dl className="kv">
      {pairs.map(([label, value]) => (
        <Fragment key={label}>
          <dt>{label}</dt>
          <dd>{value === undefined || value === null || value === "" ? "-" : value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

// Copies with the Clipboard API when the page is in a secure context. If that is refused, the text is selected
// so the operator can copy it by hand.
export function CopyButton({ label, text, target }) {
  const [caption, setCaption] = useState("Copy");
  const timer = useRef(null);
  async function copy() {
    let copied = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        copied = true;
      }
    } catch (error) {
      copied = false;
    }
    if (!copied && target && target.current) {
      const range = document.createRange();
      range.selectNodeContents(target.current);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
    }
    setCaption(copied ? "Copied" : "Selected: copy by hand");
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCaption("Copy"), 1800);
  }
  return <button type="button" className="ghost copy-btn" aria-label={"Copy " + label} onClick={copy}>{caption}</button>;
}

// A labelled block of output with its copy control.
export function Out({ label, what, text }) {
  const pre = useRef(null);
  return (
    <div>
      <div className="out-head"><p className="out-label">{label}</p><CopyButton label={what} text={text} target={pre} /></div>
      <pre className="out" tabIndex={0} ref={pre}>{text}</pre>
    </div>
  );
}
