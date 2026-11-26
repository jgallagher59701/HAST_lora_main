"""Reading record, schema version 1 (ADR-001). Standard library only."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

SCHEMA_VERSION = 1
SITE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
RECEIVED_AT_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
MIN_NODE = 1  # IC-005: leaf addresses 1-15; 0 is the main node
MAX_NODE = 15
UINT32_MAX = 0xFFFFFFFF

_INT_FIELDS = ("schema", "node", "message", "time", "last_tx_duration_ms", "status")
_NUMBER_FIELDS = ("battery_v", "temp_c", "humidity_pct")
_STR_FIELDS = ("site", "received_at")
FIELDS = (
    "schema",
    "site",
    "node",
    "message",
    "time",
    "battery_v",
    "last_tx_duration_ms",
    "temp_c",
    "humidity_pct",
    "status",
    "received_at",
)


@dataclass(frozen=True)
class Record:
    """One leaf-node reading as stored in the cloud store (ADR-001 schema 1)."""

    site: str
    node: int
    message: int
    time: int  # UTC epoch seconds, from network time
    battery_v: float  # V
    last_tx_duration_ms: int  # ms
    temp_c: float  # degrees C
    humidity_pct: float  # % relative humidity
    status: int
    received_at: str  # YYYY-MM-DDTHH:MM:SSZ, forwarder's UTC receive time
    schema: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Return the record as a plain dict."""
        return asdict(self)

    def to_json(self) -> str:
        """Return the record as canonical JSON (sorted keys, no extra whitespace)."""
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))


def utc_timestamp(when: datetime) -> str:
    """Format a datetime as the record's received_at string (UTC, second precision)."""
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate(data: dict[str, Any]) -> list[str]:
    """Check a dict against schema 1; return a list of problems, empty if it is valid."""
    problems: list[str] = []
    missing = [f for f in FIELDS if f not in data]
    if missing:
        problems.append(f"missing fields: {', '.join(missing)}")
    extra = sorted(set(data) - set(FIELDS))
    if extra:
        problems.append(f"unknown fields: {', '.join(extra)}")
    if problems:
        return problems

    for name in _INT_FIELDS:
        value = data[name]
        if isinstance(value, bool) or not isinstance(value, int):
            problems.append(f"{name} must be an integer")
    for name in _NUMBER_FIELDS:
        value = data[name]
        if isinstance(value, bool) or not isinstance(value, int | float):
            problems.append(f"{name} must be a number")
    for name in _STR_FIELDS:
        if not isinstance(data[name], str):
            problems.append(f"{name} must be a string")
    if problems:
        return problems

    if data["schema"] != SCHEMA_VERSION:
        problems.append(f"schema must be {SCHEMA_VERSION}")
    if not SITE_PATTERN.match(data["site"]):
        problems.append("site must match [A-Za-z0-9_-]{1,32}")
    if not MIN_NODE <= data["node"] <= MAX_NODE:
        problems.append(f"node must be {MIN_NODE}-{MAX_NODE}")
    for name in ("message", "time", "last_tx_duration_ms"):
        if not 0 <= data[name] <= UINT32_MAX:
            problems.append(f"{name} out of range")
    if not 0 <= data["status"] <= 0xFF:
        problems.append("status must be 0-255")
    if not RECEIVED_AT_PATTERN.match(data["received_at"]):
        problems.append("received_at must be YYYY-MM-DDTHH:MM:SSZ")
    return problems


def from_dict(data: dict[str, Any]) -> tuple[Record | None, list[str]]:
    """Build a Record from a dict; return (record, []) or (None, problems)."""
    problems = validate(data)
    if problems:
        return None, problems
    return Record(**{f: data[f] for f in FIELDS}), []
