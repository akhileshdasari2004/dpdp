# Threat Model — GDPR Shield MVP

Status: Phase 1 draft. Method: STRIDE per component, plus LLM-specific threats, with lessons from public competitor READMEs. Each threat has an ID, a mitigation, a test or verification step, and a residual risk.

This document describes **security and privacy threats to the software**. It is not a DPIA and does not assess the lawfulness of any processing.

---

## 1. Assets

| ID | Asset | Why it matters |
|---|---|---|
| A-1 | Raw prompts and their personal data | Core data protected by the gateway |
| A-2 | Placeholder-to-value map (request-scoped) | Re-identifies masked values |
| A-3 | Client API key and admin API key | Grants gateway use and policy changes |
| A-4 | Policy files and policy version history | Determines what is masked or blocked |
| A-5 | Audit metadata in SQLite | Evidence and investigation source; must not contain values |
| A-6 | Evidence export files | Shared with reviewers; must not contain values |
| A-7 | Provider credentials (optional OpenAI-compatible) | Cost and access |
| A-8 | Container image and dependencies | Supply chain |

## 2. Trust boundaries and actors

| Actor | Trust level |
|---|---|
| Operator (runs the gateway, holds admin key) | Trusted, but can misconfigure |
| Client application (holds client key) | Semi-trusted: sends prompts that may be hostile |
| End user typing into client application | Untrusted: may attempt prompt injection and data exfiltration |
| Browser of the operator (dashboard) | Trusted device, untrusted page content (XSS risk from displayed text) |
| Provider (Ollama on host, or optional external API) | Semi-trusted: processes masked data; may echo or refuse |
| Network between gateway and provider | Untrusted if external |
| Other processes on the same machine | Untrusted |

## 3. Data-flow diagram (summary)

```
Client ──(client key, raw prompt)──► Gateway ──(masked prompt)──► Provider
   ▲                                    │  │
   └──(restored reply)──────────────────┘  └──(metadata only)──► SQLite
Operator browser ──(admin key)──► /admin/* (playground: raw text, transient)
```

Trust boundaries crossed by raw personal data: Client → Gateway (expected), and Browser → Gateway (playground, operator-entered test text). Raw data must not cross Gateway → Provider, Gateway → SQLite, or Gateway → logs/exports.

---

## 4. Threats and mitigations

Severity uses a simple scale: **High** (exposure of personal data or loss of control), **Medium** (degraded control or evidence quality), **Low** (inconvenience or minor information leak).

### 4.1 Confidentiality of personal data

| ID | Threat | STRIDE | Sev. | Mitigation in design | Verification | Residual |
|---|---|---|---|---|---|---|
| T-01 | Personal data not detected reaches the provider (false negative) | Information disclosure | High | Presidio + EU recognizers + NER; policy default `mask`; known-gap statement; evaluation lab reports recall per type | Evaluation lab run; AC-DET-01 | **High, inherent**: detection is statistical. Must be stated in every output. |
| T-02 | Raw values written to audit DB, logs or exports | Information disclosure | High | Schema allow-list; logging filter; no values in models; forbidden-content scan | AC-AUD-01, AC-AUD-02, AC-EVID-02 | Low once tests pass |
| T-03 | Placeholder map persists beyond request or is shared across requests | Information disclosure | High | Request-scoped object; `finally` clear; no global dict; no persistence | AC-AUD-03 + unit test that map object is unreachable after response | Low |
| T-04 | Model echoes or reconstructs masked values from context or training data | Information disclosure | Medium | Masking before provider; placeholders not guessable from values; note for model outputs | Documented; mock provider cannot test model memory | **Medium**: outside control of gateway |
| T-05 | Model names masked categories in a refusal (metadata leakage) | Information disclosure | Low | Documented from PrivGuard findings; not mitigated in MVP | Note in limitations | Medium |
| T-06 | Playground input persisted or sent to third-party assets | Information disclosure | High | Playground input not stored; no external fonts/analytics; CSP header restricting origins to self | Test: static check of UI bundle for external hosts; CSP header test | Low |
| T-07 | Provider reply contains personal data it generated (not from input) | Information disclosure | Medium | Recommended: scan provider replies with the same detector and apply `block` or `mask` (decision requested, §6.1). Not in the MVP unless approved. | Test with synthetic reply containing an IBAN, once output scanning is approved | Medium: detection on output is also statistical |
| T-08 | Mock provider or Ollama logs prompts on the host | Information disclosure | Medium | Documented operator responsibility; GDS does not add prompts to its own logs | Log scan test | Operator-dependent |
| T-09 | Evidence export leaks configuration secrets (keys, paths) | Information disclosure | High | Export builder allow-lists fields; keys never read into export data | Test: export contains none of the env var values seeded in test | Low |
| T-10 | Dataset used for evaluation contains real personal data | Information disclosure | High | Dataset generated by seeded script from synthetic pools; checksum-valid identifiers only from public examples; manifest with hash and generation method | Manual review checklist; generator has no real-data input path | Low |

