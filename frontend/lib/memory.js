// What the console remembers while the tab is open. Held in memory only; nothing here is written to storage.
export const memory = {
  flash: null, // { kind, title, body } shown once after a reload of the screen
  playground: { text: "", language: "", model: "gds-mock" },
  requests: { limit: 200, outcome: "all", route: "all", search: "", page: 0, selected: null, keepSelection: false },
  policyDraft: null, // unsaved YAML
  evidence: { start: "", end: "" },
};

if (typeof window !== "undefined") {
  window.addEventListener("beforeunload", (event) => {
    if (memory.policyDraft) event.preventDefault();
  });
}
