"""Validate every gateway route against a running container.

Run from the host against a container started with the documented image and an operator-provisioned model
directory. The client and admin keys are read from an env file (two lines: GDS_CLIENT_API_KEY, GDS_ADMIN_API_KEY);
they are never printed or written to the evidence file. The evidence records status codes and error codes only.

Usage:
    GDS_ROUTES_ENV=/path/to/routes.env python eval/container_routes_check.py \
        --base http://127.0.0.1:8080 --out docs/evidence/v4/container/routes.json [--demo]
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TEST_EMAIL = "anna@example.test"          # synthetic
TEST_CARD = "4111 1111 1111 1111"         # public test number (Luhn-valid); blocked by the default policy


def load_keys(path: Path) -> tuple[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    return values["GDS_CLIENT_API_KEY"], values["GDS_ADMIN_API_KEY"]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Report redirects as they are (for example the 307 from /ui/index.html in demo mode) instead of following them."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(_NoRedirect)

    def call(self, method: str, path: str, *, key: str | None = None, body: bytes | None = None,
             content_type: str = "application/json") -> tuple[int, str, bytes]:
        req = urllib.request.Request(self.base + path, method=method, data=body)
        if body is not None:
            req.add_header("Content-Type", content_type)
        if key:
            req.add_header("Authorization", f"Bearer {key}")
        try:
            with self.opener.open(req, timeout=60) as resp:  # noqa: S310 - local container only
                return resp.status, resp.headers.get("Content-Type", ""), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get("Content-Type", ""), exc.read()

    def raw(self, request_bytes: bytes) -> int:
        host, port = self.base.split("//", 1)[1].split(":")
        with socket.create_connection((host, int(port)), timeout=30) as sock:
            sock.sendall(request_bytes)
            data = b""
            while b"\r\n" not in data:
                chunk = sock.recv(1024)
                if not chunk:
                    break
                data += chunk
        status_line = data.split(b"\r\n", 1)[0].decode("latin-1")
        return int(status_line.split()[1])


def error_code(body: bytes) -> str | None:
    try:
        parsed = json.loads(body)
    except ValueError:
        return None
    err = parsed.get("error") if isinstance(parsed, dict) else None
    if isinstance(err, dict):
        return err.get("code")
    return parsed.get("detail", {}).get("code") if isinstance(parsed, dict) and isinstance(parsed.get("detail"), dict) else None


def run_main(c: Client, client_key: str, admin_key: str) -> list[dict]:
    rows: list[dict] = []

    def check(name: str, expected_status: int, status: int, body: bytes = b"", expected_code: str | None = None,
              extra_ok: bool = True) -> None:
        code = error_code(body) if body else None
        ok = status == expected_status and extra_ok and (expected_code is None or code == expected_code)
        rows.append({"name": name, "expected_status": expected_status, "status": status,
                     "expected_code": expected_code, "code": code, "pass": ok})

    chat = json.dumps({"model": "gds-mock", "messages": [{"role": "user", "content": f"Mail {TEST_EMAIL} please."}]}).encode()

    # health
    s, _, b = c.call("GET", "/health")
    check("GET /health without a key", 200, s, b, extra_ok=json.loads(b) == {"status": "ok"})

    # OpenAI-compatible surface
    s, _, b = c.call("GET", "/v1/models")
    check("GET /v1/models without a key", 401, s, b, "unauthorised")
    s, _, b = c.call("GET", "/v1/models", key=admin_key)
    check("GET /v1/models with the admin key", 403, s, b, "forbidden")
    s, _, b = c.call("GET", "/v1/models", key=client_key)
    ids = sorted(m["id"] for m in json.loads(b)["data"]) if s == 200 else []
    check("GET /v1/models with the client key", 200, s, b, extra_ok=ids == ["gds-mock", "gds-ollama"])

    s, _, b = c.call("POST", "/v1/chat/completions", body=chat)
    check("POST /v1/chat/completions without a key", 401, s, b, "unauthorised")
    s, _, b = c.call("POST", "/v1/chat/completions", key=admin_key, body=chat)
    check("POST /v1/chat/completions with the admin key", 403, s, b, "forbidden")
    stream = json.dumps({"model": "gds-mock", "stream": True, "messages": [{"role": "user", "content": "hi"}]}).encode()
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=stream)
    check("POST /v1/chat/completions with stream=true", 400, s, b, "streaming_not_supported")
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=chat)
    reply = json.loads(b) if s == 200 else {}
    check("POST /v1/chat/completions, email in text (mask, 200)", 200, s, b,
          extra_ok=isinstance(reply.get("choices"), list) and len(reply["choices"]) == 1)
    card = json.dumps({"model": "gds-mock", "messages": [{"role": "user", "content": f"Card {TEST_CARD}"}]}).encode()
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=card)
    check("POST /v1/chat/completions, card number (block, 422)", 422, s, b, None)
    s, _, b = c.call("POST", "/v1/embeddings", key=client_key, body=b"{}")
    check("POST /v1/embeddings is never forwarded", 404, s, b, "unsupported_route")
    s, _, b = c.call("POST", "/v1/responses", key=client_key, body=b"{}")
    check("POST /v1/responses is never forwarded", 404, s, b, "unsupported_route")

    # admin: policy
    s, _, b = c.call("GET", "/admin/policy")
    check("GET /admin/policy without a key", 401, s, b, "unauthorised")
    s, _, b = c.call("GET", "/admin/policy", key=client_key)
    check("GET /admin/policy with the client key", 403, s, b, "forbidden")
    s, _, policy_body = c.call("GET", "/admin/policy", key=admin_key)
    check("GET /admin/policy with the admin key", 200, s, policy_body, extra_ok="yaml" in json.loads(policy_body))
    s, _, b = c.call("GET", "/admin/policy/versions", key=admin_key)
    check("GET /admin/policy/versions", 200, s, b, extra_ok="versions" in json.loads(b))
    bad_yaml = json.dumps({"yaml": "entities: [unclosed"}).encode()
    s, _, b = c.call("PUT", "/admin/policy", key=admin_key, body=bad_yaml)
    check("PUT /admin/policy with invalid YAML", 422, s, b, "policy_invalid")
    current = json.loads(policy_body)["yaml"]
    s, _, b = c.call("PUT", "/admin/policy", key=admin_key, body=json.dumps({"yaml": current}).encode())
    check("PUT /admin/policy with the current policy (new version)", 200, s, b, extra_ok="sha256" in json.loads(b))

    # admin: playground
    analyze = json.dumps({"text": f"Mail {TEST_EMAIL}", "model": "gds-mock"}).encode()
    s, _, b = c.call("POST", "/admin/playground/analyze", body=analyze)
    check("POST /admin/playground/analyze without a key", 401, s, b, "unauthorised")
    s, _, b = c.call("POST", "/admin/playground/analyze", key=admin_key, body=analyze)
    check("POST /admin/playground/analyze with the admin key", 200, s, b)
    s, _, b = c.call("POST", "/admin/playground/run", key=admin_key, body=analyze)
    run = json.loads(b) if s == 200 else {}
    check("POST /admin/playground/run with the admin key", 200, s, b,
          extra_ok={"request_id", "provider_input", "provider_reply_with_placeholders", "restored_reply"} <= set(run))

    # admin: evaluation (dataset is withheld from the release)
    s, _, b = c.call("POST", "/admin/evaluation/run", key=admin_key, body=b"")
    check("POST /admin/evaluation/run (dataset withheld)", 409, s, b, "evaluation_dataset_withheld")
    s, _, b = c.call("GET", "/admin/evaluation/runs", key=admin_key)
    check("GET /admin/evaluation/runs", 200, s, b, extra_ok=json.loads(b).get("dataset_available") is False)

    # admin: evidence and audit
    bad_range = json.dumps({"start": "2026-02-01", "end": "2026-01-01"}).encode()
    s, _, b = c.call("POST", "/admin/evidence/export", key=admin_key, body=bad_range)
    check("POST /admin/evidence/export with end before start", 422, s, b, "invalid_range")
    good_range = json.dumps({"start": "2026-01-01", "end": "2026-12-31"}).encode()
    s, _, b = c.call("POST", "/admin/evidence/export", key=admin_key, body=good_range)
    check("POST /admin/evidence/export (writes to /app/data)", 200, s, b, extra_ok="files" in json.loads(b) if s == 200 else False)
    s, _, b = c.call("GET", "/admin/audit", key=admin_key)
    audit_text = b.decode("utf-8", "replace")
    check("GET /admin/audit", 200, s, b, extra_ok=TEST_EMAIL not in audit_text and TEST_CARD.replace(" ", "") not in audit_text)

    # static UI and method handling
    s, ctype, b = c.call("GET", "/ui/index.html")
    check("GET /ui/index.html (static UI)", 200, s, b, extra_ok="text/html" in ctype)
    s, _, b = c.call("DELETE", "/health")
    check("DELETE /health (method not allowed)", 405, s, b)
    s, _, b = c.call("GET", "/no-such-route")
    check("GET /no-such-route", 404, s, b)
    s, _, b = c.call("GET", "/demo/scenarios")
    check("GET /demo/scenarios with demo mode off", 404, s, b)

    # framing (raw requests)
    host_header = c.base.split("//", 1)[1]
    raw_chunked = (f"POST /v1/chat/completions HTTP/1.1\r\nHost: {host_header}\r\nAuthorization: Bearer {client_key}\r\n"
                   "Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n").encode()
    check("chunked request body is refused", 411, c.raw(raw_chunked))
    raw_dup = (f"POST /v1/chat/completions HTTP/1.1\r\nHost: {host_header}\r\nAuthorization: Bearer {client_key}\r\n"
               "Content-Type: application/json\r\nContent-Length: 2\r\nContent-Length: 2\r\n\r\n{}").encode()
    check("duplicate Content-Length is refused", 400, c.raw(raw_dup))
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=b"{}", content_type="text/plain")
    check("non-JSON content type is refused", 415, s, b)
    big = b"{" + b'"x":"' + b"a" * 2_000_000 + b'"}'
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=big)
    check("oversize body is refused", 413, s, b)

    # rate limit last (it consumes the client bucket)
    seen_429, sent = False, 0
    for _ in range(160):
        s, _, _ = c.call("GET", "/v1/models", key=client_key)
        sent += 1
        if s == 429:
            seen_429 = True
            break
    rows.append({"name": "rate limit applies to the client key", "expected_status": 429, "status": 429 if seen_429 else 200,
                 "expected_code": "rate_limited", "code": "rate_limited" if seen_429 else None, "pass": seen_429,
                 "requests_before_429": sent - 1})
    return rows


def run_demo(c: Client, client_key: str) -> list[dict]:
    rows: list[dict] = []

    def check(name: str, ok: bool, detail: str) -> None:
        rows.append({"name": name, "pass": ok, "detail": detail})

    s, _, b = c.call("GET", "/demo/scenarios")
    check("demo: GET /demo/scenarios is served", s == 200, f"status {s}")
    s, _, b = c.call("GET", "/demo/summary")
    check("demo: GET /demo/summary is served", s == 200, f"status {s}")
    s, _, b = c.call("GET", "/ui/demo.html")
    check("demo: GET /ui/demo.html is served", s == 200, f"status {s}")
    s, _, b = c.call("GET", "/admin/policy", key=client_key)
    check("demo: /admin/* is not reachable", s in (401, 403, 404), f"status {s}")
    s, _, b = c.call("POST", "/v1/chat/completions", key=client_key, body=b"{}")
    check("demo: /v1/chat/completions is not reachable", s in (401, 403, 404), f"status {s}")
    s, _, b = c.call("GET", "/ui/index.html")
    check("demo: the operator console is not served", s in (307, 404), f"status {s}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--out", required=True)
    ap.add_argument("--demo", action="store_true", help="run the demo-mode checks instead of the main checks")
    args = ap.parse_args()
    env_path = os.environ.get("GDS_ROUTES_ENV")
    if not env_path:
        print("set GDS_ROUTES_ENV to the env file", file=sys.stderr)
        return 2
    client_key, admin_key = load_keys(Path(env_path))
    c = Client(args.base)
    if args.demo:
        rows = run_demo(c, client_key)
        label = "demo"
    else:
        rows = run_main(c, client_key, admin_key)
        label = "main"
    passed = sum(1 for r in rows if r["pass"])
    out = {
        "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base": args.base,
        "mode": label,
        "passed": passed,
        "total": len(rows),
        "checks": rows,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        print(("PASS " if r["pass"] else "FAIL ") + r["name"] + ("" if "status" not in r else f"  [{r['status']}]"))
    print(f"{passed}/{len(rows)} checks passed ({label})")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
