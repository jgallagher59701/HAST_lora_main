<!-- CONTRACT: scoped engineering/maintenance work that isn't new capability (FR/NFR/
     UC) and isn't corrective (BUG) — dependency bumps, removing dead code or stale
     compile-time directives, retrofitting tests onto code that predates them,
     build/tooling changes. The common thread: the "right" outcome is usually
     mechanical and completeness matters (did every instance get handled?), not
     open-ended design. Delete the TASK-EXAMPLE section once you've seen the shape. -->

# Task Log

Convention: `TASK-###`, sequential, never renumbered. Status: `Open` → `Plan Ready` →
`In Progress` → `Done` (or `Won't Do` / `Superseded by TASK-0XX`). **Only the user sets
`Done`** — it's a claim about verified work, not something to self-report from having
written a plan. Category is one of: Dependency
Update, Code Cleanup, Test Coverage, Build/Tooling, Documentation (add categories as
needed).

---

## TASK-EXAMPLE — Add unit tests for the legacy `parser/` module

*(delete this section once you've seen the shape)*

**Category:** Test Coverage
**Status:** Plan Ready
**Created:** YYYY-MM-DD
**Related requirements/constraints:** None found — `parser/` predates FR/NFR/UC
tracking in this repo
**Plan:** `ai-plans/task-parser-test-coverage-plan.md`

**Scope:** Every public function in `parser/`, tested against the fixtures already
in `parser/testdata/`. Does not include refactoring the module itself, even where
the tests reveal awkward internal structure — that's a separate task if pursued.

**Motivation:** `parser/` has zero test coverage and has caused two regressions in
the last quarter that tests would have caught before merge.

---

## TASK-001 — Remove unused `DEBUG`/`DPRINT*` macros from `include/print.h`

**Category:** Code Cleanup
**Status:** Done
**Created:** 2026-10-25
**Related requirements/constraints:** None

**Scope:** `include/print.h` defines `DPRINT`, `DPRINTV`, and `DPRINTF` behind an
`#if DEBUG` guard. `DEBUG` is never defined anywhere in this project's
`platformio.ini` or source, and none of the three macros are referenced anywhere in
`src/` or `include/`. Remove the macros (and the `#if DEBUG`/`#else` scaffolding
around them) from `print.h`. Does not include the rest of `print.h`/`print.cc` (the
`print()`/`flush()` functions), which are in active use.

**Motivation:** Carried over from another project (`nixies-3`, per the commit that
introduced `print.cc`/`print.h`); dead conditional-compilation scaffolding that
nothing in this codebase turns on, discovered while writing this repo's initial
requirement docs.

**Work Log**

**2026-10-25 13:07** — "Lets make those bugs." (clarified to TASK-### after flagging
that these are dead-code cleanup items, not incorrect behavior)
Logged as a task rather than a bug per this repo's own convention (`BUG-###` is for
deviations from intended behavior; dead/unused code is `TASK-###`). The user
confirmed TASK-### over the original "bug" framing when asked.

**2026-10-25 13:30** — "Work on TASKs 001 through 004. Put each on it's own branch
- if reasonable (no conflicts) - work each in isolation."
Removed the `#if DEBUG`/`#else` block defining `DPRINTV`/`DPRINT`/`DPRINTF` and the
RAM-usage comment describing them, on branch `jhrg/task-001-remove-dead-debug-macros`.
`pio run -e adafruit_feather_m0` still succeeds with identical RAM/flash usage
(9736 B / 72400 B). Left `print()`/`flush()` untouched since they're in active use.

**2026-10-25 13:50** — "OK, merge all of those branches and close out the tasks
once they are merged."
Merged `jhrg/task-001-remove-dead-debug-macros` into `main` (fast-forward); combined
build re-verified with `pio run -e adafruit_feather_m0`. Status set to `Done` per
the user's explicit instruction.

---

## TASK-002 — Resolve the unfinished `frac()` macro in `include/print.h`

**Category:** Code Cleanup
**Status:** Done
**Created:** 2026-10-25
**Related requirements/constraints:** None

**Scope:** `include/print.h` defines `frac(f)` with a `// TODO needs work` comment
directly above it, and a second, commented-out version of the same macro sits right
above that. `frac()` is not referenced anywhere else in `src/` or `include/`. Either
finish it and put it to use, or delete both the live macro and the commented-out
alternative.

