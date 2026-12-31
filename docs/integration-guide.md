# Integration guide

How to call a GDPR Shield server that you run yourself. Route schemas are in [`openapi.json`](openapi.json); the
running server serves no schema or documentation route. Runnable code is in [`examples/`](../examples/).
Neither client library is published to a package registry: use them from this repository.

Detection can miss values and can report values that are not personal data. The
[known failures](evaluation-comparison.md#known-failures-of-gdpr-shield-on-this-set) on the comparison set are listed
separately. Measure detection on data like yours before relying on it.

## Quick start

Install as described in [`quick-start.md`](quick-start.md), then:

```bash
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
python -m gds          # http://127.0.0.1:8080
```

In another terminal, with the same `GDS_CLIENT_API_KEY`:

```bash
curl -s http://127.0.0.1:8080/v1/privacy/redact \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" -H 'Content-Type: application/json' \
  -d '{"text":"Write to anna.schmidt@example.org.","language":"en"}'
```

## Two integration patterns

### 1. LLM gateway

Point an OpenAI-style client at `http://127.0.0.1:8080/v1` and use the GDPR Shield client key as the API key.
The server detects, then masks or blocks by its stored policy, calls the provider, scans the reply and restores
this request's placeholders.

Models: `gds-mock` (simulated, echoes the masked message, no model used) and `gds-ollama` (your local Ollama).

The gateway is a subset of the OpenAI chat API:

- Of the OpenAI API, only `POST /v1/chat/completions` and `GET /v1/models` exist. Other OpenAI paths return 404.
- `content` must be a string. Content-part arrays, tool calls and unknown fields are refused with 400.
- `stream: true` is refused with `streaming_not_supported`.
- `temperature`, `max_tokens` and `top_p` are accepted and not forwarded.
- `language` (`en`, `de`, `fr`) is an extra, optional field.

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8080/v1", api_key=key, max_retries=0)
client.chat.completions.create(model="gds-mock", messages=[{"role": "user", "content": "Hello"}])
```

Set `max_retries=0`: the `openai` package retries by default, which sends the text again.
See [`examples/openai_client.py`](../examples/openai_client.py).

### 2. Standalone privacy API (no LLM)

Call the privacy routes before you store, log or send text yourself. No provider is called.

| Route | Returns |
|---|---|
| `POST /v1/privacy/detect` | entity types, offsets, scores and the policy action for each |
| `POST /v1/privacy/redact` | the same, plus `redacted_text` |
| `POST /v1/privacy/check` | the decision and the blocking and masking types |
| `POST /v1/privacy/batch` | one of the three for up to 50 texts |
| `GET /v1/privacy/capabilities` | languages, entity types, selectable policies, limits |

Request fields: `text`, `language` (`en`, `de`, `fr`, `auto`), `policy` (`active`, `standard`, `strict`), and for
redaction `style` (`numbered` or `label`). `active` is the policy the gateway enforces. Choosing another policy
changes only the answer to that call. The server operator can restrict the choice with `GDS_API_POLICIES`.

`decision` is `block` if any block rule matched, otherwise `mask`, otherwise `allow`. A `block` decision is still
a 200 response, so **your code must act on it**. `redact` replaces blocked values as well as masked ones.
Redaction cannot be reversed. A batch is all or nothing: if it fails, you get no results.

## Authentication

Send the client key as `Authorization: Bearer <key>` or `x-api-key: <key>`. The admin key is refused on client
routes (403). `/health` and `/ready` need no key. Keep the key on a server; do not ship it to a browser.

The server binds to `127.0.0.1` by default and serves plain HTTP. To reach it from another host, put TLS in
front of it. Both client libraries refuse plain `http` to a non-loopback host unless you allow it explicitly
(`allow_insecure=True` / `allowInsecure: true`).

## Timeouts and retries

| | Privacy calls | Chat |
|---|---|---|
| Python | `timeout` (default 10 s) | `chat_timeout` (default 60 s) |
| TypeScript | `timeoutMs` (default 10000) | `chatTimeoutMs` (default 60000) |

Each method also takes a per-call `timeout` / `timeoutMs`. If you pass your own `httpx.Client` to the Python SDK,
its settings apply unless you give a per-call value. The server waits up to 30 s for a provider.

Neither library retries by default, because a retry sends the text again. With `max_retries` / `maxRetries` above
0, they retry rate limits, 502/503/504, timeouts and connection failures. A retried chat can reach the provider
twice. A wait longer than 60 s is not attempted; the error is raised.

Redirects are not followed. The Python SDK ignores proxy environment variables unless `trust_env=True`.

## Error handling

Error body: `{"error": {"code": "..."}}`, sometimes with `request_id`, `fields`, `entity_counts` or
`retry_after_s`. Successful responses carry `request_id` (privacy routes) and the `X-GDS-Request-Id` header.
Some errors, including 401, 403, 429 and most 400s, carry no request id.

| Status | Codes | Python | TypeScript | What to do |
|---|---|---|---|---|
| 400 | `invalid_request` (with `fields`), `bad_framing`, `streaming_not_supported`, `model_not_found` | `ValidationError` | `ValidationError` | Fix the request |
| 401 | `unauthorised` | `AuthenticationError` | `AuthenticationError` | Check the key |
| 403 | `forbidden`, `policy_not_allowed` | `AuthenticationError` | `AuthenticationError` | Use the client key; pick an allowed policy |
| 404 | `unsupported_route` | `APIError` | `ApiError` | Check the path |
| 411, 415 | `length_required`, `unsupported_media_type` | `ValidationError` | `ValidationError` | Send JSON with `Content-Length` (no chunked bodies) |
| 413 | `request_too_large`, `batch_too_large` | `ValidationError` | `ValidationError` | Send less |
| 422 | `blocked_by_policy` (with `entity_counts`) | `BlockedByPolicyError` | `BlockedByPolicyError` | Do not send this text; route it to a person |
| 429 | `rate_limited` | `RateLimitError` (`retry_after`) | `RateLimitError` (`retryAfter`) | Wait `retry_after_s` (in the body; there is no `Retry-After` header) |
| 502 | `provider_reply_blocked` | `BlockedByPolicyError` | `BlockedByPolicyError` | The reply held a blocked value and was withheld |
| 502, 503, 504 | `provider_unavailable`, `provider_bad_reply`, `provider_reply_too_large`, `provider_timeout`, `detection_unavailable`, `audit_unavailable`, `policy_missing`, `policy_invalid_stored`, `masking_failed`, `reply_scan_unavailable` | `ServiceUnavailableError` | `ServiceUnavailableError` | Stop; try later |
| none | timeout | `RequestTimeoutError` | `RequestTimeoutError` | Stop; the server may have processed it |
| none | connection or TLS failure | `TransportError` | `TransportError` | Stop |
| 200 | unexpected shape | `ResponseError` | `ResponseError` | Stop |

All inherit from `GDPRShieldError` (Python) or `GdprShieldError` (TypeScript). The errors do not carry request
text, reply text or the key.

**Fail closed:** if a privacy call raises, treat the text as not cleared. Do not fall back to the original.

```python
shield.check(text).raise_if_blocked()      # raises BlockedByPolicyError on block
```

```ts
raiseIfBlocked(await shield.check(text));  // throws BlockedByPolicyError on block
```

## Limits

Read them from `GET /v1/privacy/capabilities`. Defaults: 20,000 characters per text, 50 items and 100,000
characters per batch, 256,000 bytes per request body, 120 requests per minute per client key.

## Offsets

`start` and `end` are **Unicode code points**. They match Python string indices. JavaScript strings are indexed
in UTF-16 units, so any emoji or other character outside the Basic Multilingual Plane before an entity shifts a
plain `slice()`.

```ts
sliceByCodePoints(text, entity.start, entity.end);  // the detected value
toUtf16Offset(text, entity.start);                  // for highlighting
```

## cURL

```bash
curl -s http://127.0.0.1:8080/v1/privacy/check \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" -H 'Content-Type: application/json' \
  -d '{"text":"My card is 4111 1111 1111 1111.","language":"en"}'
```

A command-line header is visible in the process list. [`examples/curl.sh`](../examples/curl.sh) avoids that and
covers every client route.

## Python

Python 3.12 and `httpx`. From the repository root: `pip install -e sdk/python`.

```python
from gdpr_shield import GDPRShield, GDPRShieldError

with GDPRShield() as shield:  # GDS_CLIENT_API_KEY, http://127.0.0.1:8080
    try:
        result = shield.redact("Write to anna.schmidt@example.org.", language="en")
    except GDPRShieldError as error:
        raise SystemExit(f"not cleared: {error}")
    print(result.decision, result.redacted_text)
```

Methods: `detect`, `redact`, `check`, `batch`, `capabilities`, `health`, `ready`, `chat`. The client is
synchronous. See [`examples/python_app.py`](../examples/python_app.py) and
[`examples/support_workflow.py`](../examples/support_workflow.py).

## TypeScript

[`sdk/typescript/client.ts`](../sdk/typescript/client.ts) has no dependencies and uses the built-in `fetch`.
Node 24 runs it directly, without a build step. Import it by path, or copy the file into your project (Node does
not strip types from files under `node_modules`).

```ts
import { GdprShield, raiseIfBlocked } from "../sdk/typescript/client.ts";

const shield = new GdprShield();  // GDS_CLIENT_API_KEY, http://127.0.0.1:8080
const result = await shield.redact("Write to anna.schmidt@example.org.", { language: "en" });
console.log(result.decision, result.redacted_text);
```

Methods match the Python client. Response fields keep the API's names (`redacted_text`, `entity_counts`).
Result objects hold text, so do not log them whole. See [`examples/node_app.ts`](../examples/node_app.ts).
Tests: `node --test client.test.ts` in `sdk/typescript/`.
