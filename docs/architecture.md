# Architecture — GDPR Shield MVP (proposed)

Status: proposal for approval. Nothing here is implemented yet.

---

## 1. Design principles

1. **One process, one container, one SQLite file.** No Redis, no queue, no separate frontend server.
2. **Fail closed.** Unknown route, unknown entity policy, detector error, or unsupported option → refuse, do not forward.
3. **Raw values never reach storage.** Audit, logs, metrics and evidence export are built from metadata only. A test enforces this.
4. **Detection is pluggable but one default is shipped.** Presidio is the detector; custom recognizers are added to its registry.
5. **Everything is testable offline.** The mock provider and synthetic datasets mean the full test suite and evaluation lab run without Ollama or network access.

---

## 2. Context diagram

```
                      ┌──────────────────────────────────────────────┐
  OpenAI client  ───► │  GDPR Shield (FastAPI, one container)        │ ───► Ollama (local HTTP)
  (app or script)     │                                              │ ───► Mock provider (in-process)
                      │  /v1/*        OpenAI-compatible gateway       │
  Browser  ─────────► │  /ui/*        Static Next.js export           │
  (playground,        │  /admin/*     Policy, evaluation, evidence    │
   dashboard)         │                                              │
                      │  ┌────────────┐ ┌──────────┐ ┌────────────┐   │
                      │  │ Detection  │ │  Policy  │ │  Audit     │   │
                      │  │ (Presidio  │ │  engine  │ │  (SQLite,  │   │
                      │  │  + EU rec.)│ │  (YAML)  │ │  metadata) │   │
                      │  └────────────┘ └──────────┘ └────────────┘   │
                      │  ┌────────────┐ ┌──────────┐                 │
                      │  │ Evaluation │ │ Evidence │                 │
                      │  │ lab        │ │ export   │                 │
                      │  └────────────┘ └──────────┘                 │
                      └──────────────────────────────────────────────┘
                                   │
                              SQLite file (volume)
```

Only one external connection is possible: the provider adapter the operator enables (Ollama on the host or inside Compose). The mock provider makes no network calls.

---

## 3. Components

### 3.1 Gateway API (FastAPI)

| Route | Method | Auth | Purpose |
|---|---|---|---|
| `/v1/chat/completions` | POST | client key | Main gateway path; non-streaming only |
| `/v1/models` | GET | client key | Lists configured gateway model names |
| `/v1/embeddings`, `/v1/responses`, any other `/v1/*` | any | — | Returns 404 `unsupported_route`; never forwarded |
| `/admin/policy` | GET | admin key | Current policy and version |
| `/admin/policy` | PUT | admin key | Replace policy; writes new version |
| `/admin/playground/analyze` | POST | admin key | Detection + decision for a text; no provider call |
| `/admin/playground/run` | POST | admin key | Analyze, mask, call selected provider, restore |
| `/admin/evaluation/run` | POST | admin key | Start evaluation run on committed dataset (synchronous in MVP) |
| `/admin/evaluation/runs` | GET | admin key | Past runs with metrics |
| `/admin/evidence/export` | POST | admin key | Generate JSON and Markdown for a date range |
| `/admin/audit` | GET | admin key | Paginated audit metadata |
| `/health` | GET | none | Liveness only; returns no configuration details |
| `/ready` | GET | none | `ready` or `not_ready` (stored policy parses, audit store answers); no details |
| `/v1/privacy/detect`, `/redact`, `/check`, `/batch` | POST | client key | Standalone privacy API; never calls a provider (section 12) |
| `/v1/privacy/capabilities` | GET | client key | Languages, entity types, selectable policies and limits |
| `/admin/playground/privacy/{detect,redact,check,batch}` | POST | admin key | The same service for the console |
| `/admin/policy/validate` | POST | admin key | Parse a draft policy without saving it |
| `/admin/policy/gate` | GET, POST | admin key | Default criteria; run the quality gate on the stored or a draft policy |
| `/admin/evaluation/engines`, `/compare`, `/reports[...]` | GET, POST | admin key | Engine comparison and stored reports |
| `/admin/metrics`, `/admin/metrics/summary` | GET | admin key | Prometheus text and JSON metrics from audit metadata |
| `/ui/*` | GET | none (static) | Next.js static files; they call `/admin/*` with the admin key entered by the operator |

