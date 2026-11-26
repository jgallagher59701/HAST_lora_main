"""On-disk queue of records waiting to be sent (store-and-forward for the forwarder).

One file per record under <dir>/pending/, named by the record's identity
(time, node, message), so spooling the same reading twice keeps one copy. Files are
written atomically (temp file + rename), so a crash never leaves a partial record.
Records the endpoint rejects as invalid (400) move to <dir>/rejected/ for inspection.
"""

from __future__ import annotations

import os
from pathlib import Path

from .record import Record


class Spool:
    """Directory-backed queue of records, oldest reading first."""

    def __init__(self, directory: Path) -> None:
        self.pending_dir = directory / "pending"
        self.rejected_dir = directory / "rejected"
        self.pending_dir.mkdir(parents=True, exist_ok=True)
        self.rejected_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def entry_name(record: Record) -> str:
        """Return the spool file name for a record (sorts by reading time)."""
        return f"{record.time:010d}-{record.node:02d}-{record.message}.json"

    def add(self, record: Record) -> str:
        """Queue a record; return its entry name. Re-adding a reading is harmless."""
        name = self.entry_name(record)
        temp = self.pending_dir / f".{name}.tmp"
        temp.write_text(record.to_json())
        os.replace(temp, self.pending_dir / name)
        return name

    def pending(self) -> list[str]:
        """Return queued entry names, oldest reading first."""
        return sorted(p.name for p in self.pending_dir.glob("*.json"))

    def read(self, name: str) -> str:
        """Return a queued entry's JSON text."""
        return (self.pending_dir / name).read_text()

    def remove(self, name: str) -> None:
        """Drop an entry once the endpoint has stored it."""
        (self.pending_dir / name).unlink(missing_ok=True)

    def reject(self, name: str) -> None:
        """Move an entry the endpoint refused as invalid out of the queue."""
        os.replace(self.pending_dir / name, self.rejected_dir / name)
