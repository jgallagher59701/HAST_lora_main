# Feature Plan: Cloud object-store ingest proof of concept

**Requirements:** FR-017, FR-018, NFR-010, NFR-012, NFR-013, UC-003 (all `Proposed`)
**Constraints:** IC-010 (primary); IC-001, IC-002, IC-005, IC-006, IC-007, IC-009 (checked)
**Status:** Done
**Created:** 2026-11-26

> Note: `ai-plans/_template-plan.md`, which `/plan-feature` names as this plan's
> shape, does not exist in the repo (only `_template-task.md` does). This plan
> follows the sections `/plan-feature` asks for: phases citing IDs, constraints
> considered, open questions.

## Summary

Prove the cloud half of the system: readings the main node already receives
get stored in a cloud object store, and separate software can find and read
them by site, date and node. A host computer connected to the main node by
USB stands in for the future LTE/satellite uplink. The proof of concept uses
AWS S3, but only behind a replaceable adapter (IC-010).

**Firmware change: one small one.** The main node gets a site identifier from
a `platformio.ini` build flag and prints it with each reading (Phase 1).
Otherwise the host reads the `Data:` lines that `src/main-node.cc` already
prints to USB serial (FR-002).

## Requirement status

All requirements this plan relies on were `Approved` on 2026-11-29, after the
Phase 6 hardware run (they were `Proposed` while the plan was drafted and built).

NFR-011 is superseded by NFR-013. Leaf-node message numbers restart when a
leaf power-cycles or is reset, so (node, message) can't identify a reading.

| ID | What the plan must show | Phase |
|---|---|---|
| FR-017 | Every received `data_message` becomes one stored record with all eight fields | 2, 3, 4 |
| FR-018 | A reader lists records by site, date and node using prefixes, without scanning everything | 1, 3, 5 |
| NFR-010 | A reading is readable within 24 hours of the main node receiving it | 4, 6 |
| NFR-012 | Store is private; the writer can only add records; readers can only read | 3, 5, 6 |
| NFR-013 | Re-sending a reading leaves exactly one record per (node, time, message) | 3, 4, 6 |
| UC-003 | Main flow plus all three exception flows pass as acceptance tests | 5, 6 |

## Dependency: main-node time is UTC

The main node's RTC will hold UTC. That work happens outside this plan, as a
separate task or feature for a "time setter" program or mode. This plan
depends on it in two places:

- Each reading's `time` is treated as UTC.
- The `date=` part of each object name comes from `time`.

Until that work lands, `time` may be local time, because FR-007 sets the RTC
to build time. Phases 0–5 can proceed regardless. **Phase 6 (the end-to-end
run) should wait for UTC time.** Otherwise readings recorded on hardware
would be filed under the wrong date.

## Architecture

```
leaf nodes --LoRa--> main node (Feather M0, + SITE_ID) --USB serial--> host forwarder
   host forwarder --HTTPS POST, JSON record, shared-secret header--> ingest function
   ingest function --storage adapter (S3 for the PoC)--> object store
   reader tool --storage adapter, read-only credential--> object store
```

Two interfaces are meant to outlast the proof of concept, because a future
Notehub route or satellite webhook can call the same endpoint:

1. **The ingest contract:** an HTTPS POST of one JSON record.
2. **The record schema and object naming.**

The USB link and the host are temporary. Background on why this split was
chosen is in [the uplink options write-up](../docs/deep-dives/HAST%20Main%20Node%20Remote%20Data%20Uplink%20Options.md).

All Python follows the "Conventions — Python" section of `CLAUDE.md`
(added 2026-11-26).

## Phases

### Phase 0 — Record the design decisions (IC-010, FR-017, FR-018, NFR-013)

Write two ADRs in `ai-docs/decisions/DECISIONS.md` before any code:

- **ADR-001, ingest contract:**
  - HTTPS POST of a single JSON record, authenticated with a shared-secret header.
  - Defined responses: 2xx means stored; a duplicate also returns 2xx (see Phase 3).
  - Record schema version 1: `schema`, `site`, `node`, `message`, `time` (UTC
    epoch seconds), `battery_v`, `last_tx_duration_ms`, `temp_c`,
    `humidity_pct`, `status`, `received_at` (host UTC).
  - The forwarder holds no cloud-provider credentials, only the endpoint URL
    and secret.
