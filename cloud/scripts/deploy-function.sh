#!/usr/bin/env bash
# Build the ingest function zip and create or update the Lambda function and its
# public function URL. The function itself checks the X-HAST-Token header (ADR-001);
# run set-token.sh after the first deploy.
set -euo pipefail
source "$(dirname "$0")/config.sh"

build="$CLOUD_DIR/build"
rm -rf "$build"
mkdir -p "$build/pkg"

# Bundle a pinned boto3 so S3 conditional writes don't depend on the runtime's copy.
python3 -m pip install --quiet --target "$build/pkg" "boto3==1.44.12"
cp -R "$REPO_DIR/host/hast_ingest" "$build/pkg/"
cp -R "$CLOUD_DIR/hast_cloud" "$build/pkg/"
find "$build/pkg" -name "__pycache__" -type d -prune -exec rm -rf {} +
(cd "$build/pkg" && zip -q -r "$build/function.zip" .)
echo "Built $build/function.zip ($(du -h "$build/function.zip" | cut -f1))"

role_arn="arn:aws:iam::${AWS_ACCOUNT_ID}:role/${HAST_ROLE}"

if aws lambda get-function --function-name "$HAST_FUNCTION" >/dev/null 2>&1; then
    aws lambda update-function-code --function-name "$HAST_FUNCTION" \
        --zip-file "fileb://$build/function.zip" >/dev/null
    echo "Updated code for $HAST_FUNCTION"
else
    aws lambda create-function --function-name "$HAST_FUNCTION" \
        --runtime "$HAST_RUNTIME" --role "$role_arn" \
        --handler hast_cloud.aws_lambda.handler \
        --timeout 10 --memory-size 256 \
        --environment "Variables={HAST_BUCKET=$HAST_BUCKET}" \
        --zip-file "fileb://$build/function.zip" >/dev/null
    echo "Created $HAST_FUNCTION (no token yet: every request gets 401 until set-token.sh runs)"
fi
aws lambda wait function-updated --function-name "$HAST_FUNCTION"

if ! aws lambda get-function-url-config --function-name "$HAST_FUNCTION" >/dev/null 2>&1; then
    aws lambda create-function-url-config --function-name "$HAST_FUNCTION" \
        --auth-type NONE >/dev/null
fi

# A public function URL needs two resource-policy statements: InvokeFunctionUrl, and
# InvokeFunction limited to calls made through the URL. Without the second, the URL
# answers 403 before the function runs. Each is added only if missing, so re-running
# this script also repairs a function deployed before the second one was required.
policy="$(aws lambda get-policy --function-name "$HAST_FUNCTION" \
    --query Policy --output text 2>/dev/null || true)"
if [[ "$policy" != *'"Sid":"public-function-url"'* ]]; then
    aws lambda add-permission --function-name "$HAST_FUNCTION" \
        --statement-id public-function-url --action lambda:InvokeFunctionUrl \
        --principal "*" --function-url-auth-type NONE >/dev/null
    echo "Allowed public calls to the function URL"
fi
if [[ "$policy" != *'"Sid":"public-function-url-invoke"'* ]]; then
    aws lambda add-permission --function-name "$HAST_FUNCTION" \
        --statement-id public-function-url-invoke --action lambda:InvokeFunction \
        --principal "*" --invoked-via-function-url >/dev/null
    echo "Allowed the function URL to invoke the function"
fi

url="$(aws lambda get-function-url-config --function-name "$HAST_FUNCTION" \
    --query FunctionUrl --output text)"
echo "Ingest endpoint: $url"
