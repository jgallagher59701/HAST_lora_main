"""PlatformIO pre-build script: give ADJUST_TIME builds a UTC build time (TASK-009, FR-019).

When a build sets ``ADJUST_TIME=1``, this appends ``-D BUILD_EPOCH_UTC=<seconds>``,
the host's current UTC epoch seconds. The firmware sets its RTC from that value
instead of ``__DATE__``/``__TIME__``, which are the build machine's *local* time.

On every other build it does nothing, so normal builds keep identical flags and
don't trigger a full rebuild.

Hook it in with ``extra_scripts = pre:<path>/build_epoch.py``.
"""

from __future__ import annotations

import os
import re
import shlex
import time
from collections.abc import Iterable

_ADJUST_TIME_ON = re.compile(r"^-D\s*ADJUST_TIME=(\d+)$")


def adjust_time_enabled(flags: Iterable[str]) -> bool:
    """Return True if the last ``-D ADJUST_TIME=<n>`` among ``flags`` has n != 0.

    ``flags`` are build-flag strings as PlatformIO reports them; each may hold
    several space-separated flags, and ``-D NAME`` may be written ``-DNAME``.
    """
    enabled = False
    for entry in flags:
        tokens = shlex.split(entry, comments=True)
        # Re-join a split "-D NAME=value" pair into one token.
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token == "-D" and i + 1 < len(tokens):
                token = "-D" + tokens[i + 1]
                i += 1
            match = _ADJUST_TIME_ON.match(token)
            if match:
                enabled = int(match.group(1)) != 0
            i += 1
    return enabled


def build_epoch_define(now: float | None = None) -> tuple[str, int]:
    """Return the ``(name, value)`` CPPDEFINE for the current UTC epoch seconds."""
    return ("BUILD_EPOCH_UTC", int(time.time() if now is None else now))


def _apply(env) -> None:  # env: SCons construction environment
    flags = list(env.GetProjectOption("build_flags", default=[]))
    flags.append(os.environ.get("PLATFORMIO_BUILD_FLAGS", ""))
    if adjust_time_enabled(flags):
        name, value = build_epoch_define()
        env.Append(CPPDEFINES=[(name, value)])
        print(f"build_epoch.py: -D {name}={value} (UTC)")


try:
    Import("env")  # SCons builtin, present only inside PlatformIO
except NameError:  # imported by the unit tests, not by PlatformIO
    pass
else:
    _apply(env)  # noqa: F821 -- SCons Import("env") defines it in this module's globals
