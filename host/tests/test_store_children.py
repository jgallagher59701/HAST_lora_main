"""Child-prefix listing in the ObjectStore interface (FR-018, IC-010).

The in-memory store and the S3 adapter (moto) must agree on the same layout.
"""

import boto3
import pytest
from moto import mock_aws

from hast_ingest.s3_store import S3Store
from hast_ingest.store import MemoryStore

KEYS = [
    "readings/site=field/date=2026-11-26/node=03/1795702991-1.json",
    "readings/site=lab/date=2026-11-26/node=03/1795702991-1.json",
    "readings/site=lab/date=2026-11-26/node=03/1795703891-2.json",
    "readings/site=lab/date=2026-11-26/node=07/1795703051-5.json",
    "readings/site=lab/date=2026-11-27/node=03/1795789391-3.json",
    "readings/top-level.json",
    "other/thing.json",
]

CASES = [
    ("readings/", ["readings/site=field/", "readings/site=lab/"]),
    (
        "readings/site=lab/",
        ["readings/site=lab/date=2026-11-26/", "readings/site=lab/date=2026-11-27/"],
    ),
    (
        "readings/site=lab/date=2026-11-26/",
        [
            "readings/site=lab/date=2026-11-26/node=03/",
            "readings/site=lab/date=2026-11-26/node=07/",
        ],
    ),
    ("readings/site=lab/date=2026-11-26/node=03/", []),  # only objects below
    ("readings/site=nowhere/", []),
]


def fill(store):
    for key in KEYS:
        store.put_if_absent(key, b"{}", "application/json")


@pytest.mark.parametrize(("prefix", "expected"), CASES)
def test_memory_store_children(prefix, expected):
    store = MemoryStore()
    fill(store)
    assert list(store.list_children(prefix)) == expected


@pytest.mark.parametrize(("prefix", "expected"), CASES)
def test_s3_store_children_match_memory(monkeypatch, prefix, expected):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="hast")
        store = S3Store("hast", client)
        fill(store)
        assert list(store.list_children(prefix)) == expected


def test_s3_store_children_paginates(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="hast")
        store = S3Store("hast", client)
        for n in range(1005):  # more than one 1000-entry page
            store.put_if_absent(f"readings/site=s{n:04d}/x.json", b"{}", "application/json")
        children = list(store.list_children("readings/"))
        assert len(children) == 1005
        assert children == sorted(children)