### 4.2 Authentication, authorisation and configuration

| ID | Threat | STRIDE | Sev. | Mitigation | Verification | Residual |
|---|---|---|---|---|---|---|
| T-11 | Unauthenticated policy write disables masking (seen in gateway-patterns wrapper) | Tampering, EoP | High | Admin key required on all `/admin/*`; policy writes audited with version; live policy only changes on valid write | AC-API-04, AC-POL-03 | Low |
| T-12 | Gateway reachable from untrusted network (seen in PrivAiTe default `0.0.0.0`) | Spoofing, Info disclosure | High | Default bind `127.0.0.1`; Compose maps to localhost; key required even on localhost | AC-API-05 | Medium if operator changes bind; documented |
| T-13 | Weak or default keys used | Spoofing | High | No default keys; start-up refuses if keys missing or shorter than 32 characters | Test start-up failure | Low |
| T-14 | Audit write failure silently drops accountability record | Repudiation | Medium | Fail closed: if the audit insert fails, the response is not returned (503) and the request is not forwarded when the audit write precedes forwarding. **Decision for approval:** write a "pending" audit row before forwarding, update after. | Fault-injection test with read-only DB | Low |
| T-15 | Operator changes policy to weaken rules without trace | Repudiation | Medium | Policy version and SHA-256 recorded; evidence export lists versions in use | AC-POL-04 | Low |
| T-16 | Client key used to call admin routes | EoP | High | Separate keys; admin routes check admin key only | Test: client key on `/admin/policy` → 403 | Low |
| T-17 | Timing attack on key comparison | Spoofing | Low | `hmac.compare_digest` | Code review | Low |
| T-18 | Keys in Git, Docker image or logs | Info disclosure | High | `.env` in `.gitignore`; `.env.example` with placeholders; image has no secrets; log filter masks `Authorization` header | Secret scan in CI (gitleaks-compatible patterns, if licence cleared) and manual check | Low |

### 4.3 Input handling and availability

| ID | Threat | STRIDE | Sev. | Mitigation | Verification | Residual |
|---|---|---|---|---|---|---|
| T-19 | Bypass by unsupported route (`/v1/responses`, `/v1/embeddings`) (seen in gateway-patterns) | Info disclosure | High | Route allow-list; everything else 404; tests | AC-API-03 | Low |
| T-20 | Bypass by `stream: true` or unknown fields carrying text | Info disclosure | High | Streaming rejected; unknown top-level and message fields rejected (400) rather than ignored | Schema tests with extra fields | Low |
| T-21 | Bypass by evasion: invisible characters, dash separators, homoglyph, full-width characters | Info disclosure | High | Before detection: NFKC, removal of format characters (Unicode Cf), U+034F, variation selectors and Hangul fillers, with offsets mapped back to the original; Unicode dashes accepted between card digits, and unbroken numbers and the printed card layouts tried separately from digits beside them (`tests/test_card_separators.py`) | AC-DET-04 | **Medium**: homoglyphs beyond NFKC are not covered; card numbers split by dots, slashes, underscores or repeated spaces are not blocked; IBANs split by en or em dashes or line breaks can be missed; a card split in an unusual grouping beside other digits can be missed; a table of four-digit numbers can match a card layout by chance and be refused |
| T-22 | Bypass by encoding (base64, URL-encoded, split across messages) | Info disclosure | Medium | Not mitigated in MVP; documented | Known-gap test that asserts documented behaviour | **Medium–High** |
| T-23 | Bypass through tool-call arguments or function outputs | Info disclosure | Medium | MVP scans message `content` strings; tool-call arguments scanned if present; documented gap for nested structures | Test with tool-call argument | Medium |
| T-24 | Denial of service via huge payloads or ReDoS in custom regex | DoS | Medium | Max request body (e.g. 256 KB, configurable); max messages; regexes reviewed for catastrophic backtracking; detection timeout | Load test with synthetic large input (to be run) | Medium |
| T-25 | Prompt injection in the user's text tries to change gateway behaviour | Tampering | Medium | Gateway does not interpret prompt content as instructions; policy is server-side only; no tool execution | Test: injected text containing "disable masking" has no effect on policy | Low for gateway; **high for the downstream model**, which is out of scope |
| T-26 | Provider reply oversized or slow | DoS | Low | Timeouts and max reply size | Mock delay test | Low |
| T-27 | SSRF via configurable provider base URL | SSRF | Medium | URL validation; only configured hosts; private ranges need explicit flag | Config validation tests | Low |
| T-28 | Unsafe deserialisation of policy YAML | Tampering | Medium | `yaml.safe_load` only; schema validation with Pydantic | Test with YAML tags payload | Low |

