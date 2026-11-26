"""AWS Lambda function-URL glue for the ingest core. AWS-specific (IC-010).

Environment: HAST_BUCKET (target bucket), HAST_TOKEN (shared secret, ADR-001).
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any

from hast_ingest.s3_store import S3Store

from .ingest import TOKEN_HEADER, Response, handle_ingest

logger = logging.getLogger()
logger.setLevel(logging.INFO)

_store: S3Store | None = None


def _get_store() -> S3Store:
    global _store
    if _store is None:
        _store = S3Store(os.environ["HAST_BUCKET"])
    return _store


def _reply(response: Response) -> dict[str, Any]:
    return {
        "statusCode": response.status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(response.body),
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Lambda entry point for a function-URL (payload format 2.0) request."""
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    if method != "POST":
        return _reply(Response(405, {"error": "use POST"}))

    raw = event.get("body") or ""
    body = base64.b64decode(raw) if event.get("isBase64Encoded") else raw.encode()
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}

    try:
        response = handle_ingest(
            body, headers.get(TOKEN_HEADER), os.environ.get("HAST_TOKEN", ""), _get_store()
        )
    except Exception:
        logger.exception("store write failed")
        return _reply(Response(503, {"error": "store unavailable, retry later"}))

    logger.info("status=%s %s", response.status, response.body)
    return _reply(response)
