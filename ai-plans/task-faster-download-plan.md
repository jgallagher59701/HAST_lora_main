# Task Plan: Speed up `hast-read` whole-bucket downloads

**Task:** TASK-011
**Status:** Done
**Created:** 2026-12-27

## Summary

`hast-read` fetches readings one GET at a time. This task fetches them concurrently
with a thread pool, aiming for at least 10 times faster whole-bucket downloads. The
output and the stored layout stay the same.

## Motivation

FEAT-001's live check (2026-12-27) measured over 8 minutes for 3,700 readings, about
130 ms per reading. Nearly all of that is per-request round-trip latency, not
bandwidth: each object is a few hundred bytes. Overlapping the requests attacks it
directly. At the expected volume (~87,600 readings a year), sequential downloads
would take ~3 hours. Raised as GitHub issue #17.

## Related requirements / constraints

- FR-018 / UC-003: the reader path being sped up. Selection and results must not
  change.
- IC-010: the thread pool lives in `reader.py` (provider-neutral). Only the boto3
  connection-pool size goes in `s3_store.py`, the one module that imports boto3.
- ADR-002: the layout (one object per reading) is kept. Merging objects is out of
  scope.
- No NFR sets a download-time target. The 10x target is the user's acceptance
  criterion for this task, not a requirement.

## Scope

**In scope:**
1. `host/hast_ingest/reader.py`:
   - `read_records` / `find_readings` take `workers: int = 1`. With more than one
     worker, GETs run in a `concurrent.futures.ThreadPoolExecutor`. JSON parsing
     and validation stay as they are.
   - The result list is identical to a sequential read. `find_readings` already
     sorts, so the sort order is unchanged.
2. `host/hast_ingest/read_cli.py`: `--workers N` (default 16, range 1–64; 1 means
   sequential), passed to `find_readings` and to `S3Store`.
3. `host/hast_ingest/s3_store.py`: `S3Store(bucket, client=None, max_connections=10)`
   builds its client with `botocore.config.Config(max_pool_connections=...)`. The
   default stays 10, matching botocore, so existing callers like the Lambda don't
   change.
4. Tests in `host/tests/test_reader.py`, and the `hast-read` section of
   `host/README.md` (the `--workers` row and the timing note).

**Out of scope:** merging or compacting objects (ADR-002 change); Athena, DuckDB or
any query engine; asyncio or aiobotocore; the forwarder, the Lambda and the
`cloud/` package (apart from re-running its tests); caching, incremental or resumable
downloads; parallelizing the prefix listings (there are few of them: one per site,
date and node).

## Approach

