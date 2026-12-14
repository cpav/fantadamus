"""mvp-online P2 (R4.2): whatever header arrives, only a known key names a player, and only its own."""

from __future__ import annotations

import datetime as dt
import hashlib

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.mcp.keys import Keys

KEYS = {"owner": "k-owner-" + "a" * 40, "friend": "k-friend-" + "b" * 40}
HASHES = {user: hashlib.sha256(key.encode()).hexdigest() for user, key in KEYS.items()}
AT = dt.datetime(2026, 12, 14, 12, tzinfo=dt.UTC)


def _keys() -> Keys:
    return Keys(load=lambda: HASHES, clock=lambda: AT)


@given(header=st.none() | st.text(max_size=80))
def test_p2_an_unknown_header_names_nobody(header: str | None) -> None:
    if header is not None and header.removeprefix("Bearer ").strip() in KEYS.values():
        return
    assert _keys().user_for(header) is None


@given(user=st.sampled_from(sorted(KEYS)), spaces=st.sampled_from(["", " "]))
def test_p2_a_known_key_names_its_own_player(user: str, spaces: str) -> None:
    assert _keys().user_for(f"Bearer {KEYS[user]}{spaces}") == user
