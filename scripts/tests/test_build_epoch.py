"""Unit tests for scripts/build_epoch.py (TASK-009)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_epoch import adjust_time_enabled, build_epoch_define


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        ([], False),
        (["-D VERSION=1.5", "-D ADJUST_TIME=0"], False),
        (["-D ADJUST_TIME=1"], True),
        (["-DADJUST_TIME=1"], True),
        (["-D VERSION=1.5 -D ADJUST_TIME=1 -D FREQUENCY=902.3"], True),
        # The last setting wins, e.g. PLATFORMIO_BUILD_FLAGS appended after the ini.
        (["-D ADJUST_TIME=0", "-D ADJUST_TIME=1"], True),
        (["-D ADJUST_TIME=1", "-D ADJUST_TIME=0"], False),
        (["-D ADJUST_TIME_EXTRA=1"], False),
        (['-D SITE_ID=\\"lab\\"', "-D ADJUST_TIME=1"], True),
        ([""], False),
    ],
)
def test_adjust_time_enabled(flags, expected):
    assert adjust_time_enabled(flags) is expected


def test_build_epoch_define_is_utc_epoch_seconds():
    assert build_epoch_define(1_795_000_000.9) == ("BUILD_EPOCH_UTC", 1_795_000_000)
