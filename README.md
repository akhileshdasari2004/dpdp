# GDPR Shield

**AI privacy engineering infrastructure: an experimental, self-hosted privacy API and gateway for LLM applications.**

It finds personal data in English, German and French text and applies an allow, mask or block policy. Use it as a standalone API with no model, or as a gateway in front of an OpenAI-compatible chat endpoint that forwards only what the policy lets through. It also measures how much gets past it, and can fail a CI pipeline when that gets worse.

> **Status:** experimental open-source portfolio project. Not approved for pilot or production use. It does not by itself make an application compliant with the GDPR, and it is not a certification or legal assessment.

[![Download the 42-second GDPR Shield film](docs/media/gdpr-shield-launch.jpg)](docs/media/gdpr-shield-launch.mp4?raw=true)

The film uses synthetic data and is narrated with an AI voice. It downloads as an MP4.

## The problem

Prompts sent to a language model often carry names, e-mail addresses, phone numbers and bank details that the model does not need. GDPR Shield is a privacy engineering control for that boundary: it applies data minimisation and pseudonymisation before a request leaves your machine, and keeps metadata-only evidence of what it did.

## Capabilities

- **Standalone privacy API.** `POST /v1/privacy/detect`, `/redact`, `/check` and `/batch`, and `GET /v1/privacy/capabilities`. No model call, no network request, irreversible redaction.
- **Python SDK, TypeScript client and examples.** In [sdk/](sdk/) and [examples/](examples/); not published to a package registry.
- **Cross-engine evaluation.** `gdpr-shield compare` scores GDPR Shield and Microsoft Presidio on the same data; add engines through an adapter.
- **Privacy-as-Code.** Version-controlled YAML policies and acceptance criteria, a `gdpr-shield` command and a quality gate with exit codes for CI.
- **Metrics.** Prometheus text and JSON from audit metadata, behind the admin key.
- **OpenAI-compatible gateway.** `POST /v1/chat/completions`. Streaming is not supported and is refused.
- **Multilingual PII detection** in English, German and French, using Presidio, spaCy and custom recognisers for European identifiers (German tax ID, French NIR, SIREN and SIRET, IBAN, postcodes, written dates of birth, key-shaped strings). The `strict` profile covers 23 entity types.
- **Policy enforcement.** Versioned allow, mask and block rules. A blocked request is never forwarded. `strict` is the default profile and `standard` is available with `GDS_PROFILE=standard`.
- **Reversible pseudonymisation.** Values become placeholders such as `<EMAIL_ADDRESS_1_3f9a0c2b7d1e>`, unique to the request. The mapping is held in memory for that request only, and only its own placeholders are restored in the reply.
- **Fail closed.** An unknown route or policy, a detector error or a failed audit write ends in a refusal, never in raw text being forwarded.
- **Evidence and evaluation.** Metadata-only audit rows, an evidence export that states its own limitations, and an evaluation lab for synthetic data.
- **Providers.** A clearly labelled mock provider, and an adapter for a local Ollama model.

## Product tour

The operator console has Overview, Privacy Playground, Request Inspector, Policy Studio, Privacy Evidence, Evaluation Lab, Integration Guide and API Reference. All screenshots use synthetic data.

A ten-minute route through the product is in [docs/walkthrough.md](docs/walkthrough.md).

**Privacy Playground:** what the application sends, beside what the provider receives.

![Privacy Playground: the text an application sends beside the masked text the provider receives](docs/screenshots/playground.png)

**Privacy API mode:** detect, redact or check without a model call, with the request, response and client code.

![Privacy API mode showing a redacted IBAN, the request, the response and a cURL example](docs/screenshots/privacy-api.png)

**Evaluation Lab:** engines compared on the same synthetic data.

![Comparison of GDPR Shield and Microsoft Presidio with breakdowns by language and entity type](docs/screenshots/evaluation-comparison.png)

**Overview:** recent requests, outcomes and detections, from metadata only.

