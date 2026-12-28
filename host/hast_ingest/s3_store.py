"""AWS S3 adapter for ObjectStore. The only module that imports boto3 (IC-010)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .store import PutResult, StoreError


class S3Store:
    """ObjectStore backed by one S3 bucket.

    Safe to share between threads: every method only uses the boto3 client, which is
    thread-safe.
    """

    def __init__(
        self, bucket: str, client: Any | None = None, max_connections: int | None = None
    ) -> None:
        """Use the given client, or create one from the standard AWS credential chain.

        Args:
            bucket: the bucket holding the readings.
            client: an S3 client to use instead of creating one (tests pass moto's).
            max_connections: size of a created client's HTTP connection pool; set it
                to the number of threads that will call this store at once. None
                keeps botocore's default (10).

        Raises:
            StoreError: if a client can't be created (e.g. an unknown AWS_PROFILE).
        """
        self.bucket = bucket
        if client is not None:
            self.client = client
            return
        config = Config(max_pool_connections=max_connections) if max_connections else None
        try:
            self.client = boto3.client("s3", config=config)
        except BotoCoreError as err:  # e.g. AWS_PROFILE names a profile that doesn't exist
            raise StoreError(str(err)) from err

    def put_if_absent(self, key: str, body: bytes, content_type: str) -> PutResult:
        """Conditional PUT with If-None-Match: *; an existing key returns EXISTS (412)."""
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=body,
                ContentType=content_type,
                IfNoneMatch="*",
            )
        except ClientError as err:
            if _status(err) == 412:
                return PutResult.EXISTS
            raise StoreError(_describe(err)) from err
        except BotoCoreError as err:
            raise StoreError(str(err)) from err
        return PutResult.CREATED

    def list_keys(self, prefix: str) -> Iterator[str]:
        """Yield every key under prefix (S3 lists keys in lexical order)."""
        paginator = self.client.get_paginator("list_objects_v2")
        try:
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for item in page.get("Contents", []):
                    yield item["Key"]
        except ClientError as err:
            raise StoreError(_describe(err)) from err
        except BotoCoreError as err:
            raise StoreError(str(err)) from err

    def list_children(self, prefix: str) -> Iterator[str]:
        """Yield the child prefixes directly under prefix (a Delimiter="/" listing)."""
        paginator = self.client.get_paginator("list_objects_v2")
        try:
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix, Delimiter="/"):
                for item in page.get("CommonPrefixes", []):
                    yield item["Prefix"]
        except ClientError as err:
            raise StoreError(_describe(err)) from err
        except BotoCoreError as err:
            raise StoreError(str(err)) from err

    def get(self, key: str) -> bytes:
        """Return an object's body; raise KeyError if it does not exist."""
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as err:
            if _status(err) == 404:
                raise KeyError(key) from err
            raise StoreError(_describe(err)) from err
        except BotoCoreError as err:
            raise StoreError(str(err)) from err
        return response["Body"].read()


def _describe(err: ClientError) -> str:
    error = err.response.get("Error", {})
    return f"{error.get('Code', 'error')}: {error.get('Message', str(err))}"


def _status(err: ClientError) -> int | None:
    return err.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
