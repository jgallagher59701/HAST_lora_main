# Task Plan: Keep the main node's RTC in UTC

**Task:** TASK-009
**Status:** Draft
**Created:** 2026-11-27

## Summary

Make both ways of setting the main node's RTC — the `ADJUST_TIME` build flag in
`src/main-node.cc` and the `DS3231-set-time` utility — write UTC instead of the
build machine's local time. Mark the ISO 8601 times they print as UTC, and record
"the RTC holds UTC" as a requirement.

## Motivation

ADR-002 defines a stored record's `time` as UTC epoch seconds and files each
reading under the UTC date of that time. It says outright that this "depends on
the main node's RTC holding UTC" and that separate time-setter work will make it
so. Leaves take their time from the main node (UC-002), so the main node's RTC is
the single source of every reading's `time`.

Today both setters call `DateTime(F(__DATE__), F(__TIME__))`. Those macros are the
compiler's *local* wall-clock time, so the RTC ends up offset from UTC by the
build machine's UTC offset, and so does every reading. Late-evening readings get
filed under the wrong date, and object keys sort wrongly relative to readings
taken after a correctly set clock.

## Related requirements / constraints

- ADR-002 (Accepted) — the record's `time` is UTC epoch seconds; this task is the
  "time-setter work" its Consequences section names.
- FR-017, NFR-013 (`Proposed`) — forwarded records and their (node, time, message)
  identity depend on `time`.
- FR-019 (Must, Proposed) — the main node holds the network's authoritative time
  in UTC. This task implements it. It supersedes FR-006, which didn't say which
  time zone.
- FR-007 — `ADJUST_TIME` sets the RTC to the firmware's build time. This task
  changes *which* build time (UTC rather than local), not the mechanism.
- UC-002 — its precondition names both clock setters.
- IC-002 — DS3231 RTC (DS1307 fallback). Both store a time with no time zone, so
  UTC is purely a question of what gets written.
- IC-007 — `lib/soil_sensor_common` is a pinned submodule. This task doesn't touch
  it; `time_response` already carries epoch seconds read straight from the RTC.

## Scope

**In scope:**
1. `src/main-node.cc`: the `#if ADJUST_TIME` block in `setup()` and the comment
   block above `real_time_clock` that describes the procedure; `iso8601_date_time()`.
2. `platformio.ini` (root): whatever is needed to give the build a UTC timestamp
   (see Approach step 1), plus a new `scripts/build_epoch.py` if that route is chosen.
3. `DS3231-set-time/src/DS3231_Set_time.cc`: its `#if ADJUST_TIME` block and its
   `iso8601_date_time()`; `DS3231-set-time/platformio.ini`, only to hook in the same
   UTC timestamp.
4. Docs: the `ADJUST_TIME` row in `README.md`; UC-002's precondition in
   `docs/requirements/use-cases.md`; a new or amended requirement saying the RTC
   holds UTC, added through `/new-requirement`.
5. `host/tests/fixtures/serial_capture.txt` "Current time:" lines, updated to the
   `Z` form so the fixture matches real output. The parser ignores these lines, so
   this changes no assertion.

**Out of scope:**
- Setting the clock at runtime (serial command, host push, GPS, NTP). That's new
  capability and needs its own FR.
- Correcting readings already on SD cards or in the store with a local-time offset.
- Time zones, DST or local-time display anywhere.
- `time_request` / `time_response` or anything else in `lib/soil_sensor_common`
  (IC-007); leaf node firmware.
- The TFT's `mm:ss` fields, which carry no zone.
- Adding upload-delay compensation to the main node's `ADJUST_TIME` path (the
  utility's existing `TIME_OFFSET` stays as is).
- Pinning or otherwise modernizing `DS3231-set-time/platformio.ini` (its platforms
  and `RTCLibExtended` are unpinned) beyond the hook in scope item 3.
- The four medium `pio check` printf findings left over from TASK-008.
- Editing ADR-002's text. It stays as the historical record; the new requirement
  cites it.

## Approach

1. **Get a UTC build time into the firmware.** Decided (2026-11-27): a PlatformIO pre-build
   `extra_scripts` (`scripts/build_epoch.py`) that, *only when `ADJUST_TIME=1`*,
   appends `-D BUILD_EPOCH_UTC=<int(time.time())>` to the build flags.
   `time.time()` is UTC epoch seconds whatever the host's time zone or DST.
   Injecting it only when `ADJUST_TIME=1` avoids changing the flags (and forcing a
   full rebuild) on every normal build. When `ADJUST_TIME=1` and the macro is
   missing, `#error` out rather than falling back to local time.
   Rejected alternative: a manual `-D BUILD_UTC_OFFSET_S=...` flag subtracted from
   `__DATE__`/`__TIME__`. It's simpler, but it's wrong across a DST change and easy
   to forget.
