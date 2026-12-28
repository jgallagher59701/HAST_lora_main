"""Provider-neutral object-store interface (IC-010) and an in-memory implementation.

Provider adapters (e.g. s3_store) implement ObjectStore; nothing outside an adapter
talks to a provider SDK. Standard library only.
"""

from __future__ import annotations

from collections.abc import Iterator
from enum import Enum
from typing import Protocol


class StoreError(Exception):
    """The store could not be reached or refused a request (credentials, permissions,
    network). Adapters raise this instead of their SDK's exceptions, so callers can
    report the problem without importing a provider SDK."""


class PutResult(Enum):
    """Outcome of a create-only-if-absent write."""

    CREATED = "created"
    EXISTS = "exists"


class ObjectStore(Protocol):
    """The object-store operations the system relies on: conditional create, list, get."""

    def put_if_absent(self, key: str, body: bytes, content_type: str) -> PutResult:
        """Create the object only if no object has this key; never overwrite (ADR-002)."""
        ...

    def list_keys(self, prefix: str) -> Iterator[str]:
        """Yield every key that starts with prefix, in lexical order."""
        ...

    def get(self, key: str) -> bytes:
        """Return an object's body; raise KeyError if it does not exist."""
        ...

    def list_children(self, prefix: str) -> Iterator[str]:
        """Yield each distinct child "folder" directly under prefix, in lexical order.

        A child is prefix plus the next path segment and its trailing "/", e.g.
        "readings/site=lab/" under "readings/". Keys with no further "/" after prefix
        are not children. Every web object store offers this as a delimiter listing.
        """
        ...


class MemoryStore:
    """In-memory ObjectStore for tests and local runs."""

    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put_if_absent(self, key: str, body: bytes, content_type: str) -> PutResult:
        """Create the object only if absent."""
        if key in self.objects:
            return PutResult.EXISTS
        self.objects[key] = (body, content_type)
        return PutResult.CREATED

    def list_keys(self, prefix: str) -> Iterator[str]:
        """Yield matching keys in lexical order."""
        yield from sorted(k for k in self.objects if k.startswith(prefix))

    def get(self, key: str) -> bytes:
        """Return an object's body."""
        return self.objects[key][0]

    def list_children(self, prefix: str) -> Iterator[str]:
        """Yield the distinct child prefixes directly under prefix, in lexical order."""
        children = set()
        for key in self.objects:
            if key.startswith(prefix):
                rest = key[len(prefix) :]
                if "/" in rest:
                    children.add(prefix + rest.split("/", 1)[0] + "/")
        yield from sorted(children)
