#!/usr/bin/env bash
# Create the ingest function's IAM role: it may only add objects under readings/
# and write its own logs. No read, overwrite-by-delete or delete (NFR-012).
# Idempotent: re-running re-applies the inline policy.
set -euo pipefail
source "$(dirname "$0")/config.sh"

trust='{
  "Version": "2012-10-17",
  "Statement": [{"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"},
                 "Action": "sts:AssumeRole"}]
}'

policy="{
  \"Version\": \"2012-10-17\",
  \"Statement\": [
    {\"Sid\": \"AddReadings\", \"Effect\": \"Allow\", \"Action\": \"s3:PutObject\",
     \"Resource\": \"arn:aws:s3:::${HAST_BUCKET}/${HAST_PREFIX}/*\"},
    {\"Sid\": \"Logs\", \"Effect\": \"Allow\",
     \"Action\": [\"logs:CreateLogGroup\", \"logs:CreateLogStream\", \"logs:PutLogEvents\"],
     \"Resource\": \"arn:aws:logs:${AWS_REGION}:${AWS_ACCOUNT_ID}:*\"}
  ]
}"

if aws iam get-role --role-name "$HAST_ROLE" >/dev/null 2>&1; then
    echo "Role $HAST_ROLE already exists"
else
    aws iam create-role --role-name "$HAST_ROLE" \
        --assume-role-policy-document "$trust" >/dev/null
    echo "Created role $HAST_ROLE (new roles can take ~10 s to become usable)"
fi

aws iam put-role-policy --role-name "$HAST_ROLE" --policy-name hast-ingest-write \
    --policy-document "$policy"
echo "Applied write-only policy to $HAST_ROLE"
