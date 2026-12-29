// Demonstration page. Server text is written with textContent only (never innerHTML).
// The only input is a scenario ID from the predefined list; no free text is sent.
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };

  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }

  // Highlights come from the start and end offsets in the response. Overlapping spans are shown once.
  function annotate(target, text, entities) {
    clear(target);
    var cursor = 0;
    entities.slice().sort(function (a, b) { return a.start - b.start; }).forEach(function (e) {
      if (e.start < cursor || text.slice(e.start, e.end) !== e.value) return;
      target.appendChild(document.createTextNode(text.slice(cursor, e.start)));
      var span = el("span", "ent " + e.action, e.value);
      span.title = e.type + ", " + e.action;
      target.appendChild(span);
      cursor = e.end;
    });
    target.appendChild(document.createTextNode(text.slice(cursor)));
  }

  // Placeholders are shown as chips; the full token stays in the text, with its random suffix dimmed.
  function tokenised(target, text) {
    clear(target);
    var pattern = /<([A-Z_]+_\d+)(_[0-9a-f]+)>/g;
    var cursor = 0;
    var match;
    while ((match = pattern.exec(text)) !== null) {
      target.appendChild(document.createTextNode(text.slice(cursor, match.index)));
      var chip = el("span", "token", "<" + match[1]);
      chip.appendChild(el("span", "suffix", match[2]));
      chip.appendChild(document.createTextNode(">"));
      target.appendChild(chip);
      cursor = match.index + match[0].length;
    }
    target.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function stages(values) {
    var list = $("pipeline");
    clear(list);
    ["Detected", "Policy", "Provider", "Restored", "Audit"].forEach(function (name, i) {
      var item = el("li");
      item.setAttribute("data-state", values[i][1] || "done");
      item.appendChild(el("span", "stage", name));
      item.appendChild(el("span", "result", values[i][0]));
      list.appendChild(item);
    });
  }

  function setPre(id, text) { $(id).textContent = text || ""; }

  function showError(code) {
    var messages = {
      rate_limited: "Too many runs in a minute. Wait a moment and try again.",
      unknown_scenario: "That scenario is not available.",
      audit_unavailable: "The audit record could not be written, so the request was refused. Nothing was returned.",
      network_error: "The demonstration server did not respond. Check that it is running."
    };
    $("result-empty").hidden = false;
    $("result-empty").textContent = messages[code] || ("Request refused (" + code + ").");
    $("result").hidden = true;
  }

  function renderResult(data, blocked) {
    var entities = data.entities || [];
    var masked = entities.filter(function (e) { return e.action === "mask"; }).length;
    var original = data.original_text || "";
    $("result-empty").hidden = true;
    $("result").hidden = false;

    var outcome = $("outcome");
    clear(outcome);
    outcome.appendChild(el("strong", null, blocked ? "Blocked by policy" : (masked ? "Masked before forwarding" : "Forwarded unchanged")));
    outcome.appendChild(el("span", null, blocked
      ? "Nothing was forwarded to the provider."
      : (masked ? "The simulated provider received placeholders in place of the detected values." : "No personal data was detected, so the text was forwarded as written.")));
    outcome.className = "notice " + (blocked ? "error" : (masked ? "warn" : "ok"));

    annotate($("original"), original, entities);
    $("detected-badge").textContent = entities.length + (entities.length === 1 ? " value detected" : " values detected");
    var sent = $("sent-badge");
    sent.textContent = blocked ? "Blocked" : (masked ? masked + " masked" : "Unchanged");
    sent.className = "badge " + (blocked ? "block" : (masked ? "mask" : "allow"));
    if (blocked) {
      clear($("provider-input"));
      $("provider-input").appendChild(el("strong", null, "Nothing. The request stopped at the gateway."));
    } else {
      tokenised($("provider-input"), data.provider_input || "");
    }

    stages([
      [entities.length + (entities.length === 1 ? " value" : " values")],
      [blocked ? "Blocked" : (masked ? masked + " masked" : "Unchanged"), blocked ? "block" : "done"],
      blocked ? ["Not called", "block"] : ["Mock, no model"],
      [blocked ? "Nothing to restore" : (masked ? "For the caller" : "Not needed")],
      ["Metadata only"]
    ]);

    var body = $("entities");
    clear(body);
    entities.forEach(function (entity) {
      var row = document.createElement("tr");
      var type = el("td");
      type.appendChild(el("code", null, entity.type));
      row.appendChild(type);
      row.appendChild(el("td", null, entity.value));
      var action = el("td");
      action.appendChild(el("span", "badge " + entity.action, entity.action));
      row.appendChild(action);
      row.appendChild(el("td", "num", Number(entity.score).toFixed(2)));
      body.appendChild(row);
    });
    if (!entities.length) {
      var empty = document.createElement("tr");
      var td = el("td", null, "No personal data detected.");
      td.colSpan = 4;
      empty.appendChild(td);
      body.appendChild(empty);
    }
    setPre("provider-reply", blocked ? "No reply: the request was blocked." : data.provider_reply_with_placeholders);
    setPre("restored", blocked ? "No reply: the request was blocked." : data.restored_reply);
    $("request-id").textContent = data.request_id || "";
  }

  function run(id, button) {
    button.disabled = true;
    document.querySelectorAll("#scenario-list button").forEach(function (b) { b.setAttribute("aria-pressed", String(b === button)); });
    fetch("/demo/scenarios/" + encodeURIComponent(id) + "/run", { method: "POST" })
      .then(function (response) {
        return response.json().then(function (body) { return { ok: response.ok, body: body }; });
      })
      .then(function (out) {
        if (out.ok) { renderResult(out.body, false); }
        else {
          var err = out.body && out.body.error;
          if (err && err.code === "blocked_by_policy") {
            renderResult({ original_text: err.original_text, entities: err.entities, request_id: err.request_id }, true);
          } else {
            showError((err && err.code) || "request_failed");
          }
        }
        loadSummary();
        if (window.innerWidth < 1024) $("result-title").parentNode.scrollIntoView({ block: "start" });
      })
      .catch(function () { showError("network_error"); })
      .finally(function () { button.disabled = false; });
  }

  // The full gateway serves this page but not the /demo routes. Say so and point to the console instead.
  function showNotDemoServer() {
    var status = $("scenarios-status");
    status.textContent = "This server is not running the restricted demonstration, so there are no scenarios here. Start the gateway with GDS_DEMO_MODE=1, or ";
    var link = document.createElement("a");
    link.href = "index.html#/playground";
    link.textContent = "use the Privacy Playground";
    status.appendChild(link);
    status.appendChild(document.createTextNode("."));
    $("summary").textContent = "No demonstration activity on this server.";
  }

  function loadScenarios() {
    fetch("/demo/scenarios")
      .then(function (r) { return r.status === 404 ? null : r.json(); })
      .then(function (data) {
        if (data === null) { showNotDemoServer(); return; }
        var note = String(data.provider).replace(/^mock:\s*/, "");
        $("scenarios-status").textContent = note.charAt(0).toUpperCase() + note.slice(1) + ".";
        var list = $("scenario-list");
        clear(list);
        var languages = { EN: "English", DE: "German", FR: "French" };
        data.scenarios.forEach(function (s) {
          var li = document.createElement("li");
          var button = el("button");
          button.type = "button";
          button.setAttribute("aria-pressed", "false");
          button.title = s.summary;
          button.appendChild(el("span", "title", s.title));
          var meta = el("span", "meta");
          var kind = s.expected === "blocked" ? "block" : (s.expected === "masked" ? "mask" : "allow");
          meta.appendChild(el("span", "badge " + kind, s.expected === "unchanged" ? "allowed" : s.expected));
          meta.appendChild(document.createTextNode((languages[s.id.slice(0, 2)] || "") + " " + s.id));
          button.appendChild(meta);
          button.addEventListener("click", function () { run(s.id, button); });
          li.appendChild(button);
          list.appendChild(li);
        });
      })
      .catch(function () { $("scenarios-status").textContent = "Scenarios could not be loaded."; });
  }

  function loadSummary() {
    fetch("/demo/summary")
      .then(function (r) { return r.status === 404 ? null : r.json(); })
      .then(function (s) {
        if (s === null) return;
        var summary = $("summary");
        clear(summary);
        var tallies = el("span", "tallies");
        [["Runs", s.requests], ["Forwarded, masked or unchanged", s.forwarded_masked_or_unchanged],
          ["Blocked by policy", s.blocked_by_policy], ["Other", s.other]].forEach(function (pair) {
          var item = el("span", "tally");
          item.appendChild(el("span", "stat-label", pair[0]));
          item.appendChild(el("span", "stat-value", String(pair[1])));
          tallies.appendChild(item);
        });
        summary.appendChild(tallies);
        summary.appendChild(el("span", "help", s.note));
      })
      .catch(function () { $("summary").textContent = "Activity could not be loaded."; });
  }

  loadScenarios();
  loadSummary();
})();
