"""UC-003 acceptance tests for reading stored readings (FR-018, NFR-013).

Run against the in-memory store and moto's mock S3. Access-control checks against the
real bucket are in cloud/scripts/check-reader-access.sh (NFR-012).
"""

import csv
import io
import json
import sys
import threading
from datetime import date
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from hast_ingest.naming import object_key
from hast_ingest.read_cli import main as read_main
from hast_ingest.read_cli import write_records
from hast_ingest.reader import find_readings, read_records, select_keys
from hast_ingest.record import from_dict
from hast_ingest.s3_store import S3Store
from hast_ingest.store import MemoryStore, StoreError

sys.path.insert(0, str(Path(__file__).parents[1] / "examples"))
import query_duckdb  # noqa: E402

DAY1 = 1795702991  # 2026-11-26T14:23:11Z
DAY2 = DAY1 + 86400  # 2026-11-27


def make(site="lab", node=3, message=1, time=DAY1):
    record, problems = from_dict(
        {
            "schema": 1,
            "site": site,
            "node": node,
            "message": message,
            "time": time,
            "battery_v": 4.12,
            "last_tx_duration_ms": 287,
            "temp_c": 18.75,
            "humidity_pct": 43.1,
            "status": 0,
            "received_at": "2026-11-26T14:23:12Z",
        }
    )
    assert problems == []
    return record


def store_all(store, records):
    for record in records:
        store.put_if_absent(object_key(record), record.to_json().encode(), "application/json")


@pytest.fixture
def populated():
    store = MemoryStore()
    store_all(
        store,
        [
            make(node=3, message=1, time=DAY1),
            make(node=3, message=2, time=DAY1 + 900),
            make(node=7, message=5, time=DAY1 + 60),
            make(node=3, message=3, time=DAY2),
            make(site="field", node=3, message=1, time=DAY1),
        ],
    )
    return store


# UC-003 main flow


def test_select_by_site_and_date(populated):
    records = find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 26))
    assert [(r.node, r.message) for r in records] == [(3, 1), (7, 5), (3, 2)]
    assert all(r.site == "lab" for r in records)


def test_select_by_site_date_range_and_node(populated):
    records = find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 27), node=3)
    assert [r.message for r in records] == [1, 2, 3]


def test_records_carry_every_field(populated):
    record = find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 26), node=7)[0]
    assert record.to_dict() == make(node=7, message=5, time=DAY1 + 60).to_dict()


def test_selection_lists_only_requested_prefixes():
    class CountingStore(MemoryStore):
        def __init__(self):
            super().__init__()
            self.prefixes = []

        def list_keys(self, prefix):
            self.prefixes.append(prefix)
            return super().list_keys(prefix)

    store = CountingStore()
    list(select_keys(store, "lab", date(2026, 11, 26), date(2026, 11, 27), node=3))
    assert store.prefixes == [
        "readings/site=lab/date=2026-11-26/node=03/",
        "readings/site=lab/date=2026-11-27/node=03/",
    ]


# UC-003 exception flows


def test_no_match_is_empty_not_an_error(populated):
    assert find_readings(populated, "nowhere", date(2026, 11, 26), date(2026, 11, 26)) == []
    assert find_readings(populated, "lab", date(2026, 1, 1), date(2026, 1, 2)) == []


def test_reading_not_yet_forwarded_is_absent_until_it_arrives(populated):
    day = date(2026, 11, 26)
    assert len(find_readings(populated, "lab", day, day, node=9)) == 0
    store_all(populated, [make(node=9, message=1, time=DAY1)])
    assert len(find_readings(populated, "lab", day, day, node=9)) == 1


def test_resent_reading_appears_once(populated):
    store_all(populated, [make(node=3, message=1, time=DAY1)] * 3)
    records = find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 26), node=3)
    assert [r.message for r in records] == [1, 2]


def test_reading_leaves_the_store_unchanged(populated):
    before = dict(populated.objects)
    find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 27))
    assert populated.objects == before


def test_invalid_object_is_skipped(populated):
    key = "readings/site=lab/date=2026-11-26/node=03/0000000001-9.json"
    populated.objects[key] = (json.dumps({"schema": 99}).encode(), "application/json")
    records = find_readings(populated, "lab", date(2026, 11, 26), date(2026, 11, 26), node=3)
    assert [r.message for r in records] == [1, 2]


# FEAT-001: all sites, all dates, several nodes, excluded nodes (FR-018, UC-003)


