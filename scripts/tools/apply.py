"""The owner's commands that change AWS (mvp-online R2.4, R7.1; design C2, C7). The agent never runs them: the
guard hook blocks `make bootstrap` and `make deploy` for it.

`bootstrap` runs as the admin profile from the private configuration. It shows who is calling, initialises the
module, shows the plan, and applies that plan only after the owner types `yes`. The budget's amount and e-mail
reach Terraform through `TF_VAR_*` variables, never a command line.

Usage: python -m scripts.tools.apply bootstrap
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from scripts.checks._common import run_command
from scripts.tools import private_config

ROOT = Path(__file__).resolve().parents[2]
TERRAFORM = str(ROOT / "bin" / "terraform")
BOOTSTRAP = "-chdir=" + str(ROOT / "infra" / "bootstrap")
PLAN = "bootstrap.tfplan"

Run = Callable[[Sequence[str], Mapping[str, str]], int]
Ask = Callable[[str], str]


def _stream(args: Sequence[str], env: Mapping[str, str]) -> int:
    """Run a command with its output on the owner's terminal."""
    return run_command(args, env=env, capture=False).returncode


def bootstrap(config: dict[str, Any], run: Run = _stream, ask: Ask = input) -> int:
    profile = private_config.value(config, "aws", "admin_profile")
    env = {
        **os.environ,
        "AWS_PROFILE": profile,
        "AWS_REGION": str(private_config.value(config, "aws", "region")),
        "TF_VAR_region": str(private_config.value(config, "aws", "region")),
        "TF_VAR_budget_amount": str(private_config.value(config, "budget", "amount")),
        "TF_VAR_budget_email": str(private_config.value(config, "budget", "email")),
    }
    steps: list[Sequence[str]] = [
        ["aws", "sts", "get-caller-identity", "--output", "table"],
        [TERRAFORM, BOOTSTRAP, "init", "-input=false"],
        [TERRAFORM, BOOTSTRAP, "plan", "-input=false", f"-out={PLAN}"],
    ]
    for args in steps:
        if run(args, env) != 0:
            print(f"Stopped: {' '.join(args[:3])} failed.", file=sys.stderr)
            return 1
    if ask(f"Apply this plan as {profile}, the identity shown above? Type yes to apply: ").strip() != "yes":
        print("Nothing applied.")
        return 1
    return run([TERRAFORM, BOOTSTRAP, "apply", "-input=false", PLAN], env)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["bootstrap"]:
        print("usage: python -m scripts.tools.apply bootstrap", file=sys.stderr)
        return 2
    try:
        return bootstrap(private_config.load())
    except private_config.MissingConfigError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
