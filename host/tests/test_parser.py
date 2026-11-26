"""Tests for parsing main-node serial output (FR-017, IC-005).

The fixture was constructed from the firmware's format strings, not captured from a
board. Add real captures to tests/fixtures/ as they become available.
"""

from pathlib import Path

import pytest

from hast_ingest.parser import parse_line

FIXTURE = Path(__file__).parent / "fixtures" / "serial_capture.txt"
RECEIVED = "2026-11-26T14:03:12Z"


def parse_all(lines):
    results = [parse_line(line, RECEIVED) for line in lines]
    return [r for r in results if r is not None]


def test_capture_yields_only_data_lines():
    results = parse_all(FIXTURE.read_text().splitlines())
    assert len(results) == 2
    assert all(r.error is None for r in results)


def test_fields_and_unit_conversion():
    line = (
        "Data: site: lab, node: 3, message: 1042, time: 1795702991, Vbat 412 v, "
        "Tx dur 287 ms, T: 1875 C, RH: 4310 %, status: 0x00\r\n"
    )
    record = parse_line(line, RECEIVED).record
    assert record.to_dict() == {
        "schema": 1,
        "site": "lab",
        "node": 3,
        "message": 1042,
        "time": 1795702991,
        "battery_v": 4.12,
        "last_tx_duration_ms": 287,
        "temp_c": 18.75,
        "humidity_pct": 43.1,
        "status": 0,
        "received_at": RECEIVED,
    }


def test_negative_temperature_and_hex_status():
    line = (
        "Data: site: lab, node: 7, message: 1, time: 1795703020, Vbat 398 v, "
        "Tx dur 301 ms, T: -250 C, RH: 9999 %, status: 0x1f"
    )
    record = parse_line(line, RECEIVED).record
    assert record.temp_c == -2.5
    assert record.humidity_pct == 99.99
    assert record.status == 31


def test_canonical_json_is_sorted_and_compact():
    line = (
        "Data: site: lab, node: 3, message: 1, time: 10, Vbat 1 v, "
        "Tx dur 1 ms, T: 1 C, RH: 1 %, status: 0x00"
    )
    text = parse_line(line, RECEIVED).record.to_json()
    assert text.startswith('{"battery_v":0.01,')
    assert " " not in text


@pytest.mark.parametrize("line", ["", "Current time: 2026-11-26T14:03:11", "RFM95 info: RSSI -71"])
def test_non_data_lines_are_ignored(line):
    assert parse_line(line, RECEIVED) is None


@pytest.mark.parametrize(
    "line",
    [
        "Data: node: 3, message: 1, time: 10, Vbat 1 v, Tx dur 1 ms, T: 1 C, RH: 1 %, status: 0x00",
        "Data: site: lab, node: 3, message: 1, time: 10, Vbat 1 v",
        "Data: garbage",
    ],
)
def test_malformed_data_lines_are_rejected(line):
    result = parse_line(line, RECEIVED)
    assert result.record is None
    assert result.error == "unrecognized Data: line format"


@pytest.mark.parametrize("node", [0, 16, 255])
def test_out_of_range_nodes_are_rejected(node):
    line = (
        f"Data: site: lab, node: {node}, message: 1, time: 10, Vbat 1 v, "
        "Tx dur 1 ms, T: 1 C, RH: 1 %, status: 0x00"
    )
    result = parse_line(line, RECEIVED)
    assert result.record is None
    assert "node must be 1-15" in result.error


def test_invalid_site_is_rejected():
    line = (
        "Data: site: bad/site, node: 3, message: 1, time: 10, Vbat 1 v, "
        "Tx dur 1 ms, T: 1 C, RH: 1 %, status: 0x00"
    )
    result = parse_line(line, RECEIVED)
    assert result.record is None
    assert "site must match" in result.error