![Overview screen with request counts, outcomes and detections by type](docs/screenshots/overview.png)

**Policy Studio:** the action and minimum score for each entity type, with version history.

![Policy Studio with allow, mask and block rules per entity type](docs/screenshots/policy-studio.png)

**Interactive demonstration:** fixed synthetic scenarios against the real detection and policy code, with a mock provider and no admin routes. It runs locally; there is no hosted demo.

![Restricted demonstration showing detected values, the masked text and the restored reply](docs/screenshots/demo.png)

## Architecture

![Request path and trust boundaries: application, gateway, detection, policy, provider and metadata-only audit](gds/static/architecture.svg)

The component design is in [docs/architecture.md](docs/architecture.md), and the threat model is in [docs/threat-model.md](docs/threat-model.md).

## Use it as an API

```bash
curl -sS http://127.0.0.1:8080/v1/privacy/redact \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" -H "Content-Type: application/json" \
  -d '{"text": "Write to jane.doe@example.com about IBAN DE89 3704 0044 0532 0130 00.", "policy": "strict"}'
```

The response holds the decision, the redacted text, and each entity's type and offsets, but not the detected values.

```python
from gdpr_shield import GDPRShield   # pip install -e sdk/python

with GDPRShield() as shield:          # reads GDS_CLIENT_API_KEY
    print(shield.redact("Write to jane.doe@example.com").redacted_text)
```

Both integration patterns, errors, timeouts and limits are in the [integration guide](docs/integration-guide.md). The API description is [docs/openapi.json](docs/openapi.json).

## Command line and quality gates

```bash
gdpr-shield redact --text "Write to jane.doe@example.com"
gdpr-shield policy validate policy/policy-strict.yaml
gdpr-shield compare --out reports/comparison.json
gdpr-shield check --criteria eval/gates/regression.yaml   # exit 0 pass, 1 fail, 3 not evaluated
```

[docs/ci-integration.md](docs/ci-integration.md) explains the criteria file, and [.github/workflows/privacy-gate.yml](.github/workflows/privacy-gate.yml) is a working example that also checks that a weakened policy is caught.

## Technology

- **Gateway:** Python 3.12, FastAPI, Pydantic, SQLite
- **Detection:** Presidio, spaCy (`en_core_web_md`, `de_core_news_md`, `fr_core_news_md`), custom recognisers
- **Frontend:** Next.js 16 and React 19, exported as static files that the gateway serves. The built files are committed, so running the gateway does not need Node
- **LLM provider:** Ollama, or the built-in mock
- **Quality and LLMOps:** pytest, a hash-pinned benchmark manifest, detect-secrets, pip-audit, GitHub Actions

## Quick start

Requires Python 3.12. Installation needs network access; the gateway listens on `127.0.0.1` by default.

```bash
git clone https://github.com/akhileshdasari2004/dpdp.git && cd dpdp
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock.txt -r requirements-models.lock.txt
pip install -e . --no-deps
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
python -m gds
```

Open `http://127.0.0.1:8080/ui/` and enter the admin key. For the restricted demonstration, keep both keys set, run `GDS_DEMO_MODE=1 GDS_PORT=8090 python -m gds`, and open `http://127.0.0.1:8090/ui/demo.html`. More detail is in [docs/quick-start.md](docs/quick-start.md).

To use a local model, set `GDS_OLLAMA_MODEL` to one you have already pulled and send requests with `"model": "gds-ollama"`.

### Docker

The image was built and checked on this code on 2026-12-31, **on arm64 under Colima only**: health and readiness, a redaction call, the quality gate and the console, running as a non-root user. It contains no language models: provision them outside it and mount them read-only. No image is published.

```bash
docker build -t gdpr-shield:local .
scripts/provision_models.sh "$HOME/gds-models"
docker run --rm -p 127.0.0.1:8080:8080 -v "$HOME/gds-models":/opt/gds-models:ro \
  -e PYTHONPATH=/opt/gds-models --env-file ./gds.env gdpr-shield:local
```

