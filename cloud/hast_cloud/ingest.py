"""Provider-neutral ingest core (ADR-001): authenticate, validate, store once.

No provider SDK is imported here (IC-010); storage goes through an ObjectStore.
"""

from __future__ import annotations

import hmac
import json
from dataclasses import dataclass
from typing import Any

from hast_ingest.naming import object_key
from hast_ingest.record import from_dict
from hast_ingest.store import ObjectStore, PutResult

TOKEN_HEADER = "x-hast-token"
MAX_BODY_BYTES = 4096


@dataclass(frozen=True)
class Response:
    """HTTP status and JSON body to return to the sender."""

    status: int
    body: dict[str, Any]


def handle_ingest(
    body: bytes, token: str | None, expected_token: str, store: ObjectStore
) -> Response:
    """Process one POSTed record and return the ADR-001 response.

    201 stored, 200 already stored, 400 invalid (don't retry), 401 bad token,
    413 body too large. Store failures propagate so the caller returns 5xx.
    """
    if not expected_token or token is None or not hmac.compare_digest(token, expected_token):
        return Response(401, {"error": "missing or invalid token"})
    if len(body) > MAX_BODY_BYTES:
        return Response(413, {"error": f"body larger than {MAX_BODY_BYTES} bytes"})
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return Response(400, {"error": "body is not valid JSON"})
    if not isinstance(data, dict):
        return Response(400, {"error": "body must be a JSON object"})

    record, problems = from_dict(data)
    if record is None:
        return Response(400, {"error": "; ".join(problems)})

    key = object_key(record)
    result = store.put_if_absent(key, record.to_json().encode(), "application/json")
    if result is PutResult.CREATED:
        return Response(201, {"stored": key})
    return Response(200, {"already_stored": key})
