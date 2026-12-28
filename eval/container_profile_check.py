"""Check which detection profile a running gateway container is enforcing.

Stdlib only. Reads the client and admin keys from the env file named by --env-file, and never prints them.
It writes status codes, error codes and the active policy hash to --out. It never writes a response body.

Probes use synthetic values only (a public test card number, a low-entropy test key, a reserved example address).

Usage (from the repository root, with the container published on 127.0.0.1):
  python eval/container_profile_check.py --base http://127.0.0.1:18080 --env-file <keys.env> \
      --policy-file policy/policy-strict.yaml --expect-key-blocked yes --out <file.json>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from container_routes_check import Client, load_keys  # noqa: E402

CARD = "Kartennummer 4111 1111 1111 1111."
LOW_ENTROPY_KEY = 'config api_key = "sk_test_0000000000000000000000000000"'
EMAIL = "Mail anna@example.test please."


def chat(client: Client, client_key: str, text: str) -> tuple[int, str | None]:
    body = json.dumps({"model": "gds-mock", "messages": [{"role": "user", "content": text}]}).encode("utf-8")
    status, _, raw = client.call("POST", "/v1/chat/completions", key=client_key, body=body)
    code = None
    try:
        code = json.loads(raw).get("error", {}).get("code")
    except (ValueError, AttributeError):
        pass
    return status, code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--env-file", type=Path, required=True)
    ap.add_argument("--policy-file", type=Path, required=True, help="the policy file the container should be enforcing")
    ap.add_argument("--expect-key-blocked", choices=["yes", "no"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    client_key, admin_key = load_keys(args.env_file)
    client = Client(args.base)
    rows: list[dict] = []

    status, _, raw = client.call("GET", "/admin/policy", key=admin_key)
    active_sha = None
    try:
        active_sha = json.loads(raw)["sha256"]
    except (ValueError, KeyError):
        pass
    expected_sha = hashlib.sha256(args.policy_file.read_bytes()).hexdigest()
    rows.append({"check": "active policy is the expected profile file", "status": status,
                 "pass": active_sha == expected_sha, "expected_policy": args.policy_file.name})

    card_status, card_code = chat(client, client_key, CARD)
    rows.append({"check": "card number is blocked", "status": card_status, "error_code": card_code,
                 "pass": card_status == 422 and card_code == "blocked_by_policy"})

    key_status, key_code = chat(client, client_key, LOW_ENTROPY_KEY)
    key_blocked = key_status == 422 and key_code == "blocked_by_policy"
    want_blocked = args.expect_key_blocked == "yes"
    rows.append({"check": "low-entropy test key is blocked" if want_blocked else "low-entropy test key is forwarded",
                 "status": key_status, "error_code": key_code,
                 "pass": key_blocked if want_blocked else (key_status == 200)})

    mail_status, mail_code = chat(client, client_key, EMAIL)
    rows.append({"check": "example e-mail is masked, not blocked", "status": mail_status, "error_code": mail_code,
                 "pass": mail_status == 200})

    summary = {"base": args.base, "policy_file": args.policy_file.name, "active_policy_sha256": active_sha,
               "expected_policy_sha256": expected_sha, "all_pass": all(r["pass"] for r in rows), "checks": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        print(("PASS" if r["pass"] else "FAIL"), r["check"], r["status"], r.get("error_code") or "")
    return 0 if summary["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
