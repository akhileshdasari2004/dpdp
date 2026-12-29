# GDPR Shield

I built this to answer one question: what would reach a language model if my application sent it the raw text?

It is a small gateway that sits between an application and an OpenAI-style chat endpoint. It looks for personal data in English, German and French text, decides for each entity type whether to allow, mask or block it, and sends only what is left to the model.

**Status:** release candidate v4.0.0-rc.2, frozen. The public portfolio release waits for the owner's publication approval; see the [release notes](docs/release-notes-v4.0.0-rc.2.md).

This is an experiment, not a product. It does not make an application GDPR-compliant. The numbers below come from stored runs in this repository. The development set was used for tuning. Each untouched sample was used once, for its own measurement, and was then retired.

## What it does

- Accepts `POST /v1/chat/completions` in the OpenAI format. Streaming is refused for now.
- Detects personal data with Presidio and spaCy, plus my own recognisers. The strict policy covers 23 entity types. Presidio does not cover everything I needed, so I added recognisers for German tax IDs, French NIR, SIREN and SIRET numbers, IBANs written with any grouping, postcodes, cities, written dates of birth, and API-key-shaped strings.
- Applies a versioned policy from a detection profile. A block refuses the request and forwards nothing. The default profile is `strict` (`policy/policy-strict.yaml`): it blocks low-entropy credential-shaped values and never allows anything the standard profile blocks. The `standard` profile (`policy/policy.yaml`) remains available with `GDS_PROFILE=standard`. See [docs/detection-profiles.md](docs/detection-profiles.md).
- Replaces masked values with placeholders such as `<EMAIL_ADDRESS_1_3f9a0c2b7d1e>`. Each request gets its own random part, so a placeholder from one request cannot restore a value in another. The map from placeholder back to value exists only in memory, for one request, and is cleared when the request ends.
- Checks the model's reply and restores only the placeholders that were issued for that request.
- Limits each client key to a fixed number of requests per minute, refuses ambiguous request framing, and sends provider traffic only to loopback addresses or to hosts I list.
- Fails closed. An unknown route, an unknown policy, a detector error or a failed audit write all lead to a refusal, never to raw text being forwarded.

There are two providers. The mock provider labels its output `[MOCK PROVIDER, no model used]`, so nobody mistakes it for a model. The Ollama adapter talks to a local model.

The strict profile, which is the default, masks card-length numbers and phone-shaped numbers that fail validation, and it never blocks them. It also has an optional second detector, which adds person and place names from a multilingual token-classification model. The second detector is off unless you set `GDS_NER_MODEL_DIR`. Sections "Optional detector" and "Detection v4" explain them.

## How a request moves through it

```mermaid
flowchart LR
    C[Application] -->|chat request| G[Gateway]
    G --> D[Detection<br/>Presidio, spaCy, my recognisers]
    D --> P[Policy<br/>allow, mask or block]
    P -->|block| R[Refused, nothing forwarded]
    P -->|allow or mask| M[Masked text<br/>per-request placeholders]
    M --> U[Provider<br/>mock or Ollama]
    U --> S[Reply check<br/>restore this request's placeholders]
    S --> C
    G --> A[(Audit rows<br/>metadata only)]
```

The full component diagram, with the Phase 7 controls, is in [docs/architecture.md](docs/architecture.md) section 11.

## Technology stack

- Python 3.12, FastAPI and Pydantic for the gateway
- Presidio and spaCy (`en_core_web_md`, `de_core_news_md`, `fr_core_news_md`, pinned by release URL and SHA-256) for detection, with my own recognisers for EU identifiers
- SQLite for metadata-only audit rows and stored evaluation records
- An Ollama adapter for a local model, and a mock provider that is labelled as a mock
- Next.js (static export) with React for the console and product pages; the built files are committed, so Node is not needed to run the gateway. No external assets
- pytest, detect-secrets and pip-audit; GitHub Actions runs the credential scan and the test suite on every pull request
- A Docker image for the gateway, built and checked on arm64 under Colima only

