# Deployment options (feasibility, no accounts created, nothing deployed)

Date of research: 2026-12-22. Scope: zero-cost public synthetic demo and local demo. No account was created, no payment detail entered, and nothing was published or deployed. Free-tier terms change often; re-check each one before acting.

## Recommendation

1. **Now: local demo plus a recorded walkthrough.** No external dependency, no data leaves the machine, and it matches the MVP's readiness. Use the mock provider and synthetic examples only.
2. **Later, only with your approval:** a public synthetic demo on a free host. Consider Hugging Face Spaces, but only after the free-tier question below is settled by the host's current pricing page. You would create the account yourself.
3. **Not now:** a real customer pilot. See the readiness levels in the launch checklist.

## Measured footprint (this machine, Python 3.12, detector only)

| Item | Measured |
|---|---|
| Detector start-up (three spaCy pipelines, Presidio) | about 5.5 s |
| Peak resident memory of a process that loads the detector and analyses one German text | about 612 MB |
| Model package sizes (installed) | en_core_web_md 54 MB, de_core_news_md 60 MB, fr_core_news_md 62 MB |
| Virtualenv on disk (includes the above) | 394 MB |

The gateway needs roughly 1 GB of RAM with headroom, plus disk for the SQLite file and evidence exports. These figures were measured for the detector only, not under concurrent load.

## Option comparison

| Option | Cost | Fit for synthetic demo | Constraints found | Status |
|---|---|---|---|---|
| **Local demo, recorded walkthrough** | €0 | Full fit | Runs only while the laptop is on. Not reachable by others. | **Recommended now** |
| **Hugging Face Spaces (CPU Basic)** | Documented as free; not confirmed | Possible; needs Docker or Gradio runtime, which the docs say needs a paid plan for compute | Official docs: 16 GB RAM, 2 vCPU, sleeps after 48 h of inactivity, wakes on visit; no custom sleep on free tier. Recent community reports say free CPU Basic now needs PRO. Terms: no Spaces-specific commercial-use clause found. Privacy policy allows sharing anonymous data with service providers. No data-residency statement found. | **Not usable until the current pricing page confirms the free tier.** Requires your account. |
| Other free hosts (Render, Fly.io, Cloud Run, Oracle Always Free and similar) | Varies | Not researched in this session | Not checked. Would need the same review before any use. | Not evaluated |

### Hugging Face Spaces: what this means for the demo

- The free compute tier is uncertain. A Space would hit the documented 48-hour sleep, so the first visitor waits for a cold start while the models load (several seconds).
- Data residency is unknown, and the demo would be public. That is acceptable only for synthetic examples. The demo must never receive real text.
- Commercial use is not restricted by a clause I could find, but the terms are general. Check with the host before any commercial use of the demo.

## Demo requirements (apply to any public host)

Required if a public demo is ever approved:

- Accept only predefined synthetic examples from a menu. No free-text input.
- Use the labelled mock provider only. Never configure the local Ollama endpoint or any real provider.
- Disable admin writes. Do not deploy the admin API publicly, or deploy it with no admin key and no write routes. Never publish an admin credential.
- Enforce request size and rate limits, and a timeout per request.
- Show a banner: synthetic data only, not a compliance product, not production-ready.
- Use fresh, separate keys. Never reuse local test keys.
- Log metadata only, as in the main product.

## Not done

- No account was created on any host.
- No container runtime was installed, and the Docker image was not built.
- No deployment or publication was made.

## Phase 6 hosting research (2026-12-22)

**Decision status: no hosting chosen. Nothing was deployed. No account was created.** Public deployment needs owner
approval, and the public-demo verdict is FAIL until the blockers in the development record (not in this release) section 8 are addressed.

Method: public documentation, read through search results on this date. The pages were not opened in full, so treat the
figures as "as reported on this date" and re-check the live pages before any decision.

| Option | What the public sources say | Fit for a restricted demo | Concerns |
|---|---|---|---|
| Hugging Face Spaces, CPU Basic (free) | Hub documentation lists CPU Basic as free, with 2 vCPU and 16 GB memory, and says it pauses after 48 hours without activity. A forum thread from 2026 reports that free CPU Basic may require a paid plan, and that quota errors occur on new accounts; this is unconfirmed. Sources: https://huggingface.co/docs/hub/en/spaces-overview , https://huggingface.co/docs/hub/main/spaces-gpus | Possible for a static page plus the restricted gateway, if the Space accepts a Docker build. | Conflicting reports on whether the free tier still applies. Pause after inactivity means a cold start. Confirm terms and the Docker build path before use. |
| Render, free web service | Render documents that a free web service spins down after 15 minutes without inbound traffic, and takes about a minute to wake. The filesystem is ephemeral, so local changes are lost on spin-down. 750 free instance hours per workspace per month. Render may suspend a service with unusually high traffic. No free background workers. Sources: https://render.com/docs/free , https://render.com/articles/do-render-apps-sleep-or-have-cold-starts | Possible for a short demo. | Data is lost on spin-down, so the audit database and any demo state would not persist unless a paid disk is used. Keeping it awake with pings is against its terms as reported. |

### What any public host would still need

1. TLS termination and a reverse proxy with request-size limits (the application does not terminate TLS).
2. A rate limit that holds across restarts and processes (the current limiter is per process, in memory).
3. A bounded audit store, or a retention job (none exists).
4. A confirmed Docker build (the Dockerfile is not built here).
5. Owner approval for any account, domain or spend. The brief sets zero spend.