**Motivation:** An unused macro with an open `TODO` is easy to mistake for active
functionality; discovered while writing this repo's initial requirement docs.

**Work Log**

**2026-10-25 13:07** — "Lets make those bugs." (clarified to TASK-### after flagging
that these are dead-code cleanup items, not incorrect behavior)
Logged as a task rather than a bug per this repo's own convention (`BUG-###` is for
deviations from intended behavior; dead/unused code is `TASK-###`). The user
confirmed TASK-### over the original "bug" framing when asked.

**2026-10-25 13:30** — "Work on TASKs 001 through 004. Put each on it's own branch
- if reasonable (no conflicts) - work each in isolation."
Deleted the live `frac(f)` macro and the commented-out alternative above it, on
branch `jhrg/task-002-resolve-frac-macro`. Chose deletion over finishing it: it has
no caller anywhere in the codebase, and completing it would mean inventing a use for
it that wasn't requested. `pio run -e adafruit_feather_m0` still succeeds with
identical RAM/flash usage (9736 B / 72400 B).

**2026-10-25 13:50** — "OK, merge all of those branches and close out the tasks
once they are merged."
Merged `jhrg/task-002-resolve-frac-macro` into `main`; combined build re-verified
with `pio run -e adafruit_feather_m0`. Status set to `Done` per the user's explicit
instruction.

---

## TASK-003 — Remove or wire up the `VERSION` build flag

**Category:** Code Cleanup
**Status:** Done
**Created:** 2026-10-25
**Related requirements/constraints:** None

**Scope:** `platformio.ini` sets `-D VERSION=1.5`, but no source file in `src/` or
`include/` references the `VERSION` macro (no printed version string, no `#ifdef`
branch on it). Either remove the build flag, or wire it into `setup()`'s startup
banner the way a version flag would normally be used.

**Motivation:** A build flag with no effect on the compiled firmware is misleading —
it reads as configuration that matters when it currently does nothing; discovered
while writing this repo's initial requirement docs.

**Work Log**

**2026-10-25 13:07** — "Lets make those bugs." (clarified to TASK-### after flagging
that these are dead-code cleanup items, not incorrect behavior)
Logged as a task rather than a bug per this repo's own convention (`BUG-###` is for
deviations from intended behavior; dead/unused code is `TASK-###`). The user
confirmed TASK-### over the original "bug" framing when asked.

**2026-10-25 13:30** — "Work on TASKs 001 through 004. Put each on it's own branch
- if reasonable (no conflicts) - work each in isolation."
Chose to wire `VERSION` into the startup banner rather than delete it, on branch
`jhrg/task-003-wire-up-version-flag`: `-D VERSION=1.5` reads as an intentionally
maintained value, so preserving and surfacing it seemed more useful than discarding
it. `setup()`'s existing `Serial.println(F("boot"))` now also prints the firmware
version. `pio run -e adafruit_feather_m0` succeeds; flash usage grew by 40 bytes
(72400 -> 72440 B) from the added print call, RAM unchanged.

**2026-10-25 13:50** — "OK, merge all of those branches and close out the tasks
once they are merged."
Merged `jhrg/task-003-wire-up-version-flag` into `main`; combined build re-verified
with `pio run -e adafruit_feather_m0`. Status set to `Done` per the user's explicit
instruction.

---

## TASK-004 — De-duplicate the `DATA_LINE_CHARS` definition

**Category:** Code Cleanup
**Status:** Done
**Created:** 2026-10-25
**Related requirements/constraints:** NFR-006

**Scope:** `DATA_LINE_CHARS` is defined as `161` in both `include/TFTDisplay.h:8`
and again in `src/TFTDisplay.cc:93`, even though `TFTDisplay.cc` includes
`TFTDisplay.h`. Remove the redundant redefinition in `TFTDisplay.cc` so the constant
has one source of truth, and add a one-line comment on the remaining definition
saying why `161` (display line width in the font/size `TFTDisplay.cc` draws with).

**Motivation:** A silently duplicated constant is a latent bug waiting to happen —
if the two definitions are ever changed independently they'd silently disagree, and
there's currently no documented reason for the specific value of `161`; discovered
while writing this repo's initial requirement docs.

**Work Log**

**2026-10-25 13:07** — "Lets make those bugs." (clarified to TASK-### after flagging
that these are dead-code cleanup items, not incorrect behavior)
Logged as a task rather than a bug per this repo's own convention (`BUG-###` is for
deviations from intended behavior; dead/unused code is `TASK-###`). The user
confirmed TASK-### over the original "bug" framing when asked.

