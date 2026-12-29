import { sumBy } from "./format";

export function outcomeOf(row) {
  if (row.error_code === "blocked_by_policy") return "blocked";
  if (row.status === 200) return "answered";
  if (row.error_code === "unauthorised" || row.error_code === "forbidden" || row.status === 401 || row.status === 403) return "refused";
  return "other";
}
export const OUTCOMES = [
  { key: "answered", label: "Answered", badge: "allow" },
  { key: "blocked", label: "Blocked by policy", badge: "mask" },
  { key: "refused", label: "Refused key", badge: "" },
  { key: "other", label: "Other errors", badge: "block" },
];
export function detectionCount(row) {
  return sumBy(Object.values(row.entity_counts || {}), (n) => n);
}
