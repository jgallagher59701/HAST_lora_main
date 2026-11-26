#!/usr/bin/env bash
# Check a deployed endpoint end to end: a new record gets 201, the same record
# again gets 200, and a wrong token gets 401. Writes one object under
# readings/site=smoketest/ (left in place; the writer role can't delete it).
# Usage: HAST_URL=<endpoint> HAST_TOKEN=<token> ./smoke-test.sh
set -euo pipefail

: "${HAST_URL:?Set HAST_URL to the ingest endpoint}"
: "${HAST_TOKEN:?Set HAST_TOKEN to the shared secret}"

now="$(date -u +%s)"
received="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
record="{\"schema\":1,\"site\":\"smoketest\",\"node\":1,\"message\":1,\"time\":$now,\
\"battery_v\":4.0,\"last_tx_duration_ms\":300,\"temp_c\":20.0,\"humidity_pct\":50.0,\
\"status\":0,\"received_at\":\"$received\"}"

post() {
    curl -s -o /dev/null -w '%{http_code}' -X POST "$HAST_URL" \
        -H 'Content-Type: application/json' -H "X-HAST-Token: $1" -d "$record"
}

check() {
    if [ "$2" = "$3" ]; then echo "ok   $1: $2"; else echo "FAIL $1: got $2, want $3"; failed=1; fi
}

failed=0
check "new record" "$(post "$HAST_TOKEN")" 201
check "same record again" "$(post "$HAST_TOKEN")" 200
check "wrong token" "$(post "wrong-token")" 401
exit "$failed"
