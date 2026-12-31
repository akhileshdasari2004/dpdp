"""Standalone privacy API and gateway from Python. Synthetic data only.

    export GDS_CLIENT_API_KEY=...   # the key the server was started with
    python examples/python_app.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Run from a checkout without installing. With `pip install -e sdk/python` this line is not needed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk" / "python"))

from gdpr_shield import DEFAULT_BASE_URL, BlockedByPolicyError, GDPRShield, GDPRShieldError  # noqa: E402

TEXT = "\U0001F4E7 Please write to anna.schmidt@example.org about IBAN GB29 NWBK 6016 1331 9268 19."


def main() -> int:
    with GDPRShield(base_url=os.environ.get("GDS_BASE_URL", DEFAULT_BASE_URL), timeout=10.0) as shield:
        print("ready:", shield.ready())
        capabilities = shield.capabilities()
        print("languages:", ", ".join(capabilities.languages), "| policies:", ", ".join(capabilities.policies))

        detected = shield.detect(TEXT, language="en")
        for entity in detected.entities:
            # Offsets are code points, which Python string indices already are.
            print(f"  {entity.type:<14} {entity.action:<5} {TEXT[entity.start:entity.end]!r}")

        print("redacted:", shield.redact(TEXT, language="en").redacted_text)

        batch = shield.batch("check", ["The meeting is at ten.", "Card 4111 1111 1111 1111"])
        print("batch decisions:", [item.decision for item in batch.results])

        try:
            shield.check("Card 4111 1111 1111 1111", language="en").raise_if_blocked()
        except BlockedByPolicyError as blocked:
            print("stopped before use:", blocked.entity_counts)

        reply = shield.chat([{"role": "user", "content": "Draft a reply to anna.schmidt@example.org."}])
        print(f"provider={reply.provider} request_id={reply.request_id}")
        print(reply.content)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GDPRShieldError as error:  # carries a code and a request id, never text or the key
        print("GDPR Shield call failed:", error, file=sys.stderr)
        sys.exit(1)