2. **Main node** (`src/main-node.cc`): replace
   `real_time_clock.adjust(DateTime(F(__DATE__), F(__TIME__)))` with
   `real_time_clock.adjust(DateTime(static_cast<uint32_t>(BUILD_EPOCH_UTC)))`.
   Update the comment block above `real_time_clock` to say the RTC holds UTC and
   that the two-flash procedure still applies.
3. **Utility** (`DS3231-set-time`): the same replacement, keeping its existing
   `+ TIME_OFFSET` adjustment, and hook the same script into its `platformio.ini`.
   Replace the printed `__DATE__, __TIME__` with the ISO form of `BUILD_EPOCH_UTC`.
4. **Mark output as UTC:** `iso8601_date_time()` in both files appends `Z`
   (`%04d-%02d-%02dT%02d:%02d:%02dZ`). Update the serial-capture fixture to match.
5. **Docs/requirements:** FR-019 already exists. Update UC-002's precondition and
   its FR-006 citations (main flow step 4 and Related requirements → FR-019), IC-002's
   Impact column (FR-006 → FR-019), and the README `ADJUST_TIME`
   row, to say "UTC" and cite FR-019. When the work lands, FR-019's status moves to
   `Implemented` (the user's call).

**Completeness check** (mechanical part): before and after,
```bash
grep -rn "__DATE__\|__TIME__" src DS3231-set-time/src include
```
Before this task: 2 calls in `main-node.cc`/`DS3231_Set_time.cc` plus the
utility's 2 print lines. After: 0. Also
```bash
grep -rn "T%02d:%02d:%02d\"" src DS3231-set-time/src
```
After this task, every ISO format string ends in `Z` (the utility builds its
string with `strncat`; check that by reading the code).

## Verification

- `pio run -e adafruit_feather_m0` with `ADJUST_TIME=0`: builds, and RAM/flash is
  unchanged from the baseline (9752 B / 72648 B) apart from the one extra `Z` byte.
- `pio run -e adafruit_feather_m0` with `ADJUST_TIME=1`: builds, and the
  generated `-D BUILD_EPOCH_UTC=` shows up in the verbose build output.
- `pio test -e native` still passes 4/4; host pytest suite still passes (66).
- `pio check -e adafruit_feather_m0`: no new findings beyond the TASK-008 baseline.
- Bench (hardware, user): flash with `ADJUST_TIME=1`, confirm that "Startup time"
  matches `date -u` to within the upload delay, then reflash with `ADJUST_TIME=0`,
  power-cycle, and confirm the time holds. Send a `time_request` from a leaf and
  check that the returned epoch matches `date -u +%s`.
- `DS3231-set-time` builds for its default env, if it built before (open question 3).

## Risks

- **Mixed time bases in old data:** SD logs and anything already forwarded hold
  local-offset times. After the reflash, times jump by the UTC offset, which can
  look like a gap or overlap. Note the switchover date in the work log.
- **Leaves follow the main node:** every leaf's clock shifts by the UTC offset at
  its next time sync. Any leaf-side display or schedule that assumed local time
  will change. Leaf firmware is out of scope, but whoever runs the deployment
  should know.
- A build cache could reuse a stale `BUILD_EPOCH_UTC`, the same hazard
  `__DATE__`/`__TIME__` has today. The utility's header already says to clean
  first; keep that instruction and add it to the main node's comment.
- `extra_scripts` is new to this repo's build. A script error breaks every build,
  so the script must be a no-op when `ADJUST_TIME` isn't 1.

## Open questions

1. ~~Build-time UTC source~~ — Resolved 2026-11-27 by the user: the
   `extra_scripts` epoch (`scripts/build_epoch.py`).
2. ~~Requirement shape for step 5~~ — Resolved 2026-11-27: FR-019 (Must,
   Proposed) supersedes FR-006. Step 5 now only updates UC-002's precondition and
   the README row to cite FR-019.
3. Does `DS3231-set-time` build today (its envs are ESP8266 / Pro Mini with
   unpinned platforms, not the Feather M0)? If it doesn't, does step 3 stop at a
   source change verified by reading, or do we fix its build (out of scope as
   written)? This doesn't block steps 1, 2 and 4.
