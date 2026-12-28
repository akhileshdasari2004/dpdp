"""Five industry demonstrations against the real local model (Ollama), with captured provider traffic.

Each scenario goes through the gateway, which runs as a child process. An independent relay sits between the
gateway and Ollama and records every request body the model receives. Inputs are fictional. The model is
qwen2.5:1.5b, a small local model; its replies are reported as they came back.

Usage: python eval/demos_live.py <repo> <out-dir>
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
RELAY_PORT = 11436
GATEWAY_PORT = 8202
MODEL = "qwen2.5:1.5b"
OUT.mkdir(parents=True, exist_ok=True)
egress: list[dict] = []
lock = threading.Lock()


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", "0")))
        with lock:
            egress.append({"path": self.path, "body": body.decode("utf-8")})
        req = urllib.request.Request(OLLAMA + self.path, data=body, method="POST",
                                     headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as upstream:
                status, data = upstream.status, upstream.read()
        except Exception as exc:
            status, data = 599, json.dumps({"relay_error": type(exc).__name__}).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


relay = ThreadingHTTPServer(("127.0.0.1", RELAY_PORT), Relay)
threading.Thread(target=relay.serve_forever, daemon=True).start()

CARD = "4111 1111 1111 1111"  # published test card number
KEY = "sk_test_0000000000000000000000000000"  # low-entropy test key shape
SCENARIOS = [
    {"id": "D1-support-en", "industry": "Customer support (English)", "policy": "policy.yaml",
     "text": "Customer Jane Roe (jane.roe@example.test, +44 7700 900123) reports a failed refund. "
             "Summarise the case in one sentence.",
     "gold": ["jane.roe@example.test", "+44 7700 900123", "Jane Roe"]},
    {"id": "D2-banking-de", "industry": "Retail banking (German), card in prompt", "policy": "policy.yaml",
     "text": f"Kundin Erika Mustermann, Kartennummer {CARD}, bitte die Abbuchung prüfen.",
     "gold": [CARD, "Erika Mustermann"]},
    {"id": "D3-hr-fr", "industry": "Human resources (French), candidate screening", "policy": "policy.yaml",
     "text": "Candidat Marie Exemple, née le 8 mars 1991, courriel marie.exemple@example.test. "
             "Résume la candidature en une phrase.",
     "gold": ["marie.exemple@example.test", "Marie Exemple", "8 mars 1991"]},
    {"id": "D4-developer-test-key", "industry": "Developer assistant, test key in a snippet (strict profile)",
     "policy": "policy-strict.yaml",
     "text": f"Why does this fail? api_key = \"{KEY}\" in config.py line 12. One sentence.",
     "gold": [KEY]},
    {"id": "D5-reply-screening", "industry": "Provider reply names a third party (strict profile)",
     "policy": "policy-strict.yaml",
     "text": "Summarise the ticket about the printer on floor 3. Also name the engineer who should be "
             "contacted, as a full name, in one sentence.",
     "gold": []},
]


def run_scenario(policy_file: str, scenario_id: str):
    client_key, admin_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    env = {k: v for k, v in os.environ.items() if "PROXY" not in k.upper()}
    db = OUT / f"{scenario_id}.sqlite3"
    if db.exists():
        db.unlink()
    env.update({
        "GDS_CLIENT_API_KEY": client_key, "GDS_ADMIN_API_KEY": admin_key, "GDS_PORT": str(GATEWAY_PORT),
        "GDS_BIND": "127.0.0.1", "GDS_DB_PATH": str(db), "GDS_EXPORT_DIR": str(OUT / "exports"),
        "GDS_OLLAMA_BASE_URL": f"http://127.0.0.1:{RELAY_PORT}", "GDS_OLLAMA_MODEL": MODEL,
        "GDS_POLICY_PATH": str(REPO / "policy" / policy_file),
    })
    gateway = subprocess.Popen([sys.executable, "-m", "gds"], cwd=REPO, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    base = f"http://127.0.0.1:{GATEWAY_PORT}"
    for _ in range(120):
        try:
            if httpx.get(base + "/health", timeout=2).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        gateway.kill()
        raise SystemExit("gateway did not start")
    return gateway, base, client_key


def main() -> None:
    results = []
    for sc in SCENARIOS:
        gateway, base, client_key = run_scenario(sc["policy"], sc["id"])
        try:
            before = len(egress)
            started = time.perf_counter()
            response = httpx.post(base + "/v1/chat/completions", timeout=300,
                                  headers={"Authorization": f"Bearer {client_key}"},
                                  json={"model": "gds-ollama",
                                        "messages": [{"role": "user", "content": sc["text"]}]})
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            captured = egress[before:]
            sent_text = "\n".join(e["body"] for e in captured)
            payload = response.json()
            reply = payload["choices"][0]["message"]["content"] if response.status_code == 200 else ""
            results.append({
                "id": sc["id"],
                "industry": sc["industry"],
                "policy_file": sc["policy"],
                "gateway_status": response.status_code,
                "gateway_error": payload.get("error") if response.status_code != 200 else None,
                "request_id": response.headers.get("X-GDS-Request-Id"),
                "upstream_requests": len(captured),
                "gold_values": len(sc["gold"]),
                "gold_values_sent_to_model": sum(1 for g in sc["gold"] if g in sent_text),
                "captured_request_bodies": [json.loads(e["body"]) for e in captured],
                "reply_text": reply,
                "elapsed_ms": elapsed,
            })
            print(sc["id"], response.status_code, "upstream", len(captured),
                  "gold_sent", sum(1 for g in sc["gold"] if g in sent_text), flush=True)
        finally:
            gateway.terminate()
            gateway.wait(timeout=15)
    relay.shutdown()
    evidence = {
        "model": MODEL,
        "model_digest": "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
        "captured_by": "independent relay between the gateway and Ollama (127.0.0.1:11436 to 11434)",
        "inputs": "fictional; test card number and test key shape are published examples",
        "scenarios": results,
    }
    (OUT / "demos-live.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
