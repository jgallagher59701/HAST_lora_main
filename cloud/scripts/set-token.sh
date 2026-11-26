#!/usr/bin/env bash
# Set or rotate the ingest shared secret (ADR-001). Generates a new random token
# unless HAST_TOKEN is already set in the environment, stores it in the function's
# environment, and prints it once for the host forwarder's config.
# After rotating, update every forwarder's config, or its uploads get 401.
set -euo pipefail
source "$(dirname "$0")/config.sh"

token="${HAST_TOKEN:-$(openssl rand -hex 32)}"

# update-function-configuration replaces all variables, so HAST_BUCKET is re-set too.
aws lambda update-function-configuration --function-name "$HAST_FUNCTION" \
    --environment "Variables={HAST_BUCKET=$HAST_BUCKET,HAST_TOKEN=$token}" >/dev/null
aws lambda wait function-updated --function-name "$HAST_FUNCTION"

echo "Token set on $HAST_FUNCTION. Put this in the forwarder config (token = ...):"
echo "$token"
