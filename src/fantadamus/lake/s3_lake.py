"""The lake on S3, and its copy on the Lambda's disk for DuckDB (mvp-online R3.3; design C3).

DuckDB reads the lake from a local folder, as on the Mac. The lake's one writer, the collector, publishes what
it wrote and then moves a marker, `_written.json`. A reader refreshes its copy only when the marker has moved,
copying the objects whose ETags changed, `FETCHERS` at a time, and removing those gone. A request costs one
`GetObject` when nothing changed. Nothing is downloaded but the home's own files: no DuckDB extension.

The endpoint copies `silver/` alone, all an answer reads: bronze, a file for every read ever stored, had made
its start outlast Lambda's 10 seconds (R4.8). Such a copy is never published."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from botocore.config import Config
from botocore.exceptions import ClientError

from fantadamus.lake.duckdb_store import SilverOnlyError

MARKER = "_written.json"
LAKE_COPY = Path(tempfile.gettempdir()) / "home" / "lake"
"""Where a Lambda keeps its copy: on AWS, `/tmp`, its own disk, private to its container."""
FETCHERS = 32
"""How many objects a refresh fetches at once: a cold copy is the whole lake, some 2,000 small files, which
one at a time took longer than the endpoint's 60 seconds (2026-12-15)."""
S3_POOL = Config(max_pool_connections=FETCHERS)
"""The S3 clients' settings: a connection for each fetch, where boto3 keeps 10 by default."""
REFRESH_TRIES = 5
"""How often a refresh lists the lake again when the collector publishes meanwhile."""
_REPLACED = frozenset({"NoSuchKey", "404", "PreconditionFailed", "412"})
"""What S3 says of an object that is no longer as it was listed: gone, or another version."""
SILVER = "silver/"
STATE = ".copy.json"
"""Beside the copy: the marker it was made at, and each object's ETag."""
SILVER_STATE = ".silver.json"
"""The same for a silver-only copy. It has its own, so that neither kind takes the other's files for its own
in a folder both were made in."""


def _etag(data: bytes) -> str:
    """What S3 gives a file put whole: its MD5, quoted."""
    return f'"{hashlib.md5(data, usedforsecurity=False).hexdigest()}"'


@dataclass
class LakeCopy:
    """The lake under `prefix` in `bucket`, copied to `local`: all of it, or `silver/` alone."""

    client: Any
    bucket: str
    prefix: str
    local: Path
    silver_only: bool = False
    """For a reader: bronze is neither listed nor fetched, and the copy can't be published (R4.8)."""
    _state: dict[str, Any] = field(default_factory=dict)

    @property
    def _state_file(self) -> Path:
        return self.local / (SILVER_STATE if self.silver_only else STATE)

    def _key(self, relative: str) -> str:
        return f"{self.prefix.strip('/')}/{relative}"

    def _marker(self) -> str | None:
        try:
            found = self.client.get_object(Bucket=self.bucket, Key=self._key(MARKER))
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise
        text: str = found["Body"].read().decode("utf-8")
        return text

    def _objects(self) -> dict[str, str]:
        """Each object the copy is of, relative to the prefix, with its ETag; the marker aside."""
        found: dict[str, str] = {}
        start = self._key("")
        listed = start + SILVER if self.silver_only else start
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=listed):
            for item in page.get("Contents", []):
                relative = item["Key"][len(start) :]
                if relative and relative != MARKER:
                    found[relative] = item["ETag"]
        return found

    def _load_state(self) -> dict[str, Any]:
        if not self._state and self._state_file.is_file():
            self._state = json.loads(self._state_file.read_text(encoding="utf-8"))
        return self._state

    def _fetch(self, relative: str, etag: str) -> None:
        """One object into the copy, whole or not at all, and only as it was listed."""
        target = self.local / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        found = self.client.get_object(Bucket=self.bucket, Key=self._key(relative), IfMatch=etag)
        body: bytes = found["Body"].read()
        temporary = target.with_name(f".{target.name}.part")
        temporary.write_bytes(body)
        temporary.replace(target)

    def _fetch_all(self, objects: dict[str, str], had: dict[str, str]) -> ClientError | None:
        """The objects the copy doesn't have as listed, each noted in `had` once fetched; the error of one
        replaced since the listing, if any was."""

        def fetch(relative: str) -> ClientError | None:
            try:
                self._fetch(relative, objects[relative])
            except ClientError as error:
                if error.response["Error"]["Code"] not in _REPLACED:
                    raise
                return error
            had[relative] = objects[relative]
            return None

        changed = [relative for relative, etag in objects.items() if had.get(relative) != etag]
        with ThreadPoolExecutor(max_workers=FETCHERS) as pool:
            return next((error for error in list(pool.map(fetch, changed)) if error is not None), None)

    def refresh(self) -> bool:
        """Bring the copy up to date if the collector has written since; whether anything was copied. When the
        collector publishes meanwhile, the lake is listed again, and what was already fetched is kept
        (mvp-submissions design C4)."""
        state = self._load_state()
        before: dict[str, str] = dict(state.get("etags", {}))
        had = dict(before)
        for left in reversed(range(REFRESH_TRIES)):
            marker = self._marker()
            if marker is not None and state.get("marker") == marker:
                return False
            objects = self._objects()
            replaced = self._fetch_all(objects, had)
            if replaced is None:
                break
            if not left:
                raise replaced
        changed = had != before
        gone = [relative for relative in had if relative not in objects]
        for relative in gone:
            (self.local / relative).unlink(missing_ok=True)
        self.local.mkdir(parents=True, exist_ok=True)
        self._state = {"marker": marker, "etags": objects}
        self._state_file.write_text(json.dumps(self._state), encoding="utf-8")
        return bool(changed or gone)

    def publish(self, at: dt.datetime, *, always_mark: bool = False) -> int:
        """Upload what changed in the copy since it was refreshed, remove what was deleted, and move the
        marker: the collector's last step after a run (design C5). How many files went up. With `always_mark`
        the marker moves even when nothing changed: an earlier publish may have stopped just before it
        (mvp-submissions design C3). A silver-only copy refuses: what a copy lacks is deleted from S3."""
        if self.silver_only:
            raise SilverOnlyError("this copy of the lake has no bronze: publishing it could delete records")
        self.local.mkdir(parents=True, exist_ok=True)  # an empty lake has no folder yet
        state = self._load_state()
        had: dict[str, str] = dict(state.get("etags", {}))
        now: dict[str, str] = {}
        sent = 0
        for path in sorted(self.local.rglob("*")):
            relative = path.relative_to(self.local).as_posix()
            if not path.is_file() or path.name.startswith(".") or relative == MARKER:
                continue
            data = path.read_bytes()
            now[relative] = _etag(data)
            if had.get(relative) != now[relative]:
                self.client.put_object(Bucket=self.bucket, Key=self._key(relative), Body=data)
                sent += 1
        gone = had.keys() - now.keys()
        for relative in gone:
            self.client.delete_object(Bucket=self.bucket, Key=self._key(relative))
        if not sent and not gone and state.get("marker") is not None and not always_mark:
            return 0  # nothing written: the marker stays, and no reader copies anything
        previous = json.loads(self._marker() or '{"written": 0}')
        marker = json.dumps({"written": int(previous.get("written", 0)) + 1, "at": at.isoformat()})
        self.client.put_object(Bucket=self.bucket, Key=self._key(MARKER), Body=marker.encode("utf-8"))
        self._state = {"marker": marker, "etags": now}
        self._state_file.write_text(json.dumps(self._state), encoding="utf-8")
        return sent
