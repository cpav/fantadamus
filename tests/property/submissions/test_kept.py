"""mvp-submissions AT-5, P1 (R1.1, R2.3, R2.4, R4.1): for any order of submissions, repeats, failed
publishes, new collector containers and scheduled runs, the lake on S3 holds each submission reported stored
exactly once, and an endpoint's copy is that lake's silver after a refresh."""

from __future__ import annotations

import datetime as dt
import itertools
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from hypothesis import given
from hypothesis import strategies as st

from fantadamus.advice.submissions import NotStoredError, Submitted
from fantadamus.contracts.envelope import BronzeEnvelope
from fantadamus.domains.availability.silver import INJURIES
from fantadamus.domains.facts import read_silver
from fantadamus.lake.duckdb_store import LakeStore
from fantadamus.lake.s3_lake import LakeCopy
from fantadamus.mcp.endpoint import ANSWERED_BY, HandOver
from tests.aws_harness import BUCKET
from tests.hypothesis_profiles import disk_bound
from tests.memory_s3 import MemoryS3
from tests.submissions_harness import (
    NOON,
    ONLINE,
    Collector,
    client_error,
    injury,
    published,
    records,
    silver,
    tree,
)

NAMES = ("Rossi", "Neri", "Verdi")
STEPS = st.lists(
    st.one_of(
        st.tuples(st.just("submit"), st.sampled_from(NAMES), st.integers(0, 2)),
        st.tuples(st.just("fails"), st.sampled_from(NAMES), st.integers(0, 2)),
        st.tuples(st.just("run"), st.sampled_from(["injuries", "suspensions"]), st.just(0)),
        st.tuples(st.just("container"), st.just(""), st.just(0)),
    ),
    min_size=1,
    max_size=7,
)


def _sends(real: Callable[..., Any], left: int) -> Callable[..., Any]:
    """S3's `put_object`, refusing once it has sent `left` files."""
    sent = itertools.count(1)

    def put(**asked: Any) -> Any:
        if next(sent) > left:
            raise client_error("SlowDown", "PutObject")
        return real(**asked)

    return put


def _injured(record: BronzeEnvelope) -> str:
    return INJURIES.contract.model_validate(record.payload).clubs[0].players[0].name


@disk_bound
@given(steps=STEPS, puts=st.integers(0, 4))
def test_p1_each_submission_reported_stored_is_there_once(
    steps: list[tuple[str, str, int]], puts: int
) -> None:
    """`puts` is how many files a failing publish sends before it stops."""
    with tempfile.TemporaryDirectory() as made:
        s3, folder = MemoryS3({"home/lake/layout.json": b'{"version": 2}\n'}), Path(made)
        env = {"FANTADAMUS_BUCKET": BUCKET, "FANTADAMUS_PREFIX": "home"}
        collector = Collector(s3, env | ONLINE, folder)
        hand_over = HandOver(collector, "fantadamus-collect", lambda: ANSWERED_BY)
        reader = LakeCopy(s3, BUCKET, "home/lake", folder / "endpoint", silver_only=True)
        stored: set[tuple[str, dt.datetime]] = set()
        stopped = False  # the last publish that should have moved the marker stopped half-way
        for step, name, minutes in steps:
            collector.now += dt.timedelta(minutes=5)
            if step == "run":
                collector.injured = f"Bianchi {collector.now:%H%M}"
                collector.run({"facts": [name]})
            elif step == "container":
                collector.container += 1
            else:
                read = NOON - dt.timedelta(minutes=minutes)
                given_ = Submitted.model_validate(
                    {"tool": "submit_injuries", "submitted_by": "friend", **injury(name, read)}
                )
                sends = _sends(s3.put_object, puts if step == "fails" else 1000)
                with mock.patch.object(s3, "put_object", sends):
                    try:
                        hand_over(given_)
                    except NotStoredError:
                        assert step == "fails"
                        stopped = True
                    else:
                        stored.add((name, read))
                        stopped = False
            reader.refresh()
        # Only at the end: each shorter order is an example of its own.
        lake = published(s3, folder / "s3")
        if not stopped:  # until the next submission, readers may keep what they had
            assert tree(reader.local) == silver(lake)
        held = Counter((row.name, row.captured_at) for row in read_silver(LakeStore(lake), INJURIES))
        kept = Counter((_injured(record), record.captured_at) for record in records(lake))
        for one in stored:
            assert held[one] == 1
            assert kept[one] == 1
