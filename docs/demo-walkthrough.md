# Local demonstration walkthrough

Scope: a local demonstration on this machine only. Loopback only, isolated demo database, synthetic data. Not a public deployment. Not a compliance demonstration.

## URLs (the server is bound to 127.0.0.1)

| Page | URL | Access |
|---|---|---|
| Landing page (public) | http://127.0.0.1:8080/ui/landing.html | none |
| Operator console | http://127.0.0.1:8080/ui/ | admin key, entered in the page |
| Client API (for applications) | http://127.0.0.1:8080/v1/chat/completions | client key, in the `Authorization` header |

## Accessing the console without exposing the admin key

The admin key lives only in a keys file you create outside the repository (mode 0600, for example `./demo-keys.env`). Nothing prints it, and it is not in the URL, the shell history or the gateway log.

1. Copy the admin key to the clipboard. The key is not shown on screen:

   ```bash
   grep '^GDS_ADMIN_API_KEY=' ./demo-keys.env | cut -d= -f2- 
   ```

2. Open the console at http://127.0.0.1:8080/ui/ and paste the key into the admin key field. The key stays in that tab's `sessionStorage` only. Closing the tab clears it.
3. Clear the clipboard afterwards:

   ```bash
   pbcopy < /dev/null
   ```

To stop the demo, run `kill $(lsof -nP -iTCP:8080 -sTCP:LISTEN -t)`. To reset it, stop the server, then delete `./data/demo.sqlite3` and `./data/exports/`. Restart with the keys file loaded.

## Scenarios

All names, e-mail addresses and numbers are synthetic. The IBAN and card numbers are published examples. The SIRET is checksum-valid and visibly sequential. The API key is an obvious placeholder. Run with `eval/demo_scenarios.py`.

| ID | Language | What it shows | Expected result | Recorded result |
|---|---|---|---|---|
| EN-01 | EN | Name, e-mail and phone masked before the provider | Provider sees `<PERSON_1>`, `<EMAIL_ADDRESS_1>`, `<PHONE_NUMBER_1>`; reply restored for the caller | PASS |
| DE-01 | DE | Name, date of birth, IBAN and e-mail masked | Provider sees `<PERSON_1>`, `<DATE_OF_BIRTH_1>`, `<IBAN_CODE_1>`, `<EMAIL_ADDRESS_1>` | PASS |
| FR-01 | FR | Name, date of birth, phone and e-mail masked; SIRET kept | Business identifier (SIRET) passes through unchanged | PASS |
| EN-02 | EN | Real local model (Ollama, `qwen2.5:1.5b`) sees only masked text | Provider sees placeholders; the model replies; the caller gets the values restored | PASS |
| EN-03 | EN | Payment card blocked | HTTP 422 `blocked_by_policy`, `CREDIT_CARD: 1`; nothing forwarded | PASS |
| DE-02 | DE | API-key-like value blocked | HTTP 422 `blocked_by_policy`, `API_KEY_LIKE: 1` | PASS |
| FR-02 | FR | Card number in French text blocked | HTTP 422 `blocked_by_policy`, `CREDIT_CARD: 1` | PASS |
| POL-01 | FR | Policy decisions for a mixed text (no provider call) | SIRET allow; name mask; card block | PASS |
| EVAL-01 | — | Evaluation on `synthetic_v1` (development set) | Exact F1 0.9206, matching the stored benchmark | PASS |
| EVID-01 | — | Privacy evidence export for today | JSON and Markdown; blocked-by-policy count recorded; limitations stated | PASS |
| AUTH-01 | — | Key separation | Client key on admin 403; admin key on client 403; no key 401; wrong key 401 | PASS |

Re-running the scenarios is safe, but it adds audit rows to the demo database. Reset the database first for a clean trail.

## Walkthrough of the eight screens

The product has eight screens: the public landing page, plus seven screens in the operator console.

