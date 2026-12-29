# Licence inventory and licensing strategy (Phase 3)

Date: 2026-12-22. Source of truth: installed package metadata in `.venv` (76 distributions), the spaCy model `meta.json` files, the Ollama model licence text pulled from the registry, and two web checks. This is an engineering inventory, **not legal advice**. Items marked **review** need a qualified lawyer before any commercial distribution.

## 1. Summary

- Not everything is MIT. One NLP model is LGPL-LR, and several model licences depend on training corpora with their own terms.
- The French NER model `fr_core_news_md` is **LGPL-LR**. Its training sources are UD French Sequoia (LGPL-LR) and WikiNER (CC BY 4.0). No permissive French spaCy pipeline was identified in this session.
- The German and English models report MIT in metadata, but their training data (TIGER / Tiger2Dep, OntoNotes 5) has separate terms. Treat as **review**.
- The Ollama model used for testing, `qwen2.5:1.5b`, is Apache-2.0 (licence text verified from the registry).
- Nothing in the code or the repository is copied from a BSL project. The repository carries the Apache-2.0 `LICENSE` file. The owner decided on Apache-2.0 for release candidate v4.0.0-rc.2 (decision D2, 2026-12-28).

## 2. Python libraries (direct and transitive)

All 76 installed distributions were listed. The licences below are as reported by each package. Key direct dependencies are verified; transitive packages are listed by licence family.

| Package | Version | Licence (as reported) | Role |
|---|---|---|---|
| presidio-analyzer | 2.2.366 | MIT | Detection engine |
| presidio-anonymizer | 2.2.366 | MIT | Installed, not used in the code path |
| spacy | 3.8.21 | MIT | NLP runtime |
| fastapi | 0.168.4 | MIT | HTTP API |
| starlette | 1.11.2 | BSD-3-Clause | FastAPI base |
| uvicorn | 0.58.0 | BSD-3-Clause | ASGI server |
| pydantic / pydantic_core | 2.14.4 / 2.50.5 | MIT | Validation |
| PyYAML | 6.0.5 | MIT | Policy (safe_load only) |
| httpx / httpcore / h11 | 0.29.0 / 1.0.9 / 0.16.0 | BSD-3-Clause / BSD-3-Clause / MIT | Ollama client |
| phonenumbers | 9.0.46 | Apache-2.0 | Phone validation (Presidio) |
| regex | 2026.12.19 | Apache-2.0 AND CNRI-Python | spaCy / Presidio |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | transitive |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | spaCy |
| thinc, srsly, spacy-legacy, spacy-loggers, weasel, confection, catalogue, cymem, preshed, murmurhash, wasabi, typer, rich, smart_open, cloudpathlib, blis (BSD), tqdm (MPL-2.0 AND MIT) | various | MIT (blis BSD; tqdm also MPL-2.0) | spaCy stack |
| certifi | 2026.11.20 | MPL-2.0 | TLS trust store (transitive) |
| tldextract, requests, requests-file, opentelemetry-api, packaging, typing_extensions (PSF-2.0), typing-inspection, anyio, click (BSD-3), Jinja2, MarkupSafe, Pygments (BSD-2), wrapt (BSD-2), idna, urllib3, charset-normalizer, filelock, truststore, shellingham (ISC), python-dotenv (BSD-3), websockets (BSD-3), watchfiles, uvloop, httptools, cffi (MIT-0), pycparser, iniconfig, pluggy, pytest (test only), setuptools, pip, annotated-types, annotated-doc, markdown-it-py, mdurl | various | permissive (MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0 for certifi/tqdm) | transitive |

Observations:
- All Python licences are permissive. The copyleft-type entries are **MPL-2.0** (certifi, tqdm). MPL-2.0 is file-level copyleft and does not affect a separate product, but a distributed image must carry its notices.
- `typing_extensions` is PSF-2.0; `regex` includes CNRI-Python. Both are permissive, with notice requirements.
- **Not verified in this session:** the exact licence file of every transitive package. The licence fields come from metadata, and some packages report no licence field (cloudpathlib, Jinja2, markdown-it-py, mdurl, the project itself). Re-run the inventory before a release, using a tool such as pip-licenses against a clean build.

## 3. NLP models (spaCy)

| Model | Version | Licence field | Sources listed in `meta.json` | Assessment |
|---|---|---|---|---|
| `en_core_web_md` | 3.8.0 | MIT | OntoNotes 5; ClearNLP constituent-to-dependency conversion; WordNet 3.0 | MIT for the packaged model. **Review:** OntoNotes 5 is distributed by the LDC under a licence with its own restrictions. Whether that binds a model trained on it is a legal question. |
| `de_core_news_md` | 3.8.0 | MIT | TIGER Corpus; Tiger2Dep; WikiNER | MIT for the packaged model. **Review:** the TIGER corpus has its own terms, which may restrict commercial use. Confirm before shipping. |
| `fr_core_news_md` | 3.8.0 | **LGPL-LR** | UD French Sequoia v2.8 (LGPL-LR); WikiNER (CC BY 4.0); spaCy lookups data (MIT); fastText vectors (CC0) | **Review.** See section 4. |

