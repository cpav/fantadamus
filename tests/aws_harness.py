"""AWS in the tests, all of it `moto`'s (mvp-online R10.1): fake credentials, no configuration file read, and
the home's bucket made empty for each use. No test reaches AWS."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final
from unittest import mock

import boto3
from moto import mock_aws

REGION: Final = "eu-north-1"
BUCKET = "fantadamus-home-123456789012"
FAKE = {
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_SESSION_TOKEN": "testing",
    "AWS_DEFAULT_REGION": REGION,
    "AWS_CONFIG_FILE": os.devnull,
    "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
}


@contextmanager
def aws() -> Iterator[Any]:
    """An S3 client on `moto`, with the home's bucket created and empty."""
    with mock.patch.dict(os.environ, FAKE), mock_aws():
        client = boto3.client("s3", region_name=REGION)
        client.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        yield client