- **ADR-002, object naming and first provider:**
  - Keys look like
    `readings/site=<site>/date=<YYYY-MM-DD from time>/node=<NN>/<time>-<message>.json`.
    The file name carries the full (node, time, message) identity from NFR-013.
  - One immutable object per reading; no appends.
  - AWS S3 is the first provider, behind adapters, as IC-010 requires.

Exit: both ADRs reviewed and marked Accepted.

### Phase 1 — Site identifier in the main node (FR-018, IC-001)

FR-018 selects readings by site, but no reading carries one. This phase adds it
at the main node:

- Add `-D SITE_ID=\"<id>\"` to `[common_env_data] build_flags` in
  `platformio.ini`, with a fallback `#define` in `src/main-node.cc` so builds
  without the flag still compile.
- Print the site with each reading by changing the `Data:` line in
  `src/main-node.cc` to `Data: site: <id>, node: ...`. Only the `main-node.cc`
  prefix changes; the `soil_sensor_common` formatting is untouched (IC-007).
- Also print the site in the boot banner, for humans reading the serial log.
- This is print glue with no new logic, so there's no native test. The checks
  are: `pio run -e adafruit_feather_m0` builds, `pio check` is clean, and the
  existing `pio test -e native` suite still passes.

Not in scope: adding the site to the SD-card CSV. No requirement asks for it.

Exit: a flashed Feather prints `Data: site: <id>, node: ...` for each reading.

### Phase 2 — Serial parser and record builder (FR-017, UC-003 step 3)

New pure-Python package `host/hast_ingest/`:

- Parse the `Data:` line: the site prefix from Phase 1, followed by
  `data_message_to_string(..., pretty=true)` from
  `lib/soil_sensor_common/messages.cc`:
  `node: %u, message: %lu, time: %lu, Vbat %u v, Tx dur %u ms, T: %d C, RH: %u %%, status: 0x%02x`.
- Convert to real units using the `messages.h` field comments:
  battery ÷ 100 → V, temp ÷ 100 → °C, humidity ÷ 100 → %. The pretty line
  prints the raw ×100 values despite its unit labels.
- Add `received_at` (host UTC) and `schema`.
- Reject lines that don't parse, and node numbers outside 1–15 (IC-005).
  Log and count them; don't forward them.
- pytest unit tests, using real captured serial lines as fixtures.

Exit: the parser round-trips every fixture line; malformed lines and
out-of-range nodes are rejected.

### Phase 3 — Ingest function and store (FR-017, FR-018, NFR-012, NFR-013, IC-010)

Package `cloud/`:

- **Provider-neutral core:** validate the record, build the key (ADR-002),
  then call `store.put_if_absent(key, body)`.
- **S3 adapter:** a conditional PUT (`If-None-Match: *`).
  - An existing key gives HTTP 412, which the core treats as "already stored"
    and returns 2xx.
  - This satisfies NFR-013, and "writer can only add" in NFR-012, without
    granting overwrite or delete.
  - Google Cloud Storage (`ifGenerationMatch=0`) and Azure Blob
    (`If-None-Match: *`) have the same primitive, so IC-010 holds.
- **Deployment:** an AWS Lambda behind a function URL. It checks the shared
  secret and returns 401 on a mismatch.
- **Infrastructure as documented AWS CLI scripts** in `cloud/scripts/`, each
  explained in `cloud/README.md` with what it creates and how to undo it:
  - **Create the bucket:** Block Public Access on, versioning on.
  - **Create the Lambda role:** may only `PutObject` under `readings/`, with no
    `DeleteObject`.
  - **Deploy or update the function and its URL.**
  - **Set or rotate the shared secret.**
  - **Tear everything down.**
- Unit tests for the core use an in-memory store adapter. The S3 adapter is
  tested against `moto`, a library that mocks AWS.

Exit:
- Records POSTed to the deployed endpoint appear under the expected keys.
- Re-POSTing the same record returns 2xx and leaves one object.
- A bad secret returns 401.

### Phase 4 — Host forwarder (FR-017, NFR-010, NFR-013)

`host/hast_forward.py` is a new script. [PyNodeLog.py](../PyNodeLog.py) stays
unchanged, so FR-015 keeps working. The forwarder:

