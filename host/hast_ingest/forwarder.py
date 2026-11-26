"""Forwarder logic: spool parsed readings, send them, back off on failure (FR-017).

No serial or network code here: the caller feeds lines and supplies an uplink, so
the logic is testable with fakes. Re-sending is always safe (NFR-013).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from .parser import parse_line
from .record import utc_timestamp
from .spool import Spool
from .uplink import SendOutcome

logger = logging.getLogger(__name__)

INITIAL_BACKOFF_S = 5.0
MAX_BACKOFF_S = 300.0
MAX_SENDS_PER_FLUSH = 20  # keep flushes short so serial lines are read promptly


class Uplink(Protocol):
    """Anything that can send one record and report the outcome."""

    def send(self, record_json: str) -> tuple[SendOutcome, str]: ...


@dataclass
class Stats:
    """Counters for the forwarder's log and status output."""

    parsed: int = 0
    bad_lines: int = 0
    stored: int = 0
    rejected: int = 0
    failed_attempts: int = 0


@dataclass
class Forwarder:
    """Feeds serial lines into the spool and drains the spool through an uplink."""

    spool: Spool
    uplink: Uplink
    stats: Stats = field(default_factory=Stats)
    backoff_s: float = 0.0
    next_attempt: float = 0.0  # monotonic seconds; 0 = send now

    def accept_line(self, line: str, now: datetime) -> None:
        """Parse one serial line; spool it if it is a valid reading."""
        result = parse_line(line, utc_timestamp(now))
        if result is None:
            return
        if result.record is None:
            self.stats.bad_lines += 1
            logger.warning("skipped line (%s): %s", result.error, line.strip())
            return
        self.stats.parsed += 1
        self.spool.add(result.record)

    def flush(self, monotonic_now: float) -> None:
        """Send queued records, unless backing off after a failure."""
        if monotonic_now < self.next_attempt:
            return
        for name in self.spool.pending()[:MAX_SENDS_PER_FLUSH]:
            outcome, detail = self.uplink.send(self.spool.read(name))
            if outcome is SendOutcome.STORED:
                self.spool.remove(name)
                self.stats.stored += 1
                self.backoff_s = 0.0
                self.next_attempt = 0.0
            elif outcome is SendOutcome.REJECTED:
                self.spool.reject(name)
                self.stats.rejected += 1
                logger.error("endpoint rejected %s: %s", name, detail)
            else:
                self.stats.failed_attempts += 1
                self._back_off(monotonic_now, outcome, detail)
                return

    def _back_off(self, monotonic_now: float, outcome: SendOutcome, detail: str) -> None:
        if outcome is SendOutcome.UNAUTHORIZED:
            self.backoff_s = MAX_BACKOFF_S
            logger.error("endpoint refused the token; check the config: %s", detail)
        else:
            self.backoff_s = min(max(self.backoff_s * 2, INITIAL_BACKOFF_S), MAX_BACKOFF_S)
            logger.warning("send failed, retrying in %.0f s: %s", self.backoff_s, detail)
        self.next_attempt = monotonic_now + self.backoff_s
