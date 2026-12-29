# Bugfix Plan: `hast-reader` credential can't read the readings bucket

**Bug:** BUG-004
**Status:** Draft
**Created:** 2026-12-27

## Summary

The local `hast-reader` AWS profile holds a key from a different AWS account, so the
read-only reader path (NFR-012) can't be used or verified. This fix restores a
correct reader key in the profile. It also makes `check-reader-access.sh` refuse to
run as anyone but the reader user, so a wrong profile is reported as a wrong profile.

## Root cause

Established by read-only checks on 2026-12-27 (see BUG-004):

- `aws sts get-caller-identity --profile hast-reader` returns IAM user `jhrg` in AWS
  account …4135. The readings bucket and the `hast-reader` user are in account
  …1417.
- In account …1417, user `hast-reader` exists, has inline policy `hast-read-only`
  (from `cloud/scripts/create-reader.sh`) and one active access key, …SZKQ. The
  profile holds a different key, …ATGB.
- Ruled out: a missing user, a missing policy, a deactivated key, and `AWS_*`
  environment variables overriding the profile (none are set).
- Unknown: when and how the profile was overwritten. It worked on 2026-11-28.

Not yet ruled out: whether the `hast-read-only` policy also allows the delimiter
listing FEAT-001 added. By reading it, the `s3:prefix` condition `readings/*` matches
the `readings/` prefix that listing uses, but this hasn't been run with the real
reader key. Verification step 3 covers it.

Contributing gap: `cloud/scripts/check-reader-access.sh` checks list, get, put,
delete and anonymous access, but not *who* is calling. With a wrong profile it fails
or passes for the wrong reason.

## Related requirements

- NFR-012: "readers can only read". The reader credential can't be used, and the
  read-only checks can't be run as the reader.
- UC-003, precondition: "the consumer holds a read-only credential for it".

## Fix approach

1. **Restore the credential (done by the user; operational, nothing to commit).**
   The secret for key …SZKQ was printed once on 2026-11-28 and is probably gone.
   - Using an admin profile for account …1417, run
     `HAST_BUCKET=<bucket> cloud/scripts/create-reader.sh --new-key`.
   - Store the printed key with `aws configure --profile hast-reader`.
   - Confirm with `aws sts get-caller-identity --profile hast-reader` that it shows
     `user/hast-reader` in account …1417.
   - Then delete the old key:
     `aws iam delete-access-key --user-name hast-reader --access-key-id <…SZKQ>`.

   If the …SZKQ secret is still on file, restoring it in the profile works instead,
   with no rotation.
2. **Identity check in `check-reader-access.sh` (code).** Before the other checks, call
   `aws sts get-caller-identity`. Fail, and stop with a clear message, unless the ARN
   ends in `:user/${HAST_READER_USER:-hast-reader}`. If `HAST_ACCOUNT_ID` is set, also
   require that account. The reader can't look up the bucket's account itself, so the
   account check is opt-in. This would have caught this bug: the user name is `jhrg`.
3. **Docs.** In `host/README.md` and `cloud/README.md`, add the `get-caller-identity`
   check to the reader-profile setup steps.

Why this scope: the bug itself is local configuration, which code can't fix. The
narrowest repo change that stops it from recurring silently is the identity check.
Making `hast-read` itself check identity would add an STS call and AWS-specific logic
to the reader path, outside the S3 adapter (IC-010), for little gain.

## Regression risk

- `check-reader-access.sh` is run by hand only, never in CI. The new check could
  wrongly fail if `HAST_READER_USER` was customized when the reader was created. The
  check uses the same variable, with the same default as `config.sh`.
- No Python code changes, so `hast-read`, the forwarder and the Lambda are unaffected.

## Verification

- **Regression test (new):** a pytest in `cloud/tests/` runs `check-reader-access.sh`
  with a stub `aws` executable first on `PATH`.
  - When the stub's `sts get-caller-identity` returns `…:user/jhrg`, the script exits
    non-zero with a "not the reader user" message and makes no S3 calls.
  - When it returns `…:user/hast-reader`, the script proceeds to the S3 checks.

  It runs no real AWS calls. It fails before step 2 and passes after.
- **Live (user):** after fix step 1, re-run the BUG-004 reproduction steps:
  - `aws sts get-caller-identity --profile hast-reader` shows `user/hast-reader` in
    account …1417.
  - `AWS_PROFILE=hast-reader HAST_BUCKET=<bucket> cloud/scripts/check-reader-access.sh`
    passes all checks.
  - `AWS_PROFILE=hast-reader .venv/bin/hast-read --output all.csv` succeeds. This also
    confirms the FEAT-001 delimiter listing under the read-only policy.

## Out of scope

- How fast `hast-read` downloads (a separate task).
- Moving the reader from a long-lived IAM user key to SSO or role-based credentials.
- Finding out how the local profile was overwritten.

## Work log

### 2026-12-27 18:59 MST — Plan created

**Prompt:**

> /fix-bug hast-reader credential can't read the readings bucket: the read-only hast-reader user created by cloud/scripts/create-reader.sh couldn't be used to run hast-read against the live bucket during FEAT-001 verification (2026-12-27); another AWS user was needed. NFR-012's read-only reader path is unverified. User approved creating the GitHub issue with title "hast-reader credential can't read the readings bucket" and body "The read-only hast-reader user created by cloud/scripts/create-reader.sh couldn't be used to run hast-read against the live bucket during FEAT-001 verification; another AWS user was needed. NFR-012's read-only reader path is therefore unverified. Cause not yet investigated." Branch jhrg/reader-credential already created and approved.

Logged BUG-004 (Medium; NFR-012, UC-003) and created issue #16, using updated text
the user approved. Read-only AWS checks traced the cause to the local `hast-reader`
profile holding a key from another AWS account; the IAM user, policy and key are
intact. Drafted the fix: rotate and restore the key (user), add an identity check to
`check-reader-access.sh` with a stubbed-`aws` regression test, and update the docs.

### 2026-12-28 19:00 MST — Fix steps 1–3 done; live verification left

**Prompt:**

> Ok, steps 1 and 2 done, three skipped.

Fix step 1 (user): the user restored the `hast-reader` profile with the existing
…SZKQ key, so no rotation and no old key to delete. Merged `origin/main` into the
branch (FEAT-001 and TASK-011 had landed). Step 2: `check-reader-access.sh` now
calls `sts get-caller-identity` first and stops, before any S3 call, unless the ARN
ends in `:user/${HAST_READER_USER:-hast-reader}`; `HAST_ACCOUNT_ID` adds an opt-in
account check. Added `cloud/tests/test_check_reader_access.py` (7 tests, stub `aws`
on `PATH`, no real AWS): 5 failed before the change (the `user/jhrg` case passed
every check with exit 0) and all pass after. Step 3: reader setup in
`host/README.md` and `cloud/README.md` now includes the `get-caller-identity`
check. Host 126 and cloud 27 tests pass; ruff clean. Left: the user's live run of
`check-reader-access.sh` and `hast-read` with `AWS_PROFILE=hast-reader`.

### 2026-12-28 19:56 MST — BUG-004 marked Fixed

**Prompt:**

> merged #18, mark BUG-004 fixed

(Followed by "OK, it's merged now, go ahead" once PR #18 showed as merged.) PR #18,
with the identity check, regression test and docs, is merged into `main`. At the
user's word, set BUG-004 to `Fixed` in `ai-docs/bugs/BUG-LOG.md`, on branch
`jhrg/bug-004-fixed`. Issue #16 closed with the user's approval.