**2026-10-25 13:30** — "Work on TASKs 001 through 004. Put each on it's own branch
- if reasonable (no conflicts) - work each in isolation."
Correction to the original scope note: `TFTDisplay.cc` did not actually include
`TFTDisplay.h` at all (despite defining functions declared there) — that's *why* the
redefinition existed, not an oversight alongside an existing include. On branch
`jhrg/task-004-dedupe-data-line-chars`, removed the local `#define DATA_LINE_CHARS
161` from `TFTDisplay.cc`, added `#include "TFTDisplay.h"` so the constant (and the
function declarations) come from one place, and added a comment on the remaining
definition in `TFTDisplay.h` stating honestly that `161` is a historical value, not
one derived from font/screen metrics (no commit or comment anywhere establishes a
real derivation, so I didn't invent one). `pio run -e adafruit_feather_m0` succeeds
with identical RAM/flash usage (9736 B / 72400 B).

**2026-10-25 13:50** — "OK, merge all of those branches and close out the tasks
once they are merged."
Merged `jhrg/task-004-dedupe-data-line-chars` into `main`; combined build
re-verified with `pio run -e adafruit_feather_m0`. Status set to `Done` per the
user's explicit instruction.

---

## TASK-005 — Give each message type a self-consistent CSV log row shape

**Category:** Code Cleanup
**Status:** Open
**Created:** 2026-10-25
**Related requirements/constraints:** FR-002, FR-003, FR-005 describe that
`data_message`, `text`, and `time_request` are each logged to the SD card, but none
of them specify the row's column layout — this task doesn't contradict any of them.

**Scope:** The `log_data()` calls in `src/main-node.cc` for `time_request`
(`time request, <node>`, from `time_request_to_string()`) and `text` (`<node>,
<message text>`, from `text_message_to_string()`) write rows that don't match the
8-column header written once at boot (`Node, Message, Time, Battery V, Last TX Dur
ms, Temp C, Hum %, Status`), which only describes `data_message` rows. Give each
message type either its own consistent, self-describing row shape — e.g. a leading
type/column-count discriminator, or per-type headers — so a CSV reader doesn't have
to infer a row's shape from its column count. Does not include changing the on-wire
packet/message formats in `soil_sensor_common` (`data_packet.h`/`messages.h`), and
does not include the `data_message` row shape itself, which already matches its
header.

**Motivation:** Discovered while writing the `HAST_lora_main` README — any tool
reading `Sensor_data.csv` currently has to branch on column count or re-derive the
message type rather than trusting the header, since the header only describes one
of three row shapes present in the file.

---

## TASK-006 — Display `text` messages on the TFT

**Category:** Other
**Status:** Plan Ready
**Created:** 2026-10-25
**Plan:** `ai-plans/task-text-messages-on-tft-plan.md`
**Related requirements/constraints:** FR-009 ("Main node displays received
leaf-node readings and time requests as a scrolling log on an attached TFT
display") currently scopes the TFT to `data_message` and `time_request` only — it
does not mention `text`. This task would extend behavior beyond what FR-009
currently documents; flagging that rather than silently treating it as in-scope
maintenance. If this is wanted as permanent behavior, consider amending FR-009 (or
adding a new FR) via `/new-requirement` alongside this task.

**Scope:** `src/main-node.cc`'s `case text:` branch (in `loop()`) currently only
calls `print()` (serial) and `log_data()` (SD) — unlike `data_message` and
`time_request`, it never calls `tft_display_data()`. Add a TFT line for received
`text` messages, formatted via a new `tft_*` helper in `TFTDisplay.cc`/`.h`
consistent with the existing `tft_get_data_line()` / `tft_time_request()` helpers.
Does not include redesigning the TFT's scrolling-line layout (`MAX_LINE`, line
height, etc.) or changing what's logged to SD/serial for `text` messages.

**Motivation:** Requested by the user after the `HAST_lora_main` README's "on the
display vs. in the log" section noted that `text` messages are the one message type
with no TFT representation at all.

---

## TASK-007 — Log the serial-only diagnostic fields to the SD card

**Category:** Other
**Status:** Plan Ready
**Created:** 2026-10-25
**Plan:** `ai-plans/task-log-serial-diagnostics-plan.md`
**Related requirements/constraints:** FR-012 ("Main node reports LoRa link-quality
metrics ... over USB serial for each received application message") documents
RSSI/SNR/packet-count reporting as serial-only, by design. This task would extend
that beyond FR-012's current scope; flagging that rather than silently treating it
as in-scope maintenance. If wanted as permanent behavior, consider amending FR-012
(or adding a new FR) via `/new-requirement` alongside this task.

**Scope:** Three groups of fields that `src/main-node.cc` currently sends only to
`print()`/`Serial`, never to `log_data()`/SD:
1. LoRa link-quality metrics from `print_rfm95_info()` — RSSI, SNR, good/bad packet
   counts.
2. Raw RadioHead framing fields from each `recvfromAck()` call — `len`, `from`,
   `to`, `id`, `header`.
3. Boot-time diagnostics printed in `setup()` — firmware version, SD card
   init/retry outcome, LoRa radio init/frequency result, RTC startup status.

Add these to the SD log (exact row/column format TBD in the plan — may depend on how
TASK-005 resolves the per-type row-shape question). Does not include changing what's
shown on the TFT, and does not include the unrecognized-message hex dump, which
`ai-docs/requirements/use-cases.md` documents as serial-only by design.

**Motivation:** Requested by the user after the `HAST_lora_main` README noted these
fields are only visible with a serial monitor attached live — a bench session not
actively watched loses this information permanently, since it's never persisted to
the SD card.

---

## TASK-008 — Make `pio test -e native` build and `pio check` run

**Category:** Build/Tooling
**Status:** Done
**Created:** 2026-11-26
**Plan:** `ai-plans/task-native-test-build-plan.md`
**Related requirements/constraints:** FR-013 (`Proposed`) — its join message types
are what `test/native/test_messages` exercises, behind the `SUPPORT_JOIN` switch.
IC-007 — `soil_sensor_common` is a pinned submodule; this task does not change it.
No FR/NFR covers the test or static-analysis tooling itself; CLAUDE.md's Testing and
Static-analysis conventions are the motivation.

**Scope:** In: `platformio.ini` (`[env:native]` and `[env:adafruit_feather_m0]`),
and moving the hardware-independent line-formatting functions
(`tft_get_data_line()` x2, `tft_time_request()`) out of `src/TFTDisplay.cc` into a
new `src/TFTFormat.cc` that includes no Arduino/Adafruit headers. Out: changing
the tests' assertions, adding new tests, fixing any finding `pio check` reports
(including its medium-severity printf format warnings), the other `[env:...]`
sections, and anything in `lib/soil_sensor_common`.

**Motivation:** Both native suites fail to build (`'Adafruit_GFX.h' file not
found`, `'Arduino.h' file not found`) because `test_build_src = yes` compiles every
`src/` file on the host; `test_messages` also fails because `join_request_t` only
exists when `SUPPORT_JOIN` is defined. `pio check -e adafruit_feather_m0` fails
because cppcheck 2.11 can't preprocess `framework-cmsis-atmel` `sam.h:32`
(`part_is_defined` uses `defined(__ ## part ## __)`). Found while working on the S3
ingest proof of concept (`jhrg/s3-ingest-poc`), where both commands failed the same
way before and after that work.

**Work Log**

**2026-11-26** — Started from another session's request (found while working on
`jhrg/s3-ingest-poc`); branch `jhrg/native-test-build` confirmed by the user, in a
separate worktree because the main checkout is shared with that session.
Moved `tft_get_data_line()` (both overloads) and `tft_time_request()` unchanged
from `src/TFTDisplay.cc` into the new `src/TFTFormat.cc`. In `[env:native]`: set
`build_src_filter = -<*> +<TFTFormat.cc>`, added `-D SUPPORT_JOIN`, and removed the
Arduino-only `lib_deps`. In `[env:adafruit_feather_m0]`: added
`check_skip_packages = yes`. Results:
- `pio test -e native`: 4/4 test cases pass (`test_tft` 1, `test_messages` 3).
- `pio run -e adafruit_feather_m0`: succeeds, RAM/flash unchanged (9752 B /
  72648 B before and after).
- `pio check -e adafruit_feather_m0`: runs and passes. Baseline: 0 high, 4 medium,
  113 low. All 4 medium findings are in project code: printf format/argument type
  mismatches at `src/TFTFormat.cc:30,50` (`%u` with a signed int) and
  `src/main-node.cc:406,412` (`%ld` with an unsigned int). These are left for a
  follow-up (out of scope here). The other 89 lows are in `.pio/libdeps` libraries.

**2026-11-26** — "Merge that fix", then "Mark TASK-008 done and remove the worktree".
Fast-forwarded `main` to `c26bb2c` and merged `main` into `jhrg/s3-ingest-poc`
(`d02aa09`, no conflicts). On the merged branch the Feather build succeeds, `pio test -e native`
passes 4/4, and the host (66) and cloud (20) Python tests pass. Status set to `Done`
per the user's explicit instruction; the worktree was removed.

---

## TASK-009 — Keep the main node's RTC in UTC

**Category:** Other
**Status:** Done
**Created:** 2026-11-27
**Plan:** `ai-plans/task-rtc-utc-plan.md`
**Related requirements/constraints:** ADR-002 (Accepted) defines a stored record's
`time` as "UTC epoch seconds" and notes that correct dates "depend on the main
node's RTC holding UTC. Separate time-setter work makes it so" — this is that
work. FR-017 / NFR-013 (`Proposed`) — records forwarded under ADR-002 carry that
`time`. FR-006, FR-007, UC-002, IC-002 — the RTC this task sets and the two ways it
is set today. FR-019 (Must, Proposed; added 2026-11-27, supersedes FR-006) states
that the RTC holds UTC — this task implements it.

**Scope:** In:
1. `src/main-node.cc` — the `ADJUST_TIME` path sets the RTC to UTC rather than the
   build machine's local time (`__DATE__`/`__TIME__`), plus its comment block.
2. `DS3231-set-time/src/DS3231_Set_time.cc` — the same for the companion utility.
3. Marking the main node's ISO 8601 serial timestamps (`iso8601_date_time()`,
   "Startup time" / "Current time") and the utility's as UTC with a `Z` suffix.
