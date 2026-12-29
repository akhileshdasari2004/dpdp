export function fmtTime(ts) {
  if (!ts) return "-";
  return String(ts).replace("T", " ").replace(/\+00:00$/, "").slice(0, 19) + " UTC";
}
export function fmt(value, digits) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "-";
  return Number(value).toFixed(digits === undefined ? 3 : digits);
}
export function fmtInt(value) {
  return value === null || value === undefined ? "-" : String(value);
}
// Audit fields arrive as lists in most rows but may be a single string; accept both.
export function listText(value) {
  if (Array.isArray(value)) return value.length ? value.join(", ") : "-";
  return value === null || value === undefined || value === "" ? "-" : String(value);
}
export function sumBy(items, fn) {
  return items.reduce((total, item) => total + (Number(fn(item)) || 0), 0);
}
export function short(hash) {
  return hash ? String(hash).slice(0, 12) : "-";
}
export function percentOf(part, total) {
  return total ? (Math.round((part / total) * 1000) / 10).toFixed(1) + "%" : "-";
}
export function clock(ms) {
  return new Date(ms).toISOString().slice(0, 16).replace("T", " ") + " UTC";
}
