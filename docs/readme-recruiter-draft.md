<!-- Draft for the repository root. It replaces README.md only after the owner approves, and its links are relative to the root. -->

# GDPR Shield

A self-hostable gateway that finds personal data in text, masks or blocks it, and only then forwards the request to an AI
model. It also exports control evidence with the limitations written into it. It is a working prototype. It is not a
production product, and it makes no compliance claim.

## What it does

- **OpenAI-compatible gateway.** `POST /v1/chat/completions` (non-streaming in this release). Clients point at the gateway and send a gateway key.
- **Detection in English, German and French.** Presidio and spaCy, with recognisers for European identifiers, IBAN, card numbers
  that pass a Luhn check, and key-shaped secrets.
- **Policy with allow, mask and block.** Versioned and stored. Three detection profiles: `strict` (the default), `standard`
  (a compatibility option) and `ml` (an optional model, off by default).
- **Evidence export and an evaluation lab.** Metadata only. Every export lists what it does not show.

## How it is built

- **Fail closed.** An unknown route, an unknown policy, a detector error or a failed audit write leads to a refusal. Raw text is
  never forwarded as a fallback.
- **No raw values in storage or logs.** Audit rows, logs and evidence hold metadata only. A test checks this.
- **Request-scoped placeholders.** The map from placeholder to value lives in memory for one request and is cleared in a
  `finally` block. It is never stored.
- **Secure by default.** Binds to `127.0.0.1`. Client and admin keys are required, must be at least 32 characters, and must differ.
  There are no default keys.
- **Reproducible measurement.** A benchmark manifest pins dataset, code and policy hashes. A test fails if the code or policy
  changes without a new manifest revision. Old records are kept, not overwritten.
- **Container image.** Python 3.12, non-root user, no models in the image. The image refuses to start without the spaCy models,
  which the operator mounts.

## Results

Measured on a new, untouched holdout (v6): 600 synthetic-style documents, 1,773 supported gold spans. Measured once. The earlier v5 sample gave the same default leakage, 23.2%.

| Profile | Whole-value leakage | Clean texts flagged (of 120) | Clean texts blocked |
|---|---|---|---|
| standard | 32.3% | 11 | 0 |
| strict (default) | 23.2% | 16 | 0 |
| strict with optional model | 13.7% | 16 | 0 |

The leakage figure is the share of supported personal-data spans that no masking span covers. The strict profile lowers it by
masking card-length and phone-shaped numbers that fail validation, at the cost of more false positives on clean text. Exact
precision and recall are lower under strict, partly because the benchmark's typed matching does not credit those masks. The
full analysis is in [benchmark-comparison-v4.md](docs/benchmark-comparison-v4.md). Detection takes a median of about 7 ms per document
under the default profile, and about 31 to 33 ms with the optional model (single runs, indicative).

These numbers come from synthetic data. They are not an accuracy claim for production traffic.

## Run it locally

```bash
pip install -r requirements.lock.txt -r requirements-models.lock.txt
pip install -e . --no-deps
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
python -m gds                 # listens on 127.0.0.1:8080, profile strict
```

The spaCy models are installed separately with `scripts/provision_models.sh`. See [model-provisioning.md](docs/model-provisioning.md).
Tests need `requirements-dev.lock.txt` and `requirements-models.lock.txt`, then run with `python -m pytest`.

## Status and limits

- Prototype. Not reviewed by counsel. Not approved for production or pilot use.
- Licensed under the Apache License 2.0 (the `LICENSE` file). Third-party components keep their own licences, listed in `THIRD_PARTY_NOTICES.md`.
- Tested on Apple silicon (arm64) with Colima. Not tested on amd64 or Linux.
- The optional model has unresolved training-data terms, so it is not shipped.
- The measured leakage on the default profile is still 23.2%. It is reduced, not solved.

## Documents

- [Detection profiles](docs/detection-profiles.md): what each profile does, how to choose one, and the trade-offs
- [Architecture diagram](docs/architecture-diagram.md)
- [Benchmark comparison](docs/benchmark-comparison-v4.md)
- [Release notes, v4.0.0-rc.1](docs/release-notes-v4.0.0-rc.1.md): commands, verification, measured results and known limitations
- [Optional ML model](docs/optional-ml-model.md): installation, licence, resource use and failure behaviour
- [Threat model and architecture](docs/architecture.md)