## Screenshots

![Landing page: what the gateway does and does not do](docs/screenshots/landing.png)

![Restricted demonstration: fixed synthetic scenarios, a simulated provider and no admin routes](docs/screenshots/restricted-demo.png)

![Operator console before an admin key is entered](docs/screenshots/operator-console-signin.png)

The operator console's other screens (Overview, Privacy Playground, Request Inspector, Policy Studio, Evaluation Lab, Privacy Evidence and Developer API) sit behind the admin key. I checked each one in a browser on a local instance. The screenshots show only the sign-in state.

## Running it

The full steps, including the two keys you have to create, are in [docs/quick-start.md](docs/quick-start.md). The short version:

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock.txt -r requirements-models.lock.txt
pip install -e . --no-deps
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
python -m gds   # listens on 127.0.0.1:8080
```

`requirements.lock.txt` pins the 67 runtime packages the gateway needs. `requirements-models.lock.txt` pins the three spaCy language models by release URL and SHA-256. The container image contains the runtime pins only, and the models are supplied from outside it. `requirements-dev.lock.txt` adds pytest and the CI security tools. To run the tests:

```bash
pip install -r requirements-dev.lock.txt -r requirements-models.lock.txt
pytest
```

I do not redistribute the models. The French model, `fr_core_news_md`, is LGPL-LR, and the notes are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## API usage

```bash
curl -sS http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "gds-mock", "messages": [{"role": "user", "content": "Reply to jane.doe@example.com about the invoice."}]}'
```

The gateway masks the email address before the provider sees it, and restores it in the reply for that request only. The mock provider labels its output `[MOCK PROVIDER, no model used]`. Set `"model": "gds-ollama"` to send the request to a local Ollama model instead. A request that contains a card number which passes the Luhn check is refused with HTTP 422 and error code `blocked_by_policy`, and nothing is forwarded.

### Optional detector (experimental, disabled by default)

Setting `GDS_PROFILE=ml` together with `GDS_NER_MODEL_DIR` enables a second detector for person and place names. It is experimental and off by default: the default profile is `strict`, and it does not load the model. In this release it is unavailable: its packages are not installed, so start-up refuses when it is enabled. The optional path needs `requirements-optional-ner.txt` (torch and transformers) and a local copy of the model. I do not ship or redistribute the model. Its training-data terms are unresolved (threat T-79), so it stays experimental until they are. See [docs/optional-ml-model.md](docs/optional-ml-model.md) for installation, licence, resource use and failure behaviour.

The enhanced configuration, which is the optional model with the strict policy, is the only measured configuration that uses it. Its results are in the v6 table below.

### Latest untouched holdout (v6)

Holdout v6 is a 600-document external sample, drawn after the v4 and v5 samples, with no overlap with any earlier sample. I measured each configuration once. The pre-declared criteria are in [docs/holdout-v6-protocol.md](docs/holdout-v6-protocol.md), and the full results are in [docs/holdout-v6-results.md](docs/holdout-v6-results.md).

| Configuration (600 documents, 1,773 supported spans) | Whole-value leakage | Exact precision | Exact F1 | Benign texts blocked (of 120) |
|---|---|---|---|---|
| Standard profile (compatibility) | 32.26% | 0.5332 | 0.5450 | 0 |
| Strict profile (default) | 23.24% | 0.4734 | 0.5119 | 0 |
| Enhanced: optional model with the strict policy (experimental) | 13.65% | 0.4748 | 0.5465 | 0 |

The default strict profile leaves 23.24% of supported spans uncovered on this sample (whole-value leakage; the standard profile leaves 32.26%). These are synthetic figures, one measured run per configuration. That is a reduction, not a solution. The strict profile flags 16 of the 120 clean texts, and the standard profile flags 11.

### Detection v4 (historical holdout, kept for the record)

The v4 frozen configuration was the strict profile with the optional model attached. I chose it on the development split with a rule written in advance, and I measured it once on a new 600-document holdout. The details, including what I changed along the way, are in [docs/detection-v4-report.md](docs/detection-v4-report.md) and [docs/frozen-configuration-v4.md](docs/frozen-configuration-v4.md).

| Holdout v4 (600 documents, untouched) | Default | Frozen (strict + optional model) |
|---|---|---|
| Whole-value leakage, supported spans | 32.2% | 13.8% |
| Complete miss | 23.8% | 2.6% |
| Exact F1 | 0.528 | 0.513 |
| Benign texts blocked (of 120) | 0 | 0 |

The leakage figure is lower, and it is not zero. Card and phone values that fail validation are masked, not identified by type, so the type-level recall for cards does not change.

## Results

Every number here comes from a stored run. The stored records, with their dataset and code hashes, are in `docs/evidence/v3/` and `docs/results/`.

### Detection, v2 final sample (used once; no longer untouched)

I measured five detection setups on a 600-document synthetic sample (`openpii` family, seed 20280101, no overlap with the development or evaluation files). The selection rule was written down before this run. Nothing was tuned on this sample.

| Setup | Exact F1 | Lenient F1 | Whole-value leakage | Complete miss | Partial only | p50 / p95 ms | Peak memory MB |
|---|---|---|---|---|---|---|---|
| Presidio, unmodified | 0.510 | 0.622 | 38.1% | 30.1% | 7.9% | 14.9 / 47.7 | 535 |
| Current GDS detector (default) | 0.558 | 0.668 | 32.5% | 24.4% | 8.1% | 18.3 / 59.5 | 609 |
| Multilingual NER model alone | 0.461 | 0.573 | 59.0% | 45.2% | 13.8% | 63.2 / 179.8 | 337 |
| Hybrid (model replaces production names and places) | 0.594 | 0.735 | 31.6% | 16.1% | 15.5% | 100.4 / 311.8 | 769 |
| Hybrid union (model adds names and places the production detector misses) | 0.592 | 0.715 | 23.6% | 12.3% | 11.2% | 53.7 / 127.6 | 719 |
| Shipped code path with the union turned on | 0.592 | 0.715 | 23.6% | 12.4% | 11.2% | 54.9 / 125.0 | 977 |

How to read this:

- **Whole-value leakage** is the share of supported gold spans that no single predicted span covers. It is the main number. "Complete miss" is the part with no overlap at all, and "partial only" is the part that a prediction covers only in part.
- The denominator is 1,629 supported gold spans. Another 2,065 gold spans have labels the detector does not claim to cover (see below).
- **Lenient F1** counts a match at intersection over union of at least 0.5.
- The two latency columns come from the harness, which times detection only. The shipped path, measured by `eval/external/product_check.py` with the policy applied, has p50 13.2 ms and p95 33.8 ms with the optional model off, and p50 80.1 ms and p95 327.6 ms with it on.

The selection rule was: pick the setup with the lowest whole-value leakage among those with benign false positives no higher than the current detector and exact F1 at least the current detector's. It selects the hybrid union. The hybrid union measured on the untouched sample matches the development-split choice.

**The leakage problem is not solved.** With the default configuration, 32.5% of supported spans were not covered on this sample. The optional union lowered that to 23.6%. The v4 holdout above is the current measurement, and it does not reach zero either.

### Benign documents

On 120 clean texts that I wrote, the detector flags some ordinary text.

| Setup | Documents with a supported finding | Blocked by policy |
|---|---|---|
| Presidio, unmodified | 27 of 120 (22.5%) | not measured |
| Current GDS detector (default) | 11 of 120 (9.2%) | 0 of 120 |
| Multilingual NER model alone | 0 of 120 | not measured |
| Hybrid | 3 of 120 (2.5%) | not measured |
| Hybrid union | 11 of 120 (9.2%) | 0 of 120 |

### Blocking on the v2 final sample

With the default configuration, the policy blocks 19 of 600 documents (3.2%). All 19 blocks are for credit card numbers. The union configuration blocks the same 19. Neither configuration blocks any clean text.

### Supported and unsupported entity types

The external comparison scores five gold labels: person, location, email address, phone number and credit card number. The detector covers more types than that (IBAN, IP address, URL, German tax ID, French NIR, SIREN, SIRET, BIC, postcode, city, written date of birth, API-key-shaped strings and others), but the external labels for them are not mapped, so this comparison does not score them.

The external set has twelve more gold labels that are not scored: age, building number, date, driver's licence number, gender, ID card number, passport number, sex, social number, tax number, title and ZIP code. They make up 2,065 spans. This comparison does not measure whether they were masked, so their exposure is unknown, and it is outside the leakage figure above.

### Development set and the earlier comparison

The development set (`openpii_dev`, 600 documents) was used to choose the setup, so its numbers are not independent. On it, the current detector scored exact F1 0.554 and whole-value leakage 33.5%, and the hybrid union scored exact F1 0.587 and whole-value leakage 24.3%. Those are the numbers the choice was made from. The untouched sample gave the same ordering.

### Synthetic development benchmark

`synthetic_v1` is the set I tuned on. Under the current code (manifest revision 5), exact F1 is 0.9368, with precision 0.9171 and recall 0.9574. The earlier revision 4 record gave 0.9375. The one difference is a single extra span on a German word, documented in [docs/threat-model.md](docs/threat-model.md) as T-86.

### Live provider traffic

I ran the gateway against a real local model, `qwen2.5:1.5b` through Ollama, with an independent relay that records every request body the model receives. Five captured cases pass: three names and contact details that were masked before the model saw them, a test card number that was blocked with nothing sent, and a benign question that went through unchanged. The five demonstrations in `eval/demos_live.py` include a German card number that was blocked, a low-entropy key that was blocked under the strict profile, and a reply that named an engineer, which the strict profile redacted. The captured request bodies are in `docs/evidence/v3/`.

The small model sometimes drops the brackets around a placeholder, or writes its own token in place of one. In those cases the placeholder is not restored. No protected value was exposed in any captured case.

### Tests

On 2026-12-28 the full suite passed in a fresh environment built from `requirements-dev.lock.txt` and `requirements-models.lock.txt`: 360 passed, 6 skipped. The six skips need the withheld `synthetic_v1` dataset.

On 2026-12-29 I also started the gateway on `127.0.0.1` and ran 23 end-to-end checks against it: authentication, English, German and French detection, allow, mask and block, placeholder restoration, a local Ollama reply, the metadata-only audit, evidence export, and restricted-demo isolation. All 23 passed. One expectation was corrected during the run: the restricted demo redirects the console path with HTTP 307 rather than returning 404, which is the designed behaviour.

## Known gaps

- Under the standard profile (the default before this release), 32.2% of supported spans on the v4 holdout are not covered by one prediction. On holdout v5 the figure is 32.6% under standard and 23.2% under the default strict profile. The frozen strict configuration with the optional model reduces the v4 figure to 13.8% (14.5% on v5), and it needs the optional model.
- Unsupported labels make up most of the gold spans. Coverage of them varies from 0% (dates, age, passport) to 75% (tax number). Their exposure is only partly measured.
- Names and places in provider replies are not redacted under the standard profile. The default strict profile redacts them.
- A low-entropy key-shaped string is forwarded under the standard profile. The default strict profile blocks it.
- Phone numbers that fail format validation are missed.
- The optional model is experimental, off by default and unavailable in this release. Its training-data terms are unresolved, it adds a large dependency set, and it has no timeout on model inference, so a stuck model call would hold its request. See [docs/optional-ml-model.md](docs/optional-ml-model.md).
- DNS rebinding is not handled by the provider allowlist.
- The rate limiter is in memory, so it is per process.
- The release candidate image (`gds-shield:v4.0.0-rc.2`) installs its 67 runtime pins from `requirements.lock.txt`. It contains no spaCy models and refuses to start without them, so the models are mounted from outside the image. It has been built and checked on an arm64 Mac under Colima only. I have not run it on amd64 or on Linux. Check results and limitations are in [docs/release-notes-v4.0.0-rc.2.md](docs/release-notes-v4.0.0-rc.2.md), [docs/docker-verification.md](docs/docker-verification.md) and [docs/model-provisioning.md](docs/model-provisioning.md).
- Third-party licence evidence comes from package metadata and the licence files installed with each package. Re-check it before any public release. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- I tuned against the development set. The challenge set and two diagnostic sets are not independent of me.
- I withheld the datasets from this release. They contain key-shaped strings I have not reviewed for publication, and one challenge set has defective card values.
- Evidence exports state their own limitations. They are not a legal assessment.
- The Evaluation Lab cannot record a new run in this release, because the synthetic development dataset and its manifest are withheld. The Run button is disabled and says why. A fresh instance shows no stored runs. The stored results are in this README and under `docs/`.

Full details are in [docs/release-validation-v3.md](docs/release-validation-v3.md).

## Security

- The server binds to `127.0.0.1` unless you change it on purpose.
- Admin routes need a separate admin key. There are no default keys, and start-up fails if a key is missing or the two keys match.
- Provider hosts must be on `GDS_PROVIDER_ALLOWED_HOSTS` and use https, except loopback. Userinfo, wildcards, paths and ports are refused.
- Placeholders carry a random per-request part. A placeholder from one request does not restore in another.
- Audit rows, logs and exports hold metadata only. Tests check the provider payloads, the audit tables, the logs and the error bodies for protected values.
- Request bodies are capped at 256,000 bytes. Chunked bodies, duplicate or non-numeric lengths, and bodies that are not JSON are refused before any work is done.

**Limits in this release**

- The gateway is built to run on loopback only. It is not hardened for public exposure, and no public deployment exists.
- DNS rebinding is not handled. The provider allowlist checks host names, not the addresses they resolve to (threat T-83).
- The rate limiter is in memory and per process. A restart or a second worker resets its budget (threat T-84).
- The container image was built and checked on arm64 under Colima only. amd64 and Linux were not tested.
- Each client key has a request budget (`GDS_RATE_LIMIT_PER_MINUTE`, default 120). A refused request is audited without the key.
- Routes that are not documented return 404 and are never forwarded.
- The threat model, with 91 tracked threats and their status, is in [docs/threat-model.md](docs/threat-model.md). The GDPR engineering controls and the provisions they are relevant to are in [gds/control_map.yaml](gds/control_map.yaml).

## Layout

```
gds/          the application: gateway, detection, policy, audit, evaluation, console
frontend/     Next.js source of the console, product and demo pages
gds/static/   built pages the gateway serves; do not edit by hand
policy/       the versioned policy, and the strict profile
tests/        automated tests
eval/         evaluation and reproduction scripts (datasets withheld)
docs/         architecture, threat model, benchmark summary, quick start, licence notes, release validation
```

## Licence

The project is licensed under the Apache License 2.0. The owner decided this for release candidate v4.0.0-rc.2 (decision D2). The [LICENSE](LICENSE) file is the unmodified official text. The owner has not yet confirmed ownership and publication rights for this licence, so treat the licence as pending until that confirmation is recorded. Third-party components keep their own licences, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). This repository contains no model weights.

## Feedback

Issues are welcome. Please do not test it with real personal data, real credentials or real customer records.

## Changing the frontend

Edit `frontend/`, then rebuild `gds/static/` (Node 20.9 or later). Install scripts and telemetry stay off.

```bash
cd frontend
npm ci --ignore-scripts
npm run build
```
