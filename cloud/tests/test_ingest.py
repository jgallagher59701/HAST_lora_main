"""Tests for the provider-neutral ingest core (FR-017, NFR-012, NFR-013, ADR-001)."""

import json

import pytest

from hast_cloud.ingest import MAX_BODY_BYTES, handle_ingest
from hast_ingest.store import MemoryStore

TOKEN = "s3cret"
KEY = "readings/site=lab/date=2026-11-26/node=03/1795702991-1042.json"


def record(**overrides):
    data = {
        "schema": 1,
        "site": "lab",
        "node": 3,
        "message": 1042,
        "time": 1795702991,
        "battery_v": 4.12,
        "last_tx_duration_ms": 287,
        "temp_c": 18.75,
        "humidity_pct": 43.1,
        "status": 0,
        "received_at": "2026-11-26T14:23:12Z",
    }
    data.update(overrides)
    return json.dumps(data).encode()


def test_new_record_is_stored_canonically():
    store = MemoryStore()
    response = handle_ingest(record(), TOKEN, TOKEN, store)
    assert response.status == 201
    assert response.body == {"stored": KEY}
    body, content_type = store.objects[KEY]
    assert content_type == "application/json"
    assert json.loads(body) == json.loads(record())
    assert body.decode().startswith('{"battery_v":')


def test_resent_record_is_success_and_stored_once():
    store = MemoryStore()
    handle_ingest(record(), TOKEN, TOKEN, store)
    response = handle_ingest(record(received_at="2026-11-26T15:00:00Z"), TOKEN, TOKEN, store)
    assert response.status == 200
    assert response.body == {"already_stored": KEY}
    assert len(store.objects) == 1
    # The first copy is kept; nothing is overwritten (NFR-012 "writer can only add").
    assert json.loads(store.objects[KEY][0])["received_at"] == "2026-11-26T14:23:12Z"


def test_restarted_message_number_is_a_new_record():
    store = MemoryStore()
    handle_ingest(record(message=1, time=1795702991), TOKEN, TOKEN, store)
    response = handle_ingest(record(message=1, time=1795706591), TOKEN, TOKEN, store)
    assert response.status == 201
    assert len(store.objects) == 2


@pytest.mark.parametrize("token", [None, "", "wrong", TOKEN + "x"])
def test_bad_token_is_rejected_before_anything_else(token):
    store = MemoryStore()
    response = handle_ingest(b"not json", token, TOKEN, store)
    assert response.status == 401
    assert store.objects == {}


def test_unset_expected_token_rejects_everything():
    assert handle_ingest(record(), "", "", MemoryStore()).status == 401


@pytest.mark.parametrize(
    ("body", "error"),
    [
        (b"{not json", "body is not valid JSON"),
        (b"\xff\xfe", "body is not valid JSON"),
        (b"[1, 2]", "body must be a JSON object"),
        (record(node=16), "node must be 1-15"),
        (record(schema=2), "schema must be 1"),
    ],
)
def test_invalid_records_return_400(body, error):
    store = MemoryStore()
    response = handle_ingest(body, TOKEN, TOKEN, store)
    assert response.status == 400
    assert error in response.body["error"]
    assert store.objects == {}


def test_oversized_body_returns_413():
    response = handle_ingest(b" " * (MAX_BODY_BYTES + 1), TOKEN, TOKEN, MemoryStore())
    assert response.status == 413
