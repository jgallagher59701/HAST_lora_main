# Task Plan: Make `pio test -e native` build and `pio check` run

**Task:** TASK-008
**Status:** In Progress
**Created:** 2026-11-26

## Summary

Get both native Unity suites (`test/native/test_tft`, `test/native/test_messages`)
building and passing on the host, and get `pio check -e adafruit_feather_m0` to run,
without changing the Feather firmware's behavior.

## Motivation

CLAUDE.md requires native tests for hardware-independent logic and a clean
`pio check` run before a change is finished. Neither command works on `main`, so
neither rule can currently be followed. Both failures were confirmed on
`jhrg/s3-ingest-poc` before and after that branch's changes.

## Related requirements / constraints

- FR-013 (`Proposed`, not settled) — the join messages that `test_messages` tests.
  This task only defines `SUPPORT_JOIN` for the native test build; the firmware
  build keeps it off, as FR-013 describes.
- IC-007 — `soil_sensor_common` is a pinned submodule. Not touched.

## Scope

**In scope:**
- `platformio.ini`, `[env:native]`: restrict the `src/` files compiled into tests,
  define `SUPPORT_JOIN`, and drop the Arduino-only `lib_deps`.
- `platformio.ini`, `[env:adafruit_feather_m0]`: add `check_skip_packages = yes`.
- `src/TFTDisplay.cc` → new `src/TFTFormat.cc`: move `tft_get_data_line(const
  packet_t*, ...)`, `tft_get_data_line(const data_message_t*, ...)` and
  `tft_time_request()` unchanged. `include/TFTDisplay.h` keeps declaring them.

**Out of scope:**
- Changing test assertions or adding tests.
- Fixing anything `pio check` reports, including the four medium-severity printf
  format warnings (`src/TFTDisplay.cc:110,130` before the move, `src/TFTFormat.cc:30,50`
  after; `src/main-node.cc:406,412`). These are follow-up work.
- The `debugZeroUSB`, `zeroUSB` and `esp12e` environments.
- `lib/soil_sensor_common`.

## Approach

1. **Split the formatting code out of `TFTDisplay.cc`.** `test_tft` tests
   `tft_get_data_line()`, which lives in the same file as the `Adafruit_ST7735`
   object. Moving the three `snprintf`-only functions to `src/TFTFormat.cc`
   (includes only `TFTDisplay.h` and `<stdio.h>`) gives a file the host can
   compile. This also follows CLAUDE.md's rule that logic stays out of the
   hardware-adapter layer.
2. **`[env:native]`:**
   - `build_src_filter = -<*> +<TFTFormat.cc>`. This keeps `test_build_src = yes`
     but compiles only the host-safe file. `main-node.cc`, `TFTDisplay.cc` and
     `print.cc` all need Arduino or Adafruit headers.
   - `build_flags = -D SUPPORT_JOIN`, so `join_request_t` and its functions exist
     for `test_messages`.
   - Remove the `lib_deps` block. Wire, SPI, SdFat, RadioHead, RTClib and the
     Adafruit libraries are Arduino-only. `soil_sensor_common` is still found
     through `lib/`.
3. **`[env:adafruit_feather_m0]`:** `check_skip_packages = yes`. cppcheck then stops
   preprocessing framework headers, including the CMSIS `sam.h` it can't parse.
   Project sources and `.pio/libdeps` libraries are still checked.

Completeness check for step 1: the three function definitions are present exactly
once across `src/` (`grep -c` for each name in definitions), and `TFTDisplay.cc`
keeps `tft_display_header`, `tft_display_data` and `tft_setup`.

## Verification

- `pio test -e native`: both suites build, and every test case passes (4 cases
  total).
- `pio run -e adafruit_feather_m0`: succeeds. Record RAM/flash before and after;
  moving the functions to another file should leave them essentially unchanged.
- `pio check -e adafruit_feather_m0`: runs to completion. Record the
  high/medium/low counts as the baseline.

## Risks

- `check_skip_packages` also hides real findings from framework headers. Those are
  third-party code we don't change, so the loss is acceptable.
- Defining `SUPPORT_JOIN` only in the native env means the tests exercise a
  configuration the firmware doesn't ship. That's intended for now, since the join
  code exists only in the shared library (FR-013 is `Proposed`).

## Open questions

- None blocking. Whether `-Werror` / a "zero medium findings" gate should apply to
  `pio check` is a separate decision.
