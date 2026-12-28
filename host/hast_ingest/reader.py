"""Find and read stored readings by site, date and node (FR-018, UC-003).

Selection walks the site=/date=/node= key prefixes (ADR-002) and lists objects only
under the prefixes it selects, so it never scans the whole store. When a site, a
date bound or a node filter is left out, the matching prefixes are discovered with
child-prefix listings rather than by listing objects. Provider-neutral: works with
any ObjectStore (IC-010).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Collection, Iterator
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
    store: ObjectStore,
    site: str | None,
    first: date | None = None,
    last: date | None = None,
    node: int | None = None,
    *,
    nodes: Collection[int] | None = None,
    exclude_nodes: Collection[int] | None = None,
) -> list[Record]:
    """Return the selected readings ordered by site, then oldest first.

    Arguments are as for select_keys. An empty selection returns an empty list.
    """
    keys = select_keys(store, site, first, last, node, nodes=nodes, exclude_nodes=exclude_nodes)
    return sorted(read_records(store, keys), key=lambda r: (r.site, r.time, r.node, r.message))
