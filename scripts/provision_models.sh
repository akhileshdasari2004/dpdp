#!/usr/bin/env bash
# Install the spaCy models that the GDPR Shield detector loads into a directory the operator controls.
#
# The project does not redistribute these models, and the gateway image contains none. Mount the target
# directory read-only into the container and set PYTHONPATH to it. See docs/model-provisioning.md.
#
# Each wheel is downloaded from the pinned spaCy release URL and checked against its SHA-256 before anything is
# installed. A mismatch stops the script and leaves the target directory unchanged.
#
# Usage:
#   scripts/provision_models.sh <target-dir> [local-wheels-dir]
# With a local wheels directory, no network access is made; the wheels there are checked the same way.

set -euo pipefail

TARGET="${1:?usage: provision_models.sh <target-dir> [local-wheels-dir]}"
LOCAL_WHEELS="${2:-}"
PYTHON_BIN="${PYTHON:-python3}"
VERSION="3.8.0"
BASE_URL="https://github.com/explosion/spacy-models/releases/download"

# model name and the SHA-256 of its wheel at version 3.8.0
MODELS=(
  "en_core_web_md 5e6329fe3fecedb1d1a02c3ea2172ee0fede6cea6e4aefb6a02d832dba78a310"
  "de_core_news_md b903f59220f1e76dd672acdaa7fa454d6703fe056c5ccd6457820e70874116d0"
  "fr_core_news_md 8a70d090a54ef77525c3ffa6a6195b9d365f2cf369ae1cd84ede93f3d709079e"
)

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

FILES=()
for entry in "${MODELS[@]}"; do
  name="${entry% *}"
  expected="${entry#* }"
  file="${name}-${VERSION}-py3-none-any.whl"
  if [[ -n "$LOCAL_WHEELS" ]]; then
    src="$LOCAL_WHEELS/$file"
    [[ -f "$src" ]] || { echo "missing local wheel: $src" >&2; exit 1; }
    cp "$src" "$WORK/$file"
  else
    curl -fsSL -o "$WORK/$file" "$BASE_URL/${name}-${VERSION}/$file"
  fi
  actual="$(sha256_of "$WORK/$file")"
  if [[ "$actual" != "$expected" ]]; then
    echo "SHA-256 mismatch for $file: expected $expected, got $actual. Nothing installed." >&2
    exit 1
  fi
  echo "verified $file"
  FILES+=("$WORK/$file")
done

mkdir -p "$TARGET"
"$PYTHON_BIN" -m pip install --quiet --no-deps --no-cache-dir --upgrade --target "$TARGET" "${FILES[@]}"

for entry in "${MODELS[@]}"; do
  name="${entry% *}"
  [[ -d "$TARGET/$name" ]] || { echo "install incomplete: $name not found in $TARGET" >&2; exit 1; }
done
echo "installed into $TARGET: $(printf '%s ' "${MODELS[@]%% *}")"