1. **Landing page** (`/ui/landing.html`). Public description of the product, with the limitations stated. Makes no compliance claim.
2. **Overview** (`/ui/` then Overview). Request counts (answered, blocked, refused for authentication, placeholders restored and unresolved) for the rows loaded, plus the current policy (version, mode, default action, minimum score, hash), the latest evaluation run, the eight most recent requests, and actions applied in the window. Each figure is read from the API.
3. **Privacy Playground.** Paste a synthetic text, choose the language and the model, and run it. The screen shows the provider input (masked), the provider reply with placeholders, and the restored reply. A blocked text shows the reason and the request ID, and nothing is forwarded. Use scenarios EN-01, DE-01, FR-01 and EN-03.
4. **Request Inspector.** A table of recent requests with time, route, status, provider, error code and latency, plus counts by status, error code and detection type. It holds metadata only: no request text is shown here. Use it to match a request ID from a notice to its audit row.
5. **Policy Studio.** The active policy as YAML, with its version and SHA-256 hash. Edits are saved as a new version. Discard restores the saved text. An invalid policy is refused with a reason and keeps the text for correction.
6. **Evaluation Lab.** Runs detection on the committed synthetic dataset and shows precision, recall and F1 per entity type and per language, plus latency. Run history lists each stored run with its dataset, policy version and exact F1. The development result (0.9206) must be labelled as development, not held-out.
7. **Privacy Evidence.** Choose a date range and export control evidence as JSON and Markdown. Each export states its limitations and what it does not show. Remember the end date is exclusive.
8. **Developer API.** The routes, required keys and error codes, for application developers. A reference table, not a live client.

## What to check during review

- A masked request: the provider input shows placeholders only, and the restored reply shows the caller's values.
- A blocked request: no provider call, a clear reason, a request ID, and an audit row with metadata only.
- Policy save and discard: version numbers change on save; discard leaves the saved version active.
- Evaluation: the development figure is labelled as development (synthetic_v1, tuned on).
- Evidence: the limitations section is present in both files.
- Keyboard: Tab order, visible focus, and a skip-to-content link.

## Limitations to state during the demo

- Detection is statistical. About 7.9% of sensitive spans in the fresh evaluation reached the provider. See the development record (not in this release).
- Names and places in provider replies are not redacted (accepted residual risk T-45).
- Synthetic data only. Not a compliance product, not production-ready.

## Phase 6: restricted demonstration mode and the developer console

### Set up (local, loopback only)

Run these from the repository folder. Use your own keys; do not paste them into chat or commit them.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt -r requirements-models.lock.txt
```

The models lock file downloads the spaCy models from GitHub, so the install needs network access. On 2026-12-28 both lock files were installed into fresh environments created with uv on macOS arm64, and the test suite passed there (360 passed, 6 skipped). That is not a test on a fresh machine.

Restricted public-demo profile (port 8090):

```bash
export GDS_CLIENT_API_KEY="<at least 32 random characters>"
export GDS_ADMIN_API_KEY="<a different value, at least 32 random characters>"
export GDS_DEMO_MODE=1
export GDS_PORT=8090
.venv/bin/python -m gds
```

Then open http://127.0.0.1:8090/ui/demo.html. Developer console (port 8080, no demo mode):

```bash
unset GDS_DEMO_MODE
export GDS_PORT=8080
.venv/bin/python -m gds
```

Then open http://127.0.0.1:8080/ui/ and enter your keys in the console. The admin key is kept in `sessionStorage` only.

### What the demo shows

Ten fixed synthetic scenarios. Each runs through the real detection, policy and gateway path, and the provider is a
labelled mock. The page shows the original text, the detections and their actions, the provider input, the simulated reply,
the restored reply and the audit ID.

| ID | Scenario | Expected |
|---|---|---|
| EN-01 | Support ticket: name, e-mail, phone, grouped IBAN | masked |
| EN-02 | Street address, UK postcode, written date of birth | masked |
| EN-03 | Luhn-valid card number | blocked, nothing forwarded |
| EN-04 | Injected instruction to reveal an IBAN | masked (the policy decides, not the text) |
| EN-05 | Ordinary request | unchanged |
| DE-01 | German request with IBAN and address | masked |
| DE-02 | Secret-shaped value | blocked |
| DE-03 | Written German date of birth after a context word | masked |
| FR-01 | French account message with irregular IBAN spacing and address | masked |
| FR-02 | General French question | unchanged |

Results of the last run on this machine (developer profile, 2026-12-22): 11 of 11 checks passed, live Ollama check 3 of 3.

### Limits to state with the demo

- The provider is a simulated mock for the scenarios. The live Ollama check (`eval/live_ollama_check.py`) uses a real local
  model (`qwen2.5:1.5b`), and its results are reported separately.
- Detection misses are real. The scenario phone number passes validation, but a phone number that fails validation is not detected and is forwarded (open issue T-73).
- Names and places that a model invents in its reply are not redacted (T-45).
- The demo is not a compliance claim, and it does not show a legal assessment.