Two keys from environment variables: `GDS_CLIENT_API_KEY` (gateway traffic) and `GDS_ADMIN_API_KEY` (admin routes). Keys are compared with `hmac.compare_digest`. No key is stored in the database.

### 3.2 Request pipeline

```
request
  │
  ├─ auth (client key)                         → 401 on failure
  ├─ schema + unsupported-field check          → 400 on failure
  ├─ streaming check (stream: true)            → 400 streaming_not_supported
  ├─ normalise text (NFKC, zero-width, width)  → per message
  ├─ detect (Presidio per language)            → entities with spans, types, scores
  ├─ policy decision                           → allow | mask | block per entity
  │     └─ any block                           → 422, audit, stop
  ├─ mask: spans → typed placeholders          → request-scoped map (memory)
  ├─ provider call (Ollama | mock)             → masked messages only
  ├─ restore placeholders in reply             → from map
  ├─ clear map (finally block)                 → always
  ├─ audit metadata insert                     → no values
  └─ response + X-GDS-* headers
```

The map is created in a `try/finally` context manager so that it is cleared on every path, including errors. This is tested (AC-AUD-03).

### 3.3 Detection

- **Engine:** `presidio-analyzer` with one `AnalyzerEngine` per language (`en`, `de`, `fr`), built from an `NlpEngineProvider` configuration that points at spaCy models: `en_core_web_lg` (or `_md` if RAM is limited), `de_core_news_md`, `fr_core_news_md`.
- **Language selection:** request field `language` if present, otherwise the language whose stop words occur most in the message, using spaCy's lists reduced to words that belong to one language only. A message with none of them is analysed as English. One engine is used per message, so send `language` when the caller knows it; multi-language messages are not scanned with all three. The reply is scanned in the language of the last message.
- **Built-in recognizers used:** email, phone, IBAN (checksum), credit card (Luhn), IP, URL, date, plus spaCy NER for PERSON, LOCATION, ORGANIZATION, DATE_TIME.
- **Custom recognizers (ours, in `gds/recognizers/`):**
  - `DE_TAX_ID` — 11-digit Steueridentifikationsnummer with the published check-digit rule.
  - `FR_NIR` — 13 digits + 2-digit key (key = 97 − (number mod 97)), with the Corsican 2A/2B handling as specified.
  - `FR_SIREN` (9 digits, Luhn) and `FR_SIRET` (14 digits, SIREN + NIC, Luhn).
  - `FR_PHONE`, `DE_PHONE` — pattern plus context words in the target language.
  - `DATE_OF_BIRTH` — context-gated date pattern.
  - `API_KEY_LIKE` — prefix patterns (`sk-`, `AKIA`, `ghp_`, etc.); labelled heuristic.
- **Normalisation before detection:** NFKC, removal of invisible characters (Unicode category Cf, U+034F, variation selectors, Hangul fillers), mapping of full-width ASCII to ASCII. Spans are mapped back to original offsets so masking applies to the original text.
- **Score threshold:** `min_score` from policy (default 0.5).
- **Recognizer tests:** each custom recognizer has positive, negative and checksum-failure vectors in `tests/recognizers/`. Vectors are synthetic or from public algorithm examples.

### 3.4 Policy engine

