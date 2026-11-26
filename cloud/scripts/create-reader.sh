#!/usr/bin/env bash
# Create the read-only IAM user for consumers (NFR-012, UC-003): it may list the
# bucket and get objects under readings/, and nothing else.
# Idempotent: re-running re-applies the policy. An access key is created only when
# the user has none, or with --new-key (to rotate: create, switch, then delete the old one).
# The secret key is printed once; store it in an AWS CLI profile, e.g.
#   aws configure --profile hast-reader
set -euo pipefail
source "$(dirname "$0")/config.sh"

policy="{
  \"Version\": \"2012-10-17\",
  \"Statement\": [
    {\"Sid\": \"ListReadings\", \"Effect\": \"Allow\", \"Action\": \"s3:ListBucket\",
     \"Resource\": \"arn:aws:s3:::${HAST_BUCKET}\",
     \"Condition\": {\"StringLike\": {\"s3:prefix\": [\"${HAST_PREFIX}/*\"]}}},
    {\"Sid\": \"GetReadings\", \"Effect\": \"Allow\", \"Action\": \"s3:GetObject\",
     \"Resource\": \"arn:aws:s3:::${HAST_BUCKET}/${HAST_PREFIX}/*\"}
  ]
}"

if aws iam get-user --user-name "$HAST_READER_USER" >/dev/null 2>&1; then
    echo "User $HAST_READER_USER already exists"
else
    aws iam create-user --user-name "$HAST_READER_USER" >/dev/null
    echo "Created user $HAST_READER_USER"
fi

aws iam put-user-policy --user-name "$HAST_READER_USER" --policy-name hast-read-only \
    --policy-document "$policy"
echo "Applied read-only policy to $HAST_READER_USER"

keys="$(aws iam list-access-keys --user-name "$HAST_READER_USER" \
    --query 'length(AccessKeyMetadata)' --output text)"
if [ "$keys" = "0" ] || [ "${1:-}" = "--new-key" ]; then
    echo "New access key for $HAST_READER_USER (shown once):"
    aws iam create-access-key --user-name "$HAST_READER_USER" \
        --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text
else
    echo "$HAST_READER_USER already has an access key; pass --new-key to add another"
fi