class CountingStore(MemoryStore):
    """Records every listing and fetch, to show what selection touches."""

    def __init__(self):
        super().__init__()
        self.listed = []
        self.fetched = []

    def list_keys(self, prefix):
        self.listed.append(prefix)
        return super().list_keys(prefix)

    def get(self, key):
        self.fetched.append(key)
        return super().get(key)


@pytest.fixture
def counting(populated):
    store = CountingStore()
    store.objects = dict(populated.objects)
    return store


def ids(records):
    return [(r.site, r.node, r.message) for r in records]


def test_all_sites_and_dates(populated):
    assert ids(find_readings(populated, None)) == [
        ("field", 3, 1),
        ("lab", 3, 1),
        ("lab", 7, 5),
        ("lab", 3, 2),
        ("lab", 3, 3),
    ]


def test_one_site_all_dates(populated):
    assert [r.message for r in find_readings(populated, "lab")] == [1, 5, 2, 3]


@pytest.mark.parametrize(
    ("first", "last", "messages"),
    [
        (date(2026, 11, 27), None, [3]),
        (None, date(2026, 11, 26), [1, 5, 2]),
        (date(2026, 11, 26), date(2026, 11, 27), [1, 5, 2, 3]),
    ],
)
def test_open_ended_date_bounds(populated, first, last, messages):
    assert [r.message for r in find_readings(populated, "lab", first, last)] == messages


def test_several_nodes(populated):
    store_all(populated, [make(node=9, message=1, time=DAY1)])
    records = find_readings(populated, "lab", nodes={3, 9})
    assert [(r.node, r.message) for r in records] == [(3, 1), (9, 1), (3, 2), (3, 3)]


def test_excluded_nodes(populated):
    records = find_readings(populated, "lab", exclude_nodes={3})
    assert [(r.node, r.message) for r in records] == [(7, 5)]


def test_excluded_nodes_are_never_listed_or_fetched(counting):
    find_readings(counting, "lab", exclude_nodes={3})
    assert counting.listed == ["readings/site=lab/date=2026-11-26/node=07/"]
    assert all("node=03" not in key for key in counting.fetched)


def test_all_sites_lists_objects_only_under_date_prefixes(counting):
    find_readings(counting, None)
    assert counting.listed == [
        "readings/site=field/date=2026-11-26/",
        "readings/site=lab/date=2026-11-26/",
        "readings/site=lab/date=2026-11-27/",
    ]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"node": 3, "nodes": {7}},
        {"nodes": {3}, "exclude_nodes": {7}},
        {"node": 3, "exclude_nodes": {7}},
    ],
)
def test_conflicting_node_filters_are_rejected(populated, kwargs):
    with pytest.raises(ValueError):
        find_readings(populated, "lab", **kwargs)


def test_empty_store_or_unknown_site_is_empty(populated):
    assert find_readings(MemoryStore(), None) == []
    assert find_readings(populated, "nowhere") == []
    assert find_readings(populated, "lab", exclude_nodes={3, 7}) == []


def test_resent_reading_appears_once_across_all_sites(populated):
    store_all(populated, [make(site="field", node=3, message=1, time=DAY1)] * 3)
    assert len(find_readings(populated, None)) == 5


def test_unexpected_prefixes_are_skipped(populated):
    for key in [
        "readings/junk/x.json",
        "readings/site=lab/date=bogus/node=03/x.json",
        "readings/site=lab/date=2026-11-26/nodeX/x.json",
    ]:
        populated.objects[key] = (b"{}", "application/json")
    assert len(find_readings(populated, None)) == 5
    assert [r.node for r in find_readings(populated, "lab", exclude_nodes={3})] == [7]


# Same flows through the S3 adapter (moto)


def test_main_flow_through_s3(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="hast")
        store = S3Store("hast", client)
        store_all(store, [make(node=3, message=1), make(node=3, message=2, time=DAY1 + 1)])
        store_all(store, [make(node=3, message=1)])  # re-sent
        records = find_readings(store, "lab", date(2026, 11, 26), date(2026, 11, 26), node=3)
        assert [r.message for r in records] == [1, 2]


# hast-read reports store problems in one line, not a traceback


READ_ARGS = ["--bucket", "hast", "--site", "lab", "--from", "2026-11-26"]


def test_hast_read_missing_profile_is_one_line_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "credentials"))
    monkeypatch.setenv("AWS_PROFILE", "hast-reader")
    assert read_main(READ_ARGS) == 1
    err = capsys.readouterr().err
    assert err.startswith("hast-read: can't read s3://hast:")
    assert "hast-reader" in err
    assert "Traceback" not in err


