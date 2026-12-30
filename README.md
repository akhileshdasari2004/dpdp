# GDPR Shield

**An experimental, self-hosted AI privacy gateway for detecting, masking and controlling sensitive information in LLM applications.**

It sits between an application and an OpenAI-compatible chat endpoint, finds personal data in English, German and French text, applies an allow, mask or block policy, and forwards only what the policy lets through.

> **Status:** experimental open-source portfolio project. Not approved for pilot or production use. It does not by itself make an application compliant with the GDPR, and it is not a certification or legal assessment.

[![Download the 42-second GDPR Shield film](docs/media/gdpr-shield-launch.jpg)](docs/media/gdpr-shield-launch.mp4?raw=true)

The film uses synthetic data and is narrated with an AI voice. It downloads as an MP4.

## The problem

Prompts sent to a language model often carry names, e-mail addresses, phone numbers and bank details that the model does not need. GDPR Shield is a privacy engineering control for that boundary: it applies data minimisation and pseudonymisation before a request leaves your machine, and keeps metadata-only evidence of what it did.

## Capabilities

- **OpenAI-compatible API.** `POST /v1/chat/completions`. Streaming is not supported and is refused.
- **Multilingual PII detection** in English, German and French, using Presidio, spaCy and custom recognisers for European identifiers (German tax ID, French NIR, SIREN and SIRET, IBAN, postcodes, written dates of birth, key-shaped strings). The `strict` profile covers 23 entity types.
- **Policy enforcement.** Versioned allow, mask and block rules. A blocked request is never forwarded. `strict` is the default profile and `standard` is available with `GDS_PROFILE=standard`.
- **Reversible pseudonymisation.** Values become placeholders such as `<EMAIL_ADDRESS_1_3f9a0c2b7d1e>`, unique to the request. The mapping is held in memory for that request only, and only its own placeholders are restored in the reply.
- **Fail closed.** An unknown route or policy, a detector error or a failed audit write ends in a refusal, never in raw text being forwarded.
- **Evidence and evaluation.** Metadata-only audit rows, an evidence export that states its own limitations, and an evaluation lab for synthetic data.
- **Providers.** A clearly labelled mock provider, and an adapter for a local Ollama model.

## Product tour

The operator console has Overview, Privacy Playground, Request Inspector, Policy Studio, Privacy Evidence, Evaluation Lab, Integration Guide and API Reference. All screenshots use synthetic data.

**Privacy Playground:** what the application sends, beside what the provider receives.

![Privacy Playground: the text an application sends beside the masked text the provider receives](docs/screenshots/playground.png)

**Overview:** recent requests, outcomes and detections, from metadata only.

![Overview screen with request counts, outcomes and detections by type](docs/screenshots/overview.png)

**Policy Studio:** the action and minimum score for each entity type, with version history.

![Policy Studio with allow, mask and block rules per entity type](docs/screenshots/policy-studio.png)

**Interactive demonstration:** fixed synthetic scenarios against the real detection and policy code, with a mock provider and no admin routes. It runs locally; there is no hosted demo.

![Restricted demonstration showing detected values, the masked text and the restored reply](docs/screenshots/demo.png)

## Architecture

![Request path and trust boundaries: application, gateway, detection, policy, provider and metadata-only audit](gds/static/architecture.svg)

The component design is in [docs/architecture.md](docs/architecture.md), and the threat model is in [docs/threat-model.md](docs/threat-model.md).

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

The container was built and checked **at tag `v4.0.0-rc.2`, on arm64 under Colima only**. It has not been rebuilt for the current `main`. The image contains no language models: provision them outside it and mount them read-only.

```bash
git checkout v4.0.0-rc.2
docker build -t gds-shield:v4.0.0-rc.2 .
scripts/provision_models.sh "$HOME/gds-models"
docker run --rm -p 127.0.0.1:8080:8080 -v "$HOME/gds-models":/opt/gds-models:ro \
  -e PYTHONPATH=/opt/gds-models --env-file ./gds.env gds-shield:v4.0.0-rc.2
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

All data is synthetic. **Whole-value leakage** is the share of supported gold spans that no single detection covers completely; it is the main measure. Dataset, code and policy hashes are pinned in [eval/benchmark_manifest.json](eval/benchmark_manifest.json) (revision 12), and a test fails if code or policy changes without a new revision. Earlier records are kept.

### Development benchmark: used for tuning

`synthetic_v1` (SHA-256 `5017bdb18be4…`, 705 gold spans) is the set the detector was tuned on. These figures are **not** an estimate of accuracy on new text.

| Profile | Precision | Recall | F1 |
|---|---|---|---|
| `standard` | 0.9171 | 0.9574 | 0.9368 |
| `strict` (default) | 0.9000 | 0.9574 | 0.9278 |

### Held-out sample

Holdout v6: 600 synthetic documents from an external source, 1,773 supported spans, each configuration measured once ([protocol](docs/holdout-v6-protocol.md), [results](docs/holdout-v6-results.md)).

| Configuration | Whole-value leakage | Exact precision | Exact F1 | Clean texts flagged (of 120) |
|---|---|---|---|---|
| `standard` | 32.26% | 0.5332 | 0.5450 | 11 |
| `strict` (default) | 23.24% | 0.4734 | 0.5119 | 16 |
| `strict` with optional model (experimental, not shipped) | 13.65% | 0.4748 | 0.5465 | 16 |

No clean text was blocked. **The default configuration left about 23% of supported values uncovered on this sample.** It was measured on the release-candidate code and has not been re-run since a later change to language selection for short German and French text.

The full test suite reports **396 passed, 6 skipped** at commit `f6f4d43`. The six skipped tests need the withheld development dataset.

## Security and limitations

Controls: separate client and admin keys with no defaults, loopback bind, a provider host allowlist, request size limits, per-key rate limiting, and audit rows, logs and exports that hold metadata only. See [SECURITY.md](SECURITY.md).

Limitations:

- **Detection misses values and also masks ordinary words.** Phone numbers that fail format validation are missed. In the screenshot above, the word "IBAN" is labelled as an organisation.
- **Three languages only.** Text in other languages is not covered. Entity types outside the supported list are only partly covered.
- **Local models can break restoration.** A small model may rewrite a placeholder, which then is not restored.
- **The `standard` profile is weaker.** It forwards low-entropy key-shaped strings and does not redact names or places in replies.
- **Not hardened for public exposure.** DNS rebinding is not handled, and the rate limiter is in memory and per process. No public deployment exists.
- **Evidence exports are not a legal assessment.** [gds/control_map.yaml](gds/control_map.yaml) relates controls to provisions of [Regulation (EU) 2016/679](https://eur-lex.europa.eu/eli/reg/2016/679/oj); it does not establish compliance.
- **Datasets are withheld** pending review of key-shaped strings in them, so the Evaluation Lab cannot record a new run.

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
