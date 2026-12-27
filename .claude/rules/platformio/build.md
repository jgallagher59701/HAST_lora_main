---
paths:
  - "platformio.ini"
  - "**/library.json"
---

# PlatformIO — project layout & `platformio.ini`

- Pin exact versions: `platform = espressif32@6.x.x`, not a bare `platform =
  espressif32`. An unpinned platform/toolchain update is a silent way to break a build
  that worked yesterday.
- One `[env:...]` per physical target, plus a `[env:native]` (`platform = native`, no
  `board =`; uses the host compiler) for anything hardware-independent — this is what
  makes off-device unit testing possible at all.
- Build flags: `-Wall -Wextra` always on; move to `-Werror` once the codebase is
  warning-clean, and don't silence a warning with a pragma without a comment saying
  why.
- Keep algorithmic/business logic in plain C++ (`lib/` or `src/`) that does **not**
  include `Arduino.h`. Confine `Arduino.h`, `digitalRead/Write`, `Serial`, `Wire`,
  `SPI`, etc. to a thin hardware-adapter layer. Logic that doesn't touch a register
  directly has no business including the Arduino core.