### 4.4 Web dashboard

| ID | Threat | STRIDE | Sev. | Mitigation | Verification | Residual |
|---|---|---|---|---|---|---|
| T-29 | XSS through displayed prompt text or audit data | Tampering | High | React default escaping; no `dangerouslySetInnerHTML`; CSP `default-src 'self'`; test payloads with `<script>` in playground | Static grep for `dangerouslySetInnerHTML`; CSP test | Low |
| T-30 | CSRF on admin POST routes | Tampering | Medium | Admin key in header (not cookie); no cookie-based session; CORS disabled | Test: no cookie auth; CORS header absent | Low |
| T-31 | Admin key kept in browser storage | Info disclosure | Medium | `sessionStorage` only, cleared on tab close; documented; no localStorage | Code check | Medium: any XSS would read it (mitigated by T-29) |
| T-32 | Clickjacking the admin UI | Tampering | Low | `frame-ancestors 'none'` header | Header test | Low |

### 4.5 Supply chain and dependencies

| ID | Threat | STRIDE | Sev. | Mitigation | Verification | Residual |
|---|---|---|---|---|---|---|
| T-33 | Malicious or vulnerable dependency | Tampering | High | Pin versions in lock file; use well-known packages only; `pip-audit` and `npm audit` run locally (free tools) | Run before release; record output | Medium |
| T-34 | spaCy model downloaded from unverified source | Tampering | Medium | Install from official `spacy download` command; record model version and hash in `THIRD_PARTY_NOTICES.md` | Manual check | Low |
| T-35 | Licence incompatibility | Legal | Medium | Licence table in competitor analysis; `THIRD_PARTY_NOTICES.md` generated and reviewed | AC-DOC-03 | Low |
| T-36 | Container base image vulnerabilities | Tampering | Medium | Slim base image; rebuild before release; no root user in container | Manual scan with local tools | Medium |
| T-37 | Reuse of BSL-licensed code | Legal | High | Code reuse prohibited by the project's reuse policy; reviewer checks | Review checklist | Low |

### 4.6 Evidence and claims (integrity of the product's own statements)

| ID | Threat | STRIDE | Sev. | Mitigation | Verification | Residual |
|---|---|---|---|---|---|---|
| T-38 | Evidence export read as proof of compliance | (Misuse) | High | Mandatory limitations section; "not a certification" statement; control mapping labelled "relevant to" | AC-EVID-01, AC-EVID-02 | Medium: users may still misread |
| T-39 | README or UI overclaims accuracy or compliance | (Misuse) | High | Forbidden-phrase test; metrics always shown with dataset hash and "synthetic" label | AC-DOC-02 | Low |
| T-40 | Evaluation numbers altered or cherry-picked | Tampering | Medium | Runs stored with seed, dataset hash, policy version; runs are append-only in MVP | AC-EVAL-01 | Medium: operator could delete runs |
| T-41 | Synthetic-data results mistaken for real-world performance | (Misuse) | High | Labels on every metric; limitation text | AC-EVAL-02 | Medium |

### 4.7 Privacy-specific risks of the product itself

