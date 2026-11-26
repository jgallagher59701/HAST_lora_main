"""HTTPS client for the ingest endpoint (ADR-001). Standard library only."""

from __future__ import annotations

import urllib.error
import urllib.request
from enum import Enum

TOKEN_HEADER = "X-HAST-Token"


class SendOutcome(Enum):
    """What the forwarder should do with a record after one send attempt."""

    STORED = "stored"  # 201 or 200: drop it from the spool
    REJECTED = "rejected"  # 400: invalid, never retry
    UNAUTHORIZED = "unauthorized"  # 401: config problem, keep it and back off
    RETRY = "retry"  # network error, 5xx, anything else: keep it and back off


def outcome_for_status(status: int) -> SendOutcome:
    """Map an ADR-001 HTTP status to a SendOutcome."""
    if status in (200, 201):
        return SendOutcome.STORED
    if status == 400:
        return SendOutcome.REJECTED
    if status == 401:
        return SendOutcome.UNAUTHORIZED
    return SendOutcome.RETRY


class HttpUplink:
    """Sends one record per POST to the ingest endpoint."""

    def __init__(self, endpoint: str, token: str, timeout_s: float = 10.0) -> None:
        self.endpoint = endpoint
        self.token = token
        self.timeout_s = timeout_s

    def send(self, record_json: str) -> tuple[SendOutcome, str]:
        """POST one record; return the outcome and a short detail for the log."""
        request = urllib.request.Request(
            self.endpoint,
            data=record_json.encode(),
            method="POST",
            headers={"Content-Type": "application/json", TOKEN_HEADER: self.token},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                status = response.status
                detail = response.read(512).decode(errors="replace")
        except urllib.error.HTTPError as err:
            status = err.code
            detail = err.read(512).decode(errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            return SendOutcome.RETRY, f"network error: {err}"
        return outcome_for_status(status), f"HTTP {status} {detail}".strip()
