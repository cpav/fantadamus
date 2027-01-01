"""mvp-submissions R2.1, R2.2 (design C2): the wait and its limits, by the clock."""

from __future__ import annotations

import io
import os
import re
import threading
import time
from typing import Any
from unittest import mock

import boto3
import pytest
from botocore.exceptions import ConnectionClosedError

from fantadamus.advice.submissions import NotStoredError, Submitted
from fantadamus.mcp import endpoint
from fantadamus.mcp.endpoint import HandOver, RequestTime
from fantadamus.web.sites import ROOT
from tests.aws_harness import FAKE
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


def _hand_over(client: Any, time: FakeTime, left: float = endpoint.ANSWERED_BY) -> HandOver:
    return HandOver(client, "fantadamus-collect", lambda: left, sleep=time.sleep, monotonic=time.monotonic)


def test_it_waits_as_long_as_it_says_and_no_longer() -> None:
    time, client = FakeTime(), Lambdas(busy=10_000)
    began = time.monotonic()
    with pytest.raises(NotStoredError, match="busy"):
        _hand_over(client, time)(GIVEN)
    waited = time.monotonic() - began
    assert endpoint.BUSY_WAIT - endpoint.PAUSE <= waited <= endpoint.BUSY_WAIT
    assert client.calls > 10


def test_it_waits_less_when_the_request_has_less_time_left() -> None:
    """The store after the wait still fits: after a cold start, say."""
    time, client = FakeTime(), Lambdas(busy=10_000)
    began = time.monotonic()
    with pytest.raises(NotStoredError, match="busy"):
        _hand_over(client, time, left=30)(GIVEN)
    assert 30 - endpoint.STORING - endpoint.PAUSE <= time.monotonic() - began <= 30 - endpoint.STORING


def test_only_the_first_request_counts_the_containers_start() -> None:
    time = FakeTime()
    request = RequestTime(start_up=12.0, monotonic=time.monotonic)
    time.sleep(600)  # a container may be started long before its first request: only its start counts
    request.begin()
    assert request.left() == pytest.approx(endpoint.ANSWERED_BY - 12)
    time.sleep(5)
    assert request.left() == pytest.approx(endpoint.ANSWERED_BY - 17)
    request.begin()
    assert request.left() == pytest.approx(endpoint.ANSWERED_BY)


def test_the_times_fit_in_the_endpoints_minute() -> None:
    """Around what the design measured: this module's imports before a hand-over, and the store after a wait,
    by a container that was just running."""
    imports, answer, store = 7, 1, 2
    stack = (ROOT / "infra" / "stack" / "functions.tf").read_text(encoding="utf-8")
    function = stack.split('resource "aws_lambda_function" "mcp"')[1].split("\n}\n")[0]
    timeout = re.search(r"^ +timeout += (\d+)$", function, re.MULTILINE)
    assert timeout is not None
    assert imports + endpoint.ANSWERED_BY + answer < int(timeout[1])
    assert endpoint.BUSY_WAIT + endpoint.STORING <= endpoint.ANSWERED_BY
    assert store < endpoint.STORING


def test_the_aws_client_never_submits_again_by_itself() -> None:
    """Its second try would find the collector busy with the first, and say that nothing was stored."""
    sent: list[str] = []

    def lost(request: Any, **_: Any) -> Any:
        sent.append(request.url)
        raise ConnectionClosedError(endpoint_url=request.url)

    with mock.patch.dict(os.environ, FAKE):
        client = boto3.client("lambda", config=endpoint.ONE_TRY)
    client.meta.events.register("before-send.lambda.Invoke", lost)
    with pytest.raises(NotStoredError, match="couldn't confirm"):
        _hand_over(client, FakeTime())(GIVEN)
    assert len(sent) == 1


def test_the_lambda_tells_the_app_when_it_started_and_submits_with_that_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given: dict[str, Any] = {}
    monkeypatch.setattr(endpoint, "build", lambda *_, **also: given.update(also))
    with mock.patch.dict(os.environ, FAKE):
        endpoint.app()
    assert given["submits"].meta.config.retries["total_max_attempts"] == 1
    assert "total_max_attempts" not in given["lambdas"].meta.config.retries  # an answer's read, as before
    assert 0 < given["started"] < time.monotonic()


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


def test_a_collector_that_never_answers_is_left_at_the_limit() -> None:
    answered = threading.Event()

    class Hanging:
        def invoke(self, **_: Any) -> dict[str, Any]:
            answered.wait(5)
            return {"Payload": io.BytesIO(b"{}")}

    with pytest.raises(NotStoredError, match="couldn't confirm"):
        HandOver(Hanging(), "fantadamus-collect", lambda: 0.05)(GIVEN)
    answered.set()
