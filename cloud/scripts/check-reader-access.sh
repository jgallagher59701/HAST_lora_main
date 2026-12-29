#!/usr/bin/env bash
# Check NFR-012 on the real bucket: the reader credential can list and read
# readings but cannot add or delete them, and anonymous access is refused.
# Run with the reader's credentials, e.g.
#   AWS_PROFILE=hast-reader HAST_BUCKET=<bucket> cloud/scripts/check-reader-access.sh
# Needs at least one stored reading (run smoke-test.sh first).
#
# It first checks that the credentials belong to the reader user
# (HAST_READER_USER, default hast-reader) and stops if not, because the other
# checks mean nothing when run as someone else (BUG-004). Set HAST_ACCOUNT_ID to
# also require the bucket's AWS account.
set -uo pipefail

: "${HAST_BUCKET:?Set HAST_BUCKET}"
reader="${HAST_READER_USER:-hast-reader}"
failed=0
ok()   { echo "ok   $1"; }
fail() { echo "FAIL $1"; failed=1; }

arn="$(aws sts get-caller-identity --query Arn --output text 2>/dev/null)"
case "$arn" in
    arn:aws:iam::*:user/"$reader") ;;
    *)
        echo "FAIL not the reader user: these credentials are ${arn:-not valid}, not IAM user $reader."
        echo "     Set AWS_PROFILE to the reader's profile and check it with 'aws sts get-caller-identity'."
        exit 1 ;;
esac
account="$(echo "$arn" | cut -d: -f5)"
if [ -n "${HAST_ACCOUNT_ID:-}" ] && [ "$account" != "$HAST_ACCOUNT_ID" ]; then
    echo "FAIL $arn is not in account $HAST_ACCOUNT_ID"
    exit 1
fi
ok "running as $arn"

# --max-keys with --no-paginate asks S3 for one key. (--max-items with --output text
# appends a "None" pagination line, which corrupts the key used by the checks below.)
key="$(aws s3api list-objects-v2 --bucket "$HAST_BUCKET" --prefix readings/ --max-keys 1 \
    --no-paginate --query 'Contents[0].Key' --output text 2>/dev/null)"
if [ -n "$key" ] && [ "$key" != "None" ]; then ok "reader can list readings/"; else fail "reader can't list readings/ (or it is empty)"; fi

if [ -n "$key" ] && [ "$key" != "None" ] && aws s3 cp "s3://$HAST_BUCKET/$key" - >/dev/null 2>&1; then
    ok "reader can get $key"
else
    fail "reader can't get a reading"
fi

probe="readings/site=access-check/probe.json"
if aws s3api put-object --bucket "$HAST_BUCKET" --key "$probe" --body /dev/null >/dev/null 2>&1; then
    fail "reader was allowed to add $probe"
else
    ok "reader can't add objects"
fi

if [ -n "$key" ] && [ "$key" != "None" ] && \
    aws s3api delete-object --bucket "$HAST_BUCKET" --key "$key" >/dev/null 2>&1; then
    fail "reader was allowed to delete $key (versioning keeps the old version)"
else
    ok "reader can't delete objects"
fi

if [ -n "$key" ] && [ "$key" != "None" ] && \
    aws s3 cp "s3://$HAST_BUCKET/$key" - --no-sign-request >/dev/null 2>&1; then
    fail "anonymous read of $key succeeded"
else
    ok "anonymous read refused"
fi

exit "$failed"