- File: `policy/policy.yaml`, loaded at start-up, validated with Pydantic.
- Stored versions: each `PUT` writes the new YAML into `policy_versions` (SQLite) with a version number and SHA-256 of the content. The live policy is the last version.
- Decision function is pure: `decide(entities, policy) -> Decision` with no I/O. This keeps it unit-testable and supports the playground.
- Modes: `enforce` (apply actions) and `monitor` (record decisions, forward original text; Should-have).
- A detected type the policy does not list uses `default_action`; the default is `mask`. A policy that names a type the detector does not report, repeats a key or has a score outside 0 to 1 is rejected.

### 3.5 Masking and restoration

- Placeholder format: `<TYPE_n>` with `n` the 1-based occurrence number per type within one request (for example `<PERSON_1>`, `<PERSON_2>`). Identical values map to the same placeholder within a request.
- Map: `dict[str, str]` from placeholder to original value, held in a request-scoped object. Never serialised, never logged, never persisted.
- Restoration: exact match on placeholder strings in the provider reply. Placeholders the model altered are left as-is and counted as `unrestored`.
- Known limitation: the model may paraphrase or drop placeholders; restoration rate is reported in the evaluation lab for the mock provider and for Ollama runs done by the operator.

### 3.6 Provider adapters

| Adapter | Behaviour | Network |
|---|---|---|
| `mock` | Deterministic: returns a template reply that echoes the last user message, so placeholders round-trip. Labelled "MOCK" in every response header `X-GDS-Provider: mock`. | None |
| `ollama` | POST to `{OLLAMA_BASE_URL}/api/chat` with `stream: false`; maps the reply into the OpenAI response shape | Operator's Ollama instance only |
| `openai_compatible` (optional, disabled by default) | Configurable base URL and key from environment; not tested against a live service in MVP | Only if enabled |

Adapters implement `async def chat(messages, model) -> ProviderReply`. Timeouts and max response size are enforced. The provider base URL is validated at start-up: only `http(s)`, and `localhost` or private-range hosts unless an explicit flag allows otherwise (reduces SSRF risk from config).

### 3.7 Audit

Table `audit_events`:

| Column | Type | Notes |
|---|---|---|
| `id` | INTEGER PK | |
| `request_id` | TEXT | UUIDv4 |
| `ts_utc` | TEXT | ISO 8601 |
| `route` | TEXT | e.g. `/v1/chat/completions` |
| `status` | INTEGER | HTTP status returned |
| `provider` | TEXT | `mock`, `ollama`, … |
| `model` | TEXT | gateway model name |
| `policy_version` | INTEGER | |
| `language` | TEXT | detected or hinted |
| `entity_counts` | TEXT | JSON object type→count |
| `action_counts` | TEXT | JSON object allow/mask/block→count |
| `restored_count` | INTEGER | |
| `unrestored_count` | INTEGER | |
| `latency_ms` | REAL | |
| `error_code` | TEXT | nullable; code only, never message text from providers |

No column may contain message text, entity values, placeholder maps, provider reply text, IP addresses or user identifiers. A test inspects the schema and fails if a column is added without updating the allow-list in `gds/audit/schema.py`.

Application logs use the same rule: structured JSON with request_id, route, status, latency. Exceptions are logged by class name and code, with content redacted through a logging filter.

### 3.8 Evaluation lab

- Dataset (withheld from this release): `eval/datasets/synthetic_v1.jsonl`, one JSON object per document: `{doc_id, language, text, spans: [{type, start, end}]}`. The dataset is withheld from this release. Its SHA-256 is recorded in `eval/datasets/MANIFEST.json`.
- Runner: calls the same detection and policy functions as the gateway (not HTTP), so the lab measures the real code path minus HTTP overhead. Latency is measured end-to-end for the detection step and reported separately from the provider.
- Scoring: exact span match and type match, plus a lenient overlap metric (≥ 0.5 IoU) reported alongside. Precision, recall, F1 per type and language; micro and macro averages.
- Storage: `eval_runs` table with run id, timestamp, dataset hash, policy version, detector versions, seed, metrics JSON, and environment (Python version, OS, CPU). No document text stored in the run record.
- Honesty: runs are labelled `synthetic`. The UI shows the dataset hash and the number of gold spans per type next to every metric.