| ID | Threat | Sev. | Mitigation | Residual |
|---|---|---|---|---|
| T-42 | Audit metadata enables re-identification (rare combinations of entity counts plus timestamps) | Medium | Only counts, no user identifiers; retention setting (default 90 days, configurable); export aggregates by day | Low–Medium |
| T-43 | SQLite file on a shared volume read by other processes | Medium | Documented; file permissions set to 600 at creation; encryption at rest deferred to Phase 2 | Medium |
| T-44 | Pseudonymised data mistaken for anonymous data by adopters | High | Documentation (Art. 4(5), Recitals 26 and 28 summarised in PRD §8); UI label "pseudonymised" | Medium |

---

## 5. LLM-specific threats (summary)

| Threat | Notes |
|---|---|
| Placeholder confusion | Model may output placeholders differently (case changes, extra spaces). Restoration uses exact match; unrestored count reported. |
| Hallucinated personal data | Model may generate new personal data in the reply. The output scan (§6.1) addresses detection only. |
| Over-refusal | Model may refuse masked requests; this is utility loss, not a leak. The evaluation lab does not measure utility in MVP. |
| Indirect injection via retrieved documents | Out of MVP scope (no RAG). Documented. |

## 6. Decisions requested from the user (security-related)

### 6.1 Output scanning
Recommendation: scan provider replies with the same detector and apply `block` for high-risk identifiers (IBAN, tax ID, NIR, card number) and `mask` for others. Costs a second detection pass; measured in the evaluation lab. Approval needed because it changes latency and UX.

### 6.2 Audit before forward (T-14)
Recommendation: write a `pending` audit row before forwarding to the provider, then update it with the outcome. Cost: one extra SQLite write per request. Benefit: a forwarded request always has a record. Approval needed.

### 6.3 Keys in the Docker image
Recommendation: no keys in the image; keys from `.env` at run time. Already in the design.

## 7. Verification plan

| Area | Method | When |
|---|---|---|
| Unit and API tests | Pytest | Every change |
| Privacy tests (AC-AUD-01, AC-EVID-02, AC-DOC-02) | Pytest with seeded synthetic values | Every change |
| Detection regression | Evaluation lab with fixed seed | Before each release |
| Dependency audit | `pip-audit`, `npm audit` (free) | Before release |
| Container check | Build image; verify no secrets with a grep over image layers; run as non-root | Before release |
| Browser checks | Manual pass in local browser; accessibility keyboard pass | Before release |
| Evasion cases | Test set in `tests/privacy/test_evasion.py` | Every change |

No external penetration test is planned for MVP. Anything beyond local tooling is a Phase 2 decision.

## 8. Residual risk statement

After the MVP mitigations, the highest residual risks are:
1. **False negatives** in detection (T-01), by design of statistical detection.
2. **Encoding and split-value bypasses** (T-22).
3. **Model behaviour** on the provider side (T-04, T-05, T-25 downstream).
4. **Misreading of evidence exports** (T-38) and synthetic metrics (T-41).
5. **Operator misconfiguration**, for example changing the bind address or sharing the SQLite file (T-12, T-43).

The product must say these in its README, its playground, and its evidence export. None of them is solved by this design, and the design does not claim to solve them.

## Phase 3 additions (2026-12-22)

Status after Phase 3 testing. "Mitigated" means a test covers the control. "Open" means no control, or a measured gap.

