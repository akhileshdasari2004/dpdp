"""In-process load test of the gateway with the mock provider (no network, no real model).

Runs POST /v1/chat/completions through httpx's ASGI transport at several concurrency levels, using a
fixed mixed-content prompt (one email, one IBAN, one benign sentence). Reports throughput, p50, p95, p99,
error counts and peak RSS. The ASGI transport runs in this process, so the numbers include the detector,
policy, audit write and masking, but not network or TCP overhead.

Usage: python eval/load_test.py <repo> <out.json> [requests_per_level]
"""

from __future__ import annotations

import asyncio
import json
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from gds.app import create_app  # noqa: E402
from gds.config import Settings  # noqa: E402
from gds.detection import Detector  # noqa: E402

CLIENT_KEY = "load-client-key-0123456789abcdef-load"
ADMIN_KEY = "load-admin-key-0123456789abcdef-loadx"
PROMPT = ("Please write to anna.schmidt@example.de about the account DE89 3704 0044 0532 0130 00. "
          "The weather is fine and the build is green.")
LEVELS = (1, 5, 10, 25)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(pct / 100 * len(ordered))) - 1))
    return ordered[index]


async def run_level(client: httpx.AsyncClient, concurrency: int, total: int) -> dict:
    sem = asyncio.Semaphore(concurrency)
    latencies: list[float] = []
    errors: dict[str, int] = {}
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": PROMPT}]}
    headers = {"Authorization": f"Bearer {CLIENT_KEY}"}

    async def one() -> None:
        async with sem:
            started = time.perf_counter()
            try:
                response = await client.post("/v1/chat/completions", json=body, headers=headers)
                elapsed = (time.perf_counter() - started) * 1000
                if response.status_code == 200:
                    latencies.append(elapsed)
                else:
                    key = f"http_{response.status_code}"
                    errors[key] = errors.get(key, 0) + 1
            except Exception as exc:  # noqa: BLE001 - count every failure class
                key = type(exc).__name__
                errors[key] = errors.get(key, 0) + 1

    wall = time.perf_counter()
    await asyncio.gather(*(one() for _ in range(total)))
    wall = time.perf_counter() - wall
    return {
        "concurrency": concurrency,
        "requests": total,
        "ok": len(latencies),
        "errors": errors,
        "throughput_rps": round(len(latencies) / wall, 2) if wall else None,
        "p50_ms": round(percentile(latencies, 50), 1) if latencies else None,
        "p95_ms": round(percentile(latencies, 95), 1) if latencies else None,
        "p99_ms": round(percentile(latencies, 99), 1) if latencies else None,
        "mean_ms": round(statistics.fmean(latencies), 1) if latencies else None,
    }


async def main(out: Path, total: int) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="gds-load-"))
    settings = Settings(client_api_key=CLIENT_KEY, admin_api_key=ADMIN_KEY, db_path=tmp / "gds.sqlite3",
                        policy_path=ROOT / "policy" / "policy.yaml", export_dir=tmp / "exports")
    detector = Detector()
    app = create_app(settings, detector=detector)
    transport = httpx.ASGITransport(app=app)
    results = []
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        await run_level(client, 2, 20)  # warm-up, not recorded
        for level in LEVELS:
            results.append(await run_level(client, level, total))
            print(level, results[-1]["throughput_rps"], results[-1]["p95_ms"], results[-1]["errors"], flush=True)
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)  # macOS reports bytes
    report = {"harness": "in-process ASGI transport, mock provider, no network",
              "prompt_sha": "fixed prompt, see eval/load_test.py", "requests_per_level": total,
              "peak_rss_mb": round(peak_rss_mb, 1), "levels": results}
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("peak_rss_mb", round(peak_rss_mb, 1))


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 300))