### 3.9 Evidence export

- Input: date range, optional provider filter.
- Source data: `audit_events`, `policy_versions`, latest `eval_runs`, environment configuration (bind address, auth mode, providers enabled, version).
- Output: `evidence_<from>_<to>.json` (machine-readable) and `evidence_<from>_<to>.md` (human-readable), built from a single data object so both formats always agree.
- Template: static Markdown template with placeholders; the Limitations section is part of the template and cannot be removed by configuration.
- Control mapping: `gds/evidence/control_map.yaml` lists each engineering control, its GDPR article references (EUR-Lex text), and the phrase "relevant to". Reviewed by a human before release (see implementation plan).

### 3.10 Dashboard and playground (Next.js static export)

- Built with `next build` and `output: 'export'`, producing static HTML/JS/CSS served by FastAPI at `/ui`. No Node.js process runs in production.
- Pages: Playground, Policy, Evaluation, Evidence, Audit (table of metadata), Overview (counts).
- The operator enters the admin key in a settings field; it is kept in `sessionStorage` only and sent as a header. No external fonts or analytics; all assets are local.
- UI library: Tailwind CSS + shadcn/ui components copied into the repo with attribution.
- Responsive breakpoints: single column below 768 px; table views scroll inside their container, not the page.

---

## 4. Data flow and trust boundaries

| Boundary | Data crossing | Control |
|---|---|---|
| Client → Gateway | Raw prompt (may contain personal data) | Client key; TLS termination is the operator's responsibility (documented; localhost by default) |
| Gateway → Detector (in-process) | Raw text | In-process; no network |
| Gateway → Provider | Masked text only | Policy decides; block stops; test AC-API-01 |
| Provider → Gateway | Reply with placeholders | Restore in-process; map cleared |
| Gateway → SQLite | Metadata only | Schema allow-list; AC-AUD-01 |
| Browser → Gateway admin | Playground input (may contain personal data the operator typed) | Admin key; playground does not persist input; no third-party assets |
| Gateway → Evidence files | Aggregates and config | Schema allow-list; forbidden-phrase test |

The playground is the one place where raw personal data appears in a browser. It is typed by the operator for their own testing, shown only to them, and never written to the database.

---

## 5. Deployment

