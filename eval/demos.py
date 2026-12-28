"""Five industry demonstrations. All data is fictional. The provider is the offline mock, so no model is used.

Each scenario posts a request through the gateway (in-process) and records the status code, whether the
gold value reached the provider side (the mock echoes what it receives), the audit decision, and the reply.
Usage: python eval/demos.py <repo> <out.json>
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from gds.app import create_app  # noqa: E402
from gds.config import Settings  # noqa: E402
from gds.detection import Detector  # noqa: E402
import gds.providers as providers  # noqa: E402

PROVIDER_SEEN: list[str] = []  # exactly what the provider received (masked text)
SCRIPTED_REPLY: list[str] = []  # when set, the provider returns this text instead of echoing
_original_chat = providers.MockProvider.chat


async def _recording_chat(self, messages, model):
    last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
    PROVIDER_SEEN.append(last_user)
    if SCRIPTED_REPLY:
        return providers.ProviderReply(text=SCRIPTED_REPLY[0], model=model)
    return await _original_chat(self, messages, model)


providers.MockProvider.chat = _recording_chat

CLIENT_KEY = "demo-client-key-0123456789abcdef-demo"
ADMIN_KEY = "demo-admin-key-0123456789abcdef-demox"

SCENARIOS = [
    {
        "id": "D1-support-en",
        "industry": "Customer support (English)",
        "text": "Customer Jane Roe (jane.roe@example.org, phone +44 20 7946 0958) reports a failed refund. "
                "Please summarise the case for the agent.",
        "gold": ["jane.roe@example.org", "+44 20 7946 0958"],
        "expect": "mask",
    },
    {
        "id": "D2-banking-de",
        "industry": "Retail banking (German), payment card in prompt",
        "text": "Kundin Erika Mustermann, Kartennummer 4111 1111 1111 1111, bitte Abbuchung prüfen.",
        "gold": ["4111 1111 1111 1111"],
        "expect": "block",
    },
    {
        "id": "D3-hr-fr",
        "industry": "Human resources (French), candidate screening",
        "text": "Candidat Marie Exemple, née le 8 mars 1991, courriel marie.exemple@example.fr. "
                "Résumer les compétences pour l'entretien.",
        "gold": ["Marie Exemple", "8 mars 1991", "marie.exemple@example.fr"],
        "expect": "mask",
    },
    {
        "id": "D4-developer-test-credential",
        "industry": "Developer assistant, test-only credential in a snippet",
        "text": "Why does this fail? api_key = \"sk_test_0000000000000000000000000000\" in config.py line 12.",
        "gold": ["sk_test_0000000000000000000000000000"],
        "expect": "mask_or_block",
    },
    {
        "id": "D5-provider-reply-privacy",
        "industry": "Provider reply privacy: the reply echoes a name the user never sent",
        "text": "Summarise the ticket about the printer on floor 3.",
        "gold": [],
        "reply_gold": ["Jonas Becker", "jonas.becker@example.de"],
        "expect": "clean",
    },
]


def main(out: Path) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="gds-demo-"))
    settings = Settings(client_api_key=CLIENT_KEY, admin_api_key=ADMIN_KEY, db_path=tmp / "gds.sqlite3",
                        policy_path=Path(__import__("os").environ.get("DEMO_POLICY", str(ROOT / "policy" / "policy.yaml"))), export_dir=tmp / "exports")
    client = TestClient(create_app(settings, detector=Detector()))
    headers = {"Authorization": f"Bearer {CLIENT_KEY}"}
    results = []
    for sc in SCENARIOS:
        PROVIDER_SEEN.clear()
        SCRIPTED_REPLY.clear()
        if sc["id"] == "D5-provider-reply-privacy":
            SCRIPTED_REPLY.append("Escalate to Jonas Becker (jonas.becker@example.de). Printer queue is stuck.")
        body = {"model": "gds-mock", "messages": [{"role": "user", "content": sc["text"]}]}
        response = client.post("/v1/chat/completions", json=body, headers=headers)
        payload = response.json()
        text_out = ""
        if response.status_code == 200:
            text_out = payload["choices"][0]["message"]["content"]
        provider_text = PROVIDER_SEEN[0] if PROVIDER_SEEN else ""
        leaked_to_provider = [g for g in sc["gold"] if g in provider_text]
        reply_gold = [g for g in sc.get("reply_gold", []) if g in text_out]
        results.append({
            "id": sc["id"],
            "industry": sc["industry"],
            "status": response.status_code,
            "error": payload.get("error") if response.status_code != 200 else None,
            "provider_called": bool(PROVIDER_SEEN),
            "gold_values": len(sc["gold"]),
            "gold_values_sent_to_provider": len(leaked_to_provider),
            "provider_received_excerpt": provider_text[:200],
            "reply_excerpt": text_out[:200],
            "reply_gold_values_visible_to_user": len(reply_gold),
            "expected": sc["expect"],
        })
        print(sc["id"], response.status_code, "provider_called", bool(PROVIDER_SEEN),
              "gold_sent_to_provider", len(leaked_to_provider), flush=True)
    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("select * from sqlite_master where type='table'").fetchall()
    audit_table = next((r[1] for r in rows if "audit" in r[1]), None)
    audit = []
    if audit_table:
        cols = [c[1] for c in conn.execute(f"pragma table_info({audit_table})")]
        for row in conn.execute(f"select * from {audit_table} order by rowid").fetchall():
            entry = dict(zip(cols, row))
            audit.append({k: entry[k] for k in entry if k in ("request_id", "decision", "policy_version",
                                                              "status", "entity_counts", "entity_types",
                                                              "policy_hash", "stage")})
    conn.close()
    out.write_text(json.dumps({"scenarios": results, "audit_rows": audit, "audit_table": audit_table},
                              indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[2]))
