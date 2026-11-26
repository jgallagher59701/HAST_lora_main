"""Find and read stored readings by site, date and node (FR-018, UC-003).

Selection lists only the key prefixes for the requested dates (and node), so it
never scans the whole store. Provider-neutral: works with any ObjectStore (IC-010).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import date

from .naming import date_range, prefix
from .record import Record, from_dict
from .store import ObjectStore

logger = logging.getLogger(__name__)


def select_keys(
    store: ObjectStore, site: str, first: date, last: date, node: int | None = None
) -> Iterator[str]:
    """Yield keys of readings for a site between two dates (inclusive), optionally one node."""
    for day in date_range(first, last):
        yield from store.list_keys(prefix(site, day, node))


def read_records(store: ObjectStore, keys: Iterator[str]) -> Iterator[Record]:
    """Yield the record stored at each key; skip (and log) objects that fail validation."""
    for key in keys:
        if not key.endswith(".json"):
            continue
        record, problems = from_dict(json.loads(store.get(key)))
        if record is None:
            logger.warning("skipping invalid object %s: %s", key, "; ".join(problems))
            continue
        yield record


def find_readings(
    store: ObjectStore, site: str, first: date, last: date, node: int | None = None
) -> list[Record]:
    """Return readings for a site and date range (optionally one node), oldest first."""
    records = read_records(store, select_keys(store, site, first, last, node))
    return sorted(records, key=lambda r: (r.time, r.node, r.message))
