"""mvp-submissions R2.1, R2.2 (design C2): the wait and its limits, by the clock."""

from __future__ import annotations

import io
import re
import threading
from typing import Any

import pytest

from fantadamus.advice.submissions import NotStoredError, Submitted
from fantadamus.mcp import endpoint
from fantadamus.mcp.endpoint import HandOver
from fantadamus.web.sites import ROOT
from tests.collect_harness import FakeTime
from tests.submissions_harness import client_error, injury

GIVEN = Submitted.model_validate({"tool": "submit_injuries", "submitted_by": "friend", **injury()})


class Lambdas:
    """Busy for so many invokes, then the answer."""

    def __init__(self, busy: int, answer: bytes = b"", **also: Any) -> None:
        self.busy, self.answer, self.also, self.calls = busy, answer, also, 0

    def invoke(self, **_: Any) -> dict[str, Any]:
        self.calls += 1
        if self.calls <= self.busy:
            raise client_error("TooManyRequestsException")
        return {"Payload": io.BytesIO(self.answer), **self.also}


def _hand_over(client: Any, time: FakeTime) -> HandOver:
    return HandOver(client, "fantadamus-collect", sleep=time.sleep, monotonic=time.monotonic)


def test_it_waits_as_long_as_it_says_and_no_longer() -> None:
    time, client = FakeTime(), Lambdas(busy=10_000)
    began = time.monotonic()
    with pytest.raises(NotStoredError, match="busy"):
        _hand_over(client, time)(GIVEN)
    waited = time.monotonic() - began
    assert endpoint.BUSY_WAIT - endpoint.PAUSE <= waited <= endpoint.BUSY_WAIT
    assert client.calls > 10


def test_the_limits_fit_in_the_endpoints_minute() -> None:
    """Around what the design measured: a cold endpoint first; then a store after the longest wait, by a
    container that is warm, since it was busy; or one at once, by a cold collector."""
    cold_endpoint, warm_store, cold_store = 16, 6, 14
    stack = (ROOT / "infra" / "stack" / "functions.tf").read_text(encoding="utf-8")
    function = stack.split('resource "aws_lambda_function" "mcp"')[1].split("\n}\n")[0]
    timeout = re.search(r"^ +timeout += (\d+)$", function, re.MULTILINE)
    assert timeout is not None
    assert cold_endpoint + endpoint.HAND_OVER_LIMIT < int(timeout[1])
    assert max(endpoint.BUSY_WAIT + endpoint.PAUSE + warm_store, cold_store) < endpoint.HAND_OVER_LIMIT


@pytest.mark.parametrize(
    "client",
    [
        Lambdas(0, b'{"errorMessage": "SlowDown"}', FunctionError="Unhandled"),
        Lambdas(0, b'{"due": [], "published": 0, "scored": null, "alerts": {}}'),  # the old collector's run
        Lambdas(0, b"not json"),
    ],
)
def test_anything_but_a_receipt_or_a_reason_isnt_stored(client: Lambdas) -> None:
    with pytest.raises(NotStoredError, match="couldn't confirm"):
        _hand_over(client, FakeTime())(GIVEN)


def test_an_error_from_aws_isnt_stored() -> None:
    class Broken:
        def invoke(self, **_: Any) -> dict[str, Any]:
            raise client_error("ServiceException")

    with pytest.raises(NotStoredError, match="couldn't confirm"):
        _hand_over(Broken(), FakeTime())(GIVEN)


def test_a_collector_that_never_answers_is_left_at_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(endpoint, "HAND_OVER_LIMIT", 0.05)
    answered = threading.Event()

    class Hanging:
        def invoke(self, **_: Any) -> dict[str, Any]:
            answered.wait(5)
            return {"Payload": io.BytesIO(b"{}")}

    with pytest.raises(NotStoredError, match="couldn't confirm"):
        HandOver(Hanging(), "fantadamus-collect")(GIVEN)
    answered.set()
