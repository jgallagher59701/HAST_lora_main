# Task Plan: Write a guide to querying the stored readings

**Task:** TASK-012
**Status:** Done
**Created:** 2026-12-28

## Summary

Add `docs/querying-readings.md`, a short guide for anyone who wants the uploaded
readings: how to get read access, download them with `hast-read`, query them with
DuckDB, and what the records and folders contain. Link it from the three READMEs.

## Motivation

GitHub issue #14: "Write a document that describes how to query the data in S3.
This might use Athena or download the data into DuckDB." Since then, FEAT-001 added
`hast-read` and dropped Athena, and TASK-011 made whole-bucket downloads fast. The
pieces now exist but are scattered across `host/README.md`,
`host/examples/query_duckdb.py`, `cloud/README.md` and ADR-001/ADR-002.

## Related requirements / constraints

- FR-018, UC-003: other software lists and reads stored readings by site, date and
  node. The guide documents the two ways to do that.
- NFR-012: readers only read. The guide uses the `hast-reader` credential and the
  `get-caller-identity` check (BUG-004).
- IC-010: no dependency on one provider. The guide says S3 is today's store and that
  the layout (immutable JSON objects under `key=value` folders) works on any object
  store or a local copy. Examples use `s3://` because that's what exists.
- ADR-001 (record schema v1) and ADR-002 (key layout): the guide summarizes them and
  links to them rather than copying them in full.

## Scope

**In scope:**
1. New file `docs/querying-readings.md` (creates `docs/`), with these sections:
   1. Who this is for and the two routes (`hast-read` for files; DuckDB for SQL).
   2. Getting read access: the reader profile from `cloud/scripts/create-reader.sh`,
      `aws sts get-caller-identity`, `HAST_BUCKET`. Points to `cloud/README.md` for
      setup rather than repeating it.
   3. `hast-read`: install, the common selections (everything; one site; date range;
      include/exclude nodes), CSV vs JSON Lines, `--output`, expected speed. Points
      to `host/README.md` for the full options table.
   4. DuckDB: run `host/examples/query_duckdb.py`, then the same query in the DuckDB
      CLI, plus two or three short example queries (per-node daily summary; one
      node's readings over a date range; latest reading per node). Notes that site,
      date and node come from the folder names, and that filtering on them lets
      DuckDB skip folders.
   5. Data reference: record fields with types and units (from ADR-001); key layout
      (from ADR-002); `time` vs `received_at`; dates are UTC.
2. One-line links to the guide from `README.md`, `host/README.md` (the
   `hast-read` section) and `cloud/README.md` (near `create-reader.sh`).

**Out of scope:** Athena or any query service; `aws s3 sync` / copy-then-query;
pandas or other libraries; any code change (`hast-read`, `query_duckdb.py`);
moving or trimming the existing `hast-read` section of `host/README.md`.

## Approach

1. Re-read `host/README.md`, `cloud/README.md`, `query_duckdb.py`, ADR-001 and
   ADR-002 so the guide matches them exactly (option names, defaults, field names).
2. Write `docs/querying-readings.md` with the five sections above. Keep it short:
   link to existing docs for full detail instead of duplicating it.
3. Check every example query against a local copy of the layout built from test
   records (a few JSON files under `tmp/.../readings/site=lab/...`) with the DuckDB
   in `.venv` (installed by `host[read]`), so no SQL is published untested. No real
   bucket is needed.
4. Add the three links.

**Completeness check:** every command and option in the guide is checked against
`hast-read --help` and the DuckDB run in step 3. Every field in `record.FIELDS`
appears in the data reference (compare the two lists).

## Verification

- Every SQL example runs against the local test layout and gives the expected rows.
- Every `hast-read` option named in the guide exists in `hast-read --help`.
- The field table lists exactly the names in `hast_ingest.record.FIELDS`.
- All relative links in the new file and the three edited READMEs resolve.
- No code changes, so the test suites are unaffected. Run them anyway (host and
  cloud) to confirm.
- Optional, by the user: run one DuckDB example against the live bucket with
  `AWS_PROFILE=hast-reader`.

## Risks

- The guide drifts from `host/README.md` as options change. Mitigation: the guide
  links to the README's options table instead of copying it.
- DuckDB's S3 extensions change their setup syntax. Mitigation: pin the DuckDB
  version the examples were tested with in the guide.

## Open questions

- None blocking.

## Work log

### 2026-12-28 21:16 MST — Plan created

**Prompt:**

> /plan-task #14

Read issue #14, the task log, the existing reader docs and ADR-001/ADR-002. User
chose: category Documentation; `docs/querying-readings.md`; cover `hast-read`, DuckDB
SQL, and the record format and key layout (not `aws s3 sync`); branch
`jhrg/query-docs`. Logged TASK-012 and drafted this plan.

### 2026-12-28 21:19 MST — Implemented; waiting on review

**Prompt:**

> implement TASK-012, commit when done

Wrote `docs/querying-readings.md` (access, `hast-read`, DuckDB, record fields and
key layout) and linked it from `README.md`, `host/README.md` and `cloud/README.md`.
Verified against a 48-object local copy of the layout built with `hast_ingest`:
every SQL block in the guide, extracted from the file, runs on DuckDB 2.0.1;
`query_duckdb.py` runs on it too; the field table equals `record.FIELDS`; every
`hast-read` option used is in `--help`; every relative link and anchor resolves.
Host 126 and cloud 27 tests pass. Deviations: DuckDB is in `host[dev]`, not
`host[read]`, so the guide installs it with `pip install duckdb==2.0.1`; the DuckDB
command-line program isn't installed here, so the SQL was run through the Python
API only. Not checked: the S3 setup lines (`INSTALL`, `CREATE SECRET`) against the
live bucket; that's the optional user check. Task set to `In Progress`.

### 2026-12-29 19:09 MST — Marked Done

**Prompt:**

> merged #24, mark TASK-012 done and close #14

PR #24 (the guide and README links) is merged. At the user's word, set TASK-012 and
this plan to `Done`, on branch `jhrg/task-012-done`. Closed issue #14 as completed,
with the comment the user approved.
