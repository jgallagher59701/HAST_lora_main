# Plan: CSV download of uploaded readings

**Feature:** FEAT-001
**Status:** Draft
**Created:** 2026-12-26

## Summary

Issue #12 asks for a Python program that downloads the readings in the cloud store
as CSV. It should name the bucket optionally (defaulting to the uploader's bucket),
read all sites or one, and, within one site, include or exclude nodes by number.
The existing `hast-read` command (built under `s3-ingest-poc-plan.md`) already writes
CSV for one site, one date range and at most one node. This plan extends `hast-read`
to cover the rest of the issue. It doesn't add a new program or use Athena.

## Requirements traced

- FR-018: list and read stored readings, selecting by site, date and node,
  without reading every stored record. Every new selection (all sites, all dates,
  several nodes, excluded nodes) still lists only the key prefixes it needs.
- UC-003: downstream software reads uploaded readings. Main flow steps 1–3; the
  alternate flows (no match gives an empty result, a reading not yet forwarded is
  absent, a re-sent reading appears once) stay covered by the existing tests and are
  extended to the new selections.
- NFR-012: the reader stays read-only. The tool uses only list and get, with the
  existing `hast-reader` credential and its IAM policy unchanged.

Not stated by any FR (recorded as a gap in FEAT-001): CSV as the output format and
excluding nodes. This plan treats both as details of FR-018 / UC-003, as the user
decided on 2026-12-26.

## Constraints considered

- **IC-010 (provider-neutral store). Tension flagged:** the issue suggests AWS
  Athena. Athena is an AWS-only query engine. It would also need a Glue table and a
  bucket where the reader can *write* query results, which goes beyond NFR-012's
  "readers can only read". **This plan does not use Athena.** Selection works on
  ADR-002's `key=value` prefixes through the provider-neutral `ObjectStore`
  interface. The only new store operation, listing the "child folders" under a
  prefix (a delimiter listing), is offered by S3 (`Delimiter`), GCS (`delimiter`)
  and Azure Blob (`delimiter`) alike. It's implemented in `MemoryStore` and the S3
  adapter, and boto3 stays confined to `s3_store.py`. **Resolved 2026-12-26: the
  user decided to drop Athena**, so the tension doesn't arise.
- **IC-005 (nodes 1–15):** `--node` and `--exclude-node` values are validated to
  1–15. Anything else is a usage error, not an empty result.
- **ADR-002 (object layout):** relied on, not changed. Site and date are discovered
  from the `site=` and `date=` prefix levels, and node filtering happens at the
  `node=` prefix level, so excluded nodes' objects are never fetched.
- **ADR-001 (record schema v1):** CSV columns stay `record.FIELDS`, which includes
  `site`, so multi-site output stays unambiguous.
- No firmware, submodule (IC-007) or radio constraint applies. This is host-only
  Python.

## Phases

### Phase 1: Child-prefix listing in the store interface

**Goal:** discover which sites, dates and nodes exist without listing every object.
**Satisfies:** FR-018 (IC-010)

Steps:
1. Add `list_children(prefix) -> Iterator[str]` to the `ObjectStore` protocol in
   `host/hast_ingest/store.py`. It yields the immediate child "folder" prefixes under
   `prefix` (e.g. `readings/site=lab/`), in lexical order.
2. Implement it in `MemoryStore` by splitting keys at the next `/` after the prefix.
3. Implement it in `S3Store` with `list_objects_v2` and `Delimiter="/"`, reading
   `CommonPrefixes` and paginating. Map errors to `StoreError` as the other methods
   do.
4. Tests: `MemoryStore` unit tests, plus a `moto` test showing that S3 and memory
   agree on the same layout.
5. Check that the reader IAM policy allows it. A delimiter listing with
   `Prefix=readings/` matches the existing `s3:prefix` condition `readings/*`.
   Confirm with `cloud/scripts/check-reader-access.sh` (or a one-off call) during
   verification, not in automated tests (tests never touch real cloud).

**Risks:** the `cloud/` Lambda bundles `store.py`. Adding a protocol method must not
break `cloud/tests`, so run both packages' test suites.

### Phase 2: General selection in the reader

**Goal:** select by any combination of sites, dates and nodes, listing only the
prefixes needed.
**Satisfies:** FR-018, UC-003

Steps:
1. Generalize `select_keys` / `find_readings` in `host/hast_ingest/reader.py` to
   take:
   - `site: str | None` (`None` means every site found under `readings/`)
   - `first` and `last: date | None` (`None` means every date found under the site)
   - `nodes: set[int] | None` (only these) or `exclude_nodes: set[int] | None`
     (all but these)
2. Discovery uses `list_children` level by level: sites, then dates (filtered to
   the range when given), then nodes (filtered by include/exclude). Objects are
   listed only under the selected `node=` prefixes. The current signature keeps
   working, so existing callers and tests don't change.
3. Sort output by `(site, time, node, message)`. Today it's `(time, node,
   message)`, which is the same order when there is one site.
4. Tests, all against `MemoryStore` with a multi-site, multi-date fixture:
   - all sites
   - all dates
   - several included nodes
   - excluded nodes
   - include and exclude together are rejected
   - excluded nodes' objects are never fetched (a counting store wrapper, like
     the existing `test_selection_lists_only_requested_prefixes`)
   - an empty store or site gives an empty result
   - UC-003 alternate flows still hold for the new selections

**Risks:** with `--from` left out, an all-dates download does one GET per
reading, which could be slow for a long deployment. See Open questions (volume).

### Phase 3: `hast-read` command-line options

**Goal:** expose the new selections, matching issue #12's arguments.
**Satisfies:** FR-018, UC-003, NFR-012

Steps:
1. `--bucket` becomes optional, falling back to the `HAST_BUCKET` environment
   variable (the same variable `cloud/scripts/config.sh` uses for the uploader's
   bucket). If neither is set, print a one-line usage error and exit 2. (Decided
   2026-12-26.)
2. `--site` becomes optional; if it's left out, the command reads every site.
3. `--from` / `--to` become optional: with neither, read every date. `--to` alone
   means from the earliest date. `--from` alone keeps today's meaning (that date
   only).
4. `--node N` becomes repeatable. Add `--exclude-node N` (repeatable), which can't
   be combined with `--node`. Both require `--site`, as the issue specifies. Values
   outside 1–15 are a usage error (IC-005).
5. Output stays CSV by default (`--format jsonl` keeps working), with the count on
   stderr. Add `--output FILE` (decided 2026-12-26): it writes there instead of
   stdout. The file is opened only after the store has been read, so a store error
   doesn't leave an empty or partial file behind. Without `--output`, output goes to
   stdout as today.
6. Tests in `host/tests/test_reader.py` (or a new `test_read_cli.py`): argument
   validation, the `HAST_BUCKET` fallback, `--output` writing to a `tmp_path` file
   (and no file on a store error), and an end-to-end `moto` run of a multi-site
   download.

**Risks:** changing what `--from` alone means would break existing usage, so it
keeps its current meaning.

### Phase 4: Documentation and live check

**Goal:** users can find and use the new options. Confirm against the real bucket.
**Satisfies:** UC-003, NFR-012

Steps:
1. Update the `hast-read` section and the module table in `host/README.md`, with
   examples matching issue #12 (whole bucket, one site, include/exclude nodes).
2. Run `ruff format`, `ruff check` and `pytest` in `host/` and `cloud/`.
3. Manual check with `AWS_PROFILE=hast-reader` against the live bucket: whole-bucket
   CSV download, one site with `--exclude-node`. Confirms the delimiter listing works
   under the read-only policy (NFR-012).

## Open questions

Resolved 2026-12-26 (user):

- Default bucket: fall back to `HAST_BUCKET` (Phase 3, step 1).
- Athena: dropped; prefix listing only.
- Output: add `--output FILE` (Phase 3, step 5).
- Date filters: they stay, as optional `--from` / `--to`.
- Volume: one reading per hour from about 10 nodes, for a year or more. That's
  about 87,600 readings a year, or about 240 a day.

- Download time: accepted as is (sequential GETs, no parallel fetch). The
  reasoning is kept below.

Still open: none.

1. **Download time for a whole-bucket export (resolved: accepted as is).** At that volume, one GET per reading
   means about 87,600 sequential requests per year of data. At a typical 30–100 ms
   per request from a home connection, that's roughly 45 minutes to 2.5 hours per
   year of data (an estimate, not measured). Fetching in parallel (e.g. a thread
   pool of about 16 workers in the reader) would likely cut that to a few minutes.
   But **no NFR sets a download-time target**, so adding it here would be uncited
   work. Options:
   - accept the time as it is
   - run `/new-requirement` for a download-time NFR, then add a parallel-fetch
     phase citing it
   - document the DuckDB route (`host/examples/query_duckdb.py`) for big exports

   Doesn't block Phases 1–4. The live check in Phase 4 will measure the real
   per-request time.

## Out of scope

- Athena, Glue, or any query engine (dropped by the user, 2026-12-26).
- Parallel fetching. The user accepted the sequential download time (see Open
  question 1).
- Changes to the store layout, record schema, ingest path or the reader's IAM
  policy.
- Merging or compacting small objects (noted as a later option in ADR-002).
- Excluding nodes across all sites (the issue ties node filters to one site).
- Updating FR-018's wording to mention CSV / exclusion. If you want that
  captured, run `/new-requirement` separately.

## Work log

### 2026-12-26 19:55 MST: Plan created

**Prompt:**

> /plan-feature FEAT-001

Read the requirement, constraint and ADR docs, and the existing `hast-read`, reader,
store and S3 adapter code and the reader IAM policy. Found that `hast-read` already
covers CSV, bucket, site and single-node selection. Drafted a four-phase plan
extending it with all-sites, all-dates and multi-node include/exclude selection via
provider-neutral child-prefix listing, flagging the Athena / IC-010 / NFR-012
tension and five open questions.

### 2026-12-26 20:03 MST: Open questions resolved

**Prompt:**

> use HAST_BUCKET for the default bucket and drop Athena, include the --output FILE
> options, the date fileters can stay. The data volume will be one sample record per
> hour for ~10 nodes for a year or more.

Recorded the decisions: `HAST_BUCKET` default, Athena dropped, `--output FILE` added
to Phase 3, date filters kept. Estimated volume at about 87,600 readings a year.
That left one open question: whole-bucket download time with sequential GETs. No NFR
backs parallel fetching, so it's flagged rather than planned.

### 2026-12-26 20:04 MST: Download time accepted; plan committed

**Prompt:**

> accept the time as is, then commit the plan

Recorded that the user accepts the sequential whole-bucket download time, so no open
questions remain. Committed the plan and the FEAT-001 entry on `jhrg/csv-download`.

### 2026-12-26 20:19 MST: Phase 1 implemented

**Prompt:**

> start implementing all phases until you reach a point where you need me. Commit each
> phase before moving to the next one.

Installed Homebrew python@3.11 (with the user's OK) and created `.venv`. The
baseline was 69 host and 20 cloud tests passing. Added `list_children` to the
`ObjectStore` protocol, `MemoryStore` and `S3Store` (a Delimiter listing), with
tests in `host/tests/test_store_children.py` (memory and moto agree, plus
pagination). Host 80 and cloud 20 tests pass; ruff is clean. Step 5 (live IAM check)
is deferred to Phase 4's live check.

### 2026-12-26 20:20 MST: Phase 2 implemented

Generalized `select_keys` / `find_readings` in `host/hast_ingest/reader.py`:
`site=None` reads every site, either date bound may be `None` (unbounded), and
`nodes=` / `exclude_nodes=` sit beside the existing `node=`. Missing parts are
discovered with `list_children`, so excluded nodes are never listed or fetched.
Output is sorted by (site, time, node, message). The existing signature and tests
are unchanged. Added 15 tests to `host/tests/test_reader.py`. Host 95 and cloud 20
tests pass; ruff is clean.

### 2026-12-26 20:21 MST: Phase 3 implemented

Extended `hast-read` (`host/hast_ingest/read_cli.py`):
- `--bucket` falls back to `$HAST_BUCKET`.
- `--site`, `--from` and `--to` are optional; `--from` alone still means that
  date only.
- `--node` can be repeated, and `--exclude-node` is new (repeatable, can't be
  combined with `--node`). Both need `--site` and take 1–15 (IC-005).
- `--output FILE` is opened only after the store has been read, so a store error
  leaves no file behind.

Added 18 tests to `host/tests/test_reader.py`, covering usage errors, the env
fallback, selections, `--output` and the error paths. Host 113 and cloud 20 tests
pass; ruff is clean.

### 2026-12-26 20:21 MST: Phase 4 steps 1–2 done; live check pending

Updated `host/README.md`: `hast-read` examples matching issue #12, an options table,
the download-time estimate and the module table. ruff and pytest are clean (host
113, cloud 20). Step 3, the live check against the real bucket with the
`hast-reader` profile, still needs the user (AWS credentials and the bucket name).

### 2026-12-27 11:36 MST: Phase 4 live check done by the user; PR opened

**Prompt:**

> All verified with two caveats: the hast-reader user is not configured correctly so
> I used a different user and the download of `all.csv` took over 8 minutes for 3,700
> records. We will need tasks to address both of those. Those should be added to the
> GitHub issues. However, this code works and a PR should be opened.

The user verified the live downloads against the real bucket, using a different AWS
user because the `hast-reader` credential is misconfigured. So NFR-012's read-only
path is **not** yet verified live. The whole-bucket download took over 8 minutes for
3,700 readings (about 130 ms each, about 3 hours per year of hourly data from 10
nodes). Updated the README estimate to match. Both caveats are to be followed up as
separate work items; the PR for FEAT-001 has been opened.
