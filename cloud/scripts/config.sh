# Shared settings for the HAST cloud scripts. Sourced, not run.
# Override any of these in the environment before running a script.

: "${HAST_BUCKET:?Set HAST_BUCKET to the S3 bucket name (globally unique)}"
export AWS_REGION="${AWS_REGION:-us-east-1}"
export HAST_FUNCTION="${HAST_FUNCTION:-hast-ingest}"
export HAST_ROLE="${HAST_ROLE:-hast-ingest-role}"
export HAST_READER_USER="${HAST_READER_USER:-hast-reader}"
export HAST_RUNTIME="${HAST_RUNTIME:-python3.11}"
export HAST_PREFIX="readings"

AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export AWS_ACCOUNT_ID

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export SCRIPT_DIR
export CLOUD_DIR="${SCRIPT_DIR%/scripts}"
export REPO_DIR="${CLOUD_DIR%/cloud}"