Models are not bundled in the repository (by design). They are installed by the user through `python -m spacy download`.

## 4. The French model: LGPL-LR

What the licence says (from the full text shipped in the package's `LICENSES_SOURCES`, "Lesser General Public License For Linguistic Resources"):

- It applies to linguistic resources (lexicons, grammars, corpora), and it is a copyleft-style licence adapted from the LGPL.
- Copying and distributing verbatim copies is allowed, including for a fee, provided the copyright notice and the licence text are kept and the licence is distributed with the resource.
- Modifying the resource creates a "work based on" it. A modified resource must itself be a linguistic resource, be marked as changed, and be licensed to all third parties under LGPL-LR at no charge (section 2).
- Running a program that uses the resource is not restricted. Output is covered only if it is itself a work based on the resource (general statement in the preamble).

Practical reading for this project, to be confirmed by a lawyer:

| Activity | Likely position under LGPL-LR |
|---|---|
| Using `fr_core_news_md` in a SaaS or self-hosted service without redistributing it | Not restricted by the licence as written. Commercial use is allowed. |
| Users installing the model themselves from spaCy's index | The project does not redistribute the model. Low risk. |
| Shipping a Docker image that contains the unmodified model | Permitted, with notices and the LGPL-LR text included. Adds an obligation to keep the notices in the image. **Review.** |
| Modifying or retraining the model and distributing the result | Triggers the copyleft duty: the modified resource must be released under LGPL-LR. **Avoid unless intended.** |
| Output (masked text, redactions) | Not a work based on the model in the normal case. Confirm. |

Is there a suitable alternative? **Partly, and not yet proven for this product.**

| Candidate | Licence (as found) | Evidence | Assessment |
|---|---|---|---|
| `Jean-Baptiste/camembert-ner` (Hugging Face, CamemBERT fine-tune on WikiNER-fr) | MIT | Model-card metadata, found via web search | Permissive model licence. It needs the Hugging Face transformers stack (PyTorch), which is a large dependency. Its training data (WikiNER) is CC BY 4.0, so attribution is required, and the data terms still need checking. **Not benchmarked here.** |
| `stanfordnlp/stanza-fr` NER (`wikinergold_camembert-large`) | Apache-2.0 (model repo metadata) | Hugging Face repo, found via web search | Permissive licence on the repo. Trained on WikiNER-gold, so the same data-terms question applies. Large model. **Not benchmarked here.** |
| `camembert-ner-with-dates` (same author) | MIT | Model-card metadata | Same as the first candidate, with a date tag. |
| Any spaCy French pipeline other than the `fr_core_news_*` family | not checked in this session | — | Not investigated. |

Recommendation for the French NER gap:
1. Keep `fr_core_news_md` out of any shipped image until the LGPL-LR review is done. Treat it as user-installed.
2. Evaluate `camembert-ner` as a drop-in NER alternative under a **new, frozen French evaluation set**. Do not reuse `heldout_v1` for this, because it was used for the baseline. Only adopt it if precision and recall meet a threshold set in advance.
3. Confirm the WikiNER CC BY 4.0 attribution and the status of the training data before adoption.

## 5. The Ollama model and runtime

| Item | Licence | Evidence |
|---|---|---|
| `qwen2.5:1.5b` (Alibaba Qwen2.5 1.5B weights, as packaged on Ollama) | **Apache-2.0** | Licence text pulled from the Ollama registry (`application/vnd.ollama.image.license`, 11,343 bytes, "Apache License Version 2.0, January 2004") |
| `llama3.2` (not used) | Llama 3.2 Community License | Licence text pulled from the registry. Includes a 700-million-monthly-active-user clause, an Acceptable Use Policy, and a "Built with Llama" attribution duty. Not adopted. |
| Ollama runtime (0.24.0 installed) | MIT, per secondary sources (Wikipedia, ecosyste.ms, and others) | The primary `LICENSE` file in `github.com/ollama/ollama` was **not** read in this session. Confirm before shipping. |

The model is not bundled in the repository. Users pull it themselves, and the pull downloads weights whose licence they must accept.

## 6. Project licensing strategy (Apache-2.0 adopted by owner decision D2, 2026-12-28)

The release repository carries the official Apache License 2.0 text as `LICENSE`, unmodified. On 2026-12-28 it was compared byte for byte with https://www.apache.org/licenses/LICENSE-2.0.txt, and the two are identical.

The strategy below was recommended in the Phase 3 inventory. Items marked **adopted** are the owner's decision for v4.0.0-rc.2. The rest are not decided.

1. **Project code: Apache-2.0 (adopted).** It is permissive, includes an express patent grant, is compatible with every Python licence in section 2 (MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0 notices), and does not impose copyleft on customers. It also keeps the option of a commercial or hosted offering. Alternatives: MIT (simpler, no patent grant); a source-available licence with a commercial licence on top (more control, but not OSI and less adoption); AGPL-3.0 (strong protection against closed hosted forks, but deters enterprise adoption).
2. **Dual-licence option later (not decided).** To keep the right to sell a commercial licence, the project owner should hold copyright on the code (or take a contributor licence agreement from contributors) before accepting outside contributions. No contributor licence agreement exists yet (item L-9).
3. **Keep models out of the product image (adopted).** Users fetch models themselves and accept each model's terms. The v4.0.0-rc.2 image contains no spaCy model and no optional model.
4. **Ship a third-party notices file (adopted for v4.0.0-rc.2).** `THIRD_PARTY_NOTICES.md` lists every runtime package from a generated table, the three spaCy models, the optional packages and the development tools. The LGPL-LR and CC BY 4.0 texts apply to models that are not in the image.
5. **Do not describe the product as licence-clean** until items marked **review** are closed.

## 6a. Optional NER model (experimental, disabled by default, not shipped, not in the image, not in the lock)

Used only by `GDS_PROFILE=ml`, with a local copy named by `GDS_NER_MODEL_DIR`. The project does not redistribute it, and the default profile never loads it.

| Item | Value | Source |
|---|---|---|
| Model | `Davlan/distilbert-base-multilingual-cased-ner-hrl` | manifest `profiles.ml.optional_model` |
| Pinned hub commit | `d421f57d5b1d36b375408588669e9340f9b11a89` (confirmed on the public model page, 2026-12-28) | same |
| Weights SHA-256 | `c702d2d069b66236f57552155c90b50b0b89a7762190b423ded3910ef953ac29` (checked against the local copy, 2026-12-28) | same |
| Licence | AFL-3.0. The model page's licence tag reads `afl-3.0`. | model page, 2026-12-28 |
| Training data | The model card lists no training datasets, so its data terms cannot be checked from the card. Threat T-79 records the risk that the data carries research-only terms. | `docs/threat-model.md` T-79 |
| Status | Owner decision open (T-79, T-91). The model is off by default. | `docs/threat-model.md` |

Licences of `torch` 2.16.0 (Apache-2.0 AND Apache-2.0 WITH LLVM-exception, per metadata) and `transformers` 4.57.6 (Apache-2.0, per metadata) are recorded in `THIRD_PARTY_NOTICES.md`, checked on 2026-12-28. Adoption of the model is still an owner decision (item L-7). Until it is made, the ML profile stays experimental.

## 7. Open items before launch (licence)

| # | Item | Owner | Blocking? |
|---|---|---|---|
| L-1 | Lawyer review of LGPL-LR for `fr_core_news_md` (shipping an image, output status). The v4.0.0-rc.2 image does not contain the model. | Owner / counsel | Yes, for any image that contains the model |
| L-2 | Review of TIGER and OntoNotes terms for `de_core_news_md` and `en_core_web_md` | Counsel | Yes, for commercial distribution of models |
| L-3 | Read the Ollama `LICENSE` file in `github.com/ollama/ollama` (currently secondary sources only) | Engineering | Low |
| L-4 | Decide D2 (project licence). Closed 2026-12-28: Apache-2.0, `LICENSE` kept | Owner | Closed |
| L-5 | Re-run the dependency inventory on a clean build, including transitive licences. Done for v4.0.0-rc.2 with `eval/licence_table.py` on the runtime, models and development locks; repeat for each release | Engineering | Done for rc.2 |
| L-6 | Decide whether to adopt a French NER alternative after a frozen evaluation | Owner + engineering | No, but needed if the LGPL-LR review is negative |
| L-7 | Deferred by owner decision (2026-12-29): not adopted for this release. The evidence needed for any future adoption is in `docs/optional-ml-model.md` (Adoption decision). Original question: whether to adopt the optional model (T-79: training-data terms). The torch and transformers licences are recorded (2026-12-28). The model stays experimental and off by default until this is decided | Owner | Yes, before the ML profile is offered to anyone else |
| L-8 | The `LICENSE` file (Apache-2.0 text, tracked since the initial commit `4c3db7d`). Closed 2026-12-28: kept, and checked byte for byte against apache.org | Owner | Closed |
| L-9 | Contributor licence agreement: formal adoption deferred by owner decision (2026-12-29). Interim position: no CLA or DCO check is in place. Contributions intentionally submitted fall under Apache-2.0 Section 5 unless stated otherwise (see `docs/release-acceptance-v4.0.0-rc.2.md`). A CLA is still needed before any terms other than the licence's own | Owner | No, for this release candidate |
| L-10 | Owner confirmation of ownership and publication rights for the Apache-2.0 licence. Not verified by this repository. The repository is public on GitHub, and `LICENSE` has been tracked since the initial commit `4c3db7d` | Owner | Yes, before any further publication step |

This document is an engineering inventory. It is not legal advice, and it does not state that any licence is satisfied or breached.
