#!/usr/bin/env bash
# Every client route with curl. Synthetic data only.
#   export GDS_CLIENT_API_KEY=...          # the key the server was started with
#   export GDS_BASE_URL=http://127.0.0.1:8080   # optional
set -euo pipefail

: "${GDS_CLIENT_API_KEY:?set GDS_CLIENT_API_KEY to the client key of your server}"
BASE="${GDS_BASE_URL:-http://127.0.0.1:8080}"
case "$BASE" in
  https://*|http://127.0.0.1:*|http://localhost:*|"http://[::1]:"*) ;;
  *) echo "refusing to send text and the key over plain http to a non-local host" >&2; exit 2 ;;
esac

# The key is passed through --config so that it does not appear in the process list.
call() {
  curl --silent --show-error --max-time 30 --noproxy '127.0.0.1,localhost,::1' \
    --config <(printf 'header = "Authorization: Bearer %s"\n' "$GDS_CLIENT_API_KEY") "$@"
  echo
}
post() {  # post PATH JSON [extra curl options]
  local path="$1" body="$2"
  shift 2
  call "$BASE$path" --header 'Content-Type: application/json' --data-binary "$body" "$@"
}

echo "# health and readiness (no key needed)"
call --fail-with-body "$BASE/health"
call --fail-with-body "$BASE/ready"

echo "# capabilities"
call --fail-with-body "$BASE/v1/privacy/capabilities"

echo "# detect"
post /v1/privacy/detect '{"text":"Write to anna.schmidt@example.org or call +44 20 7946 0958.","language":"en"}' --fail-with-body

echo "# redact"
post /v1/privacy/redact '{"text":"Refund to IBAN DE89 3704 0044 0532 0130 00 please.","language":"en","style":"label"}' --fail-with-body

echo "# check: the decision for a test card number is block"
post /v1/privacy/check '{"text":"My card is 4111 1111 1111 1111.","language":"en"}' --fail-with-body

echo "# batch"
post /v1/privacy/batch '{"operation":"redact","items":[{"id":"t1","text":"Mail jan@example.org"},{"id":"t2","text":"The office opens at nine."}]}' --fail-with-body

echo "# gateway: models, then a chat with the mock provider (simulated reply, no model used)"
call --fail-with-body "$BASE/v1/models"
post /v1/chat/completions '{"model":"gds-mock","messages":[{"role":"user","content":"Draft a reply to anna.schmidt@example.org."}]}' --fail-with-body --include

echo "# gateway: a blocked request is refused with 422"
post /v1/chat/completions '{"model":"gds-mock","messages":[{"role":"user","content":"Charge 4111 1111 1111 1111 now."}]}' --write-out '\nHTTP %{http_code}'