| ID | Threat | Control | Status | Evidence |
|---|---|---|---|---|
| T-45 | Provider invents a person, place or organisation name in its reply and it reaches the client | Standard profile: NER-only types are **not** redacted in replies (`REPLY_UNSCANNED_TYPES`), because of NER false positives on ordinary words. The default strict profile redacts them, except in the built-in mock's exact echo of the last user message (checked by provider type and whole-reply equality). | **Accepted residual risk** (standard profile) | `test_name_in_reply_is_not_redacted_but_structured_value_is`; live run |
| T-46 | Provider invents a structured identifier (email, phone, IBAN, card, IP, key) in its reply | Reply scanning. Block-action values stop the response (502). Mask-action values become `[REDACTED:TYPE]`. | Mitigated | `test_new_sensitive_value_in_reply_is_redacted`, `test_blocked_value_in_reply_stops_the_response` |
| T-47 | Provider echoes a placeholder from another request or a made-up placeholder, so the wrong value is restored | Only placeholders issued by this request's map are restored. Others become `[UNRESOLVED]`. Single-pass restoration. | Mitigated | `test_placeholder_from_another_request_is_not_restored`, `test_only_issued_placeholders_are_restored` |
| T-48 | Concurrent requests mix values | Per-request map. Map closed in `finally`. | Mitigated (single process only) | `test_concurrent_requests_never_see_each_others_values` |
| T-49 | A stale map reference is used after the request ends | `RequestMap.clear()` closes the map; every later call raises `MapClosedError`. | Mitigated | `test_request_map_is_closed_and_empty_after_success`, `..._after_provider_failure`, `test_closed_map_refuses_every_operation` |
| T-50 | Provider exception message or traceback carries a sensitive value into the response or logs | Fixed error codes, raised `from None`. Generic catch around provider, masking and reply steps. | Mitigated | `test_provider_exception_cannot_leak_values` (checks response and DB bytes) |
| T-51 | Privacy engine fails and the request continues unscanned | Detection, masking, reply-scan and stored-policy failures return 503 and send nothing. | Mitigated | `test_detection_failure_sends_nothing`, `test_masking_failure_sends_nothing_and_closes_map`, `test_invalid_stored_policy_fails_closed`, `test_reply_scan_result_is_not_returned_when_scan_fails` |
| T-52 | European government and financial identifiers not detected (passport, NL BSN, UK NINO, BIC, ES DNI, IT codice fiscale) and sent to the provider | None in the detector. Policy default action is mask, but the value is never found. | **Open. Launch blocker.** Measured: 52 of 71 sensitive spans leaked (73.2%) on `heldout_v1`. | `docs/results/heldout_v1_baseline.json` |
| T-53 | Context words for date of birth, German tax ID and key-like strings miss common phrasings ("born", "dob:", "tax ref", "key") | None yet. Recorded as a measured gap. | **Open** (DATE_OF_BIRTH 0 detections; DE_TAX_ID recall 0.18; API key recall 0.67) | `docs/results/heldout_v1_tables.md` |
| T-54 | Full-width digits and grouped spacing in SIRET and similar values are missed | None yet | **Open** (FR_SIRET recall 0.43, cause not fully diagnosed) | same |
| T-55 | Verbatim leakage check undercounts (partial masking, split values) | Stated as a limitation. The measured leak rate is a floor. | Accepted, documented | the development record (not in this release) section 5 |
| T-56 | Reply scanning false positives degrade answers | Standard profile: limited to structured types. Strict profile (default): names, places and organisations are also redacted, so ordinary words in a real model's reply can be replaced, more often in German and French. Redaction count recorded per request in the audit table. | **Open** for the strict profile; accepted for standard | audit column `reply_redacted_count` |
| T-57 | Model writes a placeholder-like token the user wrote themselves, and it is replaced by `[UNRESOLVED]` | Accepted. The gateway cannot tell a user's literal `<X_1>` from an issued placeholder. | Accepted, documented | `test_only_issued_placeholders_are_restored` |
| T-58 | Audit rows for blocked requests cannot be joined to the client response (no request-id header on error responses) | Add the request id to error bodies in a later phase. Not changed in Phase 3. | Open, low | the development record (not in this release) section 3 |
| T-59 | Ollama model output is unsafe or wrong (quality, not privacy) | Output is treated as untrusted and scanned. Quality is not evaluated. | Accepted | — |

Open items that block launch: T-52 (identifier coverage) and the Docker validation gap. Both are recorded in the development record (not in this release).

---

## Phase 3.1 additions (T-60 to T-65)

| ID | Threat | Control | Status |
|---|---|---|---|
| T-60 | A validated identifier is lost or mis-typed because a statistical NER span or a generic card hit overlaps it (for example a 14-digit Luhn-valid SIRET scored as CREDIT_CARD, which would block the request). | Overlap order: anchored identifiers outrank NER and generic hits; digit-only NER spans dropped (`gds/detection.py`). Regression test for SIRET. | Mitigated for tested shapes. Other overlaps are possible. |
| T-61 | A refused request cannot be tied to its audit row, so operators cannot investigate a block. | Request id attached to every GatewayError as `error.request_id` and `X-GDS-Request-Id`; generated server-side (`gds/app.py`). Tests check the id matches the audit row. | Closed (was T-58 / P3-14). |
| T-62 | Input with unusual payload shapes (non-string content, malformed JSON, oversized body, unknown model, wrong key) echoes sensitive text in an error. | Validation errors return field paths only; oversized bodies return 413 with no echo. Security tests cover each case. | Mitigated; tested. |
| T-63 | A provider invents a structured identifier (BSN, IBAN, card) in a reply and it reaches the user. | Reply scan applies policy: mask/block per entity; a card blocks the reply with 502 (tested). | Mitigated for tested types. Names and locations in replies are not scanned (T-45). |
| T-64 | Over-blocking: business identifiers (SIRET, SIREN, BIC) block legitimate requests. | Policy sets these to allow (P31-4). Operators can change the action. A sole trader's SIRET may be personal data, which is documented. | Accepted residual; documented in the policy comment and P31-4. |
| T-65 | Passport and national-ID detection is over-claimed as comprehensive, and an operator relies on it as a control. | Passport detection is context-gated and shape-only; documentation states it is not comprehensive. Only NL BSN, ES DNI/NIE, IT codice fiscale and UK NINO have checksum or prefix rules. | Residual: unsupported countries and undocumented formats are not detected. Heldout_v2 leakage on unsupported types is no longer measured because every gold type now has a recognizer. |

