"""mvp-online task 14 (R5.5; design C5): scoring a finished round is the collector's extra. When it fails, the
run still publishes the facts it read and checks the alerts, and says so in its log."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from fantadamus.advice.calibrate import Calibrator
from tests.aws_harness import BUCKET
from tests.integration.online.test_alert_runs import CHECKED, _runs
from tests.integration.online.test_collector import a_home


def test_a_failed_scoring_holds_back_neither_facts_nor_alerts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError("no such player")

    monkeypatch.setattr(Calibrator, "if_due", broken)
    with a_home(tmp_path) as (s3, env):
        ran = _runs(s3, env)({"due": True}, 0)  # the run reads the injured page itself
        bronze = s3.list_objects_v2(Bucket=BUCKET, Prefix="home/lake/bronze/injuries/").get("Contents", [])
    assert len(bronze) == 1  # published: the next answer and the next run find it
    assert ran["alerts"] == CHECKED
    assert ran["scored"] is None
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert {"scoring failed": "ValueError: no such player"} in lines
