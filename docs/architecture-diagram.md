# Architecture diagram

Status: prepared 2026-12-28 for the review of PR #2. It describes the code in this branch. It shows the request path, the
trust boundaries and the optional model, and it does not describe any deployment beyond the local, loopback default.

## Request path and trust boundaries

```mermaid
flowchart TD
  client["Client application<br/>OpenAI-compatible request"] -->|"Bearer client key"| gw["Gateway<br/>POST /v1/chat/completions"]
  gw --> guard["Auth, rate limit per key,<br/>body limit 256 KB, chunked bodies refused"]
  guard --> lang["Language detection<br/>English, German, French"]
  lang --> det["Detector<br/>Presidio, spaCy md models,<br/>EU recognisers, strict credentials,<br/>uncertain number candidates"]
  det -->|"only with GDS_PROFILE=ml"| ner["Optional NER model<br/>PERSON and LOCATION spans only"]
  ner --> det
  det --> pol["Policy decision<br/>allow, mask or block<br/>(active profile file)"]
  pol -->|"block"| refuse["422 blocked_by_policy<br/>nothing is forwarded"]
  pol -->|"allow or mask"| aud1["Audit: pending row<br/>metadata only<br/>failure means nothing is sent"]
  aud1 --> mask["Masking<br/>request-scoped placeholders,<br/>held in memory, cleared in finally"]
  mask --> prov["Provider adapter<br/>mock or Ollama<br/>host allow list, timeout, reply size cap"]
  prov --> reply["Reply scan<br/>detect again, block or mask new values,<br/>restore only this request's placeholders"]
  reply --> aud2["Audit: finish row"]
  aud2 --> client

  aud1 --> db[("SQLite<br/>policy versions, audit metadata,<br/>evaluation records")]
  aud2 --> db

  subgraph admin ["Admin routes (admin key, separate from the client key)"]
    adp["Policy versions and replacement"]
    apg["Playground analysis<br/>not stored"]
    aev["Evaluation lab and evidence export<br/>metadata only; exports are files"]
  end
  admin --> db

  demo["Demo routes and restricted console<br/>only with GDS_DEMO_MODE=1"]
```

## Components

| Component | Location | Role |
|---|---|---|
| Gateway | `gds/gateway.py` | Runs the request path. Any failure before forwarding is refused, and no raw text is sent. |
| Detector | `gds/detection.py`, `gds/recognizers.py` | Presidio and spaCy with the custom EU recognisers. Strict credential spans and uncertain number candidates are enabled by the profile. |
| Optional model | `gds/ner_model.py` | Off unless `GDS_PROFILE=ml` and `GDS_NER_MODEL_DIR` are set. Its spans are added only where no structured span overlaps. |
| Profiles | `gds/config.py`, `policy/` | `strict` (default), `standard` and `ml`. See [detection-profiles.md](detection-profiles.md). |
| Policy | `gds/policy.py` | Parses the versioned policy. YAML is read with `safe_load` only. |
| Providers | `gds/providers.py` | Mock provider and local Ollama adapter. Outbound hosts come from an allow list. |
| Audit and store | `gds/store.py`, `gds/audit/` | SQLite. Audit rows and evaluation records hold metadata only. Evidence exports are written as files. |
| Evaluation and evidence | `gds/evaluation.py`, `gds/evidence/` | Runs a labelled evaluation and exports control evidence with its limitations. Not a compliance determination. |
| Demo | `gds/demo.py` | Restricted demonstration routes. Registered only in demo mode. |
| Benchmark harness | `eval/external/`, `eval/reproduce.py` | Runs stored benchmarks against the manifest's hashes. |

## What the diagram does not show

- Deployment topology. The default bind address is `127.0.0.1`. The container binds inside the container only, and the
  operator publishes it on loopback.
- The model-provisioning path. The image contains no spaCy models, no torch and no transformers. Models are mounted from
  outside the image (see [model-provisioning.md](model-provisioning.md)).
- Monitoring, backups and key management. None are part of this release.
