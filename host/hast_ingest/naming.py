"""Object naming for stored readings (ADR-002). Standard library only."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from .record import Record

ROOT = "readings"


def reading_date(epoch_seconds: int) -> date:
    """Return the UTC date of an epoch-seconds timestamp."""
    return datetime.fromtimestamp(epoch_seconds, tz=UTC).date()


def object_key(record: Record) -> str:
    """Return the object key for a record: one immutable object per (node, time, message)."""
    return (
        f"{prefix(record.site, reading_date(record.time), record.node)}"
        f"{record.time:010d}-{record.message}.json"
    )


def prefix(site: str, day: date | None = None, node: int | None = None) -> str:
    """Return the key prefix selecting a site, optionally narrowed to a date and a node.

    A node can only be given together with a date, because the date segment comes first.
    """
    if node is not None and day is None:
        raise ValueError("a node prefix needs a date")
    parts = [ROOT, f"site={site}"]
    if day is not None:
        parts.append(f"date={day.isoformat()}")
    if node is not None:
        parts.append(f"node={node:02d}")
    return "/".join(parts) + "/"


def date_range(first: date, last: date) -> list[date]:
    """Return every date from first to last inclusive."""
    if last < first:
        return []
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]
