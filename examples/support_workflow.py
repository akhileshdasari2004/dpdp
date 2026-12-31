"""A customer support flow on synthetic messages: check, redact before storing, then call the gateway.

    export GDS_CLIENT_API_KEY=...   # the key the server was started with
    python examples/support_workflow.py

Rules the flow follows:
- Only redacted text is stored. Detection can miss values, so a redacted ticket still needs access control.
- A blocked message never reaches the model. A person handles it.
- Any failed call stops the ticket: nothing is stored or sent.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk" / "python"))

from gdpr_shield import (  # noqa: E402
    DEFAULT_BASE_URL,
    BlockedByPolicyError,
    GDPRShield,
    GDPRShieldError,
)

INCOMING = {
    "T-1001": "Hello, I have not received my order. Please email me at jan.example@example.org "
              "or call +44 20 7946 0958.",
    "T-1002": "I want a refund to my card 4111 1111 1111 1111.",
}


@dataclass
class Ticket:
    ticket_id: str
    text: str  # redacted
    decision: str
    status: str
    draft: str | None = None


def handle(shield: GDPRShield, ticket_id: str, message: str) -> Ticket:
    decision = shield.check(message).decision
    redacted = shield.redact(message)
    ticket = Ticket(ticket_id, redacted.redacted_text, decision, status="open")

    if decision == "block":
        ticket.status = "needs a person: blocked content, not sent to the model"
        return ticket

    try:
        # The original goes to the gateway, which masks it before the provider sees it and restores the
        # placeholders in the reply.
        reply = shield.chat([
            {"role": "system", "content": "Draft a short, polite support reply."},
            {"role": "user", "content": message},
        ])
    except BlockedByPolicyError:
        ticket.status = "needs a person: the gateway refused it"
        return ticket
    ticket.draft = reply.content
    ticket.status = f"draft ready (provider: {reply.provider})"
    return ticket


def main() -> int:
    store: dict[str, Ticket] = {}  # stands in for your ticket database
    with GDPRShield(base_url=os.environ.get("GDS_BASE_URL", DEFAULT_BASE_URL)) as shield:
        for ticket_id, message in INCOMING.items():
            try:
                store[ticket_id] = handle(shield, ticket_id, message)
            except GDPRShieldError as error:
                print(f"{ticket_id}: not stored, not sent ({error})", file=sys.stderr)

    for ticket in store.values():
        print(f"{ticket.ticket_id} [{ticket.decision}] {ticket.status}")
        print(f"  stored: {ticket.text}")
        if ticket.draft:
            # The draft contains the customer's own details again. Treat it like the original message.
            print(f"  draft:  {ticket.draft}")
    return 0 if len(store) == len(INCOMING) else 1


if __name__ == "__main__":
    sys.exit(main())
