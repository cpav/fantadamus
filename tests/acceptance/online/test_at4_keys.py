"""mvp-online AT-4 (R4.2, R4.3; design C4; ADR-0009): no key or a wrong one gets 401 and runs no tool; each
player's key gets that player's answer; keys are hashes, refreshed within five minutes, and never logged."""

from __future__ import annotations

import datetime as dt
import hashlib
import logging

import pytest
from starlette.testclient import TestClient

from fantadamus.mcp.http import Receive, Scope, Send, key_check
from fantadamus.mcp.keys import REFRESH, Keys, make_key

AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)


class Clock:
    def __init__(self) -> None:
        self.now = AT

    def __call__(self) -> dt.datetime:
        return self.now


async def _app(scope: Scope, receive: Receive, send: Send) -> None:
    """Stands in for MCP: says it ran."""
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"ran"})


def test_at4_a_made_key_is_long_and_stored_as_its_hash() -> None:
    key, digest = make_key()
    assert len(key) >= 43  # 32 random bytes, URL-safe
    assert digest == hashlib.sha256(key.encode()).hexdigest()
    assert key not in digest


def test_at4_no_key_or_a_wrong_one_is_refused_before_anything_runs() -> None:
    key, digest = make_key()
    keys = Keys(load=lambda: {"owner": digest}, clock=Clock())
    client = TestClient(key_check(_app, keys))
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": key}, {"X-Api-Key": key}):
        answer = client.post("/mcp", headers=headers)
        assert answer.status_code == 401
        assert answer.headers["www-authenticate"] == "Bearer"
        assert answer.text != "ran"
    assert client.post("/mcp", headers={"Authorization": f"Bearer {key}"}).text == "ran"


def test_at4_each_key_names_its_player() -> None:
    (mine, mine_hash), (theirs, theirs_hash) = make_key(), make_key()
    keys = Keys(load=lambda: {"owner": mine_hash, "friend": theirs_hash}, clock=Clock())
    assert keys.user_for(f"Bearer {mine}") == "owner"
    assert keys.user_for(f"Bearer {theirs}") == "friend"


def test_at4_a_replaced_key_works_within_five_minutes_without_a_deploy() -> None:
    (old, old_hash), (new, new_hash) = make_key(), make_key()
    stored = {"owner": old_hash}
    clock = Clock()
    keys = Keys(load=lambda: dict(stored), clock=clock)
    assert keys.user_for(f"Bearer {old}") == "owner"
    stored["owner"] = new_hash  # `make key` replaced it
    assert keys.user_for(f"Bearer {new}") is None  # not yet: the hashes are kept for a while
    clock.now = AT + REFRESH
    assert keys.user_for(f"Bearer {new}") == "owner"
    assert keys.user_for(f"Bearer {old}") is None
    assert dt.timedelta(minutes=5) == REFRESH


def test_at4_no_key_reaches_the_log(caplog: pytest.LogCaptureFixture) -> None:
    key, digest = make_key()
    client = TestClient(key_check(_app, Keys(load=lambda: {"owner": digest}, clock=Clock())))
    with caplog.at_level(logging.DEBUG):
        client.post("/mcp", headers={"Authorization": f"Bearer {key}"})
        client.post("/mcp", headers={"Authorization": "Bearer wrong-key-value"})
    assert key not in caplog.text
    assert digest not in caplog.text
    assert "wrong-key-value" not in caplog.text
