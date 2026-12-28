# Quick start

This guide runs GDPR Shield on your own machine, on loopback only. It uses synthetic test data and the mock provider, so no model download is needed beyond the spaCy language models.

## Requirements

- Python 3.12 (the project pins `>=3.12,<3.13`).
- Enough free disk space for the Python packages and the three spaCy models. The total size was not measured for this release.
- Network access during installation only (PyPI and the spaCy model release URLs).
- Optional: [Ollama](https://ollama.com) with a model you have already installed, for the live-model path.

## 1. Create an environment and install

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.lock.txt -r requirements-models.lock.txt
pip install -e . --no-deps
```

`requirements.lock.txt` pins the 67 runtime packages the gateway needs. `requirements-models.lock.txt` pins the three spaCy models (`en_core_web_md`, `de_core_news_md`, `fr_core_news_md`) by release URL and SHA-256. Install both, as above. To run the tests, use `requirements-dev.lock.txt` in place of `requirements.lock.txt`: `pip install -r requirements-dev.lock.txt -r requirements-models.lock.txt`, then `pytest`. If you prefer not to use the lock files, install the packages listed in `pyproject.toml` and then run `python -m spacy download en_core_web_md` (and the German and French equivalents). Detection will not start unless all three models are present, because each language is loaded at start-up.

## 2. Create keys

The gateway refuses to start without two keys, and the two must differ. Generate them and keep them out of version control:

```bash
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
```

Store them in a file with mode `0600` if you need them again. Do not paste them into chat, logs or issue trackers.

## 3. Start the gateway

```bash
python -m gds
```

The default address is `http://127.0.0.1:8080`. Check it with:

```bash
curl -s http://127.0.0.1:8080/health
```

## 4. Send a request

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $GDS_CLIENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gds-mock","messages":[{"role":"user","content":"Please contact jane.doe@example.org about the renewal."}]}'
```

The mock provider replies with a label. The provider sees `<EMAIL_ADDRESS_1>`, not the address. A request containing a card number such as `4111 1111 1111 1111` is refused with `422 blocked_by_policy`, and nothing is forwarded.

## 5. Use the operator console

Open `http://127.0.0.1:8080/ui/`. The console needs the admin key, which is kept in `sessionStorage` for the current browser session only. It is never placed in the URL.

## 6. Run the tests

```bash
python -m pytest -q
```

Six tests are skipped in the release copy because they read the synthetic evaluation dataset, which is withheld. Each skip states its reason.

## Optional: restricted demonstration mode

```bash
GDS_DEMO_MODE=1 GDS_PORT=8090 python -m gds
```

This mode exposes only the fixed synthetic demonstration scenarios at `/ui/demo.html`. Every other route returns 404. It is meant for a local demonstration, not for public hosting.

## Optional: local model

```bash
export GDS_OLLAMA_BASE_URL=http://127.0.0.1:11434
export GDS_OLLAMA_MODEL=qwen2.5:1.5b   # any model you have already pulled
```

Then use a model name that routes to the Ollama provider. The gateway still masks the request before it leaves the process.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Start-up fails with a missing key message | `GDS_CLIENT_API_KEY` or `GDS_ADMIN_API_KEY` is unset, or the two are identical. |
| Start-up fails while loading spaCy | A language model is missing. Install the model named in the error. |
| `411 length_required` | The client sent a chunked body. Send a `Content-Length` header. |
| `503 audit_unavailable` | The audit database could not be written. Nothing was forwarded. Check `GDS_DB_PATH` and its directory permissions. |
