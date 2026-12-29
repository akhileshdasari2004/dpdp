import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { api } from "../../lib/api";
import { fmt, fmtInt, fmtTime, short } from "../../lib/format";
import { memory } from "../../lib/memory";
import { ACTION_RANK, readPolicyText, sameMap, writeAction, writeScore } from "../../lib/policy";
import { Badge, Empty, ErrorNotice, KvList, Notice, Table } from "./ui";

export async function loadPolicy() {
  const [current, versions] = await Promise.all([api("GET", "/admin/policy"), api("GET", "/admin/policy/versions")]);
  return { current, versions };
}

// Commits on the native change event (blur or Enter), not on every keystroke.
function ScoreInput({ type, value, fallback, onCommit }) {
  const ref = useRef(null);
  const commit = useRef(onCommit);
  commit.current = onCommit;
  useEffect(() => {
    const node = ref.current;
    const listen = () => flushSync(() => commit.current(node.value.trim() === "" ? null : Math.min(1, Math.max(0, Number(node.value)))));
    node.addEventListener("change", listen);
    return () => node.removeEventListener("change", listen);
  }, []);
  useEffect(() => { ref.current.value = value === undefined ? "" : String(value); }, [value]);
  return <input ref={ref} type="number" min="0" max="1" step="0.05" className="score" data-focus={type + "-score"}
    aria-label={"Minimum score for " + type} placeholder={fmt(fallback, 2)} />;
}

function Rules({ policy, original, saved, trusted, text, onEdit }) {
  const model = trusted ? readPolicyText(text) : null;
  if (!model) {
    return {
      summary: <p className="change-summary" role="status" />,
      table: <Notice kind="warn" title="The form is not available for this YAML"
        body="Its structure is one the form cannot edit without guessing. Use the YAML tab; the gateway still validates every save." />,
    };
  }
  let changes = 0;
  let weaker = 0;
  const effective = (m, type) => (m.scores[type] !== undefined ? m.scores[type] : policy.min_score);
  const rows = Object.keys(model.entities).sort((a, b) => (ACTION_RANK[saved.entities[b]] || 0) - (ACTION_RANK[saved.entities[a]] || 0) || a.localeCompare(b)).map((type) => {
    const action = model.entities[type];
    const before = saved.entities[type];
    const actionChanged = before !== undefined && before !== action;
    const scoreChanged = effective(model, type) !== effective(saved, type);
    const isWeaker = (actionChanged && ACTION_RANK[action] < ACTION_RANK[before]) || effective(model, type) > effective(saved, type);
    if (actionChanged || scoreChanged) changes += 1;
    if (isWeaker) weaker += 1;
    const note = actionChanged ? "was " + before : scoreChanged ? "threshold was " + fmt(effective(saved, type), 2) : "";
    return (
      <div key={type} className={"rule" + (actionChanged || scoreChanged ? " changed" : "")}>
        <code>{type}</code>
        <span className={"rule-note" + (isWeaker ? " weaker" : "")}>{note ? note + (isWeaker ? ", weaker" : "") : ""}</span>
        <div className="segmented action-set" role="group" aria-label={"Action for " + type}>
          {["allow", "mask", "block"].map((option) => (
            <button key={option} type="button" data-action={option} data-focus={type + "-" + option} aria-pressed={option === action}
              onClick={() => onEdit(writeAction(model, type, option))}>{option}</button>
          ))}
        </div>
        <ScoreInput type={type} value={model.scores[type]} fallback={policy.min_score} onCommit={(n) => onEdit(writeScore(model, type, n))} />
      </div>
    );
  });
  const summary = changes ? changes + (changes === 1 ? " rule changed" : " rules changed") + (weaker ? ", " + weaker + " weakens protection" : "")
    : text !== original ? "YAML text changed. No rule in this table differs." : "";
  return {
    summary: <p className={"change-summary" + (weaker ? " weaker" : "")} role="status">{summary}</p>,
    table: (
      <>
        <div className="rule rule-head" aria-hidden="true"><span>Entity type</span><span /><span>Action</span><span>Minimum score</span></div>
        {rows}
      </>
    ),
  };
}

