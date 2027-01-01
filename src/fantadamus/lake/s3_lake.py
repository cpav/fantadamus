"""The lake on S3, and its copy on the Lambda's disk for DuckDB (mvp-online R3.3; design C3).

DuckDB reads the lake from a local folder, as on the Mac. The lake's one writer, the collector, publishes what
it wrote and then moves a marker, `_written.json`. A reader refreshes its copy only when the marker has moved,
copying the objects whose ETags changed, `FETCHERS` at a time, and removing those gone. A request costs one
`GetObject` when nothing changed. Nothing is downloaded but the home's own files: no DuckDB extension.

The endpoint copies `silver/` alone, all an answer reads: bronze, a file for every read ever stored, had made
its start outlast Lambda's 10 seconds (R4.8). Such a copy is never published.

The collector copies what isn't bronze and lists bronze; a record is fetched when the store opens it
(mvp-cold-start design C2). On S3, bronze only grows: no publish deletes or replaces a record."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import tempfile
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

from botocore.config import Config
from botocore.exceptions import ClientError

from fantadamus.lake.duckdb_store import DESCRIPTION, SilverOnlyError
from fantadamus.lake.months import Description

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
BRONZE = "bronze/"
SILVER = "silver/"
STATE = ".copy.json"
"""Beside the copy: the marker it was made at, and each object's ETag."""
SILVER_STATE = ".silver.json"
"""The same for a silver-only copy. It has its own, so that neither kind takes the other's files for its own
in a folder both were made in."""
PARQUET_END = b"PAR1"
LISTED_STATE = ".listed.json"
"""The same for a copy that only lists bronze, with its records' ETags apart: nothing may take them for files
it holds."""


class RecordsError(RuntimeError):
    """A record of the lake that is missing, damaged or about to be lost: the run stops, and S3 keeps what it
    has (mvp-cold-start R3.2, R3.4)."""


def _counted(records: Collection[str]) -> str:
    return f"{len(records)} record{'' if len(records) == 1 else 's'}"


def _etag(data: bytes) -> str:
    """What S3 gives a file put whole: its MD5, quoted."""
    return f'"{hashlib.md5(data, usedforsecurity=False).hexdigest()}"'


