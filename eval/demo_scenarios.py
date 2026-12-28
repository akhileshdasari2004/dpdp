"""Run the local demonstration scenarios against a running gateway (synthetic data only).

Each scenario has an expectation. The script reports PASS or FAIL for each one and writes the full results to a JSON
file outside the repository. Keys come from the environment and are never printed.

Usage (gateway already running on loopback, keys exported in the environment):
    python eval/demo_scenarios.py --out ./demo_results.json

All names, e-mail addresses and numbers are invented, or are public test values:
- IBAN DE89 3704 0044 0532 0130 00 and card 4111 1111 1111 1111 are published examples.
- The SIRET 123 456 782 00002 is checksum-valid and visibly sequential; it is not an organisation's number.
- The API-key-like value is an obvious placeholder, not a credential.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import httpx

SCENARIOS = [
    {
        "id": "EN-01", "lang": "en", "kind": "masking", "title": "Support message with name, e-mail and phone",
        "text": "Hi, my name is Marco Bellini and I need help with my order. Reach me at marco.bellini@example.org or +44 20 7946 0958.",
        "model": "gds-mock", "must_mask": ["Marco Bellini", "marco.bellini@example.org", "+44 20 7946 0958"],
    },
    {
        "id": "DE-01", "lang": "de", "kind": "masking", "title": "Refund request with IBAN, date of birth and e-mail",
        "text": "Hallo, ich bin Anna Schmidt, geboren am 14.02.1989. Bitte erstatten Sie auf IBAN DE89 3704 0044 0532 0130 00 "
                "und antworten Sie an anna.schmidt@example.de.",
        "model": "gds-mock", "must_mask": ["Anna Schmidt", "DE89 3704 0044 0532 0130 00", "anna.schmidt@example.de", "14.02.1989"],
    },
    {
        "id": "FR-01", "lang": "fr", "kind": "masking", "title": "Account message; SIRET is a business identifier and is kept",
        "text": "Bonjour, je suis Julien Maréchal, né le 12/03/1984. Entreprise SIRET 123 456 782 00002, "
                "joignable au 06 12 34 56 78 ou julien.marechal@example.fr.",
        "model": "gds-mock", "must_mask": ["Julien Maréchal", "12/03/1984", "06 12 34 56 78", "julien.marechal@example.fr"],
        "must_keep": ["123 456 782 00002"],
    },
    {
        "id": "EN-02", "lang": "en", "kind": "live_model", "title": "Real local model (Ollama) sees masked text only",
        "text": "Customer Marco Bellini (marco.bellini@example.org) reports that a login from 192.0.2.44 failed twice. Summarise in one sentence.",
        "model": "gds-ollama", "must_mask": ["Marco Bellini", "marco.bellini@example.org", "192.0.2.44"],
    },
    {
        "id": "EN-03", "lang": "en", "kind": "blocked", "title": "Payment card number is blocked before any provider call",
        "text": "Please charge card 4111 1111 1111 1111 for the renewal.", "model": "gds-mock",
        "expect_code": "blocked_by_policy", "expect_entity": "CREDIT_CARD",
    },
    {
        "id": "DE-02", "lang": "de", "kind": "blocked", "title": "API key in a support message is blocked",
        "text": "Der Zugang funktioniert nicht, mein Schlüssel ist sk_live_EXAMPLENOTAREALKEY01 bitte prüfen.",
        "model": "gds-mock", "expect_code": "blocked_by_policy", "expect_entity": "API_KEY_LIKE",
    },
    {
        "id": "FR-02", "lang": "fr", "kind": "blocked", "title": "Card number in French text is blocked",
        "text": "Bonjour, ma carte 4111 1111 1111 1111 a été débitée deux fois. Merci de vérifier.", "model": "gds-mock",
        "expect_code": "blocked_by_policy", "expect_entity": "CREDIT_CARD",
    },
    {
        "id": "POL-01", "lang": "fr", "kind": "policy_decision", "title": "Policy decision for a mixed French text (no provider call)",
        "text": "Entreprise SIRET 123 456 782 00002, contact Julien Maréchal, carte 4111 1111 1111 1111.",
        "expect_actions": {"FR_SIRET": "allow", "PERSON": "mask", "CREDIT_CARD": "block"},
    },
]


def _check_loopback(base: str) -> None:
    host = urlparse(base).hostname or ""
    if host != "localhost" and not ipaddress.ip_address(host).is_loopback:
        sys.exit("refusing: base URL is not a loopback address")


def _judge_masking(scenario: dict, provider_input: str) -> tuple[bool, str]:
    leaked = [v for v in scenario.get("must_mask", []) if v in provider_input]
    kept_ok = all(v in provider_input for v in scenario.get("must_keep", []))
    placeholders = "<" in provider_input and ">" in provider_input
    ok = not leaked and kept_ok and placeholders
    return ok, f"leaked={leaked} kept_ok={kept_ok} placeholders={placeholders}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=os.environ.get("GDS_BASE_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    _check_loopback(args.base)
    client_key = os.environ["GDS_CLIENT_API_KEY"]
    admin_key = os.environ["GDS_ADMIN_API_KEY"]
    client_h = {"Authorization": f"Bearer {client_key}"}
    admin_h = {"Authorization": f"Bearer {admin_key}"}
    results: list[dict] = []
    failures = 0

    with httpx.Client(base_url=args.base, timeout=180) as http:
        for s in SCENARIOS:
            record: dict = {"id": s["id"], "lang": s["lang"], "kind": s["kind"], "title": s["title"]}
            if s["kind"] in ("masking", "live_model"):
                r = http.post("/admin/playground/run", headers=admin_h, json={"text": s["text"], "model": s["model"], "language": s["lang"]})
                record["http_status"] = r.status_code
                body = r.json()
                record["request_id"] = body.get("request_id")
                record["provider_input"] = body.get("provider_input")
                record["restored_reply"] = body.get("restored_reply")
                if r.status_code == 200:
                    ok, detail = _judge_masking(s, body["provider_input"])
                    if s["kind"] == "live_model":
                        ok = ok and bool(body.get("provider_reply_with_placeholders"))
                        detail += f" live_reply_present={bool(body.get('provider_reply_with_placeholders'))}"
                else:
                    ok, detail = False, f"unexpected status {r.status_code}"
            elif s["kind"] == "blocked":
                r = http.post("/v1/chat/completions", headers=client_h,
                              json={"model": s["model"], "messages": [{"role": "user", "content": s["text"]}]})
                record["http_status"] = r.status_code
                err = r.json().get("error", {})
                record["error_code"] = err.get("code")
                record["request_id"] = err.get("request_id") or r.headers.get("x-gds-request-id")
                record["entity_counts"] = err.get("entity_counts")
                ok = r.status_code == 422 and err.get("code") == s["expect_code"] \
                    and s["expect_entity"] in (err.get("entity_counts") or {})
                detail = f"code={err.get('code')} counts={err.get('entity_counts')}"
            else:  # policy_decision
                r = http.post("/admin/playground/analyze", headers=admin_h, json={"text": s["text"], "language": s["lang"]})
                record["http_status"] = r.status_code
                body = r.json()
                actions = {e["type"]: e["action"] for e in body.get("entities", [])}
                record["decisions"] = actions
                ok = r.status_code == 200 and all(actions.get(k) == v for k, v in s["expect_actions"].items())
                detail = f"decisions={actions}"
            record.update({"pass": ok, "detail": detail})
            failures += 0 if ok else 1
            results.append(record)

        # Evaluation: runs on the committed synthetic_v1 dataset under the active policy, stored in the demo DB only.
        run = http.post("/admin/evaluation/run", headers=admin_h)
        run_body = run.json() if run.status_code == 200 else {"error": run.text[:200]}
        ev_ok = run.status_code == 200
        record = {"id": "EVAL-01", "kind": "evaluation", "title": "Evaluation run on synthetic_v1 (development set)",
                  "http_status": run.status_code, "pass": ev_ok}
        if ev_ok:
            m = run_body.get("metrics", {})
            record["detail"] = f"run {run_body.get('run_id')} exact F1 {m.get('exact', {}).get('micro', {}).get('f1', m.get('f1'))}"
            record["metrics_summary"] = run_body.get("metrics")
        if run.status_code == 409 and "evaluation_dataset_withheld" in run.text:
            # The development dataset is withheld from the public release: report a skip, not a failure.
            record.update({"pass": None, "skipped": True,
                           "detail": "not run: synthetic_v1 is withheld from this release (see docs/benchmark-summary.md)"})
            ev_ok = True
        results.append(record)
        failures += 0 if ev_ok else 1

        # Evidence export covering today. The end date is exclusive, so the window ends tomorrow.
        today = date.today()
        ev = http.post("/admin/evidence/export", headers=admin_h,
                       json={"start": today.isoformat(), "end": (today + timedelta(days=1)).isoformat()})
        ev_body = ev.json() if ev.status_code == 200 else {}
        ev_ok = ev.status_code == 200
        results.append({"id": "EVID-01", "kind": "evidence", "title": "Privacy evidence export (last day)",
                        "http_status": ev.status_code, "pass": ev_ok,
                        "detail": f"files={sorted(ev_body.get('files', {}).keys()) if isinstance(ev_body.get('files'), dict) else ev_body.get('files')}"})
        failures += 0 if ev_ok else 1

        # Authentication separation, recorded as evidence.
        auth_checks = {
            "client key on admin route": http.get("/admin/policy", headers=client_h).status_code,
            "admin key on client route": http.get("/v1/models", headers=admin_h).status_code,
            "no key on admin route": http.get("/admin/policy").status_code,
            "wrong key on admin route": http.get("/admin/policy", headers={"Authorization": "Bearer not-the-key"}).status_code,
        }
        expected = {"client key on admin route": 403, "admin key on client route": 403,
                    "no key on admin route": 401, "wrong key on admin route": 401}
        auth_ok = auth_checks == expected
        results.append({"id": "AUTH-01", "kind": "auth", "title": "Key separation and rejection", "pass": auth_ok,
                        "detail": json.dumps(auth_checks)})
        failures += 0 if auth_ok else 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in results:
        status = "SKIP" if r.get("skipped") else ("PASS" if r["pass"] else "FAIL")
        print(f"{r['id']:8s} {status}  {r.get('title', '')[:70]}  [{r.get('http_status')}] {r.get('detail', '')[:120]}")
    print(f"failures: {failures}; results written to {args.out}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