- Reads the serial port.
- Parses each line (Phase 2).
- Appends each record to a local spool file.
- POSTs records from the spool, retrying with backoff.
- Marks a record sent only on a 2xx response.
- Resumes from the spool after a restart. Re-sends after a crash are harmless
  because of NFR-013.

Config (serial port, endpoint, secret) comes from a file that git ignores,
with a committed `.example` copy.

Exit:
- With the network unplugged for longer than an hour, nothing is lost and
  everything arrives after reconnecting.
- Killing and restarting the forwarder produces no duplicates.

### Phase 5 — Consumer access (FR-018, UC-003, NFR-012, IC-010)

- **Read-only access:** a reader credential (IAM user or role), created by a
  `cloud/scripts/` script, limited to `GetObject` and `ListBucket` on the bucket.
- **Reader library and CLI:** `host/hast_read.py`, `--site --from --to [--node]`.
  - Listing is by key prefix through the storage adapter, so it never scans
    the whole store.
  - Output is CSV or JSON Lines.
- **Notebook example:** DuckDB or pandas reading the same prefixes, to show
  that independent tools work.
- **UC-003 acceptance tests:**
  - The main flow.
  - No matching records returns an empty result, not an error.
  - A reading not yet forwarded is simply absent.
  - A re-sent reading still yields one record.
  - The reader credential is denied on put and delete.

Exit: all UC-003 acceptance tests pass against the real bucket.

### Phase 6 — End-to-end check on hardware (NFR-010, NFR-012, NFR-013, UC-003)

Waits on the UTC-time dependency above.

Feather M0 with live leaf nodes, the host forwarder, S3, and the reader. Run
for at least 24 hours, including a deliberate leaf-node reset so message
numbers restart. Record:

- Receive-to-readable latency for every reading. Target: under 24 hours,
  expected to be seconds.
- The count on the SD card against the count in the store.
- No reading lost across the leaf reset (NFR-013 key), and no stored reading
  with an implausible `time`.
- The duplicate test: replay the spool.
- The access tests: anonymous read is denied, and the reader cannot write.

Results go in this plan's work log.

## Constraints considered

| IC | Bearing on this plan | How the plan respects it |
|---|---|---|
| IC-010 | The core constraint: no provider lock-in outside an adapter | Provider calls appear only in the ingest-side and reader-side storage adapters and in `cloud/scripts/`. The forwarder speaks the provider-neutral HTTPS contract. Records and keys rely only on immutable objects, prefix listing and conditional create, which GCS and Azure also offer. The Lambda function URL is AWS-specific deployment glue; replacing it means redeploying the core elsewhere, with no change to the contract. |
| IC-001 | Feather M0 is the supported target | The Phase 1 change is built and tested on `adafruit_feather_m0`. The other board-select branches are left alone, but the `SITE_ID` fallback `#define` keeps them compiling. |
| IC-002 | RTC is the network time source | The RTC moving to UTC is a dependency handled outside this plan; Phase 6 waits for it |
| IC-005 | Node addresses 1–15 | The parser rejects other node numbers |
| IC-006, IC-007 | Fixed libraries; wire protocol in `soil_sensor_common` | No library or protocol change; Phase 1 only changes a `main-node.cc` print prefix. **Tension, flagged:** the parser depends on the *text format* of `data_message_to_string()` in the shared submodule. That text format isn't covered by IC-007's byte-compatibility rule, so a formatting change in either repo would silently break the forwarder. Mitigation: parser tests use captured fixtures. A lasting fix is a framed machine-readable output, which would need its own requirement. |
| IC-009 | Main node is mains-powered and listens continuously | The proof of concept assumes exactly this, with the host and main node indoors |
| IC-003, IC-004, IC-008 | Radio band, parameters, message size | Not affected |

No accepted ADRs exist yet (only the example), so nothing is reversed.

## Out of scope

- The UTC time-setter program or mode. It's tracked separately; this plan
  depends on it.
- Firmware uplink work: the co-processor interface and record/ack framing
  described in the uplink write-up. No requirement covers the firmware side of
  the uplink yet.
- LTE, satellite and ESP-01 links.
- Battery operation: FR-016 and NFR-007.
- Backfilling readings from the SD card, for periods when the host was off.
  The forwarder only sends what it sees on serial while running; the SD card
  remains the complete record.
- Free-text and time-request messages; FR-017 covers `data_message` only.
- Conversion to netCDF or serving through Hyrax.