@dataclass
class LakeCopy:
    """The lake under `prefix` in `bucket`, copied to `local`: all of it, `silver/` alone, or all but the
    records of `bronze/`, which are listed and fetched when they're opened."""

    client: Any
    bucket: str
    prefix: str
    local: Path
    silver_only: bool = False
    """For a reader: bronze is neither listed nor fetched, and the copy can't be published (R4.8)."""
    bronze_listed: bool = False
    """For the collector: a record is fetched only when its store opens it (mvp-cold-start R3)."""
    _state: dict[str, Any] = field(default_factory=dict)

    @property
    def _state_file(self) -> Path:
        name = SILVER_STATE if self.silver_only else LISTED_STATE if self.bronze_listed else STATE
        return self.local / name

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

    def _objects(self, folder: str = "") -> dict[str, str]:
        """Each object under `folder`, relative to the prefix, with its ETag; the marker aside."""
        found: dict[str, str] = {}
        start = self._key("")
        listed = start + folder
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=listed):
            for item in page.get("Contents", []):
                relative = item["Key"][len(start) :]
                if relative and relative != MARKER:
                    found[relative] = item["ETag"]
        return found

    def _load_state(self) -> dict[str, Any]:
        if not self._state and self._state_file.is_file():
            try:
                self._state = json.loads(self._state_file.read_text(encoding="utf-8"))
            except ValueError:  # torn: as if there were none
                self._state = {}
        return self._state

    def _save_state(self, marker: str | None, etags: dict[str, str], records: dict[str, str]) -> None:
        """Written whole or not at all, and the last thing a refresh or a publish does."""
        self._state = {"marker": marker, "etags": etags}
        if self.bronze_listed:
            self._state["records"] = records
        temporary = self._state_file.with_name(f"{self._state_file.name}.part")
        temporary.write_text(json.dumps(self._state), encoding="utf-8")
        temporary.replace(self._state_file)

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
        if self.bronze_listed and not state and self.local.exists():
            shutil.rmtree(self.local)  # without its state, nothing says that these files are the lake's
        before: dict[str, str] = dict(state.get("etags", {}))
        had = dict(before)
        for left in reversed(range(REFRESH_TRIES)):
            marker = self._marker()
            if marker is not None and state.get("marker") == marker:
                return False
            objects = self._objects(SILVER if self.silver_only else "")
            records = {name: objects.pop(name) for name in self._records_in(objects)}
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
        self._save_state(marker, objects, records)
        return bool(changed or gone)

    def _records_in(self, objects: Collection[str]) -> list[str]:
        """The objects this copy only lists."""
        return [name for name in objects if name.startswith(BRONZE)] if self.bronze_listed else []

    def _known(self) -> dict[str, str]:
        """The records S3 was last seen to hold, for a copy that only lists them."""
        known: dict[str, str] = self._load_state().get("records", {})
        return known

    def listed(self, source: str) -> Collection[str]:
        """The IDs of a source's records on S3, as last listed (mvp-cold-start design C1)."""
        folder = f"{BRONZE}{source}/"
        return {Path(name).stem for name in self._known() if name.startswith(folder)}

    def _holds(self, name: str, etag: str) -> bool:
        """Whether the copy has this version of the file. An ETag with a "-" isn't an MD5: it can't tell."""
        path = self.local / name
        return path.is_file() and ("-" in etag or _etag(path.read_bytes()) == etag)

    def fetch(self, source: str, part: str = "") -> None:
        """Put in the copy every record of a source whose ID holds `part`, as S3 lists them now: a list kept
        since the last refresh may lack one. Raises if one listed before is gone, or if one doesn't arrive."""
        folder = f"{BRONZE}{source}/"
        now = self._objects(folder)
        lost = [name for name in self._known() if name.startswith(folder) and name not in now]
        if lost:
            raise RecordsError(f"{_counted(lost)} of {source} gone from S3: no table is written without them")
        self._load_state().setdefault("records", {}).update(now)
        wanted = {name: etag for name, etag in now.items() if part in Path(name).stem}
        replaced = self._fetch_all(
            wanted, {name: etag for name, etag in wanted.items() if self._holds(name, etag)}
        )
        missing = [name for name, etag in wanted.items() if not self._holds(name, etag)]
        if missing:
            raise RecordsError(f"{_counted(missing)} of {source} not fetched whole") from replaced

    def _tables_files(self) -> set[str]:
        """The silver files that the copy's tables name."""
        found: set[str] = set()
        for path in (self.local / SILVER).glob(f"*/{DESCRIPTION}"):
            written = Description.model_validate_json(path.read_text(encoding="utf-8"))
            found |= {f"{SILVER}{path.parent.name}/{name}" for name in written.files.values()}
        return found

    def _refusal(self, sending: Collection[str], gone: Collection[str], marker: str | None) -> str | None:
        """Why publishing this copy would lose something S3 has, whatever left the copy so; None if it's
        safe. Nothing has been written yet (mvp-cold-start R3.4)."""
        known = self._known() | self._load_state().get("etags", {})
        harmed = [name for name in (*sending, *gone) if name.startswith(BRONZE) and name in known]
        if harmed:
            return f"publishing would delete or replace {_counted(harmed)} on S3"
        if not self.bronze_listed:
            return None
        if marker != self._load_state().get("marker"):
            return "another run published since this copy was refreshed: its tables may be older than S3's"
        cut = [name for name in sending if name.startswith(BRONZE) and not self._ends_whole(name)]
        if cut:
            return f"{_counted(cut)} cut short on disk: on S3, every rebuild would fail on it"
        named = self._tables_files() if gone else set()
        for name in gone:  # the one file a publish may delete: a silver one that a store has replaced
            if not name.startswith(SILVER) or name.endswith(f"/{DESCRIPTION}") or name in named:
                return f"the copy lost {name}, which S3 still needs"
        return None

    def _ends_whole(self, name: str) -> bool:
        """Whether a Parquet file has its end: the last thing written, and what says how to read it."""
        return (self.local / name).read_bytes().endswith(PARQUET_END)

    def _refuse(self, why: str) -> NoReturn:
        """Stop a publish. Without its state, the copy is made again from S3 by the next refresh."""
        self._state_file.unlink(missing_ok=True)
        raise RecordsError(why)

    def _send(self, name: str) -> None:
        """One file to S3. A record is only ever added: S3 refuses one whose name is taken, and the same bytes
        under it are a publish's that stopped half-way."""
        data = (self.local / name).read_bytes()
        if not name.startswith(BRONZE):
            self.client.put_object(Bucket=self.bucket, Key=self._key(name), Body=data)
            return
        try:
            self.client.put_object(Bucket=self.bucket, Key=self._key(name), Body=data, IfNoneMatch="*")
        except ClientError as error:
            if error.response["Error"]["Code"] not in _REPLACED:
                raise
            if self.client.head_object(Bucket=self.bucket, Key=self._key(name))["ETag"] != _etag(data):
                self._refuse(f"{name} is taken on S3 by another record")

    def publish(self, at: dt.datetime, *, always_mark: bool = False) -> int:
        """Send what changed in the copy since it was refreshed, records first, remove the silver files a
        store replaced, and move the marker: the collector's last step after a run (design C5). How many files
        went up. With `always_mark` the marker moves even when nothing changed: an earlier publish may have
        stopped just before it (mvp-submissions design C3).

        It compares everything first, and raises before its first write if a record would be lost; the copy is
        then made again from S3 by the next refresh. A silver-only copy always refuses."""
        if self.silver_only:
            raise SilverOnlyError("this copy of the lake has no bronze: publishing it could delete records")
        self.local.mkdir(parents=True, exist_ok=True)  # an empty lake has no folder yet
        state = self._load_state()
        had: dict[str, str] = state.get("etags", {})
        known = self._known() | had
        files = [path for path in sorted(self.local.rglob("*")) if path.is_file()]
        names = [path.relative_to(self.local).as_posix() for path in files if not path.name.startswith(".")]
        now = {name: _etag((self.local / name).read_bytes()) for name in names if name != MARKER}
        sending = [name for name, etag in now.items() if known.get(name) != etag]
        gone = had.keys() - now.keys()
        if not sending and not gone and state.get("marker") is not None and not always_mark:
            return 0  # nothing written: the marker stays, and no reader copies anything
        before = self._marker()
        refusal = self._refusal(sending, gone, before)
        if refusal is not None:
            self._refuse(f"{refusal}. Nothing was sent")
        for name in sending:
            self._send(name)
        for name in gone:
            self.client.delete_object(Bucket=self.bucket, Key=self._key(name))
        written = int(json.loads(before or '{"written": 0}').get("written", 0)) + 1
        marker = json.dumps({"written": written, "at": at.isoformat()})
        self.client.put_object(Bucket=self.bucket, Key=self._key(MARKER), Body=marker.encode("utf-8"))
        records = {name: now.pop(name) for name in self._records_in(list(now))}
        self._save_state(marker, now, self._known() | records)
        return len(sending)