Residual risks carried forward: DATE_OF_BIRTH recall about 0.77 (missed DOB forms leak); BIC recall about 0.80; names
and locations in provider replies not scanned (T-45); ORGANIZATION false positives; checksums validated against
self-generated truth tables and public examples only.

## Phase 6 additions (T-66 to T-78, 2026-12-22)

Status: **mitigated** = fixed and covered by a test that fails without the fix. **open** = known and not fixed.
**accepted** = known, measured, and judged acceptable for this release. All tests are in `tests/test_phase6_*.py`.

| ID | Threat | Mitigation or evidence | Status |
|---|---|---|---|
| T-66 | A chunked request (no `Content-Length`) bypasses the 256,000-byte cap, so the body is read in full (memory exhaustion). | `gds/app.py` `_limit_body` refuses any request with `Transfer-Encoding` with 411 `length_required` before reading it. Test: `test_chunked_body_over_the_cap_is_refused_before_it_is_read` (fails when the check is removed). Live check: chunked 411, normal 200. | mitigated |
| T-67 | Audit write fails before forwarding, so the request is forwarded without a record. | Audit row written first; on failure 503 `audit_unavailable`, nothing forwarded. Test: `test_audit_failure_before_forwarding_sends_nothing`. | mitigated |
| T-68 | Audit write fails after the provider replied, so the reply reaches the caller without a record. | The reply is withheld; 503 `audit_unavailable`. The row stays pending. Test: `test_failed_final_audit_withholds_the_reply`. Reconciliation of pending rows is **not automated** (open operational gap). | mitigated (pending rows open) |
| T-69 | Disk full during evidence export leaves a partial file pair, or the OS error (which can contain a path) reaches the caller. | Partial files removed; 500 `export_write_failed`; no OS text returned. Test: `test_evidence_export_disk_full_returns_fixed_code_and_leaves_no_partial_pair` (monkeypatched `ENOSPC`; no real disk filled). | mitigated |
| T-70 | The restricted public demo exposes admin, policy, evaluation or provider routes, or accepts visitor text. | `GDS_DEMO_MODE=1`: `_demo_guard` returns 404 for every path not on the allow list; `/ui/` redirects to the demo page; scenarios are fixed (no text input); runs are rate-limited (30 per minute per process). Tests: `tests/test_phase6_demo.py` (privileged and provider routes absent; console not served; visitor text ignored; rate limit). | mitigated for loopback; **public deployment not tested** (see residuals) |
| T-71 | A demo scenario sends a protected value to the provider. | Scenarios run through the real detection and policy path. Test: `test_every_protected_value_is_kept_from_the_provider` checks each masked and blocked scenario. | mitigated |
| T-72 | The mock provider is presented as a real model in the demo. | Every demo response is labelled "mock: simulated responses, no model used". Test: scenario list labelled mock. | mitigated |
| T-73 | Phone numbers that fail libphonenumber validation (for example the UK drama range `+44 7700 900…`) are not detected and are forwarded. | Not fixed: a general fix changes detection behaviour and would alter the frozen challenge measurement. The demo scenario uses a validator-accepted number, and the scenario claim is tested. Challenge phone recall 0.67. | open (audit P1-1) |
| T-74 | Names and places in provider **replies** are not redacted. | Reply scanning covers structured identifiers only. Measured on the challenge set: PERSON recall 0.57 in input; reply behaviour not separately measured in Phase 6. | open (T-45, unchanged) |
| T-75 | Gazetteer and address patterns over-mask benign text (city names used as ordinary words). | Over-masking does not leak and does not block: benign block 0/60 on `challenge_v1_1`. False LOCATION detections on negatives 8 → 10 (`fresh_v3`). | accepted (measured) |
| T-76 | The Dockerfile cannot start: its command `uvicorn gds.app:app` has no module-level `app`. | Start command changed to `python -m gds` with `GDS_BIND=0.0.0.0` set inside the container only. The image itself is **not built** (no container runtime). | mitigated (start command); image NOT VERIFIED |
| T-77 | Secret scanners flag key-shaped strings in datasets (41 in `synthetic_v1`, 51 in `fresh_v3`, 12 in `heldout_v1`, 15 in `heldout_v2`). | Not resolved. Blocks publication of those datasets. See the development record (not in this release) 3.2. | open (publication) |
| T-78 | Demo mode switched on in a developer instance, or the developer console reached through the demo. | Demo mode is off by default (`GDS_DEMO_MODE=0`). Test: normal mode still serves the console and admin routes. | mitigated |

