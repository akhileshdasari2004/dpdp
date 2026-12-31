"""Measure the standalone privacy API over HTTP against a running local server.

Usage (server already running, key in GDS_CLIENT_API_KEY):
  python eval/perf_privacy_api.py --url http://127.0.0.1:8080 --requests 300 --out docs/results/<name>.json

Raise GDS_RATE_LIMIT_PER_MINUTE on the server under test, or most requests are refused with 429. Texts come from
the synthetic comparison fixture. The result describes this machine and this workload only.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gds.evalkit import fixture  # noqa: E402
from gds.evaluation import _percentile  # noqa: E402


def hardware() -> dict[str, str]:
    info = {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version(),
            "logical_cpus": str(os.cpu_count())}
    for key, name in (("cpu", "machdep.cpu.brand_string"), ("memory_bytes", "hw.memsize")):
        try:
            info[key] = subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    return info


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--requests", type=int, default=300)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    docs = fixture.build()
    texts = [d["text"] for d in docs]
    long_text = " ".join(texts)[:5000]
    workloads = [
        ("redact, one short text", "redact", lambda i: {"text": texts[i % len(texts)]}, args.requests),
        ("redact, 5,000 characters", "redact", lambda i: {"text": long_text}, min(args.requests, 60)),
        ("batch check, 20 short texts", "batch",
         lambda i: {"operation": "check", "items": [{"id": str(n), "text": texts[(i + n) % len(texts)]}
                                                    for n in range(20)]}, min(args.requests, 60)),
    ]
    headers = {"Authorization": "Bearer " + os.environ["GDS_CLIENT_API_KEY"]}
    results = []
    with httpx.Client(base_url=args.url, headers=headers, timeout=60) as client:
        for name, route, payload, count in workloads:
            for concurrency in (1, 4):
                def one(i: int) -> tuple[int, float]:
                    started = time.perf_counter()
                    status = client.post(f"/v1/privacy/{route}", json=payload(i)).status_code
                    return status, (time.perf_counter() - started) * 1000

                for i in range(3):  # warm-up
                    one(i)
                started = time.perf_counter()
                with ThreadPoolExecutor(max_workers=concurrency) as pool:
                    outcomes = list(pool.map(one, range(count)))
                wall = time.perf_counter() - started
                ok = [ms for status, ms in outcomes if status == 200]
                results.append({
                    "workload": name, "concurrency": concurrency, "requests": count, "succeeded": len(ok),
                    "p50_ms": _percentile(ok, 50), "p95_ms": _percentile(ok, 95),
                    "requests_per_second": round(len(ok) / wall, 1),
                })
                print(results[-1])
    record = {"recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "hardware": hardware(),
              "server": "one process (python -m gds), loopback, client on the same machine", "results": results}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0 if all(r["succeeded"] == r["requests"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