4. Docs that describe clock setting: the `ADJUST_TIME` row in `README.md`, UC-002's
   precondition, and a new/amended requirement stating the RTC holds UTC (through
   `/new-requirement`).

Out: setting the clock at runtime (serial command, GPS, NTP, host push) — new
capability needing its own FR; correcting readings already logged or stored with a
local-time offset; DST/time-zone handling; changing the `time_request` /
`time_response` protocol or anything in `lib/soil_sensor_common` (IC-007); the leaf
node firmware; the TFT's `mm:ss` display; adding upload-delay compensation to the
main node's `ADJUST_TIME` path.

**Motivation:** ADR-002 files each reading under the UTC date of its `time`, and
leaves get `time` from the main node via UC-002. Both ways of setting the main
node's RTC today write the build machine's local time, so stored dates and keys
are offset by the build machine's UTC offset (e.g. 7–8 h in US Mountain time),
which can put readings under the wrong date.

**Work Log**

**2026-11-27** — Implemented `ai-plans/task-rtc-utc-plan.md` on `jhrg/rtc-utc`.
- New `scripts/build_epoch.py` (PlatformIO `pre:` script): when the build flags
  (ini plus `PLATFORMIO_BUILD_FLAGS`, last setting wins) set `ADJUST_TIME` to a
  non-zero value, it appends `-D BUILD_EPOCH_UTC=<int(time.time())>`; otherwise it
  does nothing. 11 pytest cases in `scripts/tests/`; ruff clean.
