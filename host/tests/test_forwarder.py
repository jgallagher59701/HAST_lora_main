"""Tests for the spool, the uplink's status mapping and the forwarder logic (FR-017, NFR-013)."""

import json
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from hast_ingest.forwarder import MAX_BACKOFF_S, MAX_SENDS_PER_FLUSH, Forwarder
from hast_ingest.parser import parse_line
from hast_ingest.spool import Spool
from hast_ingest.uplink import HttpUplink, SendOutcome, outcome_for_status

NOW = datetime(2026, 11, 26, 14, 23, 12, tzinfo=UTC)


def data_line(node=3, message=1, time=1795702991):
    return (
        f"Data: site: lab, node: {node}, message: {message}, time: {time}, Vbat 412 v, "
        "Tx dur 287 ms, T: 1875 C, RH: 4310 %, status: 0x00"
    )


class FakeUplink:
    """Returns scripted outcomes and records what was sent."""

    def __init__(self, outcomes=None):
        self.outcomes = list(outcomes or [])
        self.sent = []

    def send(self, record_json):
        self.sent.append(json.loads(record_json))
        outcome = self.outcomes.pop(0) if self.outcomes else SendOutcome.STORED
        return outcome, outcome.value


# --- spool ---


def test_spool_dedupes_and_orders_by_reading_time(tmp_path):
    spool = Spool(tmp_path)
    late = parse_line(data_line(message=2, time=200), "2026-11-26T14:23:12Z").record
    early = parse_line(data_line(message=1, time=100), "2026-11-26T14:23:12Z").record
    spool.add(late)
    spool.add(early)
    spool.add(early)
    assert spool.pending() == ["0000000100-03-1.json", "0000000200-03-2.json"]
    assert json.loads(spool.read("0000000100-03-1.json"))["message"] == 1


def test_spool_survives_a_restart(tmp_path):
    record = parse_line(data_line(), "2026-11-26T14:23:12Z").record
    Spool(tmp_path).add(record)
    assert Spool(tmp_path).pending() == [Spool.entry_name(record)]


def test_spool_reject_moves_entry_aside(tmp_path):
    spool = Spool(tmp_path)
    name = spool.add(parse_line(data_line(), "2026-11-26T14:23:12Z").record)
    spool.reject(name)
    assert spool.pending() == []
    assert (tmp_path / "rejected" / name).exists()


# --- status mapping ---


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (200, SendOutcome.STORED),
        (201, SendOutcome.STORED),
        (400, SendOutcome.REJECTED),
        (401, SendOutcome.UNAUTHORIZED),
        (403, SendOutcome.RETRY),
        (413, SendOutcome.RETRY),
        (503, SendOutcome.RETRY),
    ],
)
def test_outcome_for_status(status, outcome):
    assert outcome_for_status(status) is outcome


# --- forwarder ---


def test_readings_are_spooled_and_sent(tmp_path):
    uplink = FakeUplink()
    forwarder = Forwarder(Spool(tmp_path), uplink)
    for line in [
        "Current time: x",
        data_line(message=1),
        "RFM95 info: RSSI -71",
        data_line(message=2, time=1795703000),
    ]:
        forwarder.accept_line(line, NOW)
    forwarder.flush(0.0)
    assert [r["message"] for r in uplink.sent] == [1, 2]
    assert uplink.sent[0]["received_at"] == "2026-11-26T14:23:12Z"
    assert forwarder.spool.pending() == []
    assert forwarder.stats.parsed == 2
    assert forwarder.stats.stored == 2


def test_bad_lines_are_counted_not_spooled(tmp_path):
    forwarder = Forwarder(Spool(tmp_path), FakeUplink())
    forwarder.accept_line("Data: garbage", NOW)
    forwarder.accept_line(data_line(node=16), NOW)
    assert forwarder.stats.bad_lines == 2
    assert forwarder.spool.pending() == []


