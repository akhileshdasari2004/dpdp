// A quality gate result, shared by the Evaluation Lab and Policy Studio. An error is never shown as a pass.
import { short } from "../../lib/format";
import { Notice, Table } from "./ui";

const percent = (v) => (typeof v === "number" ? (v * 100).toFixed(2) + "%" : "-");
const HEADLINE = {
  pass: ["ok", "Gate passed"],
  fail: ["error", "Gate failed"],
  error: ["warn", "Gate could not be evaluated"],
};

export function GateResult({ result }) {
  const [kind, title] = HEADLINE[result.status] || HEADLINE.error;
  const checks = result.checks || [];
  const about = [
    result.engine ? result.engine.label : null,
    result.dataset ? "Dataset " + result.dataset.name + " (synthetic), SHA-256 " + short(result.dataset.sha256) : null,
  ].filter(Boolean).join(". ");
  const count = result.status === "error" ? result.reason
    : checks.length + (checks.length === 1 ? " check, " : " checks, ") + (result.failed || 0) + " failed.";
  return (
    <div className="stack-tight">
      <Notice kind={kind} title={title} body={count + (about ? " " + about + "." : "")} />
      {checks.length ? (
        <Table tight
          columns={[{ label: "Scope" }, { label: "Criterion" }, { label: "Measured", num: true }, { label: "Required", num: true }, { label: "Result" }]}
          rows={checks.map((c) => [c.scope, <code key="c">{c.criterion}</code>, percent(c.value),
            (c.criterion.startsWith("max_") ? "at most " : "at least ") + percent(c.limit),
            <span key="r" className={"badge " + (c.passed ? "allow" : "block")}>{c.passed ? "Pass" : "Fail"}</span>])} />
      ) : null}
    </div>
  );
}
