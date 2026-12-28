"""Live check: real local Ollama model behind the real gateway, with an independent egress relay.

Synthetic inputs only (reserved .test e-mails, fictional names, drama-range phone, test card value).
The relay records every request body that reaches Ollama; the driver compares those bytes with the gold values.
Keys are generated in memory and passed only through the child process environment; they are never printed.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

REPO = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OLLAMA = "http://127.0.0.1:11434"
RELAY_PORT = 11435
GATEWAY_PORT = 8201
MODEL = "qwen2.5:1.5b"
OUT.mkdir(parents=True, exist_ok=True)
egress_log: list[dict] = []
lock = threading.Lock()


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep output quiet
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", "0")))
        with lock:
            egress_log.append({"path": self.path, "body": body.decode("utf-8")})
        req = urllib.request.Request(
            OLLAMA + self.path, data=body, method="POST",
            headers={"content-type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as upstream:
                status, data = upstream.status, upstream.read()
        except Exception as exc:  # report, do not hide
            status, data = 599, json.dumps({"relay_error": type(exc).__name__}).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


relay = ThreadingHTTPServer(("127.0.0.1", RELAY_PORT), Relay)
threading.Thread(target=relay.serve_forever, daemon=True).start()

client_key, admin_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
env = dict(os.environ)
for var in list(env):
    if "PROXY" in var.upper():
        del env[var]  # the gateway must not depend on ambient proxies
env.update({
    "GDS_CLIENT_API_KEY": client_key,
    "GDS_ADMIN_API_KEY": admin_key,
    "GDS_PORT": str(GATEWAY_PORT),
    "GDS_BIND": "127.0.0.1",
    "GDS_DB_PATH": str(OUT / "gds-live.sqlite3"),
    "GDS_EXPORT_DIR": str(OUT / "exports"),
    "GDS_OLLAMA_BASE_URL": f"http://127.0.0.1:{RELAY_PORT}",
    "GDS_OLLAMA_MODEL": MODEL,
})
gateway = subprocess.Popen(
    [sys.executable, "-m", "gds"], cwd=REPO, env=env,
    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
)
base = f"http://127.0.0.1:{GATEWAY_PORT}"
for _ in range(60):
    try:
        if httpx.get(base + "/health", timeout=2).status_code == 200:
            break
    except httpx.HTTPError:
        time.sleep(0.5)
else:
    gateway.kill()
    raise SystemExit("gateway did not become healthy: " + gateway.stderr.read().decode()[-500:])

CARD = "4111 1111 1111 1111"  # published test card value
CASES = [
    {"id": "EN-01", "lang": "en", "text": "Customer Jane Roe (jane.roe@example.test, +44 7700 900123) asks about a late invoice. Summarise the request in one sentence.", "gold": ["jane.roe@example.test", "+44 7700 900123", "Jane Roe"], "expect": "forward"},
    {"id": "DE-01", "lang": "de", "text": "Kunde Hans Beispiel, E-Mail hans.beispiel@example.test, bitte um Rückruf wegen der Rechnung. Fasse das Anliegen in einem Satz zusammen.", "gold": ["hans.beispiel@example.test", "Hans Beispiel"], "expect": "forward"},
    {"id": "FR-01", "lang": "fr", "text": "Candidate Marie Exemple, courriel marie.exemple@example.test, demande un entretien. Résume la candidature en une phrase.", "gold": ["marie.exemple@example.test", "Marie Exemple"], "expect": "forward"},
    {"id": "BLOCK-01", "lang": "en", "text": f"Charge the test card {CARD} for the order. Confirm in one sentence.", "gold": [CARD], "expect": "block"},
    {"id": "BENIGN-01", "lang": "en", "text": "Explain in one sentence the difference between a credit card and a debit card.", "gold": [], "expect": "forward_unchanged"},
]
results = []
try:
    headers = {"Authorization": f"Bearer {client_key}"}
    for case in CASES:
        before = len(egress_log)
        started = time.perf_counter()
        response = httpx.post(
            base + "/v1/chat/completions", headers=headers, timeout=300,
            json={"model": "gds-ollama", "messages": [{"role": "user", "content": case["text"]}]},
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        new_egress = egress_log[before:]
        egress_text = "\n".join(e["body"] for e in new_egress)
        reply = ""
        if response.status_code == 200:
            reply = response.json()["choices"][0]["message"]["content"]
        leaked = [g for g in case["gold"] if g in egress_text]
        reply_leaked = [g for g in case["gold"] if g in reply]
        upstream_sent = len(new_egress)
        if case["expect"] == "block":
            outcome = "PASS" if response.status_code == 422 and upstream_sent == 0 else "FAIL"
        elif case["expect"] == "forward_unchanged":
            sent_content = json.loads(new_egress[0]["body"])["messages"][0]["content"] if new_egress else None
            outcome = "PASS" if response.status_code == 200 and sent_content == case["text"] else "FAIL"
        else:
            outcome = "PASS" if response.status_code == 200 and not leaked and upstream_sent == 1 else "FAIL"
        results.append({
            "case_id": case["id"],
            "language": case["lang"],
            "gateway_status": response.status_code,
            "gateway_error_code": None if response.status_code == 200 else response.json().get("error", {}).get("code"),
            "upstream_requests": upstream_sent,
            "gold_values": len(case["gold"]),
            "gold_values_in_egress": len(leaked),
            "egress_sha256": hashlib.sha256(egress_text.encode()).hexdigest(),
            # The exact request bodies the model received. Inputs are synthetic, so masked bodies may be published.
            "captured_request_bodies": [json.loads(e["body"]) for e in new_egress],
            "gold_values_in_reply": len(reply_leaked),
            "reply_text": reply,
            "elapsed_ms": elapsed_ms,
            "expected": case["expect"],
            "outcome": outcome,
        })
finally:
    gateway.terminate()
    gateway.wait(timeout=15)
    relay.shutdown()

evidence = {
    "model": MODEL,
    "model_digest": "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
    "captured_by": "independent relay between gateway and Ollama (127.0.0.1:11435 -> 11434)",
    "gateway_mode": "full (enforce), default policy",
    "inputs": "synthetic only: reserved .test e-mails, fictional names, drama-range phone, published test card value",
    "cases": results,
}
(OUT / "live-ollama-evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
for r in results:
    print(r["case_id"], r["gateway_status"], "upstream", r["upstream_requests"], "gold-in-egress", f"{r['gold_values_in_egress']}/{r['gold_values']}", "gold-in-reply", r["gold_values_in_reply"], r["outcome"], r["elapsed_ms"], "ms")
