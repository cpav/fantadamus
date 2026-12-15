"""The lake on S3, and its copy on the Lambda's disk for DuckDB (mvp-online R3.3; design C3).

DuckDB reads the lake from a local folder, as on the Mac. The lake's one writer, the collector, publishes what
it wrote and then moves a marker, `_written.json`. A reader refreshes its copy only when the marker has moved,
copying the objects whose ETags changed, `FETCHERS` at a time, and removing those gone. A request costs one
`GetObject` when nothing changed. Nothing is downloaded but the home's own files: no DuckDB extension."""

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

MARKER = "_written.json"
LAKE_COPY = Path(tempfile.gettempdir()) / "home" / "lake"
"""Where a Lambda keeps its copy: on AWS, `/tmp`, its own disk, private to its container."""
FETCHERS = 32
"""How many objects a refresh fetches at once: a cold copy is the whole lake, some 2,000 small files, which
one at a time took longer than the endpoint's 60 seconds (2026-12-15)."""
S3_POOL = Config(max_pool_connections=FETCHERS)
"""The S3 clients' settings: a connection for each fetch, where boto3 keeps 10 by default."""
STATE = ".copy.json"
"""Beside the copy: the marker it was made at, and each object's ETag."""


def _etag(data: bytes) -> str:
    """What S3 gives a file put whole: its MD5, quoted."""
    return f'"{hashlib.md5(data, usedforsecurity=False).hexdigest()}"'


@dataclass
class LakeCopy:
    """The lake under `prefix` in `bucket`, copied to `local`."""

    client: Any
    bucket: str
    prefix: str
    local: Path
    _state: dict[str, Any] = field(default_factory=dict)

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
        """Each object under the prefix, relative to it, with its ETag; the marker aside."""
        found: dict[str, str] = {}
        start = self._key("")
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=start):
            for item in page.get("Contents", []):
                relative = item["Key"][len(start) :]
                if relative and relative != MARKER:
                    found[relative] = item["ETag"]
        return found

    def _load_state(self) -> dict[str, Any]:
        if not self._state and (self.local / STATE).is_file():
            self._state = json.loads((self.local / STATE).read_text(encoding="utf-8"))
        return self._state

    def _fetch(self, relative: str) -> None:
        """One object into the copy, whole or not at all."""
        target = self.local / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        body: bytes = self.client.get_object(Bucket=self.bucket, Key=self._key(relative))["Body"].read()
        temporary = target.with_name(f".{target.name}.part")
        temporary.write_bytes(body)
        temporary.replace(target)

    def refresh(self) -> bool:
        """Bring the copy up to date if the collector has written since; whether anything was copied."""
        state = self._load_state()
        marker = self._marker()
        if marker is not None and state.get("marker") == marker:
            return False
        objects = self._objects()
        had: dict[str, str] = state.get("etags", {})
        changed = [relative for relative, etag in objects.items() if had.get(relative) != etag]
        with ThreadPoolExecutor(max_workers=FETCHERS) as pool:
            list(pool.map(self._fetch, changed))  # list: a failed fetch raises here
        gone = [relative for relative in had if relative not in objects]
        for relative in gone:
            (self.local / relative).unlink(missing_ok=True)
        self.local.mkdir(parents=True, exist_ok=True)
        self._state = {"marker": marker, "etags": objects}
        (self.local / STATE).write_text(json.dumps(self._state), encoding="utf-8")
        return bool(changed or gone)

    def publish(self, at: dt.datetime) -> int:
        """Upload what changed in the copy since it was refreshed, remove what was deleted, and move the
        marker: the collector's last step after a run (design C5). How many files went up."""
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
        if not sent and not gone and state.get("marker") is not None:
            return 0  # nothing written: the marker stays, and no reader copies anything
        previous = json.loads(self._marker() or '{"written": 0}')
        marker = json.dumps({"written": int(previous.get("written", 0)) + 1, "at": at.isoformat()})
        self.client.put_object(Bucket=self.bucket, Key=self._key(MARKER), Body=marker.encode("utf-8"))
        self._state = {"marker": marker, "etags": now}
        (self.local / STATE).write_text(json.dumps(self._state), encoding="utf-8")
        return sent