- Root `platformio.ini`: `extra_scripts` in `[common_env_data]`, referenced from
  the four firmware envs (`adafruit_feather_m0`, `debugZeroUSB`, `zeroUSB`,
  `esp12e`), not `native`. `DS3231-set-time/platformio.ini`: the same, via
  `pre:../scripts/build_epoch.py`, in `promini` and `esp12e`.
- `src/main-node.cc` and `DS3231-set-time/src/DS3231_Set_time.cc`: the RTC is set
  from `DateTime(BUILD_EPOCH_UTC)` (Unix epoch in both RTClib and RTClibExtended);
  `#error` if `ADJUST_TIME=1` without `BUILD_EPOCH_UTC`; ISO strings end in `Z`.
  The utility keeps its `+ TIME_OFFSET`, and prints the set time in ISO UTC.
- Docs: UC-002 (precondition, step 4, related IDs), IC-002 and the README
  `ADJUST_TIME` row now cite FR-019 / UTC. Fixture "Current time:" lines end in `Z`.

Checks: `__DATE__`/`__TIME__` in code 4 → 0 (comments only remain); the one
`snprintf` ISO format ends in `Z`, and the utility appends `"Z"`.
`pio run -e adafruit_feather_m0` (`ADJUST_TIME=0`) succeeds with RAM/flash
unchanged at 9736 B / 72488 B (this branch's baseline; the plan's 9752 / 72648
was from an earlier tree). With `ADJUST_TIME=1` (temporarily): builds (73064 B
flash), `BUILD_EPOCH_UTC` matched `date -u +%s` within the build time, and a
second build recompiled `main-node.cc` with a new value, so stale values aren't a
risk. With the script unhooked, the `#error` fires. `pio test -e native` 4/4;
host 66, cloud 20 and script 11 pytest pass. `pio check`: identical finding set
before and after (127 findings; totals 0 / 49 / 135 on this branch before the
change too).