## Risks

- **Unsynced leaf clocks (largely mitigated).** NFR-013's key includes the
  leaf's `time`. A leaf always asks for a time sync (UC-002) before sending a
  reading, so after a reset its readings carry network time and a restarted
  message number can't collide with an earlier reading. The remaining case is
  a sync request that fails. Phase 6 records whether any stored reading has an
  implausible `time`.
- **Serial text coupling** (see IC-006/IC-007 row above).
- **Local-time readings before UTC lands:** any readings stored before the RTC
  moves to UTC are filed under offset dates and need correcting or deleting.
- **Secret handling:** the shared secret sits on the host. If it leaks,
  anyone can add records, but not read or delete them. Rotation is scripted
  in Phase 3.

## Open questions

1. **Should the requirements move from `Proposed` to `Approved`** before
   Phase 3 starts? That's the first phase to deploy anything.

Resolved 2026-11-26:
- Leaf nodes always request a time sync before sending a reading → the
  (node, time, message) key in ADR-002 stands.
- Message numbers restart on leaf reset → NFR-011 superseded by NFR-013.
- Main-node time will be UTC → dependency on separate time-setter work.
- Site identifier → `platformio.ini` build flag (Phase 1).
- Python lives in this repo → conventions added to `CLAUDE.md`.
- Infrastructure → documented CLI scripts.

## Work log

- 2026-11-26 — Plan drafted.
- 2026-11-26 — Revised after review: NFR-013 replaces NFR-011; added Phase 1
  (site ID) and the UTC-time dependency; infrastructure set to CLI scripts;
  Python conventions added to `CLAUDE.md`.
- 2026-11-26 — Phases 0-5 implemented, one commit each (b69ccd4, 9bcbf7f, 2269dbd,
  dab65d8, a5d98e7, 2e81fde). 66 host and 20 cloud pytest tests pass; ruff clean.
  Feather build succeeds. Notes:
  - ADR-001 and ADR-002 are `Proposed`, awaiting review (Phase 0 exit).
  - Nothing has been deployed. The cloud scripts have only been syntax-checked;
    the Phase 3 and 5 exits that need the real bucket are left for the first
    deploy (`smoke-test.sh`, `check-reader-access.sh`). `cloud/README.md` lists
    two things moto can't confirm: S3 answering a duplicate conditional write
    with 412 when the role lacks `GetObject`, and the function-URL permission
    statements AWS currently requires.
  - The serial fixture is constructed from the firmware format strings; add
    real captures.
  - Pre-existing, unrelated to this plan: `pio test -e native` fails to build
    (`test_build_src = yes` pulls Arduino headers into the native build), and
    `pio check` fails because cppcheck can't parse the SAMD framework's `sam.h`.
    Both fail identically before and after Phase 1.
  - Phase 6 (hardware) is next, after the UTC time-setter work.
- 2026-11-27 — UTC dependency met: TASK-009 (FR-019) sets the main node's RTC to
  UTC; merged into this branch.
- 2026-11-28 — First real deploy (Phase 3 exit, in progress). Found and fixed:
  - `deploy-function.sh` passed `HAST_TOKEN=` (empty) in AWS CLI shorthand, which
    the CLI can't parse. Dropped it; an unset token already makes every request
    401. (User's commit 35a1c7c.)
  - The function URL answered 403: AWS now requires a second resource-policy
    statement, `lambda:InvokeFunction` with `--invoked-via-function-url`. Added in
    35a1c7c; then made both statements add-if-missing so re-running the script
    repairs an existing deployment. This settles one of the two "verify on first
    deploy" items in `cloud/README.md`.
  - The account's organization SCP denied `lambda:CreateFunction` on the first
    attempt; resolved by the user outside the repo. Noted in `cloud/README.md`.
  - HTTPS from the forwarder failed certificate verification: the venv had been
    built from PlatformIO's bundled Python 3.11 (OpenSSL 1.1.1, CA path from its
    build machine). Rebuilt from Homebrew's 3.11; READMEs now name the interpreter.
  - `hast-read` printed a traceback for a missing AWS profile. S3 adapter errors
    are now raised as the provider-neutral `StoreError` (IC-010), and `hast-read`
    reports them in one line with exit status 1. Regression tests added (fail
    before, pass after). 69 host and 20 cloud tests pass; ruff clean.
  - Forwarder ran against the live endpoint: real `Data:` lines from the main node
    parsed, and the spool drained with nothing in `rejected/` (bucket contents not
    yet checked independently). Still to run: `smoke-test.sh` (duplicate → 200 with
    no `GetObject`), `create-reader.sh`, `check-reader-access.sh`.
