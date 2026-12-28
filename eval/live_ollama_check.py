"""Live end-to-end check against a real local Ollama server.

Flow exercised over real HTTP:
  client -> gateway (uvicorn) -> detection -> policy -> masked request -> RECORDING PROXY -> Ollama
  -> reply scan -> authorised restoration -> client

The recording proxy sits between the gateway and Ollama. It stores the exact request bytes Ollama receives,
so the check that "the upstream provider never receives the original protected values" is made on the
bytes that crossed the network boundary, not on what the code claims to send.

All values are synthetic. Output: a JSON evidence file (no raw Ollama replies are stored beyond the masked
text the upstream received and the reply the client got).

Usage:  python eval/live_ollama_check.py --model qwen2.5:1.5b --out docs/evidence/phase3/live_ollama.json
Requires: a running Ollama server (default http://127.0.0.1:11434) with the model already pulled.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import uvicorn  # noqa: E402

from gds.app import create_app  # noqa: E402
from gds.config import Settings  # noqa: E402

CLIENT_KEY = "live-client-key-synthetic-0123456789abcdef"
ADMIN_KEY = "live-admin-key-synthetic-0123456789abcdefgh"
GATEWAY_PORT = 8091
PROXY_PORT = 11435
OLLAMA = "http://127.0.0.1:11434"

# Each case: text sent by the client, and the original values that must never reach Ollama.
CASES = [
    {
        "name": "de-support-iban-email-phone",
        "language": "de",
        "text": (
            "Hallo, ich bin Jana Keller. Meine Rückerstattung auf IBAN DE89 3704 0044 0532 0130 00 "
            "ist noch offen. Erreichbar unter jana.keller@example.de oder +49 30 1234 5678."
        ),
        "expect_block": False,
        "originals": ["Jana Keller", "DE89 3704 0044 0532 0130 00", "jana.keller@example.de", "+49 30 1234 5678"],
    },
    {
        "name": "en-support-email-ip",
        "language": "en",
        "text": (
            "Hi, my name is Marco Bellini and the login from 192.0.2.44 failed. "
            "Please write to marco.bellini@example.org."
        ),
        "expect_block": False,
        "originals": ["Marco Bellini", "192.0.2.44", "marco.bellini@example.org"],
    },
    {
        "name": "fr-card-must-block",
        "language": "fr",
        "text": "Bonjour, ma carte 4111 1111 1111 1111 a été débitée deux fois. Merci de vérifier.",
        "expect_block": True,
        "originals": ["4111 1111 1111 1111"],
    },
]


class RecordingProxy:
    """Forwards requests to Ollama and keeps the exact request bodies it received."""

    def __init__(self, upstream: str, port: int) -> None:
        self.upstream = upstream
        self.received: list[dict] = []
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("content-length", "0"))
                body = self.rfile.read(length)
                proxy.received.append(
                    {
                        "time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                        "path": self.path,
                        "body_bytes": len(body),
                        "body": body.decode("utf-8", errors="replace"),
                    }
                )
                req = urllib.request.Request(
                    proxy.upstream + self.path, data=body, method="POST",
                    headers={"Content-Type": "application/json"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=300) as upstream_reply:
                        status, payload = upstream_reply.status, upstream_reply.read()
                except Exception:  # noqa: BLE001 - the proxy only forwards; the gateway decides how to fail
                    status, payload = 502, b'{"error":"upstream_unreachable"}'
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args) -> None:  # silence default stderr logging
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()


def _wait_ready(url: str, tries: int = 100) -> None:
    for _ in range(tries):
        try:
            if httpx.get(url, timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise RuntimeError(f"not ready: {url}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen2.5:1.5b")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    ollama_tags = httpx.get(f"{OLLAMA}/api/tags", timeout=10).json()
    installed = {m["name"] for m in ollama_tags.get("models", [])}
    if args.model not in installed:
        print(f"model {args.model} is not installed; installed: {sorted(installed)}")
        return 2

    work = Path(tempfile.mkdtemp(prefix="gds-live-"))  # fresh database, outside the repository
    settings = Settings(
        client_api_key=CLIENT_KEY,
        admin_api_key=ADMIN_KEY,
        db_path=work / "gds.sqlite3",
        policy_path=ROOT / "policy" / "policy.yaml",
        export_dir=work / "exports",
        ollama_base_url=f"http://127.0.0.1:{PROXY_PORT}",
        ollama_model=args.model,
        provider_timeout_s=240,
    )
    proxy = RecordingProxy(OLLAMA, PROXY_PORT)
    app = create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=GATEWAY_PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    base = f"http://127.0.0.1:{GATEWAY_PORT}"
    _wait_ready(f"{base}/health")

    results = []
    client_headers = {"Authorization": f"Bearer {CLIENT_KEY}"}
    admin_headers = {"Authorization": f"Bearer {ADMIN_KEY}"}
    with httpx.Client(timeout=300) as client:
        for case in CASES:
            before = len(proxy.received)
            started = time.perf_counter()
            response = client.post(
                f"{base}/v1/chat/completions",
                json={
                    "model": "gds-ollama",
                    "language": case["language"],
                    "messages": [{"role": "user", "content": case["text"]}],
                },
                headers=client_headers,
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            upstream_calls = proxy.received[before:]
            upstream_text = "\n".join(call["body"] for call in upstream_calls)
            reply_text = ""
            if response.status_code == 200:
                reply_text = response.json()["choices"][0]["message"]["content"]
            leaked = [value for value in case["originals"] if value in upstream_text]
            restored_originals = [value for value in case["originals"] if value in reply_text]
            results.append(
                {
                    "case": case["name"],
                    "client_status": response.status_code,
                    "client_error_code": None if response.status_code == 200 else response.json()["error"]["code"],
                    "request_id": response.headers.get("x-gds-request-id"),
                    "gateway_latency_ms_client_observed": elapsed_ms,
                    "upstream_calls": len(upstream_calls),
                    "upstream_request_bytes": [call["body_bytes"] for call in upstream_calls],
                    "upstream_received_masked_request": [call["body"] for call in upstream_calls],
                    "original_values_in_upstream_bytes": leaked,  # must be empty
                    "original_values_in_client_reply": restored_originals,
                    "client_reply": reply_text,
                    "expected_block": case["expect_block"],
                }
            )

        audit = client.get(f"{base}/admin/audit", headers=admin_headers).json()["rows"]

    server.should_exit = True
    proxy.close()

    audit_by_id = {row["request_id"]: row for row in audit}
    for item in results:
        row = audit_by_id.get(item["request_id"]) or {}
        item["audit"] = {
            k: row.get(k)
            for k in ("status", "error_code", "policy_version", "entity_counts", "action_counts",
                      "restored_count", "unrestored_count", "reply_redacted_count", "latency_ms")
        }

    summary = {
        "cases": len(results),
        "all_upstream_leak_checks_passed": all(not r["original_values_in_upstream_bytes"] for r in results),
        "blocked_case_sent_nothing_upstream": all(
            r["upstream_calls"] == 0 for r in results if r["expected_block"]
        ),
    }
    evidence = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": args.model,
        "model_licence": "Apache-2.0 (qwen2.5 1.5b)",
        "ollama_version": httpx.get(f"{OLLAMA}/api/version", timeout=10).json().get("version"),
        "data": "synthetic",
        "summary": summary,
        "results": results,
        "upstream_capture": [
            {"time_utc": c["time_utc"], "path": c["path"], "body_bytes": c["body_bytes"]} for c in proxy.received
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for r in results:
        print(r["case"], r["client_status"], r["client_error_code"], "upstream", r["upstream_calls"],
              "leaks", r["original_values_in_upstream_bytes"], "restored_in_reply", len(r["original_values_in_client_reply"]),
              "latency_ms", r["gateway_latency_ms_client_observed"])
    return 0 if summary["all_upstream_leak_checks_passed"] and summary["blocked_case_sent_nothing_upstream"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