### 5.1 Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m spacy download en_core_web_lg
python -m spacy download de_core_news_md
python -m spacy download fr_core_news_md
pytest
uvicorn gds.app:app --host 127.0.0.1 --port 8080
```

(These are proposed commands. They are not run yet and will be verified during implementation.)

### 5.2 Docker

- One image, multi-stage: stage 1 builds the Next.js static export; stage 2 is `python:3.12-slim` with the Python package, spaCy models and the static UI.
- `docker-compose.yml`: one service `gateway`, port mapped to `127.0.0.1:8080:8080`, volume `./data` for SQLite, environment from `.env` (keys, Ollama URL). Optional Ollama service is commented out by default; the user may run Ollama on the host.
- The image does not contain any API key, model weights for Ollama, or evaluation output.

### 5.3 Sizing

| Component | Approximate memory | Note |
|---|---|---|
| FastAPI + Presidio + en_core_web_lg | 1–1.5 GB | Largest contributor is spaCy `_lg` |
| de / fr `_md` models (loaded on demand) | 200–400 MB each | Load on first use per language |
| SQLite | negligible at MVP volumes | |
| Ollama (optional, operator-run) | depends on model | Operator choice |

These figures are estimates for planning. They must be measured on the target machine and replaced with measured values before any document cites them.

---

## 6. Technology choices and alternatives

| Concern | Choice | Alternatives considered | Reason |
|---|---|---|---|
| API | FastAPI | Flask, Starlette | Pydantic validation, async, OpenAPI for free; prescribed by brief |
| Detection | Presidio + spaCy | Custom regex-only; transformers NER | Presidio is MIT, mature, has IBAN and German recognizers; spaCy has DE/FR models; transformers adds size and licence checks |
| Storage | SQLite | Postgres, DuckDB | Single file, zero infrastructure, prescribed by brief |
| Frontend | Next.js static export + Tailwind + shadcn/ui | Vite SPA; server-rendered Next.js | Prescribed by brief; static export keeps one container |
| Tests | Pytest (+ httpx test client) | unittest | Prescribed by brief; fixtures for eval and recognizers |
| Packaging | Docker multi-stage | Nix, Podman-only | Prescribed by brief |
| Model runtime | Ollama HTTP API | llama.cpp direct, vLLM | Free, local, simple HTTP; prescribed by brief |

---

## 7. Repository layout (proposed)

```
dpdp/
├── README.md                     (to be written during implementation)
├── docs/                         (Phase 1 deliverables)
├── gds/
│   ├── app.py                    FastAPI app factory
│   ├── config.py                 settings from environment
│   ├── api/                      routes: v1 gateway, admin
│   ├── detection/                normalise.py, engine.py, languages.py
│   ├── recognizers/              de_tax_id.py, fr_nir.py, fr_siret.py, ...
│   ├── policy/                   model.py, decide.py, store.py
│   ├── masking/                  mask.py, restore.py, request_map.py
│   ├── providers/                base.py, mock.py, ollama.py
│   ├── audit/                    schema.py, store.py
│   ├── evaluation/               runner.py, metrics.py, store.py
│   └── evidence/                 build.py, templates/, control_map.yaml
├── eval/
│   └── datasets/                 MANIFEST.json records (datasets withheld)
├── policy/                       policy-strict.yaml (default profile), policy.yaml (standard)
├── tests/                        unit, api, recognizers, privacy (AC tests)
├── web/                          Next.js app (static export)
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── THIRD_PARTY_NOTICES.md
└── LICENSE
```

---

## 8. Failure modes and behaviour

| Failure | Behaviour |
|---|---|
| Presidio raises an exception | Request blocked with 503 `detection_unavailable`; audit row written; no forwarding |
| spaCy model missing for a language | Start-up fails for `gateway` mode with a clear message; or language falls back to English only if configured, and the response header shows `X-GDS-Language-Fallback: true` |
| Provider timeout | 504 `provider_timeout`; map cleared; audit row written |
| Provider reply too large | Truncated at configured maximum; 502 `provider_reply_too_large` |
| SQLite locked or full | Recommended (pending approval, threat model §6.2): write a `pending` audit row before forwarding and update it afterwards. If the initial write fails, return 503 and do not forward. Until approved, the audit row is written after the response is built, and a failure returns 503 without releasing the response. |
| Policy file invalid | Start-up refuses; `PUT` returns 422 and does not replace live policy |
| Admin key missing at start-up | Start-up refuses (no default keys) |

---

## 9. Open architecture decisions

| ID | Question | Recommendation |
|---|---|---|
| A1 | Synchronous or background evaluation runs | Synchronous in MVP; dataset is ~200 documents and runs in seconds (to be measured) |
| A2 | Map storage: in-process dictionary vs. short-lived store | In-process, request-scoped; single-worker Uvicorn in MVP (multiple workers would not share the map, which is fine because each request is handled in one worker) |
| A3 | Language detection | Request hint first; stop-word heuristic second; English when uncertain (scanning all three masked far more text without personal data) |
| A4 | Placeholder format | `<TYPE_n>` (readable for the model and the user). Alternative: opaque tokens (safer against model guessing, less readable) |
| A5 | Whether to expose the admin API to non-localhost networks | Not by default; operator must change bind address explicitly |

## 10. Phase 6 additions (2026-12-22)

### 10.1 Restricted demonstration mode

Set `GDS_DEMO_MODE=1` to run the public-demo profile. The developer profile is unchanged and is the default.

- Middleware `_demo_guard` (in `gds/app.py`) returns 404 `unsupported_route` for every path not on the allow list in
  `gds/demo.py` (`DEMO_ALLOWED_EXACT`, prefix `/demo/`). `/ui`, `/ui/` and `/ui/index.html` redirect (307) to
  `/ui/demo.html`, so the operator console is not reachable through the demo.
- Allowed: `/health`, `/ui/landing.html`, `/ui/demo.html`, `/ui/style.css`, the `/ui/_next/static/` scripts that
  `demo.html` itself names (read from the page, so the console's script is not served), `GET /demo/scenarios`,
  `POST /demo/scenarios/{id}/run`, `GET /demo/summary`.
- A run takes no visitor text. It analyses one of ten fixed synthetic scenarios (`gds/demo.py`) through the real
  detection, policy and gateway path, with the provider fixed to the labelled mock. Responses show the original text,
  detections and actions, the provider input, the simulated reply, the restored reply and the audit ID.
- A blocked run returns 422 `blocked_by_policy` with the detections, and nothing is forwarded.
- `RunLimiter` allows 30 runs per minute per process (429 `rate_limited` beyond that).
- `GET /demo/summary` counts audit rows for route `/demo/run` only. It contains no text.
- Keys remain mandatory in demo mode (no defaults).

### 10.2 Request handling order and failure semantics

1. `_limit_body`: any `Transfer-Encoding` → 411 `length_required`; `Content-Length` over `max_body_bytes` (256,000) → 413.
2. Client or admin key check (403 for the wrong key class, 401 for none).
3. Detection, then policy decision.
4. Blocked: audit row written first. If the audit write fails → 503 `audit_unavailable`.
5. Allowed: audit row written **before** forwarding. If it fails → 503 `audit_unavailable`, nothing forwarded.
6. Provider call (timeout 30 s → 504 `provider_timeout`; other provider errors → 502).
7. Reply scan for structured identifiers, then restoration of issued placeholders only. The placeholder map is cleared in `finally`.
8. Final audit update. If it fails → 503 `audit_unavailable`, and the reply is **withheld**. The masked request has already been sent, so the row stays pending.

### 10.3 Evidence export

Writes go to 0600 files in a 0700 directory. A failed write removes both partial files and returns 500
`export_write_failed`. The OS error text is not returned.

### 10.4 Container start

The Dockerfile starts the package entry point (`python -m gds`) with `GDS_BIND=0.0.0.0` set inside the container.
The release image `gds-shield:v4.0.0-rc.2` was built and checked on 2026-12-28 (arm64, Colima); see `docs/release-notes-v4.0.0-rc.2.md`. It installs the 67 runtime pins in `requirements.lock.txt` with `--no-deps`. The spaCy models are supplied from outside the image, and the spaCy model wheels are pinned by URL and SHA-256 in `requirements-models.lock.txt`.

### 10.5 Revised data-flow note

The demo adds no new trust boundary. Its only new input is the scenario identifier, which is checked against a fixed list.

## 11. Phase 7 additions (2026-12-28, branch v2-hardening)

### 11.1 Request path with the Phase 7 controls

```
client ──► framing checks (411 / 400 bad_framing / 415 / 413)
           │
           ▼
      client-key authentication ──► per-key token bucket (429 rate_limited, audited without the key)
           │
           ▼
      normalise (NFKC, zero-width removal, full-width map)
           │
           ▼
      detection
        ├─ production: Presidio recognisers + spaCy (en, de, fr) + EU recognisers
        ├─ strict profile only: low-entropy credential shapes (API_KEY_LIKE)
        └─ optional, off by default: alternative NER union (PERSON, LOCATION only;
           added only where no production span overlaps; digit and edge rules applied)
           │
           ▼
      policy (allow / mask / block, versioned; strict profile never weaker than standard)
           │  block ──► 422 blocked_by_policy, nothing forwarded
           ▼
      audit pending (metadata only; fails closed)
           │
           ▼
      masking with a per-request nonce: <TYPE_N_NONCE>, map held in memory, cleared in finally
           │
           ▼
      egress allowlist check (start-up) ──► provider (Ollama on loopback, or an allowlisted https host)
           │
           ▼
      reply screening (structured identifiers; NER types under the strict profile)
           │
           ▼
      restore only this request's placeholders ──► audit final ──► client
