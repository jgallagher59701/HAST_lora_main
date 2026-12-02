# Task Plan: Pin exact library and platform versions in `platformio.ini`

**Task:** TASK-010
**Status:** In Progress
**Created:** 2026-12-01

## Summary

Replace the caret ranges in `lib_deps_external` and the unversioned `platform =`
lines in `platformio.ini` with exact versions, so every build of the main node
resolves the same libraries and toolchain no matter when its `.pio` was created.

## Motivation

CLAUDE.md requires exact pins ("An unpinned platform/toolchain update is a silent
way to break a build that worked yesterday"). That happened during BUG-002: two
library sets were in use at once.

| Library | Main checkout `.pio` (Phase 6 deploy) | Fresh worktree, 2026-11-30 (BUG-002 bench) |
|---|---|---|
| SdFat | 2.2.2 | 2.3.1 |
| RadioHead | 1.120 | 1.120 |
| RTClib | 2.1.1 | 2.1.4 |
| Adafruit ST7735 and ST7789 Library | 1.10.0 | 1.12.0 |
| Adafruit GFX Library | 1.11.5 | 1.13.0 (linked; see note) |
| Adafruit BusIO | 1.14.1 | 1.17.4 |
| Platform `atmelsam` | 8.1.0 | 8.1.0 (one global install) |

Note on GFX: the fresh worktree's `libdeps` also holds GFX **2.0.0**, installed
because ST7735 1.12.0's `library.properties` has an unversioned `depends=Adafruit
GFX Library`. The build didn't link it: `idedata.json` puts `Adafruit GFX
Library@1.13.0` (the one satisfying `^1.10.12`) on the include path. The pin is
1.13.0.

**Version choice (user, 2026-12-01): the BUG-002 bench set.** Trade-off: these
are the versions the BUG-002 fixes (PR #8, merged as `c9315b5`) were bench-tested
with, so pinning them makes that bench result the reference build. The cost is
that the Phase 6 hardware run used the older set; the newer RTClib, ST7735 and
BusIO haven't had a long run in the field. BUG-002 reproduced on both SdFat
versions, so neither set is known to fix or cause that bug.

## Related requirements / constraints

- IC-006 — names "Pinned dependencies in `platformio.ini`" as the rationale for
  the fixed library choices; this task makes that true. No change to IC-006's text
  is needed.
- IC-001 — only the Feather M0 is a maintained target; decides how far the pins
  reach (below).
- BUG-002 — where the drift was found; not part of its fix.
- No FR/NFR/UC.

## Scope

**In scope** — `platformio.ini` only, version strings only:

1. `[common_env_data] lib_deps_external` (shared by every firmware env):

   | Before | After |
   |---|---|
   | `greiman/SdFat@^2.1.2` | `greiman/SdFat@2.3.1` |
   | `mikem/RadioHead@^1.120` | `mikem/RadioHead@1.120` |
   | `adafruit/RTClib@^2.0.2` | `adafruit/RTClib@2.1.4` |
   | `adafruit/Adafruit ST7735 and ST7789 Library@^1.8.1` | `adafruit/Adafruit ST7735 and ST7789 Library@1.12.0` |
   | `adafruit/Adafruit GFX Library@^1.10.12` | `adafruit/Adafruit GFX Library@1.13.0` |
   | `adafruit/Adafruit BusIO@^1.10.1` | `adafruit/Adafruit BusIO@1.17.4` |

   `Soil_Sensor_Common` stays as is (local `lib/` submodule, pinned by git, IC-007).

2. `platform` lines:

   | Env | Before | After | Why |
   |---|---|---|---|
   | `adafruit_feather_m0` | `atmelsam` | `atmelsam@8.1.0` | The maintained target (IC-001). 8.1.0 fixes `framework-arduino-samd-adafruit ~1.7.10` and `toolchain-gccarmnoneeabi ~1.70201.0`. |
   | `zeroUSB` | `atmelsam` | `atmelsam@8.1.0` | Same platform, same install; leaving it floating would let a `pio pkg update` move the shared install. |
   | `debugZeroUSB` | `atmelsam` | `atmelsam@8.1.0` | Same as `zeroUSB`. |
   | `native` | `native` | `native@1.2.1` | CLAUDE.md's rule covers it; 1.2.1 is the installed version that runs the tests today. |
   | `esp12e` | `espressif8266` | unchanged | Not a maintained target (IC-001), the platform isn't installed here, so there's no known-good version to pin to. It still inherits the library pins through `lib_deps_external`. |

**Out of scope:**
- Any `src/`, `lib/` or `test/` change.
- Transitive dependencies not named in `lib_deps` (Adafruit seesaw, SD, the
  unused GFX 2.0.0). They aren't linked today; pinning them would mean adding
  them to `lib_deps`, which is a separate decision.
- Upgrading to versions newer than the bench set.
- `[env:esp12e]`'s platform (above); `DS3231-set-time/platformio.ini`.
- The `[env:native] build_src_filter` line (BUG-002 territory; untouched).

## Approach

1. Before editing, record the counts: `grep -cE '@\^' platformio.ini` → expect 6;
   `grep -cE '^platform = (atmelsam|native)$' platformio.ini` → expect 4.
2. Edit the six `lib_deps_external` lines and the four `platform` lines in the
   tables above. Nothing else in the file changes.
3. After: `grep -cE '@\^' platformio.ini` → 0;
   `grep -cE '^platform = (atmelsam@8\.1\.0|native@1\.2\.1)$' platformio.ini` → 4;
   `git diff --stat` shows only `platformio.ini` (plus this plan and the TASK-LOG).
4. Log the result under TASK-010's Work Log.

## Verification

1. Fresh resolution: delete this worktree's `.pio/libdeps/` (if any), then
   `pio run -e adafruit_feather_m0`. Check each
   `.pio/libdeps/adafruit_feather_m0/<lib>/library.properties` `version=` matches
   the pin, and that `.pio/build/adafruit_feather_m0/idedata.json` includes
   `Adafruit GFX Library` at 1.13.0 (not 2.0.0).
2. Size: RAM/flash from the build output compared with the 2026-11-30 bench build
   in `quizzical-hofstadter-7afb63` (`firmware.bin` 73232 B). Matching sizes, or
   a difference explained by source changes since that worktree's tree, confirm
   the same libraries.
3. `pio test -e native` passes (native env pin).
4. `pio run -e zeroUSB` builds (optional: same platform and libraries; confirms
   the pins resolve for the second board definition).
5. Hardware: flash the Feather and confirm a reading is logged to SD and shown on
   the TFT. Only needed if the user wants the pinned build field-checked before
   the next deploy; the bench build already ran these versions.

## Risks

- The pinned set differs from what the Phase 6 deploy ran (older RTClib, ST7735,
  BusIO, SdFat 2.2.2). Any field node still on the Phase 6 firmware isn't affected
  until reflashed; the next deploy is the first field run of this set.
- ST7735's unversioned `depends=` still installs GFX 2.0.0 next to 1.13.0. If a
  later PlatformIO LDF change picked the wrong copy, the build would break or
  change silently. Verification step 1 checks the include path.
- Developers with an existing `.pio/libdeps` holding other versions: PlatformIO
  reinstalls on a spec change, so this should self-correct on the next build; step
  1 confirms it does.

## Open questions

- Should transitive deps (seesaw, SD) and GFX's version for ST7735 be pinned
  explicitly in a follow-up? Doesn't block this task — they aren't linked today.
