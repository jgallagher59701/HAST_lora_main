"""Tests for the record schema (ADR-001) and object naming (ADR-002)."""

from datetime import UTC, date, datetime

import pytest

from hast_ingest.naming import date_range, object_key, prefix
from hast_ingest.record import Record, from_dict, utc_timestamp, validate


def make_dict(**overrides):
    data = {
        "schema": 1,
        "site": "lab",
        "node": 3,
        "message": 1042,
        "time": 1795702991,  # 2026-11-26T14:23:11Z
        "battery_v": 4.12,
        "last_tx_duration_ms": 287,
        "temp_c": 18.75,
        "humidity_pct": 43.1,
        "status": 0,
        "received_at": "2026-11-26T14:03:12Z",
    }
    data.update(overrides)
    return data


def test_valid_dict_round_trips():
    record, problems = from_dict(make_dict())
    assert problems == []
    assert isinstance(record, Record)
    assert record.to_dict() == make_dict()


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"schema": 2}, "schema must be 1"),
        ({"node": 0}, "node must be 1-15"),
        ({"node": "3"}, "node must be an integer"),
        ({"node": True}, "node must be an integer"),
        ({"time": -1}, "time out of range"),
        ({"message": 2**32}, "message out of range"),
        ({"status": 256}, "status must be 0-255"),
        ({"temp_c": "warm"}, "temp_c must be a number"),
        ({"site": ""}, "site must match"),
        ({"received_at": "2026-11-26 14:03:12"}, "received_at must be"),
    ],
)
def test_invalid_values(overrides, expected):
    problems = validate(make_dict(**overrides))
    assert any(expected in p for p in problems), problems


def test_missing_and_unknown_fields():
    data = make_dict(extra=1)
    del data["status"]
    problems = validate(data)
    assert "missing fields: status" in problems
    assert "unknown fields: extra" in problems


def test_object_key_uses_utc_date_and_padding():
    record, _ = from_dict(make_dict())
    assert object_key(record) == ("readings/site=lab/date=2026-11-26/node=03/1795702991-1042.json")


def test_object_key_distinguishes_restarted_message_numbers():
    before, _ = from_dict(make_dict(time=1795702991, message=1))
    after, _ = from_dict(make_dict(time=1795706591, message=1))
    assert object_key(before) != object_key(after)


def test_small_time_is_zero_padded():
    record, _ = from_dict(make_dict(time=5))
    assert object_key(record).endswith("/0000000005-1042.json")


def test_prefixes():
    assert prefix("lab") == "readings/site=lab/"
    assert prefix("lab", date(2026, 11, 26)) == "readings/site=lab/date=2026-11-26/"
    assert prefix("lab", date(2026, 11, 26), 7) == "readings/site=lab/date=2026-11-26/node=07/"
    with pytest.raises(ValueError):
        prefix("lab", node=7)


def test_date_range():
    assert date_range(date(2026, 11, 30), date(2026, 12, 1)) == [
        date(2026, 11, 30),
        date(2026, 12, 1),
    ]
    assert date_range(date(2026, 12, 1), date(2026, 11, 30)) == []


def test_utc_timestamp():
    assert utc_timestamp(datetime(2026, 11, 26, 14, 3, 12, 999, tzinfo=UTC)) == (
        "2026-11-26T14:03:12Z"
    )
