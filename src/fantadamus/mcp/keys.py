"""Each player's key (mvp-online R4.2, R4.3; design C4; ADR-0009).

A key is 32 random bytes, URL-safe, made by `make key` and printed once. Only its SHA-256 is stored: on AWS as
the SecureString `/fantadamus/keys/<user>`, locally in a git-ignored file. The endpoint keeps the hashes for
five minutes, so a replaced or withdrawn key takes effect within five minutes with no deploy. A presented key
is hashed and compared with each stored hash in constant time; nothing about a key is ever logged."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from fantadamus.core.clock import Clock
from fantadamus.lake.files import Files

REFRESH = dt.timedelta(minutes=5)
PATH = "/fantadamus/keys"

Hashes = Mapping[str, str]
"""Each player's user, with their key's SHA-256 in hex."""


def digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make_key() -> tuple[str, str]:
    """A new key, and the hash to store for it."""
    key = secrets.token_urlsafe(32)
    return key, digest(key)


@dataclass
class Keys:
    """The players' key hashes, from where they're kept, read again at most every five minutes."""

    load: Callable[[], Hashes]
    clock: Clock
    _hashes: Hashes = field(default_factory=dict)
    _read_at: dt.datetime | None = None

    def _current(self) -> Hashes:
        now = self.clock()
        if self._read_at is None or now - self._read_at >= REFRESH:
            self._hashes, self._read_at = dict(self.load()), now
        return self._hashes

    def user_for(self, authorization: str | None) -> str | None:
        """The player an `Authorization: Bearer <key>` header names, or None."""
        if not authorization or not authorization.startswith("Bearer "):
            return None
        presented = digest(authorization.removeprefix("Bearer ").strip())
        found = None
        for user, stored in self._current().items():
            if hmac.compare_digest(presented, stored):
                found = user
        return found


def ssm_hashes(client: Any, path: str = PATH) -> Callable[[], Hashes]:
    """The hashes kept in SSM Parameter Store under `path`, one parameter per player."""

    def load() -> Hashes:
        found: dict[str, str] = {}
        pages = client.get_paginator("get_parameters_by_path").paginate(Path=path, WithDecryption=True)
        for page in pages:
            for parameter in page["Parameters"]:
                found[parameter["Name"].rsplit("/", 1)[-1]] = parameter["Value"]
        return found

    return load


def file_hashes(files: Files, name: str) -> Callable[[], Hashes]:
    """The hashes in a private JSON file, `{"<user>": "<sha256>"}`, for `serve --http` on the Mac."""

    def load() -> Hashes:
        text = files.read(name)
        loaded: dict[str, str] = json.loads(text) if text is not None else {}
        return loaded

    return load