Open question 3: `DS3231-set-time` does **not** build, before or after this task.
`RTClibExtended.h` isn't found because no env uses its `lib_deps_external`. Its
change is verified by reading the source and by seeing that the script runs there
(`build_epoch.py` printed the define); fixing its build stays out of scope.

Not done (hardware, user): the bench check in the plan's Verification section.
FR-019 stays `Proposed` until that passes.

**2026-11-27** — Committed as `3c66029`. The user reported that all hardware
checks from the plan's Verification section passed: set with `ADJUST_TIME=1`,
time held after reflashing with `ADJUST_TIME=0` and power-cycling, and the
`time_response` epoch was checked against `date -u +%s`. Status set to `Done`, and FR-019 to
`Implemented`, per the user's explicit instruction.

---

<!-- Add new tasks via /plan-task, or by hand — keep the section format: metadata
     lines, then Scope / Motivation. Unlike a bug, a task doesn't need a symptom or
     reproduction — it needs a clear boundary of what's included and what isn't,
     since "remove all the X" quietly becoming "remove most of the X" is the
     characteristic failure mode here. -->

---

## TASK-010 — Pin exact library and platform versions in `platformio.ini`

**Category:** Dependency Update
**Status:** Done
**Created:** 2026-12-01
**Plan:** `ai-plans/task-pin-lib-deps-plan.md`
**Related requirements/constraints:** IC-006 lists "Pinned dependencies in
`platformio.ini`" as the basis for the fixed library choices (RadioHead, SdFat,
RTClib, Adafruit ST7735/ST7789 + GFX/BusIO), but the entries are caret ranges, so
the constraint's premise isn't true today. IC-001 — the Feather M0 is the only
maintained target, which decides how far the pins go into the other envs. BUG-002
— where the drift was noticed. No FR/NFR/UC.

