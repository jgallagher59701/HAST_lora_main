"""Parse the main node's USB serial output into records. Standard library only.

The main node prints each reading as (src/main-node.cc, with the reading text from
data_message_to_string(..., pretty=true) in lib/soil_sensor_common/messages.cc):

    Data: site: <id>, node: %u, message: %lu, time: %lu, Vbat %u v, Tx dur %u ms,
    T: %d C, RH: %u %, status: 0x%02x

Battery, temperature and humidity are printed as raw values x 100 (messages.h) despite
their unit labels; they are converted to real units here. If either repo changes that
text, this parser and its fixtures must change with it (see the plan's IC-007 note).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .record import Record, from_dict

DATA_PREFIX = "Data:"

_DATA_LINE = re.compile(
    r"^Data: site: (?P<site>\S+), "
    r"node: (?P<node>\d+), "
    r"message: (?P<message>\d+), "
    r"time: (?P<time>\d+), "
    r"Vbat (?P<battery>\d+) v, "
    r"Tx dur (?P<tx_dur>\d+) ms, "
    r"T: (?P<temp>-?\d+) C, "
    r"RH: (?P<humidity>\d+) %, "
    r"status: 0x(?P<status>[0-9A-Fa-f]{1,2})$"
)


@dataclass(frozen=True)
class ParseResult:
    """Outcome of parsing one Data: line: a record, or the reason it was rejected."""

    record: Record | None
    error: str | None


def parse_line(line: str, received_at: str) -> ParseResult | None:
    """Parse one serial line; return None for lines that aren't readings.

    received_at is the forwarder's UTC receive time (record.utc_timestamp format).
    """
    text = line.strip()
    if not text.startswith(DATA_PREFIX):
        return None
    match = _DATA_LINE.match(text)
    if match is None:
        return ParseResult(None, "unrecognized Data: line format")
    g = match.groupdict()
    data = {
        "schema": 1,
        "site": g["site"],
        "node": int(g["node"]),
        "message": int(g["message"]),
        "time": int(g["time"]),
        "battery_v": int(g["battery"]) / 100,
        "last_tx_duration_ms": int(g["tx_dur"]),
        "temp_c": int(g["temp"]) / 100,
        "humidity_pct": int(g["humidity"]) / 100,
        "status": int(g["status"], 16),
        "received_at": received_at,
    }
    record, problems = from_dict(data)
    if record is None:
        return ParseResult(None, "; ".join(problems))
    return ParseResult(record, None)
