# HAST host tooling

Python that runs on a computer connected to the main node, plus the code shared
with the cloud ingest function. `PyNodeLog.py` at the repo root (FR-015) is
separate and unchanged.

| Module | What it does |
|---|---|
| `hast_ingest/record.py` | Record schema version 1 and validation (ADR-001) |
| `hast_ingest/naming.py` | Object keys and prefixes (ADR-002) |
| `hast_ingest/parser.py` | Turns the main node's `Data:` serial lines into records |
| `hast_ingest/store.py` | Provider-neutral object-store interface and an in-memory store (IC-010) |
| `hast_ingest/s3_store.py` | AWS S3 adapter; the only module that imports `boto3` |
| `hast_ingest/spool.py` | On-disk queue of records waiting to be sent |
| `hast_ingest/uplink.py` | HTTPS client for the ingest endpoint |
| `hast_ingest/forwarder.py` | Spool-and-send logic with backoff |
| `hast_ingest/forward_cli.py` | The `hast-forward` command |
| `hast_ingest/reader.py` | Selects and reads stored readings by site, date and node (FR-018) |
| `hast_ingest/read_cli.py` | The `hast-read` command: downloads readings as CSV (FEAT-001) |
| `examples/query_duckdb.py` | Queries the store with DuckDB, without any HAST code |

`record`, `naming`, `parser` and `store` use only the standard library, because
the cloud function bundles them.

## Setup

From the repo root:

NB: Use the full path to Python to get the homebrew version which has fixes for SSL
certificate verification and a newer version of openssl. jhrg 11/28/26

```bash
/opt/homebrew/bin/python3.11 -m venv .venv
```

```bash
.venv/bin/pip install -e "host[dev,read]" -e "cloud[dev]"
```

```bash
cd host && ../.venv/bin/pytest
```

## Forwarding readings (`hast-forward`)

1. Deploy the cloud side and get an endpoint and token (`cloud/README.md`).
2. Copy `forwarder.example.toml` to `forwarder.toml` (git-ignored) and fill in
   the serial port, endpoint and token.
3. Run it from `host/`, with the main node plugged in. On a Mac, wrap it in
   `caffeinate` so the computer doesn't sleep while it runs:

```bash
caffeinate -is ../.venv/bin/hast-forward forwarder.toml
```

It echoes every serial line, like `PyNodeLog.py`. Each `Data:` line becomes a
record in `spool/pending/` and is sent to the endpoint. What happens next
depends on the endpoint's answer:

| Answer | Forwarder action |
|---|---|
| 201 or 200 | Record deleted from the spool (a duplicate counts as stored) |
| 400 | Record moved to `spool/rejected/` for inspection; never retried |
| 401 | Record kept; waits 5 minutes before trying again (check the token) |
| 5xx, no network | Record kept; retries after 5 s, doubling up to 5 minutes |

If the serial port disappears, the forwarder keeps retrying the port every 5 s.
Stopping and restarting it is safe: it resumes from `spool/pending/`, and any
record sent twice is stored once (NFR-013). It logs a status line with counters
every 10 minutes.

The forwarder sends only what it sees while it's running. Readings that arrive
while it's stopped, or while the computer is asleep, are still on the main
node's SD card, but aren't forwarded. In the first 29-hour test run, the Mac's
idle sleep lost 6 readings this way.

## Reading stored readings (`hast-read`)

For a short guide to every way of getting the data, including DuckDB SQL and the
record fields, see [docs/querying-readings.md](../docs/querying-readings.md).

Use the read-only reader credentials from `cloud/scripts/create-reader.sh`,
stored as an AWS CLI profile with `aws configure --profile hast-reader`. Check
that the profile really is the reader before using it (BUG-004). The ARN this
prints must end in `:user/hast-reader`:

```bash
aws sts get-caller-identity --profile hast-reader
```

```bash
export AWS_PROFILE=hast-reader
export HAST_BUCKET=<bucket>   # the uploader's bucket; or pass --bucket <bucket>

# Everything: every site, every date
../.venv/bin/hast-read --output all.csv

# One site, all dates, without nodes 5 and 6
../.venv/bin/hast-read --site lab --exclude-node 5 --exclude-node 6 --output lab.csv

# One site, two days, nodes 3 and 7 only
../.venv/bin/hast-read --site lab --from 2026-11-26 --to 2026-11-27 --node 3 --node 7
```

| Option | Default | Meaning |
|---|---|---|
| `--bucket NAME` | `$HAST_BUCKET` | Bucket holding the readings; an error if neither is set |
| `--site NAME` | every site | Only this site |
| `--from YYYY-MM-DD` | earliest | First UTC date; given alone, only that date |
| `--to YYYY-MM-DD` | latest | Last UTC date |
| `--node N` | every node | Only this node (1–15); repeat for several; needs `--site` |
| `--exclude-node N` | none | Skip this node (1–15); repeat for several; needs `--site`; not with `--node` |
| `--format csv\|jsonl` | `csv` | CSV with a header row, or JSON Lines |
| `--output FILE` | standard output | Write here instead; created only after every reading has been read |
| `--workers N` | 16 | Readings fetched at once (1–64); `1` fetches them one at a time |

Rows are sorted by site, then reading time. The record count goes to stderr.
Dates are the UTC dates of each reading's `time`. Only the selected site, date and
node prefixes are listed, and excluded nodes are never fetched.

Each reading is a separate object, and fetching one takes about 130 ms, almost all
of it network round trip. One at a time, a year of hourly readings from ten nodes
(about 87,600) would take about 3 hours. `hast-read` therefore fetches 16 readings at
once by default (TASK-011). Measured on 2026-12-27, that took 37 s for 3,849 readings
(about 10 ms each, 13 times faster), so a year of data takes about 15 minutes. The
output is identical for any `--workers` value. If
downloads are still slow, try `--workers 32`. For large summaries, the DuckDB route
below is faster.

Other software can read the store directly, because site, date and node are
`key=value` folders. For a per-day summary with DuckDB:

```bash
AWS_PROFILE=hast-reader ../.venv/bin/python examples/query_duckdb.py s3://<bucket>
```

The first S3 query downloads DuckDB's `httpfs` and `aws` extensions.
