// What the console remembers while the tab is open. Held in memory only; nothing here is written to storage.
export const memory = {
  flash: null, // { kind, title, body } shown once after a reload of the screen
  playground: { text: "", language: "", model: "gds-mock", mode: "gateway" },
  privacy: { operation: "redact", language: "auto", policy: "active", text: "" },
  comparison: { engines: null, dataset: "synthetic_compare_v1" },
  criteriaDraft: null, // unsaved gate criteria
  requests: { limit: 200, outcome: "all", route: "all", search: "", page: 0, selected: null, keepSelection: false },
  policyDraft: null, // unsaved YAML
  evidence: { start: "", end: "" },
};

if (typeof window !== "undefined") {
  window.addEventListener("beforeunload", (event) => {
    if (memory.policyDraft) event.preventDefault();
  });
}
