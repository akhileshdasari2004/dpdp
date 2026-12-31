"""GDPR control-evidence export. Built only from allow-listed metadata. Never a certification.

Limitations are a fixed part of the template. They are not configurable.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from gds import __version__
from gds.config import Settings
from gds.gateway import utc_now
from gds.store import Store

CONTROL_MAP_PATH = Path(__file__).parent / "control_map.yaml"

LIMITATIONS = [
    "Detection is statistical. Personal data that is not detected is not masked, and the export cannot show what was missed.",
    "Metrics come from a synthetic dataset. They are not measurements on real traffic and must not be read as accuracy in production.",
    "Pseudonymised data remains personal data under the GDPR (Art. 4(5), Recital 26). Masking reduces exposure; it does not anonymise.",
    "The export shows engineering control activity. It does not establish a lawful basis, a processor contract, provider retention, or a completed DPIA.",
    "Audit metadata records counts and outcomes only. Retention, access to the database file, and encryption at rest are the operator's responsibility in this MVP.",
    "Provider locations and safeguards for international transfers are not verified by this software.",
    "Totals and latency include privacy API calls, which analyse text and forward nothing. Their mask and block actions are decisions returned to the caller, not data withheld from a provider. See the route counts.",
]

NOT_A_CERTIFICATION = (
    "This report is not a GDPR certification, not a legal opinion, and not a finding of compliance. "
    "It does not prove that processing is lawful or complete. It records technical control activity "
    "that a controller may use as input to its own assessment."
)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 2)


def _load_control_map() -> list[dict[str, Any]]:
    return yaml.safe_load(CONTROL_MAP_PATH.read_text(encoding="utf-8"))["controls"]


def build_evidence(store: Store, settings: Settings, start_utc: str, end_utc: str) -> dict[str, Any]:
    rows = store.query_audit(start_utc, end_utc, limit=1_000_000)
    statuses = Counter(str(r["status"]) if r["status"] is not None else "pending" for r in rows)
    routes = Counter(r["route"] for r in rows)
    error_codes = Counter(r["error_code"] for r in rows if r["error_code"])
    entity_totals: Counter[str] = Counter()
    action_totals: Counter[str] = Counter()
    for row in rows:
        entity_totals.update(row["entity_counts"] or {})
        action_totals.update(row["action_counts"] or {})
    ok_latencies = [r["latency_ms"] for r in rows if r["status"] == 200 and r["latency_ms"] is not None]
    restored = sum(r["restored_count"] or 0 for r in rows)
    unrestored = sum(r["unrestored_count"] or 0 for r in rows)
    policy_versions_used = sorted({r["policy_version"] for r in rows if r["policy_version"] is not None})
    all_versions = [v for v in store.list_policy_versions() if v["created_utc"] < end_utc]
    latest_run = store.list_eval_runs(limit=1)

    return {
        "report": {
            "title": "GDPR Shield control-evidence export",
            "generated_utc": utc_now(),
            "period_start_utc": start_utc,
            "period_end_utc": end_utc,
            "software_version": __version__,
            "statement": NOT_A_CERTIFICATION,
        },
        "scope_and_configuration": {
            "bind_host": settings.bind_host,
            "providers_enabled": ["mock", "ollama"],
            "ollama_host": _host_only(settings.ollama_base_url),
            "authentication": "static API keys from environment (client and admin)",
            "audit_content": "metadata only (counts, codes, versions, timings)",
            "policy_versions_in_period": policy_versions_used,
            "policy_versions_known": all_versions,
        },
        "control_activity": {
            "requests_recorded": len(rows),
            "status_counts": dict(statuses),
            "route_counts": dict(routes),
            "error_code_counts": dict(error_codes),
            "blocked_by_policy": error_codes.get("blocked_by_policy", 0),
            "unsupported_route_refusals": error_codes.get("unsupported_route", 0),
            "streaming_refusals": error_codes.get("streaming_not_supported", 0),
            "auth_failures": error_codes.get("unauthorised", 0) + error_codes.get("forbidden", 0),
            "entity_counts": dict(entity_totals),
            "action_counts": dict(action_totals),
            "placeholders_restored": restored,
            "placeholders_unrestored": unrestored,
            "latency_ms_p50_success": _percentile(ok_latencies, 50),
            "latency_ms_p95_success": _percentile(ok_latencies, 95),
        },
        "control_mapping": {
            "wording": "Each control is relevant to the articles listed. None is shown to satisfy them.",
            "controls": _load_control_map(),
        },
        "evaluation_reference": {
            "latest_run": (
                {
                    "run_id": latest_run[0]["id"],
                    "ts_utc": latest_run[0]["ts_utc"],
                    "dataset_name": latest_run[0]["dataset_name"],
                    "dataset_sha256": latest_run[0]["dataset_sha256"],
                    "policy_version": latest_run[0]["policy_version"],
                    "micro_f1_exact": latest_run[0]["metrics"]["exact"]["micro"]["f1"],
                    "micro_f1_lenient": latest_run[0]["metrics"]["lenient_iou_0_5"]["micro"]["f1"],
                    "data": "synthetic",
                }
                if latest_run
                else None
            ),
            "note": "Shown only if an evaluation run has been stored. Synthetic data only.",
        },
        "limitations": LIMITATIONS,
    }


def _host_only(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).hostname or "unknown"


def render_markdown(evidence: dict[str, Any]) -> str:
    rep = evidence["report"]
    cfg = evidence["scope_and_configuration"]
    act = evidence["control_activity"]
    lines = [
        f"# {rep['title']}",
        "",
        f"- Period: {rep['period_start_utc']} to {rep['period_end_utc']} (end exclusive)",
        f"- Generated: {rep['generated_utc']}",
        f"- Software version: {rep['software_version']}",
        "",
        f"> {rep['statement']}",
        "",
        "## 1. Scope and configuration",
        "",
        f"- Bind host: `{cfg['bind_host']}`",
        f"- Providers enabled: {', '.join(cfg['providers_enabled'])} (Ollama host: `{cfg['ollama_host']}`)",
        f"- Authentication: {cfg['authentication']}",
        f"- Audit content: {cfg['audit_content']}",
        f"- Policy versions used in period: {cfg['policy_versions_in_period'] or 'none'}",
        "",
        "## 2. Control activity",
        "",
        f"- Requests recorded: {act['requests_recorded']}",
        f"- Route counts: `{json.dumps(act['route_counts'], sort_keys=True)}`",
        f"- Blocked by policy: {act['blocked_by_policy']}",
        f"- Unsupported route refusals: {act['unsupported_route_refusals']}",
        f"- Streaming refusals: {act['streaming_refusals']}",
        f"- Authentication failures: {act['auth_failures']}",
        f"- Placeholders restored / unrestored: {act['placeholders_restored']} / {act['placeholders_unrestored']}",
        f"- Status counts: `{json.dumps(act['status_counts'], sort_keys=True)}`",
        f"- Entity counts: `{json.dumps(act['entity_counts'], sort_keys=True)}`",
        f"- Action counts: `{json.dumps(act['action_counts'], sort_keys=True)}`",
        "",
        "## 3. Control mapping",
        "",
        evidence["control_mapping"]["wording"],
        "",
        "| Control | Engineering control | GDPR provisions (relevant to) |",
        "|---|---|---|",
    ]
    for control in evidence["control_mapping"]["controls"]:
        refs = "; ".join(control["gdpr_refs"])
        lines.append(f"| {control['id']} | {control['title']} | {refs} |")
    evaluation = evidence["evaluation_reference"]
    lines += ["", "## 4. Evaluation reference", "", evaluation["note"], ""]
    if evaluation["latest_run"]:
        run = evaluation["latest_run"]
        lines += [
            f"- Run {run['run_id']} at {run['ts_utc']} on `{run['dataset_name']}` "
            f"(sha256 `{run['dataset_sha256']}`), policy version {run['policy_version']}",
            f"- Micro F1 exact: {run['micro_f1_exact']}; lenient (IoU >= 0.5): {run['micro_f1_lenient']}",
            "- Data: synthetic.",
        ]
    lines += ["", "## 5. Limitations", ""]
    lines += [f"- {item}" for item in evidence["limitations"]]
    lines += ["", "## 6. Not a certification", "", NOT_A_CERTIFICATION, ""]
    return "\n".join(lines)


def _write_private(path: Path, text: str) -> None:
    """Write a file readable only by its owner (0600). The mode is set explicitly, so an overwritten file is restricted too."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def save_evidence(
    export_dir: Path, start: date, end: date, evidence: dict[str, Any], markdown: str
) -> dict[str, str]:
    export_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    stem = f"evidence_{start.isoformat()}_{end.isoformat()}"
    json_path = export_dir / f"{stem}.json"
    md_path = export_dir / f"{stem}.md"
    try:
        _write_private(json_path, json.dumps(evidence, indent=2, sort_keys=True))
        _write_private(md_path, markdown)
    except OSError:
        # A failed write (for example a full disk) must not leave a half-written export pair behind.
        for partial in (json_path, md_path):
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return {"json": str(json_path), "markdown": str(md_path)}
