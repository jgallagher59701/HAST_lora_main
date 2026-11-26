#!/usr/bin/env bash
# Remove the ingest function, its URL and its role. The bucket and the readings
# in it are NOT deleted; cloud/README.md describes how to delete them by hand.
# The reader user (create-reader.sh) is removed only with --reader.
set -euo pipefail
source "$(dirname "$0")/config.sh"

if aws lambda get-function --function-name "$HAST_FUNCTION" >/dev/null 2>&1; then
    aws lambda delete-function-url-config --function-name "$HAST_FUNCTION" 2>/dev/null || true
    aws lambda delete-function --function-name "$HAST_FUNCTION"
    echo "Deleted function $HAST_FUNCTION and its URL"
fi

if aws iam get-role --role-name "$HAST_ROLE" >/dev/null 2>&1; then
    aws iam delete-role-policy --role-name "$HAST_ROLE" --policy-name hast-ingest-write || true
    aws iam delete-role --role-name "$HAST_ROLE"
    echo "Deleted role $HAST_ROLE"
fi

if [ "${1:-}" = "--reader" ] && aws iam get-user --user-name "$HAST_READER_USER" >/dev/null 2>&1; then
    for key in $(aws iam list-access-keys --user-name "$HAST_READER_USER" \
        --query 'AccessKeyMetadata[].AccessKeyId' --output text); do
        aws iam delete-access-key --user-name "$HAST_READER_USER" --access-key-id "$key"
    done
    aws iam delete-user-policy --user-name "$HAST_READER_USER" --policy-name hast-read-only || true
    aws iam delete-user --user-name "$HAST_READER_USER"
    echo "Deleted reader user $HAST_READER_USER"
fi

echo "Bucket $HAST_BUCKET was left in place."
