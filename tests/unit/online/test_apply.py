"""mvp-online R2.4 (design C2): `make bootstrap` shows who is calling and the plan, and applies only after the
owner types yes; the budget's e-mail never reaches a command line."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from scripts.tools import apply

CONFIG = {
    "aws": {"admin_profile": "admin", "deploy_profile": "deploy", "region": "eu-north-1"},
    "budget": {"amount": 10, "email": "owner@example.org"},
}


class Calls:
    def __init__(self) -> None:
        self.made: list[tuple[tuple[str, ...], dict[str, str]]] = []

    def __call__(self, args: Sequence[str], env: Mapping[str, str]) -> int:
        self.made.append((tuple(args), dict(env)))
        return 0


def _steps(calls: Calls) -> list[str]:
    return [" ".join(args[:3]) if args[0] == "aws" else args[2] for args, _ in calls.made]


def test_identity_then_plan_then_apply_after_yes() -> None:
    calls = Calls()
    assert apply.bootstrap(CONFIG, run=calls, ask=lambda _prompt: "yes") == 0
    assert _steps(calls) == ["aws sts get-caller-identity", "init", "plan", "apply"]
    assert all(env["AWS_PROFILE"] == "admin" for _, env in calls.made)


def test_anything_but_yes_applies_nothing() -> None:
    for answer in ("", "no", "y", "YES please"):
        calls = Calls()

        def ask(_prompt: str, said: str = answer) -> str:
            return said

        assert apply.bootstrap(CONFIG, run=calls, ask=ask) == 1
        assert "apply" not in _steps(calls)


def test_the_email_goes_through_the_environment_only() -> None:
    calls = Calls()
    apply.bootstrap(CONFIG, run=calls, ask=lambda _prompt: "yes")
    for args, _ in calls.made:
        assert not any("owner@example.org" in arg for arg in args)
    plan_env = next(env for args, env in calls.made if "plan" in args)
    assert plan_env["TF_VAR_budget_email"] == "owner@example.org"
    assert plan_env["TF_VAR_budget_amount"] == "10"


def test_a_failed_step_stops_before_the_next() -> None:
    def failing_plan(args: Sequence[str], env: Mapping[str, str]) -> int:
        return 1 if "plan" in args else 0

    asked: list[str] = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return "yes"

    assert apply.bootstrap(CONFIG, run=failing_plan, ask=ask) == 1
    assert asked == []


def test_make_bootstrap_runs_it() -> None:
    from scripts.checks._common import run_command

    dry = run_command(["make", "-n", "-s", "bootstrap"], cwd=apply.ROOT).stdout
    assert "scripts.tools.apply bootstrap" in dry
