# Product walkthrough

About ten minutes, on your own machine, with synthetic data. No model and no network access are needed once
installed (see [quick start](quick-start.md)).

## 0. Start

```bash
export GDS_CLIENT_API_KEY="$(python -c 'import secrets;print(secrets.token_hex(24))')"
export GDS_ADMIN_API_KEY="$(python -c 'import secrets;print(secrets.token_hex(24))')"
python -m gds
```

Keep both values: applications use the client key, the console uses the admin key. Stop the server with Ctrl-C.
Check it with `curl http://127.0.0.1:8080/ready`.

## 1. Call it from an application

In a second terminal with the same `GDS_CLIENT_API_KEY`:

```bash
pip install -e sdk/python
python examples/python_app.py          # detect, redact, check, batch, chat
python examples/support_workflow.py    # one ticket drafted, one held back because it holds a card number
```

## 2. Try text in the console

Open `http://127.0.0.1:8080/ui/`, enter the admin key, then **Privacy Playground → Privacy API**. Load a sample,
choose Redact and run it. The request, the response and matching client code are shown.

![Privacy API mode in the Playground](screenshots/privacy-api.png)

## 3. Compare engines

**Evaluation Lab → Run comparison.** It takes well under a minute on an Apple M1. Switch between all types and the
types both engines claim to detect, then download the report.

![Comparison report in the Evaluation Lab](screenshots/evaluation-comparison.png)

## 4. Set a quality gate

**Policy Studio → Privacy-as-Code → Run gate on draft** passes with the stored strict policy. In the policy, change
`EMAIL_ADDRESS` to `allow` without saving, and run it again: it fails.

The same from a terminal:

```bash
gdpr-shield check --criteria eval/gates/regression.yaml --policy policy/policy-strict.yaml            # exit 0
gdpr-shield check --criteria eval/gates/regression.yaml --policy eval/gates/examples/weakened-policy.yaml  # exit 1
```

## 5. See what was recorded

**Overview** and **Request Inspector** show routes, outcomes and counts. No request text or detected value is stored.

![Overview with recorded activity](screenshots/overview.png)
