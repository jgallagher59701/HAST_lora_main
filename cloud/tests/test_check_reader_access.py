"""Tests for cloud/scripts/check-reader-access.sh's identity check (BUG-004).

The script runs against a stub `aws` placed first on PATH, so no real AWS calls are
made. The stub logs each call and acts like the reader policy: listing and getting
succeed, adding, deleting and anonymous reads are refused.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-reader-access.sh"
ACCOUNT = "111122223333"
OTHER_ACCOUNT = "444455556666"

STUB = """#!/usr/bin/env bash
echo "$*" >> "$STUB_LOG"
case "$1 $2" in
    "sts get-caller-identity")
        if [ -z "$STUB_ARN" ]; then echo "Unable to locate credentials" >&2; exit 255; fi
        echo "$STUB_ARN" ;;
    "s3api list-objects-v2") echo "readings/site=lab/date=2026-11-26/node=03/1-1.json" ;;
    "s3 cp")
        for arg in "$@"; do [ "$arg" = "--no-sign-request" ] && exit 1; done
        echo "{}" ;;
    *) echo "AccessDenied" >&2; exit 1 ;;
esac
"""


def run_check(tmp_path: Path, arn: str, **env: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Run the script with the stub aws answering get-caller-identity with arn.

    Returns the finished process and the stub's call log.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "aws"
    stub.write_text(STUB, encoding="utf-8")
    stub.chmod(0o755)
    log = tmp_path / "aws.log"
    log.touch()
    full_env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "HAST_BUCKET": "hast-test-bucket",
        "STUB_ARN": arn,
        "STUB_LOG": str(log),
        **env,
    }
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        env=full_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return result, log.read_text(encoding="utf-8")


def test_wrong_user_stops_before_s3(tmp_path: Path) -> None:
    result, calls = run_check(tmp_path, f"arn:aws:iam::{ACCOUNT}:user/jhrg")
    assert result.returncode != 0
    assert "not the reader user" in result.stdout
    assert "user/jhrg" in result.stdout
    assert calls.splitlines() == ["sts get-caller-identity --query Arn --output text"]


def test_no_credentials_stops_before_s3(tmp_path: Path) -> None:
    result, calls = run_check(tmp_path, "")
    assert result.returncode != 0
    assert "not the reader user" in result.stdout
    assert not any(line.startswith("s3") for line in calls.splitlines())


def test_reader_user_runs_every_check(tmp_path: Path) -> None:
    result, calls = run_check(tmp_path, f"arn:aws:iam::{ACCOUNT}:user/hast-reader")
    assert result.returncode == 0, result.stdout
    assert "FAIL" not in result.stdout
    assert f"running as arn:aws:iam::{ACCOUNT}:user/hast-reader" in result.stdout
    assert any(line.startswith("s3api list-objects-v2") for line in calls.splitlines())
    assert any(line.startswith("s3api delete-object") for line in calls.splitlines())


def test_name_must_match_exactly(tmp_path: Path) -> None:
    result, _ = run_check(tmp_path, f"arn:aws:iam::{ACCOUNT}:user/not-hast-reader")
    assert result.returncode != 0
    assert "not the reader user" in result.stdout


def test_custom_reader_user(tmp_path: Path) -> None:
    arn = f"arn:aws:iam::{ACCOUNT}:user/lab-reader"
    result, _ = run_check(tmp_path, arn, HAST_READER_USER="lab-reader")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize(("account", "passes"), [(ACCOUNT, True), (OTHER_ACCOUNT, False)])
def test_optional_account_check(tmp_path: Path, account: str, passes: bool) -> None:
    arn = f"arn:aws:iam::{account}:user/hast-reader"
    result, calls = run_check(tmp_path, arn, HAST_ACCOUNT_ID=ACCOUNT)
    assert (result.returncode == 0) is passes, result.stdout
    if not passes:
        assert f"not in account {ACCOUNT}" in result.stdout
        assert not any(line.startswith("s3") for line in calls.splitlines())
