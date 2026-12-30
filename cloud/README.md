# HAST cloud ingest

Receives readings by HTTPS POST and stores each one once in an object store
(ADR-001, ADR-002). The proof of concept runs on AWS: a Lambda function behind a
function URL, writing to an S3 bucket.

| Path | What it is |
|---|---|
| `hast_cloud/ingest.py` | Provider-neutral core: token check, validation, store-once write |
| `hast_cloud/aws_lambda.py` | AWS Lambda function-URL glue (AWS-specific) |
| `../host/hast_ingest/` | Shared record schema, object naming and storage adapters, bundled into the function |
| `scripts/` | AWS CLI scripts that create, update and remove the cloud resources |

Moving to another provider (IC-010) means a new storage adapter beside
`host/hast_ingest/s3_store.py`, a new glue module beside `aws_lambda.py`, and new
scripts. The core, the record schema and the object names don't change.

## Tests

From the repo root, with the virtual environment set up. Name a Python 3.11 whose
OpenSSL has working CA certificates, such as Homebrew's: a bare `python3.11` may
resolve to PlatformIO's bundled copy, which can't verify HTTPS certificates
(`host/README.md`).

```bash
/opt/homebrew/bin/python3.11 -m venv .venv
```

```bash
.venv/bin/pip install -e "host[dev,read]" -e "cloud[dev]"
```

```bash
cd cloud && ../.venv/bin/pytest
```

Tests use an in-memory store and moto's mock S3. They never touch a real AWS account.

## Deploying

The scripts need the AWS CLI, configured with credentials allowed to manage S3,
IAM and Lambda. Each one reads its settings from `scripts/config.sh`:

| Variable | Default | Meaning |
|---|---|---|
| `HAST_BUCKET` | (required) | Bucket name, globally unique |
| `AWS_REGION` | `us-east-1` | Region for every resource |
| `HAST_FUNCTION` | `hast-ingest` | Lambda function name |
| `HAST_ROLE` | `hast-ingest-role` | The function's IAM role |
| `HAST_READER_USER` | `hast-reader` | Read-only IAM user (see `create-reader.sh`) |
| `HAST_RUNTIME` | `python3.11` | Lambda runtime; matches the dev Python version |

Run them in this order. Each script can be run again safely.

| Script | Creates or changes | Undo |
|---|---|---|
| `create-bucket.sh` | The bucket, with Block Public Access and versioning on | Delete by hand (below) |
| `create-ingest-role.sh` | IAM role allowed only `s3:PutObject` under `readings/`, plus its logs | `teardown.sh` |
| `deploy-function.sh` | Builds `build/function.zip`, creates or updates the function and its public URL, prints the endpoint | `teardown.sh` |
| `set-token.sh` | Sets or rotates the shared secret in the function's environment and prints it | Run again to rotate |
| `smoke-test.sh` | Posts one test record under `site=smoketest`: expects 201, then 200, then 401 for a wrong token | Object stays (write-only role) |
| `create-reader.sh` | Read-only IAM user and access key for consumers | `teardown.sh --reader` |
| `check-reader-access.sh` | Run with the reader's credentials: stops unless they are the reader user, then confirms it can list and get, can't add or delete, and anonymous reads fail (NFR-012) | Changes nothing if the checks pass |
| `teardown.sh` | Deletes the function, its URL and role; with `--reader`, also the reader user | — |

Example:

```bash
export HAST_BUCKET=<your-bucket-name>
```

```bash
cloud/scripts/create-bucket.sh && cloud/scripts/create-ingest-role.sh && cloud/scripts/deploy-function.sh
```

```bash
cloud/scripts/set-token.sh
```

```bash
HAST_URL=<endpoint printed by deploy> HAST_TOKEN=<token printed by set-token> cloud/scripts/smoke-test.sh
```

To set up a reader, run `create-reader.sh` and store the key it prints in a
profile. Then check the profile: the ARN must end in `:user/hast-reader` (or
your `HAST_READER_USER`), in the bucket's account. A profile holding some other
key is easy to miss, because many commands still work (BUG-004).

```bash
aws configure --profile hast-reader
```

```bash
aws sts get-caller-identity --profile hast-reader
```

```bash
AWS_PROFILE=hast-reader cloud/scripts/check-reader-access.sh
```

`check-reader-access.sh` makes the same identity check, and stops before the
other checks if it fails. Set `HAST_ACCOUNT_ID` to also require the bucket's
account.

Readers then download or query the data as described in
[docs/querying-readings.md](../docs/querying-readings.md).

### Things to verify on the first real deploy

These can't be checked against moto:

- **Duplicates get 200, not an error.** The role has `s3:PutObject` but not
  `s3:GetObject`. The smoke test's second POST confirms that S3 answers the
  conditional write with "precondition failed" (412), which the function turns
  into 200.
- **Function URL permissions (confirmed 2026-11-28).** A public function URL
  needs two resource-policy statements: `lambda:InvokeFunctionUrl`, and
  `lambda:InvokeFunction` restricted to calls made through the URL. With only
  the first, the URL answers 403 `Forbidden` before the function runs.
  `deploy-function.sh` adds whichever is missing, so re-running it repairs an
  older deployment.
- **Service control policies.** On an account inside an AWS Organization, a
  service control policy can deny Lambda outright ("explicit deny in a service
  control policy"). No permission in the account overrides that; it has to be
  changed in the organization, or the scripts run in a region it allows
  (`AWS_REGION`).

### Deleting the bucket

`teardown.sh` never deletes data. To remove the bucket and every reading in
it, which can't be undone, empty all object versions first:

```bash
aws s3api delete-objects --bucket "$HAST_BUCKET" --delete "$(aws s3api list-object-versions --bucket "$HAST_BUCKET" --query '{Objects: Versions[].{Key:Key,VersionId:VersionId}}' --output json)"
```

```bash
aws s3api delete-bucket --bucket "$HAST_BUCKET"
```

The first command deletes up to 1000 versions per run. Repeat it until the
bucket is empty, and do the same for `DeleteMarkers`.
