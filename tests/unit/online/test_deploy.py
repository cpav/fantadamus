"""mvp-online R7.1, R7.3 (design C7, C9): `make deploy` runs only as fantadamus-deploy, checks the web
adapter's layer is in the region, shows the plan and applies only after `yes`, then runs the smoke test; the
players' e-mails never reach a command line. `make probe` reads each page once from AWS and keeps the result
private."""

from __future__ import annotations

import io
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError
from scripts.tools import apply

CONFIG = {
    "aws": {"admin_profile": "admin", "deploy_profile": "deploy", "region": "eu-north-1"},
    "online": {"bucket": "fantadamus-home-123456789012", "read_from_aws": "", "smoke_key": "smoke-key"},
    "players": {"owner": "owner@example.org", "friend": "friend@example.org"},
}
DEPLOY_ARN = "arn:aws:sts::123456789012:assumed-role/fantadamus-deploy/session"


class Client:
    def __init__(self, arn: str = DEPLOY_ARN, *, layer: bool = True, payload: Any = None) -> None:
        self.arn, self.layer, self.payload = arn, layer, payload

    def get_caller_identity(self) -> dict[str, str]:
        return {"Arn": self.arn, "Account": "123456789012"}

    def get_layer_version_by_arn(self, **call: str) -> dict[str, str]:
        if not self.layer:
            raise ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "no"}}, "Get")
        return {"LayerVersionArn": call["Arn"]}

    def invoke(self, **call: Any) -> dict[str, Any]:
        self.invoked = call
        return {"StatusCode": 200, "Payload": io.BytesIO(json.dumps(self.payload).encode())}


class Session:
    def __init__(self, client: Client) -> None:
        self.made = client

    def client(self, name: str) -> Client:
        return self.made


class Steps:
    def __init__(self) -> None:
        self.ran: list[tuple[tuple[str, ...], dict[str, str]]] = []

    def __call__(self, args: Sequence[str], env: Mapping[str, str]) -> int:
        self.ran.append((tuple(args), dict(env)))
        return 0

    def names(self) -> list[str]:
        return [args[2] for args, _ in self.ran]


def _deploy(
    session: Session, answer: str, steps: Steps, smoked: list[str], read: list[dict[str, str]] | None = None
) -> int:
    def output(_name: str, env: Mapping[str, str]) -> str:
        (read if read is not None else []).append(dict(env))
        return "https://abc.lambda-url.eu-north-1.on.aws/"

    def smoke(url: str, key: str, _session: object, _account: str, _bucket: str) -> list[str]:
        smoked.append(url)
        return []

    return apply.deploy(
        CONFIG,
        run=steps,
        ask=lambda _prompt: answer,
        session=lambda _profile, _region: session,
        build=lambda out: out / "fantadamus-lambda.zip",
        output=output,
        smoke=smoke,
    )


def test_deploy_shows_the_plan_applies_after_yes_and_smokes() -> None:
    steps, smoked = Steps(), list[str]()
    assert _deploy(Session(Client()), "yes", steps, smoked) == 0
    assert steps.names() == ["init", "plan", "apply"]
    init = steps.ran[0][0]
    assert "-backend-config=bucket=fantadamus-tfstate-123456789012" in init
    assert smoked == ["https://abc.lambda-url.eu-north-1.on.aws/"]


def test_deploy_applies_nothing_without_yes() -> None:
    steps, smoked = Steps(), list[str]()
    assert _deploy(Session(Client()), "no", steps, smoked) == 1
    assert steps.names() == ["init", "plan"]
    assert smoked == []


def test_deploy_runs_only_as_the_deploy_role() -> None:
    steps = Steps()
    assert _deploy(Session(Client("arn:aws:iam::123456789012:user/admin")), "yes", steps, []) == 1
    assert steps.ran == []


def test_deploy_stops_when_the_adapter_layer_is_not_in_the_region() -> None:
    steps = Steps()
    assert _deploy(Session(Client(layer=False)), "yes", steps, []) == 1
    assert steps.ran == []


def test_the_players_emails_reach_terraform_through_the_environment_only() -> None:
    steps = Steps()
    _deploy(Session(Client()), "yes", steps, [])
    for args, _ in steps.ran:
        assert not any("example.org" in arg for arg in args)
    plan_env = next(env for args, env in steps.ran if "plan" in args)
    assert json.loads(plan_env["TF_VAR_alert_emails"]) == CONFIG["players"]
    assert plan_env["TF_VAR_read_from_aws"] == ""
    assert plan_env["AWS_PROFILE"] == "deploy"


def test_the_probe_keeps_its_result_private_and_reports_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pages = [
        {"page": "round", "url": "https://www.fantacalcio-online.com/x", "status": 200, "recognised": True},
        {
            "page": "statistics",
            "url": "https://www.fantacalcio.it/y",
            "outcome": "BlockedError",
            "said": "403",
        },
    ]
    client = Client(payload={"probe": pages})
    assert apply.probe(CONFIG, session=lambda _p, _r: Session(client), out=tmp_path) == 0
    assert client.invoked["FunctionName"] == "fantadamus-collect"
    assert json.loads(client.invoked["Payload"]) == {"probe": True}
    (saved,) = tmp_path.glob("probe-*.json")
    assert json.loads(saved.read_text(encoding="utf-8")) == pages
    said = capsys.readouterr().out
    assert "www.fantacalcio-online.com: 1 page, 1 answered, 1 recognised" in said
    assert "www.fantacalcio.it: 1 page, 0 answered (BlockedError)" in said


@pytest.mark.parametrize(("online", "reserve"), [({}, "true"), ({"reserve_concurrency": False}, "false")])
def test_the_concurrency_caps_follow_the_private_configuration(online: dict[str, Any], reserve: str) -> None:
    steps = Steps()
    config = {**CONFIG, "online": {**CONFIG["online"], **online}}
    apply.deploy(
        config,
        run=steps,
        ask=lambda _prompt: "no",
        session=lambda _profile, _region: Session(Client()),
        build=lambda out: out / "fantadamus-lambda.zip",
    )
    plan_env = next(env for args, env in steps.ran if "plan" in args)
    assert plan_env["TF_VAR_reserve_concurrency"] == reserve


def test_the_outputs_are_read_as_the_deploy_profile() -> None:
    """The first deploy read them with the default profile, which can't read the state: the address came back
    empty and the smoke test had nothing to call (2026-12-15)."""
    read: list[dict[str, str]] = []
    assert _deploy(Session(Client()), "yes", Steps(), [], read) == 0
    assert read
    assert all(env["AWS_PROFILE"] == "deploy" for env in read)


def test_deploy_refuses_a_site_the_allowlist_doesnt_have() -> None:
    """A name in `[online] read_from_aws` that matches no approved site would be read nowhere, quietly: the
    deploy stops before planning (2026-12-15)."""
    steps = Steps()
    config = {**CONFIG, "online": {**CONFIG["online"], "read_from_aws": "www.fantacalcio.it,www.example.com"}}
    code = apply.deploy(
        config,
        run=steps,
        ask=lambda _prompt: "yes",
        session=lambda _profile, _region: Session(Client()),
        build=lambda out: out / "fantadamus-lambda.zip",
    )
    assert code == 1
    assert steps.ran == []