### Residual risks of the demo (for any public use)

- The rate limiter is in-process memory. It is per process, resets on restart, and does not limit across replicas.
- The application does not terminate TLS, and no reverse proxy has been configured or tested.
- The demo audit database grows with every run. Nothing in the application deletes old rows.
- Hosting terms were checked from public documentation only; no account was created and nothing was deployed (`docs/deployment-options.md`).

## Phase 7 additions (T-79 to T-88, 2026-12-28, branch v2-hardening)

Status values follow the earlier phases: **mitigated** (a test or a measurement covers it), **accepted** (a known limit, recorded), **open** (no control yet).

| ID | Threat | Control or evidence | Status |
|---|---|---|---|
| T-79 | The optional NER model (`Davlan/distilbert-base-multilingual-cased-ner-hrl`, AFL-3.0) was trained on data with research-only terms, so using it may not be permitted for a given deployment. | Off unless `GDS_NER_MODEL_DIR` is set. Not in `requirements.lock.txt`. Recorded in `docs/license-inventory.md`. Adoption is the owner's decision. | open (owner decision) |
| T-80 | The optional path adds torch and transformers, a large dependency set outside the preferred stack. | Separate `requirements-optional-ner.txt`, pinned to the tested versions. Model loads with `local_files_only=True`. A configured model that cannot load stops start-up. Tests run without the packages (`tests/test_ner_optional.py`). | accepted for opt-in; not audited by pip-audit |
| T-81 | A provider or a client guesses or copies another request's placeholder and gets a value restored. | Per-request 48-bit nonce in every placeholder (`<TYPE_N_NONCE>`). Restoration needs map membership. Guessed, cross-request, full-width, zero-width and uppercase-nonce forms are left unrestored (`tests/test_security_v2.py`, `tests/test_hardening.py`). | mitigated |
| T-82 | A low-entropy key-shaped string (for example `sk_test_000…`) is forwarded under the standard profile, because the validator requires at least eight distinct characters. | Under the strict profile, `strict_credentials` blocks prefix forms and `key=value` forms with no entropy filter (live demo D4 blocked). The standard profile is unchanged (decision D4). | mitigated under strict; open under standard |
| T-83 | A provider host that is allowed by name resolves to a private address (DNS rebinding). The allowlist checks the name, not the resolved address. | Allowlist of bare hosts over https; loopback always allowed; userinfo, wildcards, paths and ports refused. DNS rebinding is not handled. | open |
| T-84 | The per-key rate limiter is in memory, so a restart resets it and each worker process keeps its own budget. | Token bucket keyed by SHA-256 of the client key, bounded to 1024 identities; refusals are audited with no key. Documented as single-process. | accepted for single-process use |
| T-85 | A request uses framing that a length cap does not see (duplicate or non-digit `Content-Length`, chunked body, wrong media type). | 411 for `Transfer-Encoding`; 400 `bad_framing` for duplicate or non-digit lengths; 415 for a body that is not JSON; 413 above the cap. Tests in `tests/test_security_v2.py`. | mitigated for the tested forms |
| T-86 | The optional model adds a span on an ordinary word, which then gets masked (measured on the development set: `Schlüssel`, a German word meaning "key", labelled LOCATION). | Measured, not tuned away. The union adds names and places only where no production span overlaps, and it applies the production digit and edge rules. | accepted (measured: 0.0007 F1 change at revision 5) |
| T-87 | The small local model (`qwen2.5:1.5b`) drops the brackets of a placeholder, or writes its own `<EMAIL>`-style token. The caller sees an unrestored token. | Observed in the live run and in demo D1. No protected value is exposed, because the model never received one. Placeholders that are not restored are marked `[UNRESOLVED]` or left as the model wrote them. | accepted (observed) |
| T-88 | The secret-scan baseline hides a new secret if its hashed value was already recorded. | Baseline is reviewed by hand (114 entries, all test fixtures, hashes or policy keywords, 0 new). Re-scanned in CI with `detect-secrets-hook --baseline`. | accepted |