export function Policy({ data, reload }) {
  const { current, versions } = data;
  const policy = current.policy;
  const original = current.yaml;
  const [text, setText] = useState(() => (memory.policyDraft && memory.policyDraft.base === original ? memory.policyDraft.text : original));
  const [pane, setPane] = useState("Rules");
  const [message, setMessage] = useState(null); // { discarded } | { saving } | { error }
  const editor = useRef(null);

  // The form is offered only if this reading of the saved YAML matches the gateway's own parse of it.
  const saved = readPolicyText(original);
  const trusted = Boolean(saved) && sameMap(saved.entities, policy.entities || {}) && sameMap(saved.scores, policy.entity_min_scores || {})
    && (saved.defaultAction === null || saved.defaultAction === policy.default_action) && (saved.minScore === null || saved.minScore === policy.min_score);

  const changed = text !== original;
  const saving = Boolean(message && message.saving);
  function edit(next) {
    memory.policyDraft = next !== original ? { base: original, text: next } : null;
    setText(next);
  }
  function discard() {
    const discarded = text;
    edit(original);
    setMessage({ discarded });
  }
  async function save() {
    setMessage({ saving: true });
    try {
      const result = await api("PUT", "/admin/policy", { yaml: text });
      memory.policyDraft = null;
      memory.flash = { kind: "ok", title: "Saved as version " + result.version, body: "Requests from now on use this policy. Hash " + short(result.sha256) + "." };
      reload();
    } catch (error) {
      setMessage({ error });
    }
  }

  const rules = Rules({ policy, original, saved, trusted, text, onEdit: edit });
  const versionRows = (versions.versions || []).slice().reverse().map((v, index) => [
    fmtInt(v.version), fmtTime(v.created_utc), <code key="h">{short(v.sha256)}</code>,
    index === 0 ? <Badge key="c" action="current" /> : "",
  ]);

  return (
    <div className="policy-grid">
      <section className="panel stack-tight" aria-labelledby="pol-edit-h">
        <div className="section-head">
          <h2 id="pol-edit-h">{"Rules in version " + current.version}</h2>
          <div className="segmented" role="group" aria-label="Editor">
            {["Rules", "YAML"].map((name) => <button key={name} type="button" aria-pressed={pane === name} onClick={() => setPane(name)}>{name}</button>)}
          </div>
        </div>
        <div id="pol-pane-rules" hidden={pane !== "Rules"}>
          <div className="rules">{rules.table}</div>
          <p className="help">{"An empty score uses the policy default of " + fmt(policy.min_score, 2) + ". Changing a control edits that value in the YAML and leaves the rest of the file as written."}</p>
        </div>
        <div id="pol-pane-yaml" hidden={pane !== "YAML"}>
          <label htmlFor="pol-yaml" className="visually-hidden">Policy YAML</label>
          <textarea id="pol-yaml" ref={editor} className="mono-input" rows={31} spellCheck={false} autoComplete="off" aria-describedby="pol-dirty"
            value={text} onInput={(e) => edit(e.target.value)} />
        </div>
        <div className="save-bar">
          <div>
            <p id="pol-dirty" className="help" role="status">{changed ? "Unsaved changes. The gateway still uses version " + current.version + "." : "No unsaved changes."}</p>
            {rules.summary}
          </div>
          <div className="actions">
            <button type="button" disabled={!changed || saving} onClick={discard}>Discard changes</button>
            <button type="button" className="primary" disabled={!changed || saving} onClick={save}>Save as new version</button>
          </div>
        </div>
        <div role="status">
          {!message ? null : message.saving ? <p className="loading">Saving…</p>
            : message.error ? <ErrorNotice error={message.error} title="Policy not saved" />
              : (
                <div className="actions">
                  <span className="help">Changes discarded.</span>
                  <button type="button" onClick={() => { edit(message.discarded); setMessage(null); if (pane === "YAML") editor.current.focus(); }}>Undo</button>
                </div>
              )}
        </div>
      </section>
      <div className="stack">
        <section className="panel stack-tight">
          <h2>This version</h2>
          <KvList pairs={[
            ["Mode", policy.mode],
            ["Default action", policy.default_action],
            ["Default minimum score", fmt(policy.min_score, 2)],
            ["Saved (UTC)", fmtTime(current.created_utc)],
            ["SHA-256", <code key="h" title={current.sha256}>{short(current.sha256)}</code>],
          ]} />
          <p className="help">Enforce mode masks or blocks detected types. Monitor mode only records what would happen. Each save is validated by the gateway and creates a new version.</p>
        </section>
        <section className="panel stack-tight">
          <h2>Version history</h2>
          {versionRows.length
            ? <Table tight columns={[{ label: "Version", num: true }, { label: "Saved (UTC)" }, { label: "SHA-256" }, { label: "" }]} rows={versionRows} />
            : <Empty title="No versions saved." body="A version is created when a policy is saved." />}
        </section>
      </div>
    </div>
  );
}
