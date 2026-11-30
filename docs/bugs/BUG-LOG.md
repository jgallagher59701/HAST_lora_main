<!-- CONTRACT: deviations from intended behavior, tracked from report through root
     cause to fix. Not a duplicate of docs/requirements/ — a bug means something
     already documented (or implicitly assumed) isn't holding true in practice.
     Delete the BUG-EXAMPLE section once you've seen the shape. -->

# Bug Log

Convention: `BUG-###`, sequential, never renumbered. Status: `Open` → `Investigating`
→ `Fix Planned` → `Fixed` → (or `Won't Fix` / `Duplicate of BUG-0XX`). `Open` means
logged with reproduction steps but root cause not yet looked at (`/fix-bug` sets it
at step 4 and moves to `Investigating` at step 5; an entry logged by hand starts here
too). **Only the user sets a bug to `Fixed`** — that's a claim about verified
deployed behavior, not something to self-report from having written a fix plan.

---

## BUG-EXAMPLE — Password reset link accepted after expiry

*(delete this section once you've seen the shape)*

**Severity:** High
**Status:** Fix Planned
**Reported:** YYYY-MM-DD
**Related requirements:** FR-EXAMPLE, UC-EXAMPLE (violates the "time-limited" part of both)
**Fix plan:** `plans/bugfix-reset-link-expiry-plan.md`

**Reproduction steps:**
1. Request a password reset
2. Wait past the stated expiry window (currently 1 hour)
3. Follow the link anyway

**Expected behavior:** Link is rejected with an "expired, request a new one" message
(per FR-EXAMPLE).

**Actual behavior:** Link still succeeds and resets the password.

**Root cause:** Expiry is checked against token creation time using the token's own
embedded claim, but that claim is client-suppliable and never verified against issue
time recorded server-side. *(Fill this in during investigation — leave `TBD` until
actually found in the code, not guessed from symptoms.)*

---

## BUG-001 — Forwarder terminal shows raw ×100 temperature/RH/battery values with real-unit labels

**Severity:** Medium
**Status:** Fix Planned
**Reported:** 2026-11-29
**Related requirements:** FR-017 (context only). No requirement covers the forwarder's
terminal output, so the expected behavior below was never written down.
**Fix plan:** `plans/bugfix-forwarder-raw-echo-plan.md`

**Reproduction steps:**
1. On the dev Mac, run `hast-forward host/forwarder.toml` from the repo `.venv`, with
   the main node connected over USB.
2. Wait for a leaf node's reading. Lab nodes 10/11 read about 1 °C / 99.99 % RH.
3. Look at the `Data:` line the forwarder prints to the terminal.

**Expected behavior:** The terminal shows the reading in the same real units that are
uploaded, e.g. `T: -0.66 C, RH: 99.99 %`. At minimum, it doesn't label ×100 values as
°C and %.

**Actual behavior:** The terminal shows `T: -66 C, RH: 9999 %` (and `Vbat 398 v`), so the
uploaded values look unscaled. They are not: the record sent to the ingest endpoint
has `"temp_c": -0.66, "humidity_pct": 99.99, "battery_v": 3.98`. This was confirmed by
running `parse_line` on the same line in the repo `.venv`. The S3 objects themselves
were not read.

**Root cause:** `run()` in `host/hast_ingest/forward_cli.py:54` prints every serial line
exactly as received, before parsing. The main node's `Data:` line comes from
`data_message_to_string(..., pretty=true)` in the `soil_sensor_common` submodule, which
prints battery, temperature and humidity as raw ×100 integers next to `v`, `C` and `%`
labels. `parse_line` (`host/hast_ingest/parser.py:62-65`) divides by 100 correctly, and
the Lambda stores the posted JSON unchanged (`cloud/hast_cloud/ingest.py`). The upload
path is therefore correct, and only the terminal echo shows the misleading raw line.

---

<!-- Add new bugs via /fix-bug, or by hand — keep the section format: metadata lines,
     then Reproduction / Expected / Actual / Root Cause. A bug with no reproduction
     steps yet is a symptom report, not a bug entry — get concrete steps before
     assigning an ID if at all possible. -->
