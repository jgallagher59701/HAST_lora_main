---
paths:
  - "src/**"
  - "lib/**"
  - "include/**"
  - "**/*.ino"
---

# PlatformIO — language, style, analysis, documentation

## Language & style

- No exceptions, no RTTI — this matches the Arduino core's default
  `-fno-exceptions -fno-rtti` build. Report failure with status codes / enums, not
  `throw`.
- Fixed-width integer types (`uint8_t`, `int16_t`, `uint32_t`, ...) for anything tied
  to register widths, protocol fields, EEPROM/flash layout, or wire formats. Plain
  `int`/`long` are fine for loop counters and ordinary arithmetic, nowhere else.
- No dynamic allocation after `setup()` on RAM-constrained boards (classic AVR,
  SAMD21, anything in the 2–32 KB RAM range — `project.md` says which targets are): no
  `new`, no `malloc`, no `String` concatenation in a loop. Heap fragmentation on a
  device with a few KB of RAM is a real, field-reported failure mode, not a style
  nitpick. Use fixed-size buffers (plain arrays, or `std::array` where the toolchain
  ships the C++ standard library — classic AVR's typically doesn't) instead. On boards
  with a real heap (ESP32, Teensy, etc.) this relaxes, but allocation still never
  happens inside an ISR or a tight timing loop.
- Avoid Arduino `String` in library/logic code — use `char[]` buffers or fixed spans.
  `String` is acceptable in top-level sketch glue code, not in reusable modules.
- Long string literals and lookup/constant tables go in flash (`PROGMEM`, `F()`) on
  AVR targets rather than RAM; skip this where the target has ample RAM and no flash
  pressure.
- Every variable shared between an ISR and the main loop is `volatile`. ISRs do the
  minimum possible work (set a flag, copy a value) and defer everything else to
  `loop()`.
- No blocking `delay()` in library code or anywhere with concurrent responsibilities —
  use `millis()`/`micros()`-driven state machines so multiple timed behaviors can
  coexist without starving each other.
- Pin numbers and board-specific constants are named `constexpr`s in one place (e.g.
  `pins.h`), never magic numbers scattered through `.cpp` files.

## Static analysis & formatting

- `pio check` runs clean (cppcheck/clang-tidy backend) before a change is considered
  finished, or a new warning is justified inline with a comment.
- `clang-format` (config committed to the repo) is the formatting source of truth —
  don't hand-format around it.

## Documentation

- Every public function/class in `lib/` gets a one-line comment: what it does, units
  where relevant, and any hardware precondition (e.g. "call after `Wire.begin()`").
