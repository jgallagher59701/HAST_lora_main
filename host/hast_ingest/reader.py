"""Find and read stored readings by site, date and node (FR-018, UC-003).

Selection walks the site=/date=/node= key prefixes (ADR-002) and lists objects only
under the prefixes it selects, so it never scans the whole store. When a site, a
date bound or a node filter is left out, the matching prefixes are discovered with
child-prefix listings rather than by listing objects. Provider-neutral: works with
any ObjectStore (IC-010).

Objects can be fetched concurrently (workers > 1) with a thread pool. Each object is
small, so a download is dominated by per-request latency, which overlapping requests
hides (TASK-011).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from .naming import ROOT, date_range, prefix
from .record import Record, from_dict
from .store import ObjectStore

logger = logging.getLogger(__name__)


def _child_value(child: str, name: str) -> str | None:
    """Return the value of a "name=value/" child prefix, or None if it isn't one."""
    segment = child.rstrip("/").rsplit("/", 1)[-1]
    key, sep, value = segment.partition("=")
    if key != name or not sep or not value:
        return None
    return value


def _sites(store: ObjectStore, site: str | None) -> list[str]:
    """Return the requested site, or every site found in the store."""
    if site is not None:
        return [site]
    found = []
    for child in store.list_children(f"{ROOT}/"):
        value = _child_value(child, "site")
        if value is None:
            logger.warning("skipping unexpected prefix %s", child)
            continue
        found.append(value)
    return found


def _dates(store: ObjectStore, site: str, first: date | None, last: date | None) -> list[date]:
    """Return the dates to read for a site; None for a bound means unbounded."""
    if first is not None and last is not None:
        return date_range(first, last)
    found = []
    for child in store.list_children(prefix(site)):
        value = _child_value(child, "date")
        try:
            day = date.fromisoformat(value) if value is not None else None
        except ValueError:
            day = None
        if day is None:
            logger.warning("skipping unexpected prefix %s", child)
            continue
        if (first is None or day >= first) and (last is None or day <= last):
            found.append(day)
    return found


def _node_prefixes(
    store: ObjectStore,
    site: str,
    day: date,
    nodes: Collection[int] | None,
    exclude_nodes: Collection[int] | None,
) -> list[str]:
    """Return the key prefixes to list for one site and date."""
    if nodes is not None:
        return [prefix(site, day, node) for node in sorted(set(nodes))]
    if not exclude_nodes:
        return [prefix(site, day)]
    selected = []
    for child in store.list_children(prefix(site, day)):
        value = _child_value(child, "node")
        if value is None or not value.isdigit():
            logger.warning("skipping unexpected prefix %s", child)
            continue
        if int(value) not in exclude_nodes:
            selected.append(child)
    return selected


def select_keys(
    store: ObjectStore,
    site: str | None,
    first: date | None = None,
    last: date | None = None,
    node: int | None = None,
    *,
    nodes: Collection[int] | None = None,
    exclude_nodes: Collection[int] | None = None,
) -> Iterator[str]:
    """Yield keys of the selected readings.

    Args:
        store: where the readings are stored.
        site: one site, or None for every site in the store.
        first: first UTC date (inclusive), or None for no lower bound.
        last: last UTC date (inclusive), or None for no upper bound.
        node: only this node (shorthand for nodes={node}).
        nodes: only these nodes.
        exclude_nodes: every node except these.

    Raises:
        ValueError: if more than one of node, nodes and exclude_nodes is given.
        StoreError: if the store can't be listed.
    """
    if sum(x is not None for x in (node, nodes, exclude_nodes)) > 1:
        raise ValueError("give at most one of node, nodes and exclude_nodes")
    if node is not None:
        nodes = (node,)
    for each_site in _sites(store, site):
        for day in _dates(store, each_site, first, last):
            for node_prefix in _node_prefixes(store, each_site, day, nodes, exclude_nodes):
                yield from store.list_keys(node_prefix)


def _parse(key: str, body: bytes) -> Record | None:
    """Return the record in an object's body, or None (logged) if it fails validation."""
    record, problems = from_dict(json.loads(body))
    if record is None:
        logger.warning("skipping invalid object %s: %s", key, "; ".join(problems))
    return record


def read_records(store: ObjectStore, keys: Iterable[str], workers: int = 1) -> Iterator[Record]:
    """Yield the record stored at each .json key, in key order.

    Objects that fail validation are skipped and logged.

    Args:
        store: where the readings are stored. With workers > 1, store.get is called
            from several threads at once, so it must be thread-safe (MemoryStore and
            S3Store are: both only read shared state, and a boto3 client is
            thread-safe).
        keys: object keys to read; keys not ending in ".json" are ignored.
        workers: how many objects to fetch at once; 1 fetches them one at a time.

    Raises:
        ValueError: if workers is less than 1.
        StoreError: if an object can't be fetched. With workers > 1, fetches not yet
            started are cancelled first.
    """
    if workers < 1:
        raise ValueError(f"workers must be at least 1, got {workers}")
    json_keys = [key for key in keys if key.endswith(".json")]
    if workers == 1:
        for key in json_keys:
            record = _parse(key, store.get(key))
            if record is not None:
                yield record
        return
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        # map submits every fetch now and yields results in key order.
        for key, body in zip(json_keys, pool.map(store.get, json_keys), strict=True):
            record = _parse(key, body)
            if record is not None:
                yield record
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def find_readings(
    store: ObjectStore,
    site: str | None,
    first: date | None = None,
    last: date | None = None,
    node: int | None = None,
    *,
    nodes: Collection[int] | None = None,
    exclude_nodes: Collection[int] | None = None,
    workers: int = 1,
) -> list[Record]:
    """Return the selected readings ordered by site, then oldest first.

    Selection arguments are as for select_keys; workers is as for read_records. An
    empty selection returns an empty list.
    """
    keys = select_keys(store, site, first, last, node, nodes=nodes, exclude_nodes=exclude_nodes)
    records = read_records(store, keys, workers)
    return sorted(records, key=lambda r: (r.site, r.time, r.node, r.message))
