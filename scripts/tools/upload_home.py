"""Bring the owner's home to S3, once, every file's bytes kept (mvp-online R3.5; design C3). The owner's step:
`make upload-home`, as the deploy profile, after the first deploy.

Every file under the home goes up under the bucket's `home/` prefix, but for the copy of the lake kept from
before `mvp-app` and hidden files. Each upload is checked against its MD5, and the lake's marker is set, so
the endpoint copies the lake on its first request. A home already on S3 is never overwritten. It reports
counts only.

Usage: python -m scripts.tools.upload_home [--home data/local]"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fantadamus.lake.home import DEFAULT_HOME
from fantadamus.lake.migrate import BACKUP
from fantadamus.lake.s3_lake import MARKER
from scripts.tools import private_config

PREFIX = "home"


class NotEmptyError(Exception):
    """The bucket already holds a home: nothing is uploaded over it."""


@dataclass(frozen=True)
class Counts:
    files: int
    left: int
    checked: int


def _kept(relative: Path) -> bool:
    return relative.parts[0] != BACKUP and not any(part.startswith(".") for part in relative.parts)


def upload(home: Path, client: Any, bucket: str, prefix: str, at: dt.datetime) -> Counts:
    there = client.list_objects_v2(Bucket=bucket, Prefix=f"{prefix}/", MaxKeys=1).get("KeyCount", 0)
    if there:
        raise NotEmptyError(f"{bucket}/{prefix}/ already holds a home: nothing uploaded")
    every = sorted(path for path in home.rglob("*") if path.is_file())
    kept = [path for path in every if _kept(path.relative_to(home))]
    checked = 0
    for path in kept:
        data = path.read_bytes()
        key = f"{prefix}/{path.relative_to(home).as_posix()}"
        sent = client.put_object(Bucket=bucket, Key=key, Body=data, IfNoneMatch="*")
        if sent["ETag"].strip('"') == hashlib.md5(data, usedforsecurity=False).hexdigest():
            checked += 1
    marker = json.dumps({"written": 1, "at": at.isoformat()}).encode("utf-8")
    client.put_object(Bucket=bucket, Key=f"{prefix}/lake/{MARKER}", Body=marker)
    return Counts(files=len(kept), left=len(every) - len(kept), checked=checked)


def report(counts: Counts) -> None:
    print(
        f"{counts.files} files uploaded and checked; {counts.left} left behind (the lake from before mvp-app,"
        " hidden files)"
        if counts.checked == counts.files
        else f"{counts.files} files uploaded, {counts.files - counts.checked} NOT matching their bytes:"
        " check them"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.tools.upload_home")
    parser.add_argument("--home", type=Path, default=DEFAULT_HOME)
    args = parser.parse_args(argv)
    try:
        config = private_config.load()
        bucket = private_config.value(config, "online", "bucket")
        profile = private_config.value(config, "aws", "deploy_profile")
        import boto3  # here, not at the top: only this owner's step needs AWS

        client = boto3.Session(profile_name=profile).client("s3")
        counts = upload(args.home, client, bucket, PREFIX, dt.datetime.now(dt.UTC))
    except (private_config.MissingConfigError, NotEmptyError) as error:
        print(error, file=sys.stderr)
        return 1
    report(counts)
    return 0 if counts.checked == counts.files else 1


if __name__ == "__main__":
    raise SystemExit(main())
