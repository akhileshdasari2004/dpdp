# Third-party notices

Reviewed for release candidate v4.0.0-rc.2 on 2026-12-28 (Python 3.12.13, macOS arm64 for the environments; the container image is Linux, `python:3.12-slim`). Licence names come from the installed package metadata, which is the evidence in the tables below. Packages that ship a licence file in their installed distribution were checked for that file. The two Presidio packages ship none, so their MIT text is reproduced in the Presidio notice at the end of this file. Metadata alone does not settle redistribution obligations. **Re-check each component against its upstream project before any public release.**

The tables are generated, not typed. To regenerate one, build an environment from the lock file and run:

```bash
python eval/licence_table.py requirements.lock.txt
python eval/licence_table.py requirements-models.lock.txt
python eval/licence_table.py requirements-dev.lock.txt
```

## This project

GDPR Shield is licensed under the Apache License, Version 2.0. The owner decided this for release candidate v4.0.0-rc.2 (decision D2). The `LICENSE` file is the unmodified official text: it was compared byte for byte with https://www.apache.org/licenses/LICENSE-2.0.txt on 2026-12-28. The owner is responsible for the rights to license the project's own code, and this file does not verify those rights. Copyright notices for the project are not included in this file. No code from the Business Source License project below is included.

## What the container image contains

The image installs the 67 packages in `requirements.lock.txt` (runtime only) and the project itself. It contains no spaCy language models, no optional NER model, and no test or CI tools.

### Runtime packages (installed in the image)

| Package | Version | Licence (installed metadata) | Licence file in package |
|---|---|---|---|
| annotated-doc | 0.0.7 | MIT | yes |
| annotated-types | 0.8.0 | MIT | yes |
| anyio | 4.16.0 | MIT | yes |
| blis | 1.3.4 | BSD | yes |
| catalogue | 2.0.10 | MIT | yes |
| certifi | 2026.11.20 | MPL-2.0 | yes |
| cffi | 2.1.1 | MIT-0 | yes |
| charset-normalizer | 3.5.3 | MIT | yes |
| click | 8.5.1 | BSD-3-Clause | yes |
| cloudpathlib | 0.26.0 | MIT License (classifier) | yes |
| confection | 1.3.4 | MIT | yes |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | yes |
| cymem | 2.0.16 | MIT | yes |
| fastapi | 0.168.4 | MIT | yes |
| filelock | 4.7.0 | MIT | yes |
| h11 | 0.16.0 | MIT | yes |
| httpcore | 1.0.9 | BSD-3-Clause | yes |
| httpcore2 | 2.18.1 | BSD-3-Clause | yes |
| httptools | 0.9.0 | MIT | yes |
| httpx | 0.29.0 | BSD-3-Clause | yes |
| httpx2 | 2.18.1 | BSD-3-Clause | yes |
| idna | 3.22 | BSD-3-Clause | yes |
| Jinja2 | 3.1.6 | BSD License (classifier) | yes |
| markdown-it-py | 4.4.0 | MIT License (classifier) | yes |
| MarkupSafe | 3.0.4 | BSD-3-Clause | yes |
| mdurl | 0.1.2 | MIT License (classifier) | yes |
| murmurhash | 1.0.16 | MIT | yes |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | yes |
| opentelemetry-api | 1.46.2 | Apache-2.0 | yes |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | yes |
| phonenumbers | 9.0.46 | Apache-2.0 | yes |
| preshed | 3.0.13 | MIT | yes |
| presidio_analyzer | 2.2.366 | MIT | no |
| presidio_anonymizer | 2.2.366 | MIT | no |
| pycparser | 3.12 | BSD-3-Clause | yes |
| pydantic | 2.14.4 | MIT | yes |
| pydantic_core | 2.50.5 | MIT | yes |
| Pygments | 2.21.0 | BSD-2-Clause | yes |
| python-dotenv | 1.2.4 | BSD-3-Clause | yes |
| PyYAML | 6.0.5 | MIT | yes |
| regex | 2026.12.19 | Apache-2.0 AND CNRI-Python | yes |
| requests | 2.34.2 | Apache-2.0 | yes |
| requests-file | 3.0.1 | Apache 2.0 | yes |
| rich | 15.0.0 | MIT | yes |
| setuptools | 84.2.1 | MIT | yes |
| shellingham | 1.5.4 | ISC License | yes |
| smart_open | 10.0.5 | MIT | yes |
| spacy | 3.8.21 | MIT | yes |
| spacy-legacy | 3.0.12 | MIT | yes |
| spacy-loggers | 1.0.5 | MIT | yes |
| srsly | 2.5.6 | MIT | yes |
| starlette | 1.11.2 | BSD-3-Clause | yes |
| thinc | 10.0.0 | MIT | yes |
| tldextract | 5.4.0 | BSD-3-Clause | yes |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | yes |
| truststore | 0.10.5 | MIT | yes |
| typer | 0.29.5 | MIT | yes |
| typing_extensions | 4.16.0 | PSF-2.0 | yes |
| typing-inspection | 0.4.5 | MIT | yes |
| urllib3 | 2.8.1 | MIT | yes |
| uvicorn | 0.58.0 | BSD-3-Clause | yes |
| uvloop | 0.24.0 | MIT License | yes |
| wasabi | 1.1.3 | MIT | yes |
| watchfiles | 1.3.0 | MIT | yes |
| weasel | 1.1.0 | MIT | yes |
| websockets | 17.4 | BSD-3-Clause | yes |
| wrapt | 2.5.2 | BSD-2-Clause | yes |