Steps:
1. **Base on FEAT-001.** The reader changes this task touches (`list_children`,
   the new `find_readings` signature) are on `jhrg/csv-download` (PR #15), not yet
   on `main`. Start implementing after PR #15 merges, then rebase this branch onto
   `main`. If PR #15 is still open when work starts, ask first.
2. **Reader.** In `read_records`, with `workers > 1`, submit `store.get(key)` for each
   `.json` key to a `ThreadPoolExecutor(max_workers=workers)`, and consume the results
   with `executor.map`, which keeps key order.
   - On the first `StoreError`, stop waiting: leave the `with` block, and call
     `shutdown(cancel_futures=True)` so queued GETs don't run. Then re-raise, so
     `hast-read` keeps its one-line error.
   - Invalid objects are skipped and logged, as now.
   - `workers < 1` raises `ValueError`.
3. **Thread safety.** A boto3 *client* is thread-safe; one `S3Store` client is shared
   by all workers. `MemoryStore.get` only reads a dict. Note both in docstrings, as
   `style.md` asks for when thread-safety isn't obvious.
4. **Adapter.** Add `max_connections` to `S3Store`. Without it, more than 10 workers
   would trigger urllib3 "Connection pool is full" warnings and lose the extra
   concurrency.
5. **CLI.** Add `--workers`, validated to 1–64 (`argparse` type function; 2 on error).
   Create `S3Store(bucket, max_connections=args.workers)`.
6. **Tests** (deterministic, no sleeps, no real AWS):
   - Parallel and sequential reads of the same `MemoryStore` return identical lists.
   - Concurrency happens: a store whose `get` waits on a `threading.Barrier(4)`
     with a timeout succeeds with `workers=4`, and the barrier times out with
     `workers=1`.
   - A `StoreError` from one GET propagates out of `find_readings` with
     `workers=8`, and the CLI reports it in one line.
   - `--workers 0` and `--workers 65` are usage errors.
   - A moto whole-bucket run with `--workers 8` matches the sequential output.
   - `S3Store(..., max_connections=32)` sets the client's `max_pool_connections`.
7. **Docs.** Add a `--workers` row to the README options table, and replace the ~3
   hours note with the measured result from Verification.

## Verification

- `ruff format`, `ruff check` and `pytest` in `host/` and `cloud/`, all clean.
- **Live, by the user**, with the same bucket and selection as the FEAT-001 baseline:
  `time .venv/bin/hast-read --output all.csv`. Pass: at least 10 times faster than
  the baseline. The bucket keeps growing, so compare time per reading: the baseline
  is ~130 ms per reading (over 8 minutes for 3,700), and the target is ≤ 13 ms per
  reading. The count is printed on stderr.
  - Also run with `--workers 1` and compare `all.csv` byte-for-byte (`cmp`) with the
    parallel output: it must be identical.
- If 16 workers misses the target, measure 32 and 64 before considering anything
  beyond this scope.

## Risks

- Throttling: S3 allows thousands of GETs per second per prefix, so 16–64 workers are
  well below its limits. A home connection may saturate first, which would show up as
  a missed target, not as errors.
- Memory: every key is submitted up front, which is fine for ~10⁵ keys (a few tens
  of MB).
- Error handling under concurrency: a failure mid-download must still give the
  one-line error and no partial `--output` file. FEAT-001's write-after-read order
  already ensures the latter; the tests cover the former.
- The `cloud/` Lambda constructs `S3Store(bucket)`. The new keyword has a default,
  so it's unaffected. Re-run `cloud/tests`.

## Open questions

- Is 16 the right default? It doesn't block anything: the live check measures it,
  and the default can change then.

## Work log

### 2026-12-27 19:07 MST — Plan created

**Prompt:**

> /plan-task Speed up hast-read whole-bucket downloads: hast-read fetches each reading with a separate GET, in sequence; during FEAT-001 verification (2026-12-27) 3,700 readings took over 8 minutes (~130 ms each), so a year of hourly readings from 10 nodes (~87,600) would take ~3 hours. Options include fetching in parallel or periodically merging readings into larger objects. User approved creating a GitHub issue titled "Speed up hast-read whole-bucket downloads" with body "hast-read fetches each reading with a separate GET, in sequence: 3,700 readings took over 8 minutes (~130 ms each), so a year of hourly readings from 10 nodes (~87,600) would take ~3 hours. Options include fetching in parallel or periodically merging readings into larger objects." Branch jhrg/faster-download already created and approved. Note: depends on FEAT-001 (PR #15), which isn't merged into main yet.

Logged TASK-011 (Other/Performance; scope: parallel fetch only; target: at least 10
times faster) and created GitHub issue #17 with the approved text. Drafted a
thread-pool plan in the reader, with `--workers` and a matching S3 connection pool.
Implementation waits for PR #15.

### 2026-12-27 19:23 MST: Implemented; live timing pending

**Prompt:**

> merged #15, start TASK-011

Merged `origin/main` (with #15) into `jhrg/faster-download` rather than rebasing,
to avoid force-pushing PR #19's branch. Set TASK-011 to In Progress. Implemented:
- `read_records` / `find_readings` take `workers`; with more than one, a
  `ThreadPoolExecutor` with `map` keeps key order, and pending fetches are
  cancelled on error.
- `S3Store(max_connections=)` sets botocore's connection pool.
- `hast-read --workers N` (default 16, range 1–64).
- 13 new tests, including barrier-based proof of concurrency and parallel output
  identical to sequential; the README is updated.

Host 126 and cloud 20 tests pass; ruff is clean. In a local simulation with 130 ms
per get, 160 readings took 133.5 ms/reading sequentially, 8.4 ms with 16 workers and
4.2 ms with 32. Not yet verified live: the timed download against the real bucket
(target: 13 ms/reading or less) and the `cmp` against `--workers 1`.

### 2026-12-27 20:01 MST: Live verification passed (user)

**Prompt:**

> The tests passed: [time .venv/bin/hast-read --output /tmp/all-par.csv → 3849
> readings, 37.297 total; .venv/bin/hast-read --workers 1 --output /tmp/all-seq.csv &&
> cmp /tmp/all-par.csv /tmp/all-seq.csv → 3849 readings, no cmp output] update PR
> #19's title and description

Live whole-bucket download with the default 16 workers: 3,849 readings in 37.3 s,
about 9.7 ms per reading. That's about 13 times faster than the 130 ms baseline and
meets the target of 13 ms or less. The parallel and `--workers 1` outputs are
byte-identical. The README now gives the measured figure, and PR #19's title and
description were updated. TASK-011 stays In Progress until the user sets Done.

### 2026-12-27 20:07 MST: Done

**Prompt:**

> merged #19, mark TASK-011 done. Close the issue if you can.

The user merged PR #19 and set TASK-011 to Done; this plan's status is now Done too.
Closed GitHub issue #17 as completed.