- 2026-11-28 — Phase 3 and 5 exits on the real bucket (`jhrg-dirt-1`):
  - `smoke-test.sh`: 201 new, 200 duplicate, 401 wrong token. Confirms S3 answers a
    duplicate conditional write with 412 even though the role lacks `GetObject`
    (the last "verify on first deploy" item).
  - `check-reader-access.sh` first reported "reader can't get a reading". Script
    bug: `--max-items` with `--output text` appends a `None` line to the key, so the
    get, delete and anonymous-read checks all used a malformed key (the latter two
    passed without testing anything). Switched to `--max-keys 1 --no-paginate`.
    Re-run: all five checks pass (list, get, can't add, can't delete, anonymous
    refused), and the probed reading was unchanged afterwards (NFR-012).
  - `hast-read` with the reader profile returns the forwarded live readings.
  - Remaining: Phase 6 (24-hour hardware run).
- 2026-11-29 — Phase 6 (hardware run), 2026-11-28 18:04Z to 2026-11-29 23:11Z
  (29 h), 5 leaf nodes (5, 6, 10, 11, 12), site `lab`. Export: `phase6.csv`
  (144 readings).
  - NFR-010: receive-to-readable latency 14-16 s for every reading (target 24 h).
  - NFR-013: no (node, time, message) stored twice. Leaf reset: node 12 reset at
    04:18Z (user, deliberate); message number went 29 -> 1, and every later reading
    was stored. Duplicate test: three stored readings copied back into the spool
    and resent; bucket version count 161 before and after, and the probed object's
    `VersionId`/`LastModified` unchanged.
  - NFR-012: `check-reader-access.sh` all five checks pass (2026-11-28).
  - Plausibility: every `time` is 14-16 s before its `received_at` (no failed
    leaf time sync). Cold, saturated readings from nodes 10/11 (buried, snow) and
    node 11's status 0x28 (known failed SD card) are expected per the user.
  - Gaps: 7 readings missing, each a skipped message number (the leaf sent it):
    all five nodes in the 16:00Z hour on 11-29, node 10 at 09:00Z, node 12 at
    13:00Z. Cause not determined.
  - Not verified: SD-card count vs store count. The main node's `Sensor_data.csv`
    holds only the boot header, no readings, so it can't tell whether the gaps
    were missed by the radio or by the upload path. The SD logging failure is a
    main-node problem outside this plan (not yet logged as a BUG).
- 2026-11-29 — Phase 6 gaps explained (forwarder log plus macOS `pmset -g log`):
  - 16:00Z hour, all five nodes: the host Mac slept from 09:02:02 to 09:17:27
    local (16:02-16:17Z). The forwarder's 10-minute status lines skip from 09:01
    to 09:27 and its counts don't change. The main node didn't reboot: no startup
    banner, and the RFM95 good-packet count runs on from 261 to 270, so the radio
    received those packets while the host wasn't reading serial.
  - Node 12 at 13:11Z: the Mac went to sleep at 06:11:03 local, seconds before
    that reading would have arrived.
  - Node 10 at 09:09Z (02:09 local): no sleep events then; probably a lost radio
    packet (buried node).
  - So 6 of 7 missing readings were lost on the host side because the computer
    slept: the known limitation that the forwarder only sends what it sees. The
    upload path itself lost nothing it was given. Mitigation: run the forwarder
    under `caffeinate -is` (`host/README.md`). Recovering missed readings needs
    working SD logging on the main node (see the SD log bug) plus a backfill
    path, neither in this plan's scope.
- 2026-11-29 — Closed by the user: plan `Done`. FR-017, FR-018, NFR-010, NFR-012
  and NFR-013 set to `Approved`; ADR-001 and ADR-002 were already `Accepted`.
  `phase6.csv` (the run's export) committed. Branch merged into `main`. Open,
  outside this plan: the main node's SD log holds no readings (proposed as a
  separate bug), so the SD-card count comparison waits on that fix; recovering
  readings the forwarder missed needs an SD backfill path.