`gds.env` holds the two keys. See [docs/model-provisioning.md](docs/model-provisioning.md) and [docs/docker-verification.md](docs/docker-verification.md).

## API example

```bash
curl -sS http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "gds-mock", "messages": [{"role": "user", "content": "Reply to jane.doe@example.com about the invoice."}]}'
```

The provider receives a placeholder instead of the address, and the reply to the caller has it restored. A request with a Luhn-valid card number is refused with HTTP 422 `blocked_by_policy`, and nothing is forwarded.

## Evaluation

### Comparison with Microsoft Presidio

`synthetic_compare_v1`: 360 generated documents with 1,084 labelled values, SHA-256 `eb4db3d4394b…`. The Presidio baseline uses only recognisers that ship with Presidio, registered for English, German and French, with the same spaCy models. It is not tuned. [Full report](docs/results/comparison_synthetic_compare_v1_rev15.md) and [method](docs/evaluation-comparison.md).

All labelled types:

| Engine | Precision | Recall | F1 (exact) | Values surviving in whole or part | Over-redaction |
|---|---|---|---|---|---|
| GDPR Shield standard | 69.7% | 75.4% | 72.4% | 24.5% | 3.4% |
| GDPR Shield strict | 65.6% | 75.4% | 70.2% | 18.2% | 6.0% |
| Presidio, built-in recognisers for en/de/fr | 55.2% | 66.0% | 60.1% | 21.0% | 10.0% |
| Presidio, default registry | 52.1% | 61.7% | 56.5% | 25.1% | 10.5% |

Seven types that every setup covers except as noted (name, location, e-mail, phone, IBAN, card, IP address; the default registry detects cards in English only):

| Engine | Precision | Recall | F1 (exact) | Values surviving in whole or part | Over-redaction |
|---|---|---|---|---|---|
| GDPR Shield standard | 69.5% | 79.8% | 74.3% | 15.7% | 3.5% |
| GDPR Shield strict | 69.2% | 79.8% | 74.1% | 15.7% | 3.5% |
| Presidio, built-in recognisers for en/de/fr | 65.2% | 72.4% | 68.6% | 19.5% | 4.8% |
| Presidio, default registry | 64.7% | 70.9% | 67.7% | 21.0% | 4.8% |

Presidio does better on several things. With its recognisers set up it lets fewer values through than GDPR Shield strict in English (17.2% against 18.1%), on JSON, CSV, log and form documents (30.8% against 33.3%), and on birth dates, Spanish DNI, Dutch BSN, names, organisations and phone numbers. It lets fewer through than the GDPR Shield standard profile overall. The data was written by an AI agent told not to read the detector, but for this project, so it is not an independent benchmark, and none of these figures is accuracy on real text.

### Historical benchmarks

All data is synthetic. In these records, **whole-value leakage** is the share of supported gold spans that no single detection covers completely; it is the main measure. Dataset, code and policy hashes are pinned in [eval/benchmark_manifest.json](eval/benchmark_manifest.json) (revision 21), and a test fails if code or policy changes without a new revision. Earlier records are kept.

### Development benchmark: used for tuning

`synthetic_v1` (SHA-256 `5017bdb18be4…`, 705 gold spans) is the set the detector was tuned on. These figures are **not** an estimate of accuracy on new text.

| Profile | Precision | Recall | F1 |
|---|---|---|---|
| `standard` | 0.9171 | 0.9574 | 0.9368 |
| `strict` (default) | 0.9171 | 0.9574 | 0.9368 |