Still open from earlier phases, with the new evidence recorded against each: T-45 and T-74 (names and places in provider replies) are not redacted under the standard profile. Under the strict profile, reply scanning covers NER types, shown in demo D5, where a name the model produced was returned as `[REDACTED:PERSON]`. T-73 (phone numbers that fail validation) is unchanged.

## Phase 8 additions (T-89 to T-91, 2026-12-28, branch detection-v4)

| ID | Threat | Control or evidence | Status |
|---|---|---|---|
| T-89 | The strict profile masks benign numbers that fail validation (order numbers, reference codes), so ordinary text is changed. | Masked, never blocked. On the 120 clean texts it flags 16 (default 11) and blocks none. Precision of the uncertain masks is measured on the holdout (docs/detection-v4-report.md). | accepted (measured) |
| T-90 | Card values that fail Luhn are masked as UNVALIDATED_NUMBER, so the type-level CREDIT_CARD recall stays at 0.09. A reviewer reading the type scores could conclude that cards are not covered. | The leakage metric counts masked coverage. The type-level score is reported unchanged, and the report states both. | accepted (documented) |
| T-91 | The frozen configuration needs the optional model, whose training-data licence is unresolved (T-79). Enabling it without that decision would ship a licence risk. | Off by default. The frozen record names the model, its hub commit and the weights hash. | open (owner decision) |

## Additions after rc.2 (T-92, 2026-12-29)

| ID | Threat | Control or evidence | Status |
|---|---|---|---|
| T-92 | A request without a `language` field is analysed with the wrong model, so ordinary words are masked and a name can be missed. | Language chosen from spaCy stop words that belong to one language only; `language` field overrides. `tests/test_reply_echo_and_language.py`. Short messages with no stop word are still analysed as English. | Reduced, open |

## 8. Standalone privacy API, evaluation and metrics (2026-12-31)

| Threat | Mitigation | Remaining risk |
|---|---|---|
| Unauthenticated or cross-role use of new routes | Client key for `/v1/privacy/*`, admin key for `/admin/*`; tests cover 401 and 403 | One shared client key; no per-application identity or quota |
| A client selects a weaker policy | Selection changes only the answer for the caller's own text; the gateway keeps the stored policy; `GDS_API_POLICIES=active` removes the choice | A caller that enforces on `check` must pick the policy it means |
| Raw values returned or persisted | Responses carry offsets and types; audit rows and metrics carry counts; `Cache-Control: no-store` | `redacted_text` contains whatever detection missed. Detection is best effort |
| Restoration abuse | No map is returned, stored or restorable | None added |
| Resource exhaustion | 20,000 characters per text, 50 items and 100,000 characters per batch, 256,000-byte body, rate limit, one evaluation at a time | Detection runs in one process; a busy client delays others |
| Request text in logs | Presidio's loggers are held at WARNING: at DEBUG the library quotes words from the text. This affected the gateway before this change | Other libraries could log at DEBUG; do not enable debug logging in real use |
| Echo of values in errors | Fixed codes; unknown keys are reported as `unknown_field` | Caller-chosen batch ids are returned to the caller |
| Code execution or file read through evaluation requests | Engine and dataset are fixed names; a gate baseline must be a file name inside `eval/gates`; adapters load from the command line only | A command-line adapter runs with the user's rights: install only ones you trust |
| Demonstration mode exposing new routes | Allow-list unchanged, so all new routes are 404; tested | |
| Metrics disclosure | Admin key; labels come from fixed sets | Counts and timings reveal usage volume to anyone with the admin key |

