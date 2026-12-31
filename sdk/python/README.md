# gdpr_shield: Python client

Client for a GDPR Shield server that you run yourself. It is not published to any package registry. The only
dependency is `httpx`. Tested with Python 3.12.

```bash
pip install -e sdk/python        # from the repository root
export GDS_CLIENT_API_KEY=...    # the client key the server was started with
```

```python
from gdpr_shield import BlockedByPolicyError, GDPRShield

with GDPRShield(base_url="http://127.0.0.1:8080", timeout=10.0) as shield:
    result = shield.check("Card 4111 1111 1111 1111")
    try:
        result.raise_if_blocked()        # fail closed
    except BlockedByPolicyError as exc:
        print("stopped:", exc.entity_counts)
    print(shield.redact("Write to anna@example.org").redacted_text)
```

| Method | Route |
|---|---|
| `detect(text, language="auto", policy="active")` | `POST /v1/privacy/detect` |
| `redact(text, language="auto", policy="active", style="numbered")` | `POST /v1/privacy/redact` |
| `check(text, language="auto", policy="active")` | `POST /v1/privacy/check` |
| `batch(operation, items, policy="active", style="numbered")` | `POST /v1/privacy/batch` |
| `capabilities()` | `GET /v1/privacy/capabilities` |
| `health()`, `ready()` | `GET /health`, `GET /ready` |
| `chat(messages, model="gds-mock", language=None)` | `POST /v1/chat/completions` |

Errors, timeouts, retries and offsets are described in [`docs/integration-guide.md`](../../docs/integration-guide.md).
The client is synchronous; there is no async client.
