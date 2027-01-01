"""S3 in memory, with the calls the home makes: for tests that make thousands of them, where `moto`'s HTTP
layer was most of their time (mvp-submissions P1). `tests/integration/submissions/test_memory_s3.py` holds its
answers to `moto`'s."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from botocore.exceptions import ClientError

PAGE = 1_000
"""How many objects S3 lists in one answer."""


def _error(code: str, call: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, call)


def _etag(data: bytes) -> str:
    return f'"{hashlib.md5(data, usedforsecurity=False).hexdigest()}"'


@dataclass
class MemoryS3:
    objects: dict[str, bytes] = field(default_factory=dict)

    def get_object(self, **asked: Any) -> dict[str, Any]:
        data = self.objects.get(asked["Key"])
        if data is None:
            raise _error("NoSuchKey", "GetObject")
        if asked.get("IfMatch", _etag(data)) != _etag(data):
            raise _error("PreconditionFailed", "GetObject")
        return {"Body": io.BytesIO(data), "ETag": _etag(data)}

    def head_object(self, **asked: Any) -> dict[str, Any]:
        if asked["Key"] not in self.objects:
            raise _error("404", "HeadObject")
        return {"ETag": _etag(self.objects[asked["Key"]])}

    def put_object(self, **asked: Any) -> dict[str, Any]:
        data = self.objects.get(asked["Key"])
        if data is None and "IfMatch" in asked:
            raise _error("NoSuchKey", "PutObject")
        if data is not None and ("IfNoneMatch" in asked or asked.get("IfMatch", _etag(data)) != _etag(data)):
            raise _error("PreconditionFailed", "PutObject")
        self.objects[asked["Key"]] = asked["Body"]
        return {"ETag": _etag(asked["Body"])}

    def delete_object(self, **asked: Any) -> dict[str, Any]:
        self.objects.pop(asked["Key"], None)
        return {}

    def get_paginator(self, name: str) -> MemoryS3:
        assert name == "list_objects_v2"
        return self

    def paginate(self, **asked: Any) -> Iterator[dict[str, Any]]:
        """The objects, `PAGE` at a time; no `Contents` when there are none."""
        prefix, delimiter = asked["Prefix"], asked.get("Delimiter")
        keys = sorted(key for key in self.objects if key.startswith(prefix))
        if delimiter:
            keys = [key for key in keys if delimiter not in key[len(prefix) :]]
        listed = [{"Key": key, "ETag": _etag(self.objects[key])} for key in keys]
        for start in range(0, max(len(listed), 1), PAGE):
            yield {"Contents": listed[start : start + PAGE]} if listed else {}
