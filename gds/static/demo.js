// Demonstration page. Server text is written with textContent only (never innerHTML).
// The only input is a scenario ID from the predefined list; no free text is sent.
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };

  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }

  function cell(text) {
    var td = document.createElement("td");
    td.textContent = text == null ? "" : String(text);
    return td;
  }

  function setPre(id, text) { $(id).textContent = text || ""; }

  function showError(code) {
    var messages = {
      rate_limited: "Too many runs in a minute. Wait a moment and try again.",
      unknown_scenario: "That scenario is not available.",
      blocked_by_policy: "Blocked by policy: nothing was forwarded to the provider.",
      audit_unavailable: "The audit record could not be written, so the request was refused. Nothing was returned."
    };
    $("result-empty").hidden = true;
    $("result").hidden = false;
    $("outcome").textContent = messages[code] || ("Request refused (" + code + ").");
    $("outcome").className = "notice error";
    clear($("entities"));
    setPre("original", "");
    setPre("provider-input", "");
    setPre("provider-reply", "");
    setPre("restored", "");
    $("request-id").textContent = "";
  }

  function renderResult(data) {
    $("result-empty").hidden = true;
    $("result").hidden = false;
    var blocked = data.provider_input === "";
    $("outcome").textContent = blocked
      ? "Blocked by policy."
      : "Forwarded to the simulated provider after masking.";
    $("outcome").className = "notice " + (blocked ? "warn" : "ok");
    setPre("original", data.original_text);
    var body = $("entities");
    clear(body);
    (data.entities || []).forEach(function (entity) {
      var row = document.createElement("tr");
      row.appendChild(cell(entity.type));
      row.appendChild(cell(entity.value));
      row.appendChild(cell(entity.action));
      row.appendChild(cell(entity.score));
      body.appendChild(row);
    });
    if (!(data.entities || []).length) {
      var empty = document.createElement("tr");
      var td = cell("No personal data detected. Forwarded unchanged.");
      td.colSpan = 4;
      empty.appendChild(td);
      body.appendChild(empty);
    }
    setPre("provider-input", blocked ? "(nothing forwarded)" : data.provider_input);
    setPre("provider-reply", data.provider_reply_with_placeholders || "(no reply: request blocked)");
    setPre("restored", data.restored_reply || "(no reply: request blocked)");
    $("request-id").textContent = data.request_id || "";
  }

  function run(id, button) {
    button.disabled = true;
    fetch("/demo/scenarios/" + encodeURIComponent(id) + "/run", { method: "POST" })
      .then(function (response) {
        return response.json().then(function (body) { return { ok: response.ok, body: body }; });
      })
      .then(function (out) {
        if (out.ok) { renderResult(out.body); }
        else {
          var code = out.body && out.body.error && out.body.error.code;
          if (code === "blocked_by_policy") {
            var err = out.body.error;
            renderResult({
              original_text: err.original_text, entities: err.entities || [],
              provider_input: "", request_id: err.request_id
            });
            $("outcome").textContent = "Blocked by policy: nothing was forwarded to the provider.";
          } else {
            showError(code || "request_failed");
          }
        }
        loadSummary();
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
        $("scenarios-status").textContent = data.provider + ". Choose a scenario:";
        var list = $("scenario-list");
        clear(list);
        data.scenarios.forEach(function (s) {
          var li = document.createElement("li");
          var button = document.createElement("button");
          button.type = "button";
          button.className = "btn";
          button.setAttribute("aria-label", s.id + ": " + s.title + " (expected: " + s.expected + ")");
          button.textContent = s.id + "  " + s.title;
          button.addEventListener("click", function () { run(s.id, button); });
          var note = document.createElement("p");
          note.className = "small muted";
          note.textContent = s.summary + " Expected: " + s.expected + ".";
          li.appendChild(button);
          li.appendChild(note);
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
        $("summary").textContent = "Runs: " + s.requests + ". Forwarded after masking or unchanged: "
          + s.forwarded_masked_or_unchanged + ". Blocked by policy: " + s.blocked_by_policy + ". Other: "
          + s.other + ". " + s.note;
      })
      .catch(function () { $("summary").textContent = "Activity could not be loaded."; });
  }

  loadScenarios();
  loadSummary();
})();