Measured at revision 13. At revision 12, `strict` precision was 0.9000 and F1 0.9278; the difference is the field-label change described in [the comparison method](docs/evaluation-comparison.md#one-change-made-while-building-this).

### Held-out sample

Holdout v6: 600 synthetic documents from an external source, 1,773 supported spans, each configuration measured once ([protocol](docs/holdout-v6-protocol.md), [results](docs/holdout-v6-results.md)).

| Configuration | Whole-value leakage | Exact precision | Exact F1 | Clean texts flagged (of 120) |
|---|---|---|---|---|
| `standard` | 32.26% | 0.5332 | 0.5450 | 11 |
| `strict` (default) | 23.24% | 0.4734 | 0.5119 | 16 |
| `strict` with optional model (experimental, not shipped) | 13.65% | 0.4748 | 0.5465 | 16 |

No clean text was blocked. **The default configuration left about 23% of supported values uncovered on this sample.** It was measured on the release-candidate code and has not been re-run since a later change to language selection for short German and French text.

On this code (2026-12-31) the test suite reports **920 passed, 6 skipped**, and the TypeScript client tests 11 passed. The six skipped tests need the withheld development dataset. What was run by hand, and what was not, is in [the test record](docs/privacy-platform-test-record.md).

## Security and limitations

Controls: separate client and admin keys with no defaults, loopback bind, a provider host allowlist, request and batch limits, per-key rate limiting, and audit rows, logs, metrics and exports that hold metadata only. See [SECURITY.md](SECURITY.md).

Limitations:

- **Detection misses values and also masks ordinary words.** Birth dates with abbreviated months, national ID numbers with no keyword nearby, parts of addresses in CSV rows and `..._API_KEY=` environment variables are missed; see [known failures](docs/evaluation-comparison.md#known-failures-of-gdpr-shield-on-this-set).
- **Values can be hidden from the detector on purpose.** Dashes and invisible characters inside card numbers are handled, but this is not general evasion resistance: a card split in an unusual grouping with other digits beside it can still be missed, and a table of four-digit numbers can be refused as a card by chance. Card numbers split by double spaces or underscores are forwarded. With dots or slashes, the `strict` profile masks them as `UNVALIDATED_PHONE` instead of blocking, and `standard` forwards them. IBANs split by en or em dashes or across two lines are missed or only partly masked. Names inside some JSON values, names in CSV rows (often missed, wholly or partly), digits-only passport numbers (not typed as passports) and `password:` values are also missed.
- **One process.** Detection is CPU-bound and runs one request at a time, so concurrency adds latency, not throughput. A large batch also delays `/health` for as long as it runs (measured at about 2.2 s for a 100,000-character batch), so set probe timeouts accordingly. Run more processes behind a proxy for more throughput; each needs about 1 GB of memory at start and keeps its own rate limit.
- **`redacted_text` is only as good as detection.** Treat it as reduced risk, not as anonymised data.
- **Three languages only.** Text in other languages is not covered. Entity types outside the supported list are only partly covered.
- **Local models can break restoration.** A small model may rewrite a placeholder, which then is not restored.
- **The `standard` profile is weaker.** It forwards low-entropy key-shaped strings and does not redact names or places in replies.
- **Not hardened for public exposure.** DNS rebinding is not handled, and the rate limiter is in memory and per process. No public deployment exists.
- **Evidence exports are not a legal assessment.** [gds/control_map.yaml](gds/control_map.yaml) relates controls to provisions of [Regulation (EU) 2016/679](https://eur-lex.europa.eu/eli/reg/2016/679/oj); it does not establish compliance.
- **The historical datasets are withheld** pending review of key-shaped strings in them. The comparison set is generated, so it runs anywhere.

## Licence

[Apache License 2.0](LICENSE). Third-party components and models keep their own licences: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [docs/license-inventory.md](docs/license-inventory.md). No model weights are distributed. The French model `fr_core_news_md` is LGPL-LR, and the training-data terms of the English and German models are still under review.

One point is open: the author has not yet recorded confirmation of ownership of, and the right to license, all of the project's own code. Until then, treat the grant for that code as unconfirmed.

## Contributing and frontend changes

Issues are welcome. Do not test with real personal data, real credentials or real customer records.

The frontend source is in `frontend/`. To rebuild `gds/static/` (Node 20.9 or later):

```bash
cd frontend
npm ci --ignore-scripts
npm run build
```
