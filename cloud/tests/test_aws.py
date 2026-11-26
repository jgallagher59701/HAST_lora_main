"""Tests for the S3 adapter and Lambda glue against moto's mock S3 (no real AWS)."""

import base64
import json

import boto3
import pytest
from moto import mock_aws

from hast_ingest.s3_store import S3Store
from hast_ingest.store import PutResult

BUCKET = "hast-test-bucket"
TOKEN = "s3cret"
RECORD = {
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
KEY = "readings/site=lab/date=2026-11-26/node=03/1795702991-1042.json"


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield client


def test_s3_put_if_absent_creates_then_reports_exists(s3):
    store = S3Store(BUCKET, s3)
    assert store.put_if_absent("a/b.json", b"first", "application/json") is PutResult.CREATED
    assert store.put_if_absent("a/b.json", b"second", "application/json") is PutResult.EXISTS
    assert store.get("a/b.json") == b"first"


def test_s3_list_and_get(s3):
    store = S3Store(BUCKET, s3)
    for key in ["p/2.json", "p/1.json", "q/1.json"]:
        store.put_if_absent(key, key.encode(), "application/json")
    assert list(store.list_keys("p/")) == ["p/1.json", "p/2.json"]
    with pytest.raises(KeyError):
        store.get("p/missing.json")


def event(body, token=TOKEN, method="POST", b64=False):
    text = json.dumps(body)
    return {
        "requestContext": {"http": {"method": method}},
        "headers": {"X-HAST-Token": token, "content-type": "application/json"},
        "body": base64.b64encode(text.encode()).decode() if b64 else text,
        "isBase64Encoded": b64,
    }


@pytest.fixture
def lambda_env(s3, monkeypatch):
    monkeypatch.setenv("HAST_BUCKET", BUCKET)
    monkeypatch.setenv("HAST_TOKEN", TOKEN)
    from hast_cloud import aws_lambda

    monkeypatch.setattr(aws_lambda, "_store", None)
    return aws_lambda


def test_lambda_stores_then_reports_duplicate(lambda_env, s3):
    first = lambda_env.handler(event(RECORD), None)
    assert first["statusCode"] == 201
    second = lambda_env.handler(event(RECORD, b64=True), None)
    assert second["statusCode"] == 200
    assert json.loads(second["body"]) == {"already_stored": KEY}
    stored = json.loads(s3.get_object(Bucket=BUCKET, Key=KEY)["Body"].read())
    assert stored == RECORD


def test_lambda_rejects_bad_token_and_method(lambda_env):
    assert lambda_env.handler(event(RECORD, token="nope"), None)["statusCode"] == 401
    assert lambda_env.handler(event(RECORD, method="GET"), None)["statusCode"] == 405


def test_lambda_store_failure_returns_503(lambda_env, monkeypatch):
    monkeypatch.setenv("HAST_BUCKET", "no-such-bucket")
    assert lambda_env.handler(event(RECORD), None)["statusCode"] == 503
