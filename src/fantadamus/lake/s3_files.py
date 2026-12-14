"""Private files on S3, with conditional writes (mvp-online R3.1, R3.2; design C3).

The same four operations as `LocalFiles`, on one bucket under one prefix. A write is conditional on the
version this instance last saw: `If-Match` with the ETag of its last read or write, or `If-None-Match: *` when
the file wasn't there. A file never seen here is looked at first (`HeadObject`). When another writer got there
first, S3 answers 412 and the write raises `ConflictError`, so no change is lost silently: `update` reads
again and retries, and `append` does the same on its own, up to five times."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from botocore.exceptions import ClientError

from fantadamus.lake.files import ConflictError

APPEND_TRIES = 5
_ABSENT = ""
"""What `_seen` records for a file that isn't there."""
_CONFLICTS = {"PreconditionFailed", "ConditionalRequestConflict", "412", "409"}


class S3Files:
    """Files under `prefix` in `bucket`. Paths are relative, with `/`, and can't leave the prefix."""

    def __init__(self, client: Any, bucket: str, prefix: str) -> None:
        self.client, self.bucket, self.prefix = client, bucket, prefix.strip("/")
        self._seen: dict[str, str] = {}
        """Each key's ETag as this instance last saw it, or `_ABSENT`."""

    def _key(self, path: str) -> str:
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"a private file's path stays inside its folder, got {path!r}")
        return "/".join(part for part in (self.prefix, relative.as_posix()) if part and part != ".")

    def read(self, path: str) -> str | None:
        key = self._key(path)
        try:
            found = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
                self._seen[key] = _ABSENT
                return None
            raise
        self._seen[key] = found["ETag"]
        body: bytes = found["Body"].read()
        return body.decode("utf-8", errors="replace")  # a bad byte costs its line, as on disk

    def _look(self, key: str) -> str:
        try:
            return str(self.client.head_object(Bucket=self.bucket, Key=key)["ETag"])
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404", "NotFound"):
                return _ABSENT
            raise

    def write(self, path: str, text: str) -> None:
        key = self._key(path)
        seen = self._seen[key] if key in self._seen else self._look(key)
        condition = {"IfNoneMatch": "*"} if seen == _ABSENT else {"IfMatch": seen}
        try:
            body = text.encode("utf-8")
            written = self.client.put_object(Bucket=self.bucket, Key=key, Body=body, **condition)
        except ClientError as error:
            if error.response["Error"]["Code"] in _CONFLICTS:
                self._seen.pop(key, None)
                raise ConflictError(f"{key} changed since it was read") from error
            raise
        self._seen[key] = written["ETag"]

    def append(self, path: str, line: str) -> None:
        for attempt in range(APPEND_TRIES):
            text = self.read(path) or ""
            try:
                self.write(path, text + line + "\n")
                return
            except ConflictError:
                if attempt == APPEND_TRIES - 1:
                    raise

    def list(self, folder: str) -> list[str]:
        start = self._key(folder) if folder else self.prefix
        found: list[str] = []
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=f"{start}/" if start else "", Delimiter="/"
        )
        for page in pages:
            found += [item["Key"].rsplit("/", 1)[-1] for item in page.get("Contents", [])]
        return sorted(name for name in found if name and not name.startswith("."))
