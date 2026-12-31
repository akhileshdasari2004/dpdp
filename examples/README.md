# Integration examples

All data here is synthetic. Start a server, then run any example from the repository root.

```bash
# terminal 1: the server, on http://127.0.0.1:8080
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_hex(24))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_hex(24))')"
python -m gds
```

In the second terminal, set `GDS_CLIENT_API_KEY` to the same value as in the first. Set `GDS_BASE_URL` if the
server is not on `http://127.0.0.1:8080`. No example contains or prints a key.

| File | Shows | Needs |
|---|---|---|
| `bash examples/curl.sh` | every client route with plain HTTP | curl 7.76 or newer |
| `python examples/python_app.py` | Python SDK: detect, redact, check, batch, chat | Python 3.12, `httpx` |
| `node examples/node_app.ts` | TypeScript client, no build step | Node 24 |
| `python examples/openai_client.py` | the `openai` package pointed at the gateway | `pip install openai` |
| `python examples/support_workflow.py` | check, redact before storing, then draft a reply | Python 3.12, `httpx` |

The model `gds-mock` is a simulated provider that echoes the masked message. It uses no model.

See [`docs/integration-guide.md`](../docs/integration-guide.md) for authentication, errors, timeouts and offsets.
