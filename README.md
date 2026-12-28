# GDPR Shield

I built this to answer one question: what would reach a language model if my application sent it the raw text?

It is a small gateway that sits between an application and an OpenAI-style chat endpoint. It looks for personal data in English, German and French text, decides for each entity type whether to allow, mask or block it, and sends only what is left to the model.

This is an experiment, not a product. It does not make an application GDPR-compliant. The numbers below come from test data I wrote, and one of the test sets was used for tuning, so read them with that in mind.

## What it does

- Accepts `POST /v1/chat/completions` in the OpenAI format. Streaming is refused for now.
- Detects 21 entity types with Presidio and spaCy. Presidio does not cover everything I needed, so I added recognisers for German tax IDs, French NIR, SIREN and SIRET numbers, IBANs written with any grouping, postcodes, cities, written dates of birth, and API-key-shaped strings.
- Applies a versioned policy from `policy/policy.yaml`. A block refuses the request and forwards nothing.
- Replaces masked values with placeholders such as `<EMAIL_ADDRESS_1>`. The map from placeholder back to value exists only in memory, for one request, and is cleared when the request ends.
- Checks the model's reply and restores only the placeholders that were issued for that request.
- Fails closed. An unknown route, an unknown policy, a detector error or a failed audit write all lead to a refusal, never to raw text being forwarded.

There are two providers. The mock provider labels its output `[MOCK PROVIDER, no model used]`, so nobody mistakes it for a model. The Ollama adapter talks to a local model.

## How a request moves through it

```mermaid
flowchart LR
    C[Application] -->|chat request| G[Gateway]
    G --> D[Detection<br/>Presidio, spaCy, my recognisers]
    D --> P[Policy<br/>allow, mask or block]
    P -->|block| R[Refused, nothing forwarded]
    P -->|allow or mask| M[Masked text]
    M --> U[Provider<br/>mock or Ollama]
    U --> S[Reply check<br/>restore this request's placeholders]
    S --> C
    G --> A[(Audit rows<br/>metadata only)]
```

A static SVG of the same flow is in `portfolio/architecture.svg` in the release package.

## Running it

The full steps, including the two keys you have to create, are in [docs/quick-start.md](docs/quick-start.md). The short version:

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock.txt
pip install -e . --no-deps
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
python -m gds   # listens on 127.0.0.1:8080
```

The lock file pins the spaCy models to their release URLs. I do not redistribute the models. The French model, `fr_core_news_md`, is LGPL-LR, and the notes are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Results

Every number here comes from a stored run in this repository. The denominators, and the datasets I withheld, are in [docs/benchmark-summary.md](docs/benchmark-summary.md).

| Measure | Value | Context |
|---|---|---|
| Automated tests | 227 passing, 6 skipped in the release copy | The six skips need the withheld dataset. The development repository had 231 passing. |
| Entity types | 21 | English, German, French |
| Exact F1, development set | 0.9375 | `synthetic_v1`. I tuned against this set. |
| Exact F1, frozen challenge set | 0.7226 | `challenge_v1_1`. Frozen, and written by me, so not independent. |
| Sensitive leakage, challenge set | 18.2% (134 of 735) | Sensitive values that still reached the provider. |
| Detector latency | p50 3.57 ms, p95 7.36 ms | 270 challenge documents, one development machine, detector only. |
| Benign documents blocked | 0 of 60 | Challenge negatives. |

I set targets of exact F1 of at least 0.90, leakage below 2%, and phone recall of at least 98%. I missed all three. The table reports what the runs measured.

## Known gaps

- Leakage on the frozen challenge set is 18.2%. Names and places in provider replies are the weakest area, followed by dates of birth.
- Phone numbers that fail format validation are missed.
- I tuned against the development set. The challenge set and two diagnostic sets are not independent of me.
- I withheld the datasets from this release. They contain key-shaped strings I have not reviewed for publication, and one challenge set has defective card values. The benchmark summary says so, and the result files and manifests record the input hashes.
- Demo mode runs a fixed set of synthetic scenarios. It is not a hosted service.
- I could not verify the Docker build, because I had no container runtime.
- Evidence exports state their own limitations. They are not a legal assessment.

## Security

- The server binds to `127.0.0.1` unless you change it on purpose.
- Admin routes need a separate admin key. There are no default keys, and start-up fails if a key is missing or the two keys match.
- Audit rows, logs and exports hold metadata only. A test checks this.
- Request bodies are capped at 256,000 bytes, and chunked bodies are refused.
- Routes that are not documented return 404 and are never forwarded.
- The threat model, with 78 tracked threats and their status, is in [docs/threat-model.md](docs/threat-model.md).

## Layout

```
gds/          the application: gateway, detection, policy, audit, evaluation, console
gds/static/   operator console and demo pages (plain HTML, CSS and JavaScript)
policy/       the versioned policy
tests/        automated tests
eval/         evaluation and reproduction scripts (datasets withheld)
docs/         architecture, threat model, benchmark summary, quick start, licence notes
```

## Licence

Apache License 2.0. The [LICENSE](LICENSE) file is the unmodified official text. Third-party components keep their own licences, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). This repository contains no model weights.

## Feedback

Issues are welcome. Please do not test it with real personal data, real credentials or real customer records.
