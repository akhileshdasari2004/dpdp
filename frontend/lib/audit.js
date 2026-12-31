import { sumBy } from "./format";

// The privacy routes analyse text and return a result. Nothing is forwarded to a provider.
export function isAnalysis(route) {
  const name = String(route || "");
  return name.startsWith("/v1/privacy/") || name.startsWith("/admin/playground/privacy");
}
export function decisionOf(row) {
  const counts = row.action_counts || {};
  return counts.block > 0 ? "block" : counts.mask > 0 ? "mask" : "allow";
}
export function outcomeOf(row) {
  if (row.error_code === "blocked_by_policy") return "blocked";
  if (row.status === 200) return isAnalysis(row.route) ? "analysed" : "answered";
  if (row.error_code === "unauthorised" || row.error_code === "forbidden" || row.status === 401 || row.status === 403) return "refused";
  return "other";
}
export const OUTCOMES = [
  { key: "answered", label: "Answered", badge: "allow" },
  { key: "analysed", label: "Analysed", badge: "" },
  { key: "blocked", label: "Blocked by policy", badge: "mask" },
  { key: "refused", label: "Refused key", badge: "" },
  { key: "other", label: "Other errors", badge: "block" },
];
export function detectionCount(row) {
  return sumBy(Object.values(row.entity_counts || {}), (n) => n);
}