**Scope:** In:
1. `platformio.ini` `[common_env_data] lib_deps_external`: replace the six caret
   ranges with exact versions — the set the BUG-002 fixes were bench-tested with
   (user's choice, 2026-12-01): SdFat 2.3.1, RadioHead 1.120, RTClib 2.1.4,
   Adafruit ST7735 and ST7789 Library 1.12.0, Adafruit GFX Library 1.13.0,
   Adafruit BusIO 1.17.4.
2. `platform = atmelsam` → `atmelsam@8.1.0` in `adafruit_feather_m0`, `zeroUSB` and
   `debugZeroUSB`; `platform = native` → `native@1.2.1` in `[env:native]`.

Out: `src/` and `lib/` (no code changes); `[env:esp12e]`'s `platform =
espressif8266` (not installed, not a maintained target per IC-001); transitive
dependencies not named in `lib_deps` (Adafruit seesaw, SD, the GFX 2.0.0 that
ST7735's `depends=` pulls in but the build doesn't link); upgrading to any newer
version; `DS3231-set-time/platformio.ini`; the `Soil_Sensor_Common` submodule
(IC-007, already pinned by git).

**Motivation:** CLAUDE.md requires exact pins. During BUG-002 the main checkout's
`.pio` held SdFat 2.2.2 (and the rest of the Phase 6 set) while a fresh worktree
build on 2026-11-30 resolved SdFat 2.3.1 and newer Adafruit libraries; firmware
from both was flashed during debugging, so which libraries a given build used
depended on when its `.pio` was created.

**Work Log**

**2026-12-01** — Implemented `ai-plans/task-pin-lib-deps-plan.md` on `jhrg/pin-lib-deps`.
- `platformio.ini`: the six `lib_deps_external` caret ranges are now exact
  versions (SdFat 2.3.1, RadioHead 1.120, RTClib 2.1.4, ST7735/ST7789 1.12.0, GFX
  1.13.0, BusIO 1.17.4); `atmelsam@8.1.0` in `adafruit_feather_m0`, `zeroUSB`,
  `debugZeroUSB`; `native@1.2.1` in `native`. `esp12e` left as is.

Checks: `@^` in `platformio.ini` 6 → 0; pinned `platform` lines 0 → 4; only
`platformio.ini` changed. From an empty `.pio`, every `library.properties`
version matches its pin, and `idedata.json` includes `Adafruit GFX
Library@1.13.0` (2.0.0 is still installed by ST7735's `depends=`, not linked).
`pio run -e adafruit_feather_m0`: RAM 9752 B, flash 73232 B, and `firmware.bin`
is byte-identical (`cmp`) to the 2026-11-30 BUG-002 bench build
(`quizzical-hofstadter-7afb63`, whose `src/`, `lib/`, `include/` match `main`).
`pio test -e native`: 12/12 pass. `pio run -e zeroUSB` fails with `va_start`
undeclared in `src/print.cc` — also fails with `main`'s unpinned
`platformio.ini`, so it predates this task (not a maintained target, IC-001).
Not done: hardware flash (plan step 5, optional).

---

## TASK-011 — Speed up `hast-read` whole-bucket downloads

**Category:** Other (Performance)
**Status:** Done
**Created:** 2026-12-27
**Plan:** `ai-plans/task-faster-download-plan.md`
**Related requirements/constraints:** FR-018 / UC-003: the reader path this speeds up;
no behavior change. IC-010: concurrency goes in the provider-neutral reader, and only
the connection-pool size goes in the S3 adapter. No NFR sets a download-time target.
FEAT-001 (PR #15) added the whole-bucket download this task speeds up, and this task
depends on it. Raised as GitHub issue #17 at the user's request (TASK entries aren't
formally linked, per CLAUDE.md).

**Scope:** In:
1. `host/hast_ingest/reader.py`: fetch readings concurrently, with a thread pool of N
   workers (default 16). Same records, same order, same skipping of invalid objects.
2. `host/hast_ingest/read_cli.py`: a `--workers N` option (1 = sequential).
3. `host/hast_ingest/s3_store.py`: size boto3's connection pool to match the workers.
4. Tests in `host/tests/`, and the `hast-read` section of `host/README.md`.

Out: merging readings into larger objects (that changes ADR-002's layout and needs its
own ADR); Athena, DuckDB or any query engine; asyncio; the forwarder and the Lambda;
caching or incremental downloads.

**Motivation:** FEAT-001's live check (2026-12-27): a whole-bucket download of 3,700
readings took over 8 minutes (~130 ms per sequential GET), so a year of hourly
readings from 10 nodes (~87,600) would take ~3 hours. Done when the same download is
at least 10 times faster (user's target, 2026-12-27).

---

## TASK-012 — Write a guide to querying the stored readings

**Category:** Documentation
**Status:** In Progress
**Created:** 2026-12-28
**Plan:** `ai-plans/task-query-docs-plan.md`
**Related requirements/constraints:** FR-018 / UC-003: the reader path the guide
documents. NFR-012: readers use the read-only reader credential. IC-010: the guide
presents S3 as the current store, not the only one; the layout works on any object
store. ADR-001 (record fields) and ADR-002 (key layout) are what the guide explains.
From GitHub issue #14 (TASK entries aren't formally linked, per CLAUDE.md).

**Scope:** In:
1. New `docs/querying-readings.md` covering: getting reader access; `hast-read` to
   CSV/JSON Lines; DuckDB SQL directly against the store; the record fields and units
   (ADR-001) and the `readings/site=/date=/node=` key layout (ADR-002).
2. Links to it from `README.md`, `host/README.md` and `cloud/README.md`.

Out: Athena or any other query service (dropped in FEAT-001); `aws s3 sync` and other
copy-then-query routes; pandas or other libraries; changes to `hast-read`,
`query_duckdb.py` or any other code; moving the existing `hast-read` section out of
`host/README.md`.

**Motivation:** Issue #14 asks for a short document on how to query the S3 store.
The material is spread across `host/README.md`, `host/examples/query_duckdb.py` and
the ADRs; someone who only wants the data has no single place to start.
