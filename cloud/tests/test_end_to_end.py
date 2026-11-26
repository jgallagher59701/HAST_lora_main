"""Forwarder -> HTTP -> ingest core -> store, over a real local HTTP server.

Covers the Phase 4 exit criteria without hardware or AWS: readings survive an
endpoint outage and a forwarder restart, and each is stored exactly once (NFR-013).
"""

import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from hast_cloud.ingest import handle_ingest
from hast_ingest.forwarder import Forwarder
from hast_ingest.spool import Spool
from hast_ingest.store import MemoryStore
from hast_ingest.uplink import HttpUplink

TOKEN = "s3cret"
FIXTURE = Path(__file__).parents[2] / "host" / "tests" / "fixtures" / "serial_capture.txt"


@pytest.fixture
def endpoint():
    store = MemoryStore()
    state = {"up": True}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if not state["up"]:
                self.send_response(503)
                self.end_headers()
                return
            response = handle_ingest(body, self.headers.get("X-HAST-Token"), TOKEN, store)
            self.send_response(response.status)
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}/", store, state
    httpd.shutdown()


def test_outage_then_restart_stores_each_reading_once(endpoint, tmp_path):
    url, store, state = endpoint
    now = datetime(2026, 11, 26, 14, 23, 12, tzinfo=UTC)

    state["up"] = False
    forwarder = Forwarder(Spool(tmp_path), HttpUplink(url, TOKEN, timeout_s=5))
    for line in FIXTURE.read_text().splitlines():
        forwarder.accept_line(line, now)
    forwarder.flush(0.0)
    assert store.objects == {}
    assert len(forwarder.spool.pending()) == 2

    # Endpoint comes back; a fresh forwarder process resumes from the spool.
    state["up"] = True
    restarted = Forwarder(Spool(tmp_path), HttpUplink(url, TOKEN, timeout_s=5))
    restarted.flush(0.0)
    assert restarted.spool.pending() == []
    assert sorted(store.objects) == [
        "readings/site=lab/date=2026-11-26/node=03/1795702991-1042.json",
        "readings/site=lab/date=2026-11-26/node=07/1795703020-1.json",
    ]

    # The same readings forwarded again (e.g. a replayed spool) change nothing.
    for line in FIXTURE.read_text().splitlines():
        restarted.accept_line(line, now)
    restarted.flush(0.0)
    assert len(store.objects) == 2
    assert restarted.stats.stored == 4
