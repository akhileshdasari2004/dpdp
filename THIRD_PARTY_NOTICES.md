# Third-party notices

Reviewed for the release candidate on 2026-12-22 (Python 3.12.13, macOS arm64). Licence names come from installed package metadata. Where the installed package includes its licence file, the text was checked as well. **Re-check against each upstream project before any public release.** Metadata alone does not settle redistribution obligations.

## Direct dependencies and models

| Component | Version | Licence (as reported) | Use in this project | Redistributed by this repository? |
|---|---|---|---|---|
| presidio-analyzer | 2.2.366 | MIT (upstream LICENSE at tag 2.2.366 checked; see Presidio notice below) | Detection engine | No (installed from PyPI) |
| presidio-anonymizer | 2.2.366 | MIT (same upstream repository and licence; see Presidio notice below) | Installed; not used in the detection path | No |
| spaCy | 3.8.21 | MIT (licence file present) | NLP runtime for Presidio | No |
| en_core_web_md | 3.8.0 | MIT (licence file present) | English NER model | No. Installed from its release URL. |
| de_core_news_md | 3.8.0 | MIT (licence file present) | German NER model | No. Installed from its release URL. |
| fr_core_news_md | 3.8.0 | **LGPL-LR** (metadata) | French NER model | No. Installed from its release URL. **Owner review required before any redistribution, including inside a container image.** |
| FastAPI | 0.168.4 | MIT | HTTP API | No |
| Starlette | 1.11.2 | BSD-3-Clause | Web framework (via FastAPI) | No |
| Uvicorn | 0.58.0 | BSD-3-Clause | ASGI server | No |
| Pydantic | 2.14.4 | MIT | Validation | No |
| PyYAML | 6.0.5 | MIT | Policy parsing (`safe_load` only) | No |
| HTTPX | 0.29.0 | BSD-3-Clause | HTTP client for the Ollama adapter | No |
| phonenumbers | 9.0.46 | Apache-2.0 (licence file present) | Phone-number validation | No |
| pytest | 9.2.0 | MIT | Tests (development only) | No |

The complete list of pinned packages, including transitive dependencies and the licence evidence for each, is in the release review package (`review/THIRD-PARTY-REVIEW.md`).

## Services not bundled

- **Ollama** is an optional local model server, called over HTTP at `GDS_OLLAMA_BASE_URL`. It is not bundled. The project does not pull or ship any model. Its licence should be confirmed from the Ollama project before any statement about it is published.
- **qwen2.5:1.5b** and any other model a user pulls into Ollama are the user's responsibility. Check each model's licence before use. This project does not include any model weights.

## Not used

- SovereignGuard (Business Source License 1.1): concept reference only, no code copied.
- PrivAiTe detection model: not used.
- Gitleaks rules: not used.

## This project

GDPR Shield is licensed under the Apache License, Version 2.0 (see `LICENSE`). Copyright notices for the project are not included in this file. No code from the Business Source License project above is included.

## Presidio notice

Presidio (presidio-analyzer and presidio-anonymizer, version 2.2.366) is distributed under the MIT licence. Its licence text, from https://github.com/microsoft/presidio/blob/2.2.366/LICENSE, is reproduced below so that the notice travels with any copy of this repository.

```text
The MIT License (MIT)

Copyright (c) Presidio Contributors.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
