# Platform: Arduino / PlatformIO (C/C++)

**Stack:** C++14, Arduino framework via PlatformIO. Verify each target toolchain
actually builds C++14 — older AVR toolchains default to gnu++11 — and bump to C++17
only if every target board supports it; check before assuming.

Use this platform **instead of** `cpp/`, not with it: embedded C++ here has no
exceptions, no RTTI, and no heap after `setup()` on small boards, which conflicts with
the general C++ platform.

Detail loads when you work on `platformio.ini` (`build.md`), sources (`style.md`), or
tests (`testing.md`).

## Choices this platform needs

Record this repo's answer to each in `.claude/rules/project.md` under
"Platform choices":

- **Target board(s) / MCU family** — e.g. ATmega328P (Uno), ESP32-WROOM, SAMD21. Say
  which are RAM-constrained (2–32 KB), since the no-allocation rule depends on it.

## Essentials

- Pin exact platform versions in `platformio.ini`; keep an `[env:native]` so logic can
  be unit-tested on the host (`pio test -e native`).
- Logic code never includes `Arduino.h`; hardware access lives in a thin adapter layer.
- No exceptions or RTTI; report failure with status codes / enums.
- New logic-layer code isn't done without a native test. A bug fix isn't done without
  a regression test that fails before the fix and passes after.
