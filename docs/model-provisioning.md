# spaCy model provisioning

The gateway loads three spaCy pipelines at start-up: `en_core_web_md`, `de_core_news_md` and `fr_core_news_md`. Without them it refuses to start. This page describes how an operator supplies them without the project redistributing them.

## Position

- The project does not redistribute spaCy models. The repository contains no model files, and the gateway image contains none. The image was checked on 2026-12-28: no `core_news` or `core_web` package is installed in it.
- The operator installs the models into a directory they control, and mounts that directory read-only into the container. This is the same arrangement the licence inventory describes ("Users installing the model themselves from spaCy's index").
- The wheels come from the pinned spaCy 3.8.0 release URLs, and each is checked against its SHA-256 before installation. The script is `scripts/provision_models.sh`.

## Licence status (from `docs/license-inventory.md`)

| Model | Licence of the packaged model | Open review |
|---|---|---|
| `en_core_web_md` 3.8.0 | MIT | L-2: OntoNotes 5 terms, for commercial distribution of the model |
| `de_core_news_md` 3.8.0 | MIT | L-2: TIGER corpus terms, for commercial distribution |
| `fr_core_news_md` 3.8.0 | LGPL-LR | L-1: counsel review before any shipped image contains it |

Because the project does not ship an image with these models, L-1 and L-2 apply to a future decision to distribute a model-bearing image. They do not block an operator who installs the models for their own use. This is an engineering reading, not legal advice.

## Provisioning

```bash
# on the operator's machine; the target directory is outside the repository
PYTHON=python3 scripts/provision_models.sh "$HOME/gds-models"
```

To install from wheels already on disk, with no network access:

```bash
scripts/provision_models.sh "$HOME/gds-models" /path/to/wheels
```

A corrupted or substituted wheel stops the script with a hash mismatch and installs nothing. The test was run on 2026-12-28: a clean install passed, and a one-byte change to the English wheel stopped the script before the target directory was created.

## Running the container

```bash
docker run --rm -p 127.0.0.1:8080:8080 \
  -v "$HOME/gds-models":/opt/gds-models:ro \
  -e PYTHONPATH=/opt/gds-models \
  --env-file ./gds.env \
  gds-shield:detection-v4
```

`gds.env` must define `GDS_CLIENT_API_KEY` and `GDS_ADMIN_API_KEY`, each at least 32 characters and distinct. There are no defaults. The container binds to 127.0.0.1 on the host.

## Not done

- `en_core_web_lg` (allowed by the preferred stack) was not installed. Its wheel is 400 MB, and its installed size is roughly twice that. The machine had 2.2 GiB free when this was considered, and the owner asked that disk use be kept down. It can be provisioned with the same method once there is room. It would need a new manifest revision and a new benchmark run.
- No model is installed for Chinese, Spanish or other languages. Text in those languages is not covered by the detector.