Two packages ship no licence file in their installed distribution: presidio-analyzer and presidio-anonymizer. Their MIT text is reproduced in the Presidio notice below. Two runtime packages are licensed under MPL-2.0 (certifi, and tqdm which is also MIT). The image carries them unmodified. MPL-2.0 requires source to be made available for any modified MPL-covered file; this project does not modify them.

## Language models (not in the image, not redistributed by this project)

Operators install these from their release URLs with `requirements-models.lock.txt`, for local use and CI. The image does not contain them, and the project does not redistribute them.

| Package | Version | Licence (installed metadata) | Licence file in package |
|---|---|---|---|
| de_core_news_md | 3.8.0 | MIT | yes |
| en_core_web_md | 3.8.0 | MIT | yes |
| fr_core_news_md | 3.8.0 | LGPL-LR | yes |

**fr_core_news_md is LGPL-LR.** Review its terms before any redistribution, including inside a container image. It is not in the image, and this project does not ship it. See docs/license-inventory.md section 4.

## Optional NER model (experimental, disabled by default, not shipped)

The optional path uses torch and transformers, which are installed only from `requirements-optional-ner.txt`, and a local copy of `Davlan/distilbert-base-multilingual-cased-ner-hrl` (hub commit d421f57d5b1d36b375408588669e9340f9b11a89). The model card gives AFL-3.0. Its training-data terms are unresolved (threat T-79). The project does not ship or redistribute the model, and the optional packages are not in the image.

| Component | Version | Licence (metadata or model card) | Status |
|---|---|---|---|
| torch | 2.16.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception (metadata) | Optional; not in the image |
| transformers | 4.57.6 | Apache-2.0 (metadata) | Optional; not in the image |
| Davlan/distilbert-base-multilingual-cased-ner-hrl | hub commit d421f57 | AFL-3.0 (model card) | Optional; not shipped; training-data terms open (T-79) |

## Development and CI tools (not in the image, not distributed)

`requirements-dev.lock.txt` adds pytest and the CI security tools pip-audit and detect-secrets, with their dependencies. These run in development and in CI only. Their licences, per metadata, are listed by `python eval/licence_table.py requirements-dev.lock.txt`. Two of them, packageurl-python and pip-requirements-parser, ship no licence file in their distribution, and their metadata states MIT. detect-secrets states UNKNOWN in its licence field, and its classifier says Apache Software License.

## Services not bundled

- **Ollama** is an optional local model server, called over HTTP at `GDS_OLLAMA_BASE_URL`. It is not bundled. The project does not pull or ship any model. Its licence should be confirmed from the Ollama project before any statement about it is published.
- **qwen2.5:1.5b** and any other model a user pulls into Ollama are the user's responsibility. Check each model's licence before use. This project does not include any model weights.

## Not used

- SovereignGuard (Business Source License 1.1): concept reference only, no code copied.
- PrivAiTe detection model: not used.
- Gitleaks rules: not used.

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

## Frontend build (shipped in gds/static)

The console and demonstration JavaScript in `gds/static/_next/` is built from Next.js 16.5.3, React 19.3.1, react-dom 19.3.1 and scheduler, with the libraries Next.js vendors. All four are MIT licensed. Build-only packages listed in `frontend/package-lock.json` are not shipped.

### Next.js

```text
The MIT License (MIT)

Copyright (c) 2025 Vercel, Inc.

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

### React

```text
MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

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

### react-dom

```text
MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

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

### scheduler

```text
MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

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
