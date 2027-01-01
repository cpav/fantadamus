"""The S3 in memory that P1 runs on answers each call the home makes as `moto` does."""

from __future__ import annotations

from typing import Any

from botocore.exceptions import ClientError

from tests.aws_harness import BUCKET, aws
from tests.memory_s3 import MemoryS3

STALE = '"0123456789abcdef0123456789abcdef"'
CALLS: list[tuple[str, dict[str, Any]]] = [
    ("get_object", {"Key": "a/x"}),
    ("head_object", {"Key": "a/x"}),
    ("put_object", {"Key": "a/x", "Body": b"1", "IfMatch": STALE}),
    ("put_object", {"Key": "a/x", "Body": b"1", "IfNoneMatch": "*"}),
    ("put_object", {"Key": "a/x", "Body": b"2", "IfNoneMatch": "*"}),
    ("put_object", {"Key": "a/x", "Body": b"2", "IfMatch": STALE}),
    ("put_object", {"Key": "a/b/y", "Body": b"3"}),
    ("put_object", {"Key": "ab", "Body": b"4"}),
    ("get_object", {"Key": "a/x"}),
    ("get_object", {"Key": "a/x", "IfMatch": STALE}),
    ("get_object", {"Key": "gone", "IfMatch": STALE}),
    ("head_object", {"Key": "a/x"}),
    ("list_objects_v2", {"Prefix": "a/"}),
    ("list_objects_v2", {"Prefix": "a/", "Delimiter": "/"}),
    ("list_objects_v2", {"Prefix": "none/"}),
    ("delete_object", {"Key": "a/x"}),
    ("delete_object", {"Key": "a/x"}),
    ("list_objects_v2", {"Prefix": ""}),
]


def _answers(client: Any) -> list[Any]:
    found: list[Any] = []
    for name, asked in CALLS:
        try:
            if name == "list_objects_v2":
                pages = client.get_paginator(name).paginate(Bucket=BUCKET, **asked)
                found.append(
                    [(item["Key"], item["ETag"]) for page in pages for item in page.get("Contents", [])]
                )
                continue
            answer = getattr(client, name)(Bucket=BUCKET, **asked)
        except ClientError as error:
            found.append(error.response["Error"]["Code"])
        else:
            body = answer["Body"].read() if name == "get_object" else None
            found.append((body, answer.get("ETag")))
    return found


def test_it_answers_as_moto_does() -> None:
    with aws() as client:
        assert _answers(MemoryS3()) == _answers(client)
