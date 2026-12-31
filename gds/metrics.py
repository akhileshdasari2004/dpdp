"""Operational metrics computed from the metadata-only audit table.

Labels come from fixed sets (route, status, error code, entity type, action), never from request text, so no
value, key or placeholder can reach a metric. Counts cover every audit row in the database, so they only grow
while the database is kept.
"""

from __future__ import annotations

from typing import Any

from gds.store import Store

# Upper bounds in seconds for the latency histogram.
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def summarise(store: Store) -> dict[str, Any]:
    """Aggregated view used by the console and by the text exposition below."""
    data = store.metric_aggregates(tuple(bound * 1000 for bound in LATENCY_BUCKETS))
    requests = sum(row["count"] for row in data["routes"])
    errors = sum(row["count"] for row in data["routes"] if row["status"] is not None and row["status"] >= 500)
    refused = sum(row["count"] for row in data["routes"] if row["status"] is not None and 400 <= row["status"] < 500)
    return {
        "requests_total": requests,
        "server_errors_total": errors,
        "client_refusals_total": refused,
        "server_error_rate": round(errors / requests, 4) if requests else None,
        "decisions": data["decisions"],
        "entities": data["entities"],
        "routes": data["routes"],
        "latency": {
            "count": data["latency_count"],
            "mean_ms": round(data["latency_sum_ms"] / data["latency_count"], 3) if data["latency_count"] else None,
            "p50_ms": data["p50_ms"],
            "p95_ms": data["p95_ms"],
            "buckets": [
                {"le_s": bound, "count": count} for bound, count in zip(LATENCY_BUCKETS, data["bucket_counts"])
            ],
            "sum_ms": data["latency_sum_ms"],
        },
        "note": "Computed from audit metadata. Counts and timings only; no request text.",
    }


def _label(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def render_prometheus(summary: dict[str, Any], policy_version: int) -> str:
    """Prometheus text exposition format 0.0.4, written by hand so that no dependency is added."""
    out: list[str] = []

    def metric(name: str, kind: str, help_text: str) -> None:
        out.append(f"# HELP {name} {help_text}")
        out.append(f"# TYPE {name} {kind}")

    metric("gds_requests_total", "counter", "Audited requests by route, HTTP status and error code.")
    for row in summary["routes"]:
        status = "pending" if row["status"] is None else row["status"]
        out.append(
            f'gds_requests_total{{route="{_label(row["route"])}",status="{status}",'
            f'error_code="{_label(row["error_code"] or "")}"}} {row["count"]}'
        )
    metric("gds_decisions_total", "counter", "Requests with a detection result, by strictest policy action.")
    for decision, count in sorted(summary["decisions"].items()):
        out.append(f'gds_decisions_total{{decision="{_label(decision)}"}} {count}')
    metric("gds_entities_detected_total", "counter", "Detected spans by entity type.")
    for entity, count in sorted(summary["entities"].items()):
        out.append(f'gds_entities_detected_total{{entity_type="{_label(entity)}"}} {count}')
    latency = summary["latency"]
    metric("gds_request_duration_seconds", "histogram", "Processing time of completed requests.")
    for bucket in latency["buckets"]:
        out.append(f'gds_request_duration_seconds_bucket{{le="{bucket["le_s"]}"}} {bucket["count"]}')
    out.append(f'gds_request_duration_seconds_bucket{{le="+Inf"}} {latency["count"]}')
    out.append(f"gds_request_duration_seconds_sum {latency['sum_ms'] / 1000:.6f}")
    out.append(f"gds_request_duration_seconds_count {latency['count']}")
    metric("gds_policy_version", "gauge", "Version of the stored policy the gateway enforces.")
    out.append(f"gds_policy_version {policy_version}")
    return "\n".join(out) + "\n"
