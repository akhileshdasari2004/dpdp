"""The official `openai` package pointed at the gateway. Synthetic data only.

    pip install openai             # not a GDPR Shield dependency
    export GDS_CLIENT_API_KEY=...  # the key the server was started with
    python examples/openai_client.py

"gds-mock" is a simulated provider: it echoes the masked message and uses no model. Nothing is sent to OpenAI.
The gateway accepts string message content only and rejects streaming and unknown request fields.
"""

from __future__ import annotations

import os
import sys
from urllib.parse import urlsplit

from openai import APIStatusError, DefaultHttpxClient, OpenAI

BASE = os.environ.get("GDS_BASE_URL", "http://127.0.0.1:8080").rstrip("/")


def main() -> int:
    key = os.environ.get("GDS_CLIENT_API_KEY")
    if not key:
        print("set GDS_CLIENT_API_KEY to the client key of your server", file=sys.stderr)
        return 2
    url = urlsplit(BASE)
    if url.scheme != "https" and url.hostname not in ("127.0.0.1", "localhost", "::1"):
        print("refusing to send text and the key over plain http to a non-local host", file=sys.stderr)
        return 2

    client = OpenAI(
        base_url=f"{BASE}/v1",
        api_key=key,  # the GDPR Shield client key, not an OpenAI key
        timeout=60.0,
        max_retries=0,  # the library retries by default, which would send the text again
        http_client=DefaultHttpxClient(trust_env=False),  # no environment proxy between app and gateway
    )
    print("models:", ", ".join(model.id for model in client.models.list()))

    raw = client.chat.completions.with_raw_response.create(
        model="gds-mock",
        messages=[{"role": "user", "content": "Draft a reply to anna.schmidt@example.org."}],
    )
    completion = raw.parse()
    print("provider:", raw.headers.get("x-gds-provider"), "| entities:", raw.headers.get("x-gds-entities"))
    print(completion.choices[0].message.content)

    try:
        client.chat.completions.create(
            model="gds-mock", messages=[{"role": "user", "content": "Charge 4111 1111 1111 1111 now."}]
        )
    except APIStatusError as error:
        # The library reduces the body to the object under "error".
        code = error.body.get("code") if isinstance(error.body, dict) else None
        print(f"refused: HTTP {error.status_code} {code}")
        return 0 if code == "blocked_by_policy" else 1
    print("the test card was not blocked: check the active policy", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
