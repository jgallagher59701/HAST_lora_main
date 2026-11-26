#!/usr/bin/env bash
# Create the private, versioned bucket that holds readings (NFR-012, ADR-002).
# Idempotent: re-running re-applies the public-access block and versioning.
set -euo pipefail
source "$(dirname "$0")/config.sh"

if aws s3api head-bucket --bucket "$HAST_BUCKET" 2>/dev/null; then
    echo "Bucket $HAST_BUCKET already exists"
elif [ "$AWS_REGION" = "us-east-1" ]; then
    aws s3api create-bucket --bucket "$HAST_BUCKET" --region "$AWS_REGION" >/dev/null
    echo "Created bucket $HAST_BUCKET"
else
    aws s3api create-bucket --bucket "$HAST_BUCKET" --region "$AWS_REGION" \
        --create-bucket-configuration "LocationConstraint=$AWS_REGION" >/dev/null
    echo "Created bucket $HAST_BUCKET"
fi

aws s3api put-public-access-block --bucket "$HAST_BUCKET" \
    --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$HAST_BUCKET" \
    --versioning-configuration Status=Enabled
echo "Public access blocked and versioning enabled on $HAST_BUCKET"
