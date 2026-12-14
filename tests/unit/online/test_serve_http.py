"""mvp-online R4.1, R4.6 (design C4): `serve --http` runs the same tools over HTTP on the Mac, behind the keys
in a local file, on 127.0.0.1 only; `serve` on stdio is unchanged."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from scripts.tools import keys as key_tool

from fantadamus.cli import __main__ as cli


def test_serve_http_listens_on_this_mac_only_behind_the_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hashes = tmp_path / "keys.json"
    key = key_tool.add_to_file(hashes, "owner")
    ran: dict[str, Any] = {}
    monkeypatch.setattr(cli, "_uvicorn_run", lambda app, **options: ran.update(app=app, **options))
    assert (
        cli.main(["serve", "--http", "--port", "8799", "--keys", str(hashes), "--home", str(tmp_path)]) == 0
    )
    assert ran["host"] == "127.0.0.1"
    assert ran["port"] == 8799
    assert callable(ran["app"])
    assert key not in hashes.read_text(encoding="utf-8")


def test_a_local_key_file_holds_hashes_only_and_keeps_the_others(tmp_path: Path) -> None:
    hashes = tmp_path / "keys.json"
    mine = key_tool.add_to_file(hashes, "owner")
    theirs = key_tool.add_to_file(hashes, "friend")
    stored = json.loads(hashes.read_text(encoding="utf-8"))
    assert set(stored) == {"owner", "friend"}
    assert mine not in hashes.read_text(encoding="utf-8")
    assert theirs not in hashes.read_text(encoding="utf-8")
    again = key_tool.add_to_file(hashes, "owner")  # a new key replaces the old
    assert again != mine
    assert json.loads(hashes.read_text(encoding="utf-8"))["friend"] == stored["friend"]


def test_keys_go_to_ssm_as_secure_strings_under_the_path() -> None:
    from moto import mock_aws

    from tests.aws_harness import FAKE, REGION

    with pytest.MonkeyPatch.context() as patch:
        for name, value in FAKE.items():
            patch.setenv(name, value)
        with mock_aws():
            import boto3

            ssm = boto3.client("ssm", region_name=REGION)
            key = key_tool.add_to_ssm(ssm, "friend")
            stored = ssm.get_parameter(Name="/fantadamus/keys/friend", WithDecryption=True)["Parameter"]
            assert stored["Type"] == "SecureString"
            assert stored["Value"] != key
            assert len(stored["Value"]) == 64
