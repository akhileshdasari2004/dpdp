"""Bounded local load test: start-up, latency, throughput, memory, /health under load and one against two processes.

Run from the repository root with GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY set:
  python eval/perf_load.py --out docs/results/<name>.json
It starts its own servers on ports 8151 and 8152 with the rate limit raised, and stops them when it ends.
"""

import json, os, platform, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="gds-perf-"))
PY = sys.executable
sys.path.insert(0, str(REPO))
from gds.evalkit import fixture  # noqa: E402

texts = [d["text"] for d in fixture.build()]
long_text = " ".join(texts)[:5000]
huge_items = [{"id": str(i), "text": " ".join(texts)[:2000]} for i in range(50)]  # 100,000 characters
HEAD = {"Authorization": "Bearer " + os.environ["GDS_CLIENT_API_KEY"]}


def start(port: int) -> tuple[subprocess.Popen, float]:
    env = {**os.environ, "GDS_PORT": str(port), "GDS_DB_PATH": str(WORK / f"{port}.sqlite3"),
           "GDS_EXPORT_DIR": str(WORK / f"exports{port}"), "GDS_RATE_LIMIT_PER_MINUTE": "1000000",
           "PYTHONDONTWRITEBYTECODE": "1"}
    log = open(WORK / f"{port}.log", "w")
    began = time.perf_counter()
    proc = subprocess.Popen([PY, "-m", "gds"], cwd=REPO, env=env, stdout=log, stderr=log)
    while time.perf_counter() - began < 90:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/ready", timeout=2).status_code == 200:
                return proc, time.perf_counter() - began
        except httpx.HTTPError:
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("server did not become ready")


def ps(pid: int) -> tuple[float, float]:
    """(resident MB, accumulated CPU seconds) of one process."""
    rss, cpu = subprocess.run(["ps", "-o", "rss=,time=", "-p", str(pid)], capture_output=True, text=True).stdout.split()
    parts = [float(p) for p in cpu.replace("-", ":").split(":")]
    return round(int(rss) / 1024, 1), sum(v * 60 ** i for i, v in enumerate(reversed(parts)))


def pct(values, p):
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))], 1)


def load(ports, route, payload, count, concurrency, pid=None, limit_s=45):
    clients = [httpx.Client(base_url=f"http://127.0.0.1:{p}", headers=HEAD, timeout=30) for p in ports]

    def one(i):
        began = time.perf_counter()
        try:
            status = clients[i % len(clients)].post(f"/v1/privacy/{route}", json=payload(i)).status_code
        except httpx.HTTPError as exc:
            status = type(exc).__name__
        return status, (time.perf_counter() - began) * 1000

    cpu0 = ps(pid)[1] if pid else 0
    peak, began, out, pending, nxt = 0.0, time.perf_counter(), [], set(), 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        while nxt < count or pending:
            while nxt < count and len(pending) < concurrency and time.perf_counter() - began < limit_s:
                pending.add(pool.submit(one, nxt))
                nxt += 1
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            out.extend(f.result() for f in done)
            if pid and len(out) % 50 == 0:
                peak = max(peak, ps(pid)[0])
    wall = time.perf_counter() - began
    for c in clients:
        c.close()
    ok = [ms for s, ms in out if s == 200]
    row = {"concurrency": concurrency, "sent": len(out), "errors": len(out) - len(ok),
           "error_kinds": sorted({str(s) for s, _ in out if s != 200}),
           "rps": round(len(ok) / wall, 1), "p50_ms": pct(ok, 50), "p95_ms": pct(ok, 95),
           "p99_ms": pct(ok, 99) if len(ok) >= 500 else None, "max_ms": round(max(ok), 1)}
    if pid:
        rss, cpu1 = ps(pid)
        row["server_cpu_cores_used"] = round((cpu1 - cpu0) / wall, 2)
        row["server_rss_peak_mb"] = max(peak, rss)
    return row


def probe_health(port, pid):
    """Latency of /health while one 100,000-character batch is being processed."""
    idle = []
    for _ in range(20):
        t = time.perf_counter(); httpx.get(f"http://127.0.0.1:{port}/health", timeout=30); idle.append((time.perf_counter() - t) * 1000)
    with ThreadPoolExecutor(max_workers=1) as pool:
        began = time.perf_counter()
        job = pool.submit(lambda: httpx.post(f"http://127.0.0.1:{port}/v1/privacy/batch", headers=HEAD, timeout=60,
                                             json={"operation": "redact", "items": huge_items}).status_code)
        time.sleep(0.15)
        t = time.perf_counter(); httpx.get(f"http://127.0.0.1:{port}/health", timeout=60)
        during = (time.perf_counter() - t) * 1000
        status = job.result()
    return {"health_idle_p95_ms": pct(idle, 95), "health_during_large_batch_ms": round(during, 1),
            "large_batch_status": status, "large_batch_ms": round((time.perf_counter() - began) * 1000, 1)}


record = {"hardware": {"cpu": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip(),
                       "cpus": os.cpu_count(), "memory_gb": int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) // 2**30,
                       "platform": platform.platform(), "load_average_before": os.getloadavg()}}
procs = []
try:
    server, startup = start(8151); procs.append(server)
    record["startup_seconds"] = [round(startup, 2)]
    record["rss_idle_mb"] = ps(server.pid)[0]
    short = lambda i: {"text": texts[i % len(texts)]}
    load([8151], "redact", short, 20, 1)
    record["short_redact"] = [load([8151], "redact", short, 1000, c, server.pid) for c in (1, 5, 10, 20)]
    print(*record["short_redact"], sep="\n")
    record["redact_5000_chars"] = [load([8151], "redact", lambda i: {"text": long_text}, 100, c, server.pid) for c in (1, 5, 10, 20)]
    print(*record["redact_5000_chars"], sep="\n")
    batch = lambda i: {"operation": "check", "items": [{"id": str(n), "text": texts[(i + n) % len(texts)]} for n in range(20)]}
    record["batch_20_items"] = [load([8151], "batch", batch, 100, c, server.pid) for c in (1, 5, 10, 20)]
    print(*record["batch_20_items"], sep="\n")
    record["event_loop"] = probe_health(8151, server.pid)
    print(record["event_loop"])
    record["rss_after_load_mb"] = ps(server.pid)[0]
    server.send_signal(signal.SIGINT)
    began = time.perf_counter(); server.wait(timeout=20)
    record["shutdown_seconds"] = round(time.perf_counter() - began, 2); record["shutdown_exit_code"] = server.returncode
    procs.clear()
    one, s1 = start(8151); two, s2 = start(8152); procs += [one, two]
    record["startup_seconds"] += [round(s1, 2), round(s2, 2)]
    record["one_process_c10"] = load([8151], "redact", short, 1000, 10, one.pid)
    record["two_processes_c10"] = load([8151, 8152], "redact", short, 1000, 10)
    print("one:", record["one_process_c10"]["rps"], "two:", record["two_processes_c10"]["rps"])
finally:
    for p in procs:
        p.terminate(); p.wait(timeout=20)
out = Path(sys.argv[sys.argv.index("--out") + 1])
if out.exists():
    raise SystemExit(f"refusing to overwrite {out}")
out.write_text(json.dumps(record, indent=2) + "\n")
print({k: record[k] for k in ("startup_seconds", "rss_idle_mb", "rss_after_load_mb", "shutdown_seconds", "shutdown_exit_code")})