def test_hast_read_missing_bucket_is_one_line_error(monkeypatch, capsys):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        assert read_main(READ_ARGS) == 1
    assert "NoSuchBucket" in capsys.readouterr().err


def test_hast_read_success_exits_zero(monkeypatch, capsys):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="hast")
        store_all(S3Store("hast"), [make(message=1)])
        assert read_main(READ_ARGS) == 0
    captured = capsys.readouterr()
    assert captured.err.strip() == "1 readings"
    assert captured.out.count("\n") == 2  # header + one row


# hast-read options for FEAT-001 (FR-018, UC-003, NFR-012)


@pytest.fixture
def aws(monkeypatch):
    """Mock S3 with a bucket "hast" holding two sites; HAST_BUCKET is unset."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("HAST_BUCKET", raising=False)
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="hast")
        store_all(
            S3Store("hast"),
            [
                make(node=3, message=1, time=DAY1),
                make(node=7, message=5, time=DAY1 + 60),
                make(node=3, message=3, time=DAY2),
                make(site="field", node=3, message=1, time=DAY1),
            ],
        )
        yield


def csv_rows(text):
    return [(row["site"], row["node"], row["message"]) for row in csv.DictReader(io.StringIO(text))]


def test_hast_read_whole_bucket(aws, capsys):
    assert read_main(["--bucket", "hast"]) == 0
    captured = capsys.readouterr()
    assert csv_rows(captured.out) == [
        ("field", "3", "1"),
        ("lab", "3", "1"),
        ("lab", "7", "5"),
        ("lab", "3", "3"),
    ]
    assert captured.err.strip() == "4 readings"


def test_hast_read_bucket_defaults_to_hast_bucket(aws, monkeypatch, capsys):
    monkeypatch.setenv("HAST_BUCKET", "hast")
    assert read_main(["--site", "field"]) == 0
    assert csv_rows(capsys.readouterr().out) == [("field", "3", "1")]


def test_hast_read_without_any_bucket_is_a_usage_error(monkeypatch, capsys):
    monkeypatch.delenv("HAST_BUCKET", raising=False)
    with pytest.raises(SystemExit) as exit_info:
        read_main(["--site", "lab"])
    assert exit_info.value.code == 2
    assert "HAST_BUCKET" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (
            ["--site", "lab", "--node", "3", "--node", "7"],
            [("lab", "3", "1"), ("lab", "7", "5"), ("lab", "3", "3")],
        ),
        (["--site", "lab", "--exclude-node", "3"], [("lab", "7", "5")]),
        (["--site", "lab", "--to", "2026-11-26"], [("lab", "3", "1"), ("lab", "7", "5")]),
        (["--site", "lab", "--from", "2026-11-27"], [("lab", "3", "3")]),
        (
            ["--from", "2026-11-26", "--to", "2026-11-27", "--exclude-node", "7", "--site", "lab"],
            [("lab", "3", "1"), ("lab", "3", "3")],
        ),
    ],
)
def test_hast_read_selections(aws, capsys, args, expected):
    assert read_main(["--bucket", "hast", *args]) == 0
    assert csv_rows(capsys.readouterr().out) == expected


@pytest.mark.parametrize(
    "args",
    [
        ["--node", "3"],  # node filters need --site
        ["--exclude-node", "3"],
        ["--site", "lab", "--node", "3", "--exclude-node", "7"],
        ["--site", "lab", "--node", "0"],  # IC-005: nodes are 1-15
        ["--site", "lab", "--node", "16"],
        ["--site", "lab", "--exclude-node", "x"],
        ["--from", "26-11-2026"],
        ["--workers", "0"],  # TASK-011: 1-64
        ["--workers", "65"],
        ["--workers", "many"],
    ],
)
def test_hast_read_usage_errors(monkeypatch, args):
    monkeypatch.setenv("HAST_BUCKET", "hast")
    with pytest.raises(SystemExit) as exit_info:
        read_main(args)
    assert exit_info.value.code == 2


def test_hast_read_output_file(aws, tmp_path, capsys):
    path = tmp_path / "lab.csv"
    assert read_main(["--bucket", "hast", "--site", "lab", "--output", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "3 readings"
    text = path.read_text(encoding="utf-8")
    assert csv_rows(text) == [("lab", "3", "1"), ("lab", "7", "5"), ("lab", "3", "3")]


def test_hast_read_store_error_leaves_no_output_file(aws, tmp_path, capsys):
    path = tmp_path / "out.csv"
    assert read_main(["--bucket", "missing", "--output", str(path)]) == 1
    assert "NoSuchBucket" in capsys.readouterr().err
    assert not path.exists()


def test_hast_read_unwritable_output_is_one_line_error(aws, tmp_path, capsys):
    path = tmp_path / "no-such-dir" / "out.csv"
    assert read_main(["--bucket", "hast", "--output", str(path)]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"hast-read: can't write {path}:")
    assert "Traceback" not in err


# TASK-011: concurrent fetching gives the same results, faster


class BarrierStore(MemoryStore):
    """A store whose get only returns once `parties` gets are waiting at the same time."""

    def __init__(self, parties, timeout):
        super().__init__()
        self.barrier = threading.Barrier(parties, timeout=timeout)

    def get(self, key):
        self.barrier.wait()
        return super().get(key)


def eight_readings(store):
    store_all(store, [make(node=n, message=m) for n in (3, 7) for m in (1, 2, 3, 4)])
    return store


def test_parallel_read_matches_sequential(populated):
    keys = list(select_keys(populated, None))
    assert list(read_records(populated, keys, workers=8)) == list(read_records(populated, keys))
    assert find_readings(populated, None, workers=8) == find_readings(populated, None)


def test_parallel_read_fetches_concurrently():
    store = eight_readings(BarrierStore(parties=4, timeout=10))
    assert len(find_readings(store, "lab", workers=4)) == 8


def test_sequential_read_fetches_one_at_a_time():
    store = eight_readings(BarrierStore(parties=2, timeout=0.2))
    with pytest.raises(threading.BrokenBarrierError):
        find_readings(store, "lab", workers=1)


def test_parallel_read_skips_invalid_objects(populated):
    key = "readings/site=lab/date=2026-11-26/node=03/0000000001-9.json"
    populated.objects[key] = (json.dumps({"schema": 99}).encode(), "application/json")
    records = find_readings(populated, "lab", nodes={3}, workers=8)
    assert [r.message for r in records] == [1, 2, 3]


def test_parallel_read_store_error_propagates():
    class FailingStore(MemoryStore):
        def get(self, key):
            if key.endswith("-3.json"):
                raise StoreError("AccessDenied: no")
            return super().get(key)

    store = eight_readings(FailingStore())
    with pytest.raises(StoreError):
        find_readings(store, "lab", workers=8)


@pytest.mark.parametrize("workers", [0, -1])
def test_workers_below_one_is_rejected(populated, workers):
    with pytest.raises(ValueError):
        find_readings(populated, "lab", workers=workers)


def test_hast_read_parallel_output_matches_sequential(aws, capsys):
    assert read_main(["--bucket", "hast", "--workers", "1"]) == 0
    sequential = capsys.readouterr().out
    assert read_main(["--bucket", "hast", "--workers", "8"]) == 0
    assert capsys.readouterr().out == sequential


def test_hast_read_parallel_store_error_is_one_line(aws, monkeypatch, capsys):
    def get(self, key):
        raise StoreError("AccessDenied: no")

    monkeypatch.setattr(S3Store, "get", get)
    assert read_main(["--bucket", "hast", "--workers", "8"]) == 1
    err = capsys.readouterr().err
    assert err == "hast-read: can't read s3://hast: AccessDenied: no\n"


def test_s3_store_connection_pool_follows_max_connections(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    assert S3Store("hast", max_connections=32).client.meta.config.max_pool_connections == 32
    assert S3Store("hast").client.meta.config.max_pool_connections == 10


# Output formats


def test_csv_and_jsonl_output():
    records = [make(message=1), make(message=2, time=DAY1 + 1)]
    out = io.StringIO()
    assert write_records(records, "csv", out) == 2
    lines = out.getvalue().splitlines()
    assert lines[0].startswith("schema,site,node,message,time")
    out = io.StringIO()
    write_records(records, "jsonl", out)
    assert [json.loads(line)["message"] for line in out.getvalue().splitlines()] == [1, 2]


# An independent tool reads the same layout


def test_duckdb_reads_the_layout(tmp_path):
    for record in [make(node=3, message=1), make(node=3, message=2, time=DAY1 + 1), make(node=7)]:
        path = tmp_path / object_key(record)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(record.to_json())
    con = query_duckdb.connect(str(tmp_path))
    rows = query_duckdb.daily_summary(con, str(tmp_path))
    assert [(r[0], str(r[1]), r[2], r[3]) for r in rows] == [
        ("lab", "2026-11-26", 3, 2),
        ("lab", "2026-11-26", 7, 1),
    ]