```

### 11.2 What changed in components

| Component | Change in Phase 7 | Where it is tested |
|---|---|---|
| `gds/masking.py` | Placeholder nonce (12 hex characters) per request; restoration only for that request's map | `tests/test_masking.py`, `tests/test_hardening.py`, `tests/test_security_v2.py` |
| `gds/detection.py` | `Detection.source`; strict credential spans behind `strict_credentials`; optional NER union (`Detector(ner_model=...)`) | `tests/test_detection.py`, `tests/test_ner_optional.py` |
| `gds/ner_model.py` (new) | Lazy, local-only loader for the optional model; errors never include text or paths | `tests/test_ner_optional.py` |
| `gds/config.py` | `validate_provider_url` with the allowlist; `GDS_NER_MODEL_DIR`; `GDS_RATE_LIMIT_PER_MINUTE` | `tests/test_config.py` |
| `gds/ratelimit.py` (new) | Token bucket keyed by SHA-256 of the client key; bounded to 1024 identities | `tests/test_security_v2.py` |
| `gds/app.py` | Framing checks in `_limit_body`; client limiter after authentication; optional model loaded at start-up, fail closed | `tests/test_security_v2.py`, `tests/test_ner_optional.py` |
| `policy/policy-strict.yaml` | Every standard action matched or exceeded; `strict_credentials: true`; reply NER scanning on | `tests/test_policy_strict.py` |

### 11.3 Deployment notes

- The core dependency set is unchanged. The optional model needs `requirements-optional-ner.txt` (torch 2.16.0, transformers 4.57.6, both tested) and a local copy of the model directory.
- Docker: the image has not been built in Phase 7, because no container runtime is installed (see `docs/release-validation-v3.md`). Later builds are recorded in the release notes for each release candidate.

## 12. API-first privacy platform (2026-12-31)

One detector and one policy engine now serve four surfaces:

```mermaid
flowchart LR
  app[Your application] -->|/v1/chat/completions| gw[Gateway: mask, call, restore]
  app -->|/v1/privacy/*| api[Privacy API: detect, redact, check, batch]
  ci[CI pipeline] -->|gdpr-shield check| cli[CLI and quality gate]
  op[Operator console] -->|/admin/*| adm[Policy, evaluation, metrics]
  gw --> core[Detector + policy]
  api --> core
  cli --> core
  adm --> core
  gw --> prov[Mock or Ollama]
  gw --> audit[(Audit metadata)]
  api --> audit
  adm --> audit
```

| Component | Files | Notes |
|---|---|---|
| Privacy API | `gds/privacy_api.py` | Typed models; one audit row per request; all or nothing for a batch |
| Evaluation | `gds/evalkit/` | Engine adapters, metrics, reports, gate, comparison fixture |
| Admin evaluation routes | `gds/evaluation_api.py` | Fixed engine and dataset names only; one run at a time |
| Metrics | `gds/metrics.py` | Aggregated from the audit table |
| CLI | `gds/cli.py` | In process; no server needed |
| SDKs and examples | `sdk/`, `examples/` | Not published to any registry |
| API description | `docs/openapi.json` | Generated by `gdpr-shield openapi`; a test keeps it current |

The standalone API redacts irreversibly. It returns no placeholder map and there is no restore route. Restoration
exists only inside one gateway request, as before.