def test_outage_keeps_records_and_backs_off_exponentially(tmp_path):
    uplink = FakeUplink([SendOutcome.RETRY] * 20)
    forwarder = Forwarder(Spool(tmp_path), uplink)
    forwarder.accept_line(data_line(), NOW)

    clock = 0.0
    delays = []
    for _ in range(8):
        forwarder.flush(clock)
        delays.append(forwarder.backoff_s)
        forwarder.flush(clock + 0.1)  # still backing off: no new attempt
        clock = forwarder.next_attempt
    assert delays == [5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 300.0, 300.0]
    assert len(uplink.sent) == 8
    assert len(forwarder.spool.pending()) == 1


def test_recovery_after_outage_sends_everything_and_resets_backoff(tmp_path):
    uplink = FakeUplink([SendOutcome.RETRY, SendOutcome.RETRY])
    forwarder = Forwarder(Spool(tmp_path), uplink)
    # Readings keep arriving during an hour-long outage.
    for i in range(12):
        forwarder.accept_line(data_line(message=i, time=1795702991 + 300 * i), NOW)
        forwarder.flush(300.0 * i)
    forwarder.flush(10_000.0)
    assert forwarder.spool.pending() == []
    assert forwarder.stats.stored == 12
    assert forwarder.backoff_s == 0.0


def test_rejected_record_does_not_block_the_queue(tmp_path):
    uplink = FakeUplink([SendOutcome.REJECTED])
    forwarder = Forwarder(Spool(tmp_path), uplink)
    forwarder.accept_line(data_line(message=1), NOW)
    forwarder.accept_line(data_line(message=2, time=1795703000), NOW)
    forwarder.flush(0.0)
    assert forwarder.stats.rejected == 1
    assert forwarder.stats.stored == 1
    assert forwarder.spool.pending() == []


def test_unauthorized_backs_off_at_the_maximum(tmp_path):
    forwarder = Forwarder(Spool(tmp_path), FakeUplink([SendOutcome.UNAUTHORIZED]))
    forwarder.accept_line(data_line(), NOW)
    forwarder.flush(0.0)
    assert forwarder.backoff_s == MAX_BACKOFF_S
    assert len(forwarder.spool.pending()) == 1


def test_flush_sends_a_bounded_batch(tmp_path):
    uplink = FakeUplink()
    forwarder = Forwarder(Spool(tmp_path), uplink)
    for i in range(MAX_SENDS_PER_FLUSH + 5):
        forwarder.accept_line(data_line(message=i, time=1795702991 + i), NOW)
    forwarder.flush(0.0)
    assert len(uplink.sent) == MAX_SENDS_PER_FLUSH
    forwarder.flush(0.0)
    assert forwarder.spool.pending() == []


def test_restart_resends_pending_without_duplicating(tmp_path):
    first = Forwarder(Spool(tmp_path), FakeUplink([SendOutcome.RETRY]))
    first.accept_line(data_line(), NOW)
    first.flush(0.0)
    # The process dies; a new one picks up the same spool directory.
    uplink = FakeUplink()
    Forwarder(Spool(tmp_path), uplink).flush(0.0)
    assert len(uplink.sent) == 1


# --- HTTP uplink against a local server ---


@pytest.fixture
def server():
    responses = []
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            received.append((self.headers["X-HAST-Token"], self.rfile.read(length)))
            status = responses.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}/", responses, received
    httpd.shutdown()


def test_http_uplink_maps_statuses_and_sends_token(server):
    url, responses, received = server
    responses.extend([201, 400, 503])
    uplink = HttpUplink(url, "tok", timeout_s=5)
    assert uplink.send('{"a":1}')[0] is SendOutcome.STORED
    assert uplink.send('{"a":1}')[0] is SendOutcome.REJECTED
    assert uplink.send('{"a":1}')[0] is SendOutcome.RETRY
    assert received[0] == ("tok", b'{"a":1}')


def test_http_uplink_network_error_is_retry():
    outcome, detail = HttpUplink("http://127.0.0.1:9/", "tok", timeout_s=1).send("{}")
    assert outcome is SendOutcome.RETRY
    assert detail.startswith("network error")
