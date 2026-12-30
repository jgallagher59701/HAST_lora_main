# Querying the stored readings

The forwarder uploads every soil-sensor reading to a cloud object store,
currently an AWS S3 bucket. This guide is for anyone who wants that data back:
as a file to open in a spreadsheet or analysis tool, or with SQL.

There are two ways in:

| You want | Use | Section |
|---|---|---|
| A CSV or JSON Lines file of some or all readings | `hast-read` | [Downloading with `hast-read`](#downloading-with-hast-read) |
| SQL queries, summaries, or joins | DuckDB, reading the store directly | [Querying with DuckDB](#querying-with-duckdb) |

Both use the same read-only credential, and neither can change the data.

## Getting read access

Readers use the read-only `hast-reader` IAM user. It can list and read readings,
and can't add or delete them (NFR-012). Whoever manages the bucket creates it, and
its key, with `cloud/scripts/create-reader.sh`. See
[cloud/README.md](../cloud/README.md#deploying).

Store the key in an AWS CLI profile, then check that the profile really is the
reader. The ARN this prints must end in `:user/hast-reader`:

```bash
aws configure --profile hast-reader
aws sts get-caller-identity --profile hast-reader
```

Then, for everything below:

```bash
export AWS_PROFILE=hast-reader
export HAST_BUCKET=<bucket>
```

## Downloading with `hast-read`

`hast-read` is part of the `hast_ingest` package in `host/`. Install it once, from
the repo root:

```bash
/opt/homebrew/bin/python3.11 -m venv .venv
.venv/bin/pip install -e "host[read]"
```

Common selections:

```bash
# Everything: every site, every date
.venv/bin/hast-read --output all.csv

# One site, all dates
.venv/bin/hast-read --site lab --output lab.csv

# One site, a date range (UTC dates, inclusive)
.venv/bin/hast-read --site lab --from 2026-11-26 --to 2026-11-30 --output lab-nov.csv

# One day only (--from alone)
.venv/bin/hast-read --site lab --from 2026-11-26

# Only some nodes, or all but some (both need --site)
.venv/bin/hast-read --site lab --node 3 --node 7 --output lab-3-7.csv
.venv/bin/hast-read --site lab --exclude-node 5 --output lab-no-5.csv

# JSON Lines instead of CSV
.venv/bin/hast-read --site lab --format jsonl --output lab.jsonl
```

- Rows are sorted by site, then reading time. The CSV has a header row whose
  columns are the [record fields](#record-fields).
- Without `--output`, the data goes to standard output. The count of readings
  always goes to standard error.
- `--output FILE` is written only after every reading has been read, so a failed
  run never leaves a partial file.
- Each reading is a separate object, so a download takes time in proportion to the
  number of readings. With the default 16 at once, it's about 10 ms per reading:
  roughly 40 s for 4,000 readings, and 15 minutes for a year of hourly readings
  from ten nodes.

All options, with defaults, are listed in
[host/README.md](../host/README.md#reading-stored-readings-hast-read), and in
`hast-read --help`.

## Querying with DuckDB

[DuckDB](https://duckdb.org) can query the stored JSON files in place, and turns
the `site=`, `date=` and `node=` folder names into columns. It needs no HAST code.
The examples here were tested with DuckDB 2.0.1, the version the repo pins. To add
it to the venv from above:

```bash
.venv/bin/pip install duckdb==2.0.1
```

### A ready-made summary

`host/examples/query_duckdb.py` prints one line per site, date and node: the
number of readings, mean temperature and humidity, and lowest battery voltage.

```bash
.venv/bin/python host/examples/query_duckdb.py s3://$HAST_BUCKET
```

The first S3 query downloads DuckDB's `httpfs` and `aws` extensions.

### Your own queries

Run these in Python with `duckdb.connect().execute(...)`, or in the DuckDB
command-line program. First, load S3 support and make a `readings` view over the
whole store:

```sql
INSTALL httpfs; LOAD httpfs;
INSTALL aws; LOAD aws;
CREATE SECRET hast (TYPE s3, PROVIDER credential_chain);  -- uses AWS_PROFILE
SET TimeZone = 'UTC';

CREATE VIEW readings AS
SELECT * FROM read_json_auto(
    's3://<bucket>/readings/site=*/date=*/node=*/*.json',
    hive_partitioning = true,
    hive_types = {'site': VARCHAR, 'date': DATE, 'node': INTEGER}
);
```

`SET TimeZone = 'UTC'` makes `to_timestamp(time)` show UTC, the time the sensors
use. The view has one column per [record field](#record-fields), plus `date`.

Daily summary per site and node (the same query as the example script):

```sql
SELECT site, date, node, count(*) AS readings,
       round(avg(temp_c), 2) AS mean_temp_c,
       round(avg(humidity_pct), 2) AS mean_humidity_pct,
       min(battery_v) AS min_battery_v
FROM readings
GROUP BY site, date, node
ORDER BY site, date, node;
```

One node's readings over a date range:

```sql
SELECT to_timestamp(time) AS reading_time, temp_c, humidity_pct, battery_v
FROM readings
WHERE site = 'lab' AND node = 3
  AND date BETWEEN DATE '2026-11-26' AND DATE '2026-11-30'
ORDER BY time;
```

The latest reading from each node, for checking batteries and which nodes are
still reporting:

```sql
SELECT site, node, to_timestamp(time) AS reading_time, battery_v, status
FROM readings
QUALIFY row_number() OVER (PARTITION BY site, node ORDER BY time DESC) = 1
ORDER BY site, node;
```

Save any result as CSV:

```sql
COPY (SELECT * FROM readings WHERE site = 'lab' ORDER BY time, node)
    TO 'lab.csv' (HEADER);
```

Filter on `site`, `date` and `node` when you can. They come from folder names, so
DuckDB can skip folders that don't match instead of reading every file. A query
over the whole store reads every reading, one request each, like a whole-store
`hast-read`.

## The data

### Record fields

Each reading is one JSON object (schema version 1, from ADR-001):

| Field | Type | Meaning |
|---|---|---|
| `schema` | integer | Always `1` for this version |
| `site` | string | The main node's site name, e.g. `lab` |
| `node` | integer 1–15 | Leaf node number |
| `message` | integer | The leaf's message number; restarts when the leaf resets |
| `time` | integer | When the reading was taken, UTC seconds since 1970-01-01 |
| `battery_v` | number | Leaf battery voltage, V |
| `last_tx_duration_ms` | integer | How long the leaf's previous radio transmission took, ms |
| `temp_c` | number | Temperature, °C |
| `humidity_pct` | number | Relative humidity, % |
| `status` | integer 0–255 | Sensor status code |
| `received_at` | string | When the forwarder received the reading, UTC, `YYYY-MM-DDTHH:MM:SSZ` |

Use `time` for when something was measured. `received_at` is later, by however
long the reading took to reach the forwarder, and is mainly useful for diagnosing
delivery.

### Where readings are stored

Each reading is a separate object that is never changed after it is written
(ADR-002):

```
readings/site=<site>/date=<YYYY-MM-DD>/node=<NN>/<TTTTTTTTTT>-<message>.json
```

For example, `readings/site=lab/date=2026-11-26/node=03/1795702991-1042.json`.

- `date` is the UTC date of the reading's `time`, not of when it was received.
- `NN` is the node number with two digits, and `TTTTTTTTTT` is `time` with ten
  digits, so names sort by time within a folder.
- A reading sent twice is stored once.

The `key=value` folder names are the "Hive partitioning" convention that DuckDB,
pyarrow and other tools understand. Nothing here depends on S3 (IC-010): the
same layout works in any object store, or in a local copy of the `readings/`
folder. To query a local copy, use the path of the folder that contains
`readings/` in place of `s3://<bucket>`, both for `query_duckdb.py` and in
`read_json_auto`.
